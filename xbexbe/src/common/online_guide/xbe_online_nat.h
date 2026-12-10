#pragma once
#include "xbe_online_nat_wire.h"
#include <optional>
#include <limits>

namespace trial_nat {
using Address=trial_peer_route::Endpoint;
struct Packet {Address endpoint;Bytes bytes;};
inline bool TaggedEqual(const uint8_t* a,const uint8_t* b,size_t n){unsigned diff=0;for(size_t i=0;i<n;++i)diff|=a[i]^b[i];return diff==0;}
inline bool GamePayload(const Bytes& p,const std::array<uint8_t,3>& spi){
    if(p.size()<24||p.size()>1408)return false;
    const auto kind=p[0]&15;
    return ((kind>=4&&kind<=6)||kind>=13)&&std::equal(spi.begin(),spi.end(),p.begin()+1);
}
template<class Crypto> class Transport {
    struct Probe {Address endpoint;std::array<uint8_t,12> token{};uint64_t sent=0;};
    struct Peer {
        Grant grant;uint64_t expires=0,created=0,next_probe=0,last_echo=0,nominate_at=0,next_nominate=0;
        uint64_t tx=0,rx=0,window=0,rate_at=0;unsigned rate_count=0;
        Address logical{},selected{},pending{};std::array<uint8_t,12> selection_token{};
        bool direct=false,disabled=false,nominated=false;
        std::vector<Address> reachable;std::vector<Probe> probes;
    };
    Registration<Crypto> registration_;
    Address server_,local_;
    Bytes registration_packet_;
    uint64_t nonce_at_=0,next_register_=0,attempt_at_=0;
    bool registered_=false;
    std::vector<Peer> peers_;
    static Bytes Header(const Peer& peer,uint8_t kind){
        Bytes packet(24);packet[0]='X';packet[1]='N';packet[2]='A';packet[3]='T';packet[4]=1;packet[5]=kind;packet[6]=peer.grant.direction;
        std::copy(peer.grant.id.begin(),peer.grant.id.end(),packet.begin()+8);return packet;
    }
    static void Sign(Bytes& bytes,const std::array<uint8_t,32>& key){
        const auto tag=Crypto::Hmac(key.data(),key.size(),bytes.data(),bytes.size());bytes.insert(bytes.end(),tag.begin(),tag.end());
    }
    static Bytes Control(const Peer& p,uint8_t kind,const std::array<uint8_t,12>& token){
        auto bytes=Header(p,kind);bytes.insert(bytes.end(),token.begin(),token.end());Sign(bytes,p.grant.key);return bytes;
    }
    static std::array<uint8_t,32> DataKey(const Peer& p,uint8_t direction){
        constexpr uint8_t label[]="XNAT data v1";Bytes bytes(label,label+sizeof(label)-1);bytes.push_back(direction);
        return Crypto::Hmac(p.grant.key.data(),p.grant.key.size(),bytes.data(),bytes.size());
    }
    static bool Candidate(const Peer& p,Address endpoint){return std::find(p.grant.candidates.begin(),p.grant.candidates.end(),endpoint)!=p.grant.candidates.end();}
    static void Select(Peer& p,uint64_t now,std::vector<Packet>& output){
        if(!p.logical.Valid()||p.disabled||(p.direct&&p.grant.direction==0))return;
        if(p.grant.direction==0&&!p.nominated&&!p.reachable.empty()){
            p.selected=p.reachable.front();Crypto::Random(p.selection_token.data(),p.selection_token.size());
            p.nominated=true;p.nominate_at=now;p.next_nominate=now;
        }
        if(p.grant.direction==0&&p.nominated&&now>=p.next_nominate){
            output.push_back({p.selected,Control(p,6,p.selection_token)});p.next_nominate=now+200;
        }
        if(p.grant.direction==1&&p.pending.Valid()&&std::find(p.reachable.begin(),p.reachable.end(),p.pending)!=p.reachable.end()){
            output.push_back({p.pending,Control(p,7,p.selection_token)});p.selected=p.pending;p.pending={};p.direct=true;p.last_echo=now;
        }
    }
public:
    bool Registered()const{return registered_;}
    size_t PeerCount()const{return peers_.size();}
    size_t DirectCount()const{return std::count_if(peers_.begin(),peers_.end(),[](const Peer& p){return p.direct&&!p.disabled;});}
    Transport(const std::array<uint8_t,12>& serial,const std::array<uint8_t,16>& key,Address server,Address local)
        :registration_(serial,key,server),server_(server),local_(local){}
    std::vector<Packet> Tick(uint64_t now){
        std::vector<Packet> output;
        if(now>=next_register_){
            if(registration_packet_.empty()||registered_){attempt_at_=now;}
            if(registration_packet_.empty()||registered_||now-nonce_at_>=10000){
                registration_packet_=registration_.Start(local_,now);nonce_at_=now;registered_=false;
            }
            output.push_back({server_,registration_packet_});
            // Reference 14045889F: retry for five seconds, then back off for thirty.
            next_register_=now+(now-attempt_at_<5000?500:30000);
        }
        peers_.erase(std::remove_if(peers_.begin(),peers_.end(),[&](const Peer& p){return now>=p.expires;}),peers_.end());
        for(auto& p:peers_){
            if(p.disabled)continue;
            if((p.direct&&now-p.last_echo>=3000)||(!p.direct&&now-p.created>=3000)){
                if(p.selected.Valid())output.push_back({p.selected,Control(p,9,{})});p.disabled=true;p.direct=false;continue;
            }
            if(now>=p.next_probe){
                p.next_probe=now+(p.direct?1000:200);
                for(auto endpoint:p.grant.candidates){
                    if(p.direct&&endpoint!=p.selected)continue;
                    Probe probe{endpoint,{},now};Crypto::Random(probe.token.data(),probe.token.size());
                    if(p.probes.size()>=32)p.probes.erase(p.probes.begin());p.probes.push_back(probe);
                    output.push_back({endpoint,Control(p,4,probe.token)});
                }
            }
            Select(p,now,output);
        }
        return output;
    }
    std::optional<Packet> Send(Address destination,const Bytes& payload,uint64_t now){
        Peer* found=nullptr;
        for(auto& p:peers_)if(!p.disabled&&now<p.expires&&GamePayload(payload,p.grant.send_spi)){
            if(found)return {};found=&p;
        }
        if(!found)return {};auto& p=*found;
        if(p.logical.Valid()&&p.logical!=destination)return {};
        p.logical=destination;
        if(!p.direct||now-p.last_echo>=3000||p.tx==std::numeric_limits<uint64_t>::max())return {};
        auto bytes=Header(p,8);const auto seq=++p.tx;
        for(unsigned i=0;i<8;++i)bytes.push_back(uint8_t(seq>>(56-i*8)));
        bytes.insert(bytes.end(),payload.begin(),payload.end());Sign(bytes,DataKey(p,p.grant.direction));return Packet{p.selected,std::move(bytes)};
    }
    // Returns true for every XNAT marker, including rejected controls: never inject it into guest XNet.
    bool Receive(Address source,const Bytes& bytes,uint64_t now,std::vector<Packet>& replies,std::optional<Packet>& game){
        if(bytes.size()<4||bytes[0]!='X'||bytes[1]!='N'||bytes[2]!='A'||bytes[3]!='T')return false;
        if(bytes.size()<8||bytes[4]!=1||bytes[7])return true;
        if(source==server_){
            Grant grant;if(!registration_.Accept(source,bytes,now,grant))return true;
            // Reference 140459453: an admitted peer grant also acknowledges registration.
            const auto acknowledge=[&]{registered_=true;next_register_=now+10000;};
            if(grant.registration){acknowledge();return true;}
            for(auto& p:peers_)if(p.grant.id==grant.id){
                if(!p.disabled&&p.grant.key==grant.key&&p.grant.direction==grant.direction&&p.grant.receive_spi==grant.receive_spi&&p.grant.send_spi==grant.send_spi){
                    p.expires=now+grant.lifetime_ms;acknowledge();
                }
                return true;
            }
            if(peers_.size()<64){Peer p;p.expires=now+grant.lifetime_ms;p.created=now;p.grant=std::move(grant);peers_.push_back(std::move(p));acknowledge();}
            return true;
        }
        if(bytes.size()<24||!source.Valid())return true;
        auto it=std::find_if(peers_.begin(),peers_.end(),[&](const Peer& p){return !p.disabled&&now<p.expires&&std::equal(p.grant.id.begin(),p.grant.id.end(),bytes.begin()+8);});
        if(it==peers_.end())return true;auto& p=*it;
        if(bytes[6]!=1-p.grant.direction||!Candidate(p,source))return true;
        if(bytes[5]==8){
            if(bytes.size()<88||bytes.size()>1472||!p.direct||source!=p.selected||!p.logical.Valid())return true;
            const auto key=DataKey(p,bytes[6]);const auto tag=Crypto::Hmac(key.data(),key.size(),bytes.data(),bytes.size()-32);
            if(!TaggedEqual(tag.data(),bytes.data()+bytes.size()-32,32))return true;
            Bytes payload(bytes.begin()+32,bytes.end()-32);if(!GamePayload(payload,p.grant.receive_spi))return true;
            uint64_t seq=0;for(unsigned i=24;i<32;++i)seq=seq<<8|bytes[i];
            if(!seq||(seq<=p.rx&&(p.rx-seq>=64||(p.window&(uint64_t(1)<<(p.rx-seq))))))return true;
            if(seq>p.rx){const auto delta=seq-p.rx;p.window=delta>=64?1:(p.window<<delta)|1;p.rx=seq;}
            else p.window|=uint64_t(1)<<(p.rx-seq);
            game=Packet{p.logical,std::move(payload)};return true;
        }
        if(bytes.size()!=68||!((bytes[5]>=4&&bytes[5]<=7)||bytes[5]==9))return true;
        const auto tag=Crypto::Hmac(p.grant.key.data(),p.grant.key.size(),bytes.data(),36);
        if(!TaggedEqual(tag.data(),bytes.data()+36,32))return true;
        if(now-p.rate_at>=1000){p.rate_at=now;p.rate_count=0;}if(++p.rate_count>64)return true;
        std::array<uint8_t,12> token{};std::copy_n(bytes.begin()+24,12,token.begin());
        switch(bytes[5]){
        case 4:replies.push_back({source,Control(p,5,token)});break;
        case 5:{
            const auto probe=std::find_if(p.probes.begin(),p.probes.end(),[&](const Probe& v){return v.endpoint==source&&v.token==token&&now>=v.sent&&now-v.sent<3000;});
            if(probe==p.probes.end())break;p.probes.erase(probe);
            if(std::find(p.reachable.begin(),p.reachable.end(),source)==p.reachable.end())p.reachable.push_back(source);
            if(p.direct&&source==p.selected)p.last_echo=now;break;
        }
        case 6:if(p.grant.direction==1){p.pending=source;p.selection_token=token;}break;
        case 7:if(p.grant.direction==0&&p.nominated&&source==p.selected&&token==p.selection_token){p.direct=true;p.last_echo=now;}break;
        case 9:p.disabled=true;p.direct=false;break;
        }
        Select(p,now,replies);return true;
    }
};
}
