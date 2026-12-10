#pragma once
#include <array>
#include <cstdint>
#include <map>
#include <stdexcept>
#include <string>

namespace trial_peer_route {
struct Endpoint {
    uint32_t ip=0;
    uint16_t port=0;
    bool operator==(const Endpoint&) const = default;
    bool operator<(const Endpoint& b) const {return ip<b.ip||(ip==b.ip&&port<b.port);}
    bool Valid() const {return ip&&ip!=0xffffffffu&&(ip>>24)!=0&&(ip>>28)!=14&&port;}
};
inline Endpoint Parse(const std::string& text){
    Endpoint result;size_t pos=0;
    for(unsigned part=0;part<5;++part){
        const auto start=pos;unsigned value=0;
        while(pos<text.size()&&text[pos]>='0'&&text[pos]<='9'){
            value=value*10+unsigned(text[pos++]-'0');
            if(value>(part==4?65535u:255u))throw std::invalid_argument("Invalid relay endpoint");
        }
        if(pos==start||(pos-start>1&&text[start]=='0'))throw std::invalid_argument("Invalid relay endpoint");
        if(part<4){
            result.ip=(result.ip<<8)|value;
            if(pos==text.size()||text[pos++]!=(part==3?':':'.'))throw std::invalid_argument("Invalid relay endpoint");
        }else result.port=uint16_t(value);
    }
    if(pos!=text.size()||!result.Valid())throw std::invalid_argument("Invalid relay endpoint");
    return result;
}
struct Destinations {std::array<Endpoint,2> endpoints{};unsigned count=1;};
// Reference 1403CAA20 / 1403C8ED0: original UDP payload, no relay envelope.
// This selector does not authenticate a peer or implement the separate XNAT layer.
class Relay {
    enum class Phase {Unknown,Handshake,Direct,Fallback};
    struct Peer {Phase phase=Phase::Unknown;uint64_t since=0;};
    Endpoint relay_;
    std::map<Endpoint,Peer> peers_;
    static bool Handshake(const uint8_t* p,size_t n){
        return n>=8&&!(p[0]|p[1]|p[2]|p[3])&&p[5]==0x58&&p[4]<6;
    }
    Peer* Find(Endpoint endpoint,uint64_t now){
        auto it=peers_.find(endpoint);
        if(it!=peers_.end())return &it->second;
        // Bounded admission: never evict an active peer because of an unrelated packet.
        if(peers_.size()>=256)return nullptr;
        return &peers_.emplace(endpoint,Peer{Phase::Unknown,now}).first->second;
    }
public:
    explicit Relay(Endpoint endpoint={}):relay_(endpoint){}
    void Reset(){peers_.clear();}
    Destinations Send(uint16_t source,Endpoint destination,const uint8_t* p,size_t n,uint64_t now){
        Destinations out{{destination,{}},1};
        if(source!=3074||!relay_.Valid()||destination==relay_||!destination.Valid())return out;
        auto* peer=Find(destination,now);if(!peer)return out;
        if(Handshake(p,n)&&peer->phase==Phase::Unknown){peer->phase=Phase::Handshake;peer->since=now;}
        if((peer->phase==Phase::Unknown||peer->phase==Phase::Handshake)&&now>=peer->since&&now-peer->since>=1500)
            peer->phase=Phase::Fallback;
        if(peer->phase==Phase::Fallback)out.endpoints[0]=relay_;
        else if(peer->phase==Phase::Unknown&&n>=6&&!(p[0]|p[1]|p[2]|p[3])&&p[4]==6&&p[5]==0x58){
            out.endpoints[1]=relay_;out.count=2;
        }
        return out;
    }
    void Receive(uint16_t local,Endpoint source,const uint8_t* p,size_t n,uint64_t now){
        if(local!=3074||!relay_.Valid()||source==relay_||!source.Valid())return;
        auto* peer=Find(source,now);if(!peer)return;
        if(Handshake(p,n)){
            if(peer->phase==Phase::Unknown){peer->phase=Phase::Handshake;peer->since=now;}
        }else if(peer->phase==Phase::Unknown||
            (peer->phase==Phase::Handshake&&n>=24&&(p[0]|p[1]|p[2]|p[3])))peer->phase=Phase::Direct;
    }
};
}
