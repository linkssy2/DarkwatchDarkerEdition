#ifdef DARKWATCH_NATIVE_LINUX
#include <arpa/inet.h>
#include <cerrno>
#include <sys/socket.h>
#include <unistd.h>
#include "xbe_online_linux_http.h"
#else
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#include <winhttp.h>
#endif
#include "xbe_online_guest_net.h"
#include "xbe_online_console.h"
#include "xbe_online_ethernet.h"
#include "xbe_online_peer_route.h"
#include "xbe_online_nat.h"
#include "xbe_online_nat_crypto.h"
#include "xbe_online_net_diagnostics.h"
#include "kernel/kernel.h"
#include <deque>
#include "../online_service.h"
#include <map>
#include <mutex>
#include <thread>

namespace dispatch {uint32_t HostThunk(X86Func* fn);}

namespace trial_guest_net {
using namespace kernel;
using trial_ethernet::Bytes;
namespace {
#ifdef DARKWATCH_NATIVE_LINUX
using Socket=int;
using AddressLength=socklen_t;
constexpr Socket InvalidSocket=-1;
constexpr int WouldBlock=EWOULDBLOCK;
inline Socket UdpSocket(){return ::socket(AF_INET,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,IPPROTO_UDP);}
inline int SocketError(){return errno;}
inline void CloseSocket(Socket socket){::close(socket);}
inline uint64_t Milliseconds(){
    return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
#else
using Socket=SOCKET;
using AddressLength=int;
constexpr Socket InvalidSocket=INVALID_SOCKET;
constexpr int WouldBlock=WSAEWOULDBLOCK;
inline Socket UdpSocket(){return ::socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);}
inline int SocketError(){return WSAGetLastError();}
inline void CloseSocket(Socket socket){closesocket(socket);}
inline uint64_t Milliseconds(){return GetTickCount64();}
#endif
constexpr size_t kQueueLimit=256,kPortLimit=64;
struct Configuration {bool enabled=false;uint32_t ip=0;trial_peer_route::Endpoint relay;};
const Configuration& Config(){
    static const Configuration result=[] {
        Configuration c;const char* ip=std::getenv("DARKWATCH_XBL_GUEST_IP");
        if(!ip||!*ip)return c;
        if(!trial_online::RuntimeConsole())throw std::runtime_error("Guest network requires a selected console profile");
        const std::string text=ip,prefix="192.168.77.";
        if(text.compare(0,prefix.size(),prefix)!=0)throw std::runtime_error("Invalid guest network address");
        const auto suffix=text.substr(prefix.size());unsigned last=0;
        if(suffix.empty()||suffix.size()>3||(suffix.size()>1&&suffix[0]=='0'))throw std::runtime_error("Invalid guest network address");
        for(char digit:suffix){if(digit<'0'||digit>'9')throw std::runtime_error("Invalid guest network address");last=last*10+digit-'0';}
        if(last<2||last>254)throw std::runtime_error("Invalid guest network address");
        if(const char* relay=std::getenv("DARKWATCH_XBL_RELAY_SERVER");relay&&*relay)c.relay=trial_peer_route::Parse(relay);
        c.ip=0xc0a84d00|last;c.enabled=true;return c;
    }();return result;
}
void Range(uint32_t address,uint32_t size){
    if(!address||uint64_t(address)+size>0x100000000ull)throw std::invalid_argument("Invalid Ethernet guest range");
    for(uint64_t p=address&~uint64_t(4095);p<uint64_t(address)+size;p+=4096)
        if(!mem::IsCommitted(uint32_t(p)))throw std::invalid_argument("Unmapped Ethernet guest range");
}
#ifndef DARKWATCH_NATIVE_LINUX
struct Internet {
    HINTERNET handle;
    explicit Internet(HINTERNET h):handle(h){if(!h)throw std::runtime_error("Guest DNS connection failed");}
    ~Internet(){WinHttpCloseHandle(handle);}
    operator HINTERNET()const{return handle;}
};
#endif
Bytes Dns(const Bytes& query){
    if(query.size()<12||query.size()>1472||(query[2]&0x80))return {};
#ifdef DARKWATCH_NATIVE_LINUX
    const auto response=trial_online::linux_http::Request("/api/v1/dns-query",true,
        std::string_view(reinterpret_cast<const char*>(query.data()),query.size()),{},true);
    if(response.status!=200){LOG_FIRST(8,"Guest DNS HTTP failure: status=%u",unsigned(response.status));return {};}
    Bytes reply(response.body.begin(),response.body.end());
#else
    Internet session(WinHttpOpen(L"Darkwatch/GuestDNS",WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,nullptr,nullptr,0));
    WinHttpSetTimeouts(session,2000,2000,2000,2000);
    Internet connection(WinHttpConnect(session,L"online.xb.live",INTERNET_DEFAULT_HTTPS_PORT,0));
    Internet request(WinHttpOpenRequest(connection,L"POST",L"/api/v1/dns-query",nullptr,WINHTTP_NO_REFERER,WINHTTP_DEFAULT_ACCEPT_TYPES,WINHTTP_FLAG_SECURE));
    DWORD redirects=WINHTTP_OPTION_REDIRECT_POLICY_NEVER;
    if(!WinHttpSetOption(request,WINHTTP_OPTION_REDIRECT_POLICY,&redirects,sizeof redirects)||
       !WinHttpSendRequest(request,L"Content-Type: application/dns-message\r\nAccept: application/dns-message\r\n",DWORD(-1),
           const_cast<uint8_t*>(query.data()),DWORD(query.size()),DWORD(query.size()),0)||!WinHttpReceiveResponse(request,nullptr))return {};
    DWORD status=0,size=sizeof status;
    if(!WinHttpQueryHeaders(request,WINHTTP_QUERY_STATUS_CODE|WINHTTP_QUERY_FLAG_NUMBER,nullptr,&status,&size,nullptr)||status!=200){
        LOG_FIRST(8,"Guest DNS HTTP failure: status=%u",unsigned(status));return {};
    }
    Bytes reply;std::array<uint8_t,512> buffer{};DWORD count=0;
    do{if(!WinHttpReadData(request,buffer.data(),DWORD(buffer.size()),&count)||reply.size()+count>1472)return {};reply.insert(reply.end(),buffer.begin(),buffer.begin()+count);}while(count);
#endif
    if(reply.size()<12||reply[0]!=query[0]||reply[1]!=query[1]||!(reply[2]&0x80))return {};
    return reply;
}
struct Work {uint64_t generation;Bytes frame;};
struct State {
    std::mutex queue_mutex;
    std::recursive_mutex callback_mutex;
    std::deque<Work> transmit,receive;
    uint64_t generation=1;
    uint32_t object=0,callback=0,dpc=0,buffer=0;
    bool dpc_queued=false,started=false;
    std::atomic<bool> attached{false};
    uint64_t drops=0;
};
State& S(){static auto* state=new State;return *state;}
void QueueReceive(Bytes bytes,uint64_t generation){
    auto& s=S();bool wake=false;
    {std::lock_guard lock(s.queue_mutex);
        if(generation!=s.generation||!s.attached)return;
        if(s.receive.size()>=kQueueLimit){++s.drops;return;}
        s.receive.push_back({generation,std::move(bytes)});
        if(!s.dpc_queued){s.dpc_queued=true;wake=true;}
    }
    if(wake)QueueDpc(s.dpc,0,0);
}
uint32_t CallThis(X86Context& ctx,uint32_t object,uint32_t method,std::initializer_list<uint32_t> args){
    Range(object,4);const auto table=R32(object);Range(table+method,4);
    struct Restore {X86Context& ctx;uint32_t ecx;~Restore(){ctx.ecx=ecx;}} restore{ctx,ctx.ecx};
    ctx.ecx=object;return CallGuest(ctx,R32(table+method),args);
}
X86_FUNC(Pump){
    auto& s=S();std::lock_guard callback_lock(s.callback_mutex);
    const auto irql=G<uint8_t>(Current()->kpcr+0x24);
    struct RestoreIrql{uint8_t value;~RestoreIrql(){G<uint8_t>(Current()->kpcr+0x24)=value;}} restore{irql};
    G<uint8_t>(Current()->kpcr+0x24)=2;
    for(unsigned i=0;i<32;++i){
        Work work;
        {std::lock_guard lock(s.queue_mutex);if(s.receive.empty())break;work=std::move(s.receive.front());s.receive.pop_front();if(work.generation!=s.generation)continue;}
        if(!s.callback||work.frame.size()<14||work.frame.size()>1514)continue;
        std::memcpy(HostPtr(s.buffer),work.frame.data(),work.frame.size());
        // Retail callback takes payload (without Ethernet header) and little-endian EtherType.
        const uint32_t type=work.frame[12]|uint32_t(work.frame[13])<<8;
        CallThis(ctx,s.callback,4,{uint32_t(work.frame[0]&1),s.buffer+14,uint32_t(work.frame.size()-14),type});
    }
    bool again;
    {std::lock_guard lock(s.queue_mutex);again=!s.receive.empty();s.dpc_queued=again;}
    if(again)QueueDpc(s.dpc,0,0);
    Return(ctx,0,4);
}
void Worker(){
    auto& s=S();std::map<uint16_t,Socket> ports;uint64_t epoch=0;
    const char* diagnostic_option=std::getenv("DARKWATCH_SESSION_LOG");
    Diagnostics diagnostics(diagnostic_option&&std::strcmp(diagnostic_option,"1")==0);
    auto active_relay=Config().relay;uint64_t service_epoch=0;
    trial_peer_route::Relay routes(active_relay);
    std::unique_ptr<trial_nat::Transport<trial_nat::Crypto>> nat;
    bool nat_failed=false;size_t nat_peers=0,nat_direct=0;bool nat_registered=false;
    auto close=[&]{for(auto [port,socket]:ports)CloseSocket(socket);ports.clear();routes.Reset();nat.reset();nat_failed=false;nat_peers=nat_direct=0;nat_registered=false;};
    auto send=[&](Socket socket,trial_peer_route::Endpoint target,const Bytes& payload){
        sockaddr_in remote{};remote.sin_family=AF_INET;remote.sin_port=htons(target.port);remote.sin_addr.s_addr=htonl(target.ip);
        const int sent=sendto(socket,reinterpret_cast<const char*>(payload.data()),int(payload.size()),0,reinterpret_cast<sockaddr*>(&remote),sizeof remote);
        if(sent==-1){diagnostics.Error(Diagnostics::SendError,SocketError());return false;}
        diagnostics.Add(Diagnostics::UdpSent);return true;
    };
    trial_ethernet::Bridge bridge(trial_online::RuntimeConsole()->mac,Config().ip,
        [&](Bytes frame){QueueReceive(std::move(frame),epoch);},
        [&](trial_ethernet::Datagram datagram){
            if(datagram.destination==((Config().ip&0xffffff00)|1)&&datagram.destination_port==53){
                try{auto answer=Dns(datagram.payload);if(!answer.empty()){
                    diagnostics.Add(Diagnostics::DnsReply);
                    LOG_FIRST(8,"Guest DNS reply: bytes=%u",unsigned(answer.size()));
                    QueueReceive(bridge.Udp(datagram.destination,53,datagram.source_port,answer),epoch);
                }else {diagnostics.Add(Diagnostics::DnsFailure);LOG_FIRST(8,"Guest DNS empty or invalid reply");}}
                catch(const std::exception&){diagnostics.Add(Diagnostics::DnsFailure);LOG_FIRST(4,"Guest DNS request failed");}return;
            }
            auto it=ports.find(datagram.source_port);
            if(it==ports.end()){
                if(ports.size()>=kPortLimit){LOG_FIRST(4,"Guest UDP port limit reached");return;}
                Socket socket=UdpSocket();if(socket==InvalidSocket){diagnostics.Error(Diagnostics::BindError,SocketError());return;}
                sockaddr_in local{};local.sin_family=AF_INET;local.sin_port=htons(datagram.source_port);
#ifdef DARKWATCH_NATIVE_LINUX
                if(::bind(socket,reinterpret_cast<sockaddr*>(&local),sizeof local)){
#else
                u_long nonblocking=1;
                if(bind(socket,reinterpret_cast<sockaddr*>(&local),sizeof local)||ioctlsocket(socket,FIONBIO,&nonblocking)){
#endif
                    const int error=SocketError();diagnostics.Error(Diagnostics::BindError,error);CloseSocket(socket);
                    LOG_FIRST(8,"Guest UDP bind failed: port=%u error=%d",unsigned(datagram.source_port),error);return;
                }
                it=ports.emplace(datagram.source_port,socket).first;
            }
            if(datagram.source_port==3074&&active_relay.Valid()&&!nat&&!nat_failed){
                try{
                    // Reference advertises the routed host interface, not the virtual guest IP.
                    Socket probe=UdpSocket();
                    if(probe==InvalidSocket)throw std::runtime_error("NAT interface socket failed");
                    sockaddr_in target{};target.sin_family=AF_INET;target.sin_port=htons(active_relay.port);target.sin_addr.s_addr=htonl(active_relay.ip);
                    sockaddr_in local{};AddressLength size=sizeof local;
                    const bool ready=connect(probe,reinterpret_cast<sockaddr*>(&target),sizeof target)==0&&getsockname(probe,reinterpret_cast<sockaddr*>(&local),&size)==0;
                    CloseSocket(probe);
                    if(!ready)throw std::runtime_error("NAT interface lookup failed");
                    nat=std::make_unique<trial_nat::Transport<trial_nat::Crypto>>(trial_online::RuntimeConsole()->serial,
                        trial_online::RuntimeConsole()->online_key,active_relay,trial_peer_route::Endpoint{ntohl(local.sin_addr.s_addr),3074});
                    LOG_FIRST(4,"Guest NAT initialized on game UDP socket");
                }catch(const std::exception&){nat_failed=true;LOG_FIRST(4,"Guest NAT initialization failed; relay remains available");}
            }
            if(datagram.source_port==3074&&nat){
                try{
                    if(auto direct=nat->Send({datagram.destination,datagram.destination_port},datagram.payload,Milliseconds())){
                        if(send(it->second,direct->endpoint,direct->bytes)){diagnostics.Add(Diagnostics::DirectSent);return;}
                    }
                }catch(const std::exception&){nat.reset();nat_failed=true;LOG_FIRST(4,"Guest NAT send failed; relay remains available");}
            }
            const auto destinations=routes.Send(datagram.source_port,{datagram.destination,datagram.destination_port},
                datagram.payload.data(),datagram.payload.size(),Milliseconds());
            for(unsigned i=0;i<destinations.count;++i){
                const auto target=destinations.endpoints[i];
                if(!send(it->second,target,datagram.payload))
                    LOG_FIRST(8,"Guest UDP send failed");
                else {
                    if(datagram.destination!=active_relay.ip||datagram.destination_port!=active_relay.port)
                        if(target==active_relay)diagnostics.Add(Diagnostics::RelayedSent);
                    LOG_FIRST(24,"Guest UDP sent: source_port=%u destination_port=%u bytes=%u",
                        unsigned(datagram.source_port),unsigned(target.port),unsigned(datagram.payload.size()));
                }
            }
        });
    for(;;){
        auto service=darkwatch::online_service::Snapshot();
        const auto next_epoch=service?service->generation:0;
        if(next_epoch!=service_epoch){
            close();service_epoch=next_epoch;
            active_relay=service?trial_peer_route::Parse(service->session.relay):Config().relay;
            routes=trial_peer_route::Relay(active_relay);
            std::lock_guard lock(s.queue_mutex);++s.generation;s.transmit.clear();s.receive.clear();
        }
        Work work;bool have=false;
        {std::lock_guard lock(s.queue_mutex);
            if(epoch!=s.generation){close();epoch=s.generation;diagnostics.Reset(Milliseconds());}
            if(!s.transmit.empty()){work=std::move(s.transmit.front());s.transmit.pop_front();have=work.generation==epoch;}
        }
        if(have&&!bridge.Transmit(work.frame.data(),work.frame.size())){
            // Header properties only: never log addresses, identifiers or packet payloads.
            const auto& f=work.frame;const bool ipv4=f.size()>=34&&trial_ethernet::Be16(f.data()+12)==0x800;
            LOG_FIRST(16,"Guest Ethernet frame rejected: reason=%s bytes=%u type=%04X protocol=%u fragment=%04X source_mac_match=%u",
                bridge.Rejection(),unsigned(f.size()),f.size()>=14?unsigned(trial_ethernet::Be16(f.data()+12)):0,
                ipv4?unsigned(f[23]):0,ipv4?unsigned(trial_ethernet::Be16(f.data()+20)):0,
                unsigned(f.size()>=12&&std::equal(trial_online::RuntimeConsole()->mac.begin(),trial_online::RuntimeConsole()->mac.end(),f.begin()+6)));
        }
        for(auto [port,socket]:ports){
            std::array<uint8_t,1473> bytes{};sockaddr_in from{};AddressLength from_size=sizeof from;
            const int count=recvfrom(socket,reinterpret_cast<char*>(bytes.data()),int(bytes.size()),0,reinterpret_cast<sockaddr*>(&from),&from_size);
            if(count==-1){
                const int error=SocketError();
                if(error!=WouldBlock)diagnostics.Error(Diagnostics::ReceiveError,error);
            }
            if(count>=0&&count<=1472){
                diagnostics.Add(Diagnostics::UdpReceived);
                if(port==3074&&count>=4&&std::memcmp(bytes.data(),"XNAT",4)==0){
                    diagnostics.Add(Diagnostics::NatReceived);
                    LOG_FIRST(8,"Guest NAT packet: bytes=%u kind=%u",unsigned(count),count>=6?unsigned(bytes[5]):0);
                    if(nat)try{
                        std::vector<trial_nat::Packet> replies;std::optional<trial_nat::Packet> game;
                        nat->Receive({ntohl(from.sin_addr.s_addr),ntohs(from.sin_port)},Bytes(bytes.begin(),bytes.begin()+count),Milliseconds(),replies,game);
                        for(const auto& reply:replies)send(socket,reply.endpoint,reply.bytes);
                        if(game)QueueReceive(bridge.Udp(game->endpoint.ip,game->endpoint.port,port,game->bytes),epoch);
                    }catch(const std::exception&){nat.reset();nat_failed=true;LOG_FIRST(4,"Guest NAT receive failed; relay remains available");}
                    continue;
                }
                routes.Receive(port,{ntohl(from.sin_addr.s_addr),ntohs(from.sin_port)},bytes.data(),size_t(count),Milliseconds());
                LOG_FIRST(24,"Guest UDP received: source_port=%u destination_port=%u bytes=%u",unsigned(ntohs(from.sin_port)),unsigned(port),unsigned(count));
                QueueReceive(bridge.Udp(ntohl(from.sin_addr.s_addr),ntohs(from.sin_port),port,Bytes(bytes.begin(),bytes.begin()+count)),epoch);
            }
        }
        if(nat)try{
            const auto it=ports.find(3074);
            if(it!=ports.end())for(const auto& packet:nat->Tick(Milliseconds())){
                const bool sent=send(it->second,packet.endpoint,packet.bytes);
                if(sent&&packet.bytes.size()>=6&&packet.bytes[5]==1)diagnostics.Registration(Milliseconds());
                LOG_FIRST(8,"Guest NAT transmission: bytes=%u kind=%u sent=%u",unsigned(packet.bytes.size()),unsigned(packet.bytes[5]),unsigned(sent));
            }
            if(nat_registered!=nat->Registered()||nat_peers!=nat->PeerCount()||nat_direct!=nat->DirectCount()){
                nat_registered=nat->Registered();nat_peers=nat->PeerCount();nat_direct=nat->DirectCount();
                LOG_FIRST(32,"Guest NAT state: registered=%u peers=%u direct=%u",unsigned(nat_registered),unsigned(nat_peers),unsigned(nat_direct));
            }
        }catch(const std::exception&){nat.reset();nat_failed=true;LOG_FIRST(4,"Guest NAT maintenance failed; relay remains available");}
        if(diagnostics.Enabled()&&(have||!ports.empty())){
            uint64_t drops;{std::lock_guard lock(s.queue_mutex);drops=s.drops;}
            if(const char* line=diagnostics.Poll(Milliseconds(),nat&&nat->Registered(),nat?nat->PeerCount():0,nat?nat->DirectCount():0,drops))LOGR("%s",line);
        }
        if(!have)std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
}
X86_FUNC(Unused){Return(ctx,kInvalidParameter,0);}
X86_FUNC(Initialize){
    Args a{ctx};Range(a[2],6);Range(a[3],4);auto& s=S();std::lock_guard lock(s.callback_mutex);
    if(!s.started){
#ifndef DARKWATCH_NATIVE_LINUX
        WSADATA data{};if(WSAStartup(MAKEWORD(2,2),&data)){Return(ctx,kUnsuccessful,4);return;}
#endif
        s.started=true;std::thread(Worker).detach();
    }
    std::memcpy(HostPtr(a[2]),trial_online::RuntimeConsole()->mac.data(),6);W32(a[3],1);Return(ctx,0,4);
}
X86_FUNC(Attach){
    auto& s=S();Args a{ctx};Range(a[0],4);Range(R32(a[0]),16);
    std::lock_guard lock(s.callback_mutex);s.callback=a[0];s.attached=true;Return(ctx,0,1);
}
X86_FUNC(Detach){
    auto& s=S();std::lock_guard callback_lock(s.callback_mutex);
    s.attached=false;s.callback=0;
    {std::lock_guard lock(s.queue_mutex);++s.generation;s.receive.clear();s.transmit.clear();}
    Return(ctx,0,0);
}
X86_FUNC(Send){
    auto& s=S();Args a{ctx};const auto packet=a[0],address=a[1],size=a[2];
    Range(packet,20);if(size<14||size>1514){Return(ctx,kInvalidParameter,3);return;}Range(address,size);
    std::lock_guard callback_lock(s.callback_mutex);
    {std::lock_guard lock(s.queue_mutex);
        if(s.transmit.size()<kQueueLimit&&s.attached){const auto* bytes=static_cast<const uint8_t*>(HostPtr(address));s.transmit.push_back({s.generation,Bytes(bytes,bytes+size)});}
        else ++s.drops;
    }
    // Completion releases the guest-owned packet; the host queue owns a copy.
    if(s.callback)CallThis(ctx,s.callback,0,{packet});Return(ctx,0,3);
}
X86_FUNC(Available){auto& s=S();std::lock_guard lock(s.queue_mutex);Return(ctx,s.attached&&s.transmit.size()<kQueueLimit,0);}
}
bool Enabled(){return Config().enabled;}
uint32_t LinkState(){return Enabled()?0x0b:0;}
void BindCurrentThread(){
    if(!Enabled()||!Current())return;auto& s=S();std::lock_guard lock(s.callback_mutex);
    if(!s.object){
        s.object=mem::AllocSystem(64,16);s.dpc=mem::AllocSystem(32,16);s.buffer=mem::AllocSystem(1536,16);
        if(!s.object||!s.dpc||!s.buffer)throw std::runtime_error("Cannot allocate guest Ethernet interface");
        W32(s.object,s.object+32);W32(s.object+4,0x58424436);
        X86Func* methods[]={Unused,Initialize,Attach,Detach,Unused,Send,Available};
        for(unsigned i=0;i<7;++i)W32(s.object+32+i*4,dispatch::HostThunk(methods[i]));
        W32(s.dpc+0x0c,dispatch::HostThunk(Pump));
    }
    W32(R32(Current()->kpcr+0x20)+0x24c,s.object);
}
}
