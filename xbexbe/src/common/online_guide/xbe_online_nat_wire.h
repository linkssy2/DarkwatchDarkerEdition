#pragma once
#include "xbe_online_peer_route.h"
#include <algorithm>
#include <array>
#include <vector>

namespace trial_nat {
using Bytes=std::vector<uint8_t>;
inline uint32_t Read32(const uint8_t* p){return uint32_t(p[0])<<24|uint32_t(p[1])<<16|uint32_t(p[2])<<8|p[3];}
inline void Write32(uint8_t* p,uint32_t n){for(unsigned i=0;i<4;++i)p[i]=uint8_t(n>>(24-i*8));}
inline trial_peer_route::Endpoint Endpoint(const uint8_t* p){return {Read32(p),uint16_t(uint16_t(p[4])<<8|p[5])};}
inline bool Nonzero(const uint8_t* p,size_t n){return std::any_of(p,p+n,[](uint8_t b){return b!=0;});}
struct Grant {
    bool registration=false;
    std::array<uint8_t,16> id{};
    std::array<uint8_t,32> key{};
    uint8_t direction=0;
    std::array<uint8_t,3> receive_spi{},send_spi{};
    std::vector<trial_peer_route::Endpoint> candidates;
    uint32_t lifetime_ms=0;
};
// Wire fields witnessed in reference 1404586F0 and 1404591A0.
// Owns the registration nonce and rejects stale/replayed/unauthenticated grants.
template<class Crypto> class Registration {
    std::array<uint8_t,12> serial_{};
    std::array<uint8_t,32> auth_{};
    std::array<uint8_t,16> nonce_{};
    trial_peer_route::Endpoint server_;
    uint64_t created_=0;
    uint32_t sequence_=0;
    bool started_=false;
public:
    Registration(const std::array<uint8_t,12>& serial,const std::array<uint8_t,16>& key,trial_peer_route::Endpoint server)
        :serial_(serial),server_(server){
        if(!server.Valid()||!Nonzero(key.data(),key.size())||
           !std::all_of(serial.begin(),serial.end(),[](uint8_t c){return c>='0'&&c<='9';}))throw std::invalid_argument("Invalid NAT identity");
        constexpr uint8_t label[]="XNAT auth v1";auth_=Crypto::Hmac(key.data(),key.size(),label,sizeof(label)-1);
    }
    Bytes Start(trial_peer_route::Endpoint local,uint64_t now){
        if(!local.Valid())throw std::invalid_argument("Invalid NAT local endpoint");
        std::array<uint8_t,16> nonce{};Crypto::Random(nonce.data(),nonce.size());
        Bytes packet(42);packet[0]='X';packet[1]='N';packet[2]='A';packet[3]='T';packet[4]=1;packet[5]=1;
        std::copy(serial_.begin(),serial_.end(),packet.begin()+8);std::copy(nonce.begin(),nonce.end(),packet.begin()+20);
        Write32(packet.data()+36,local.ip);packet[40]=uint8_t(local.port>>8);packet[41]=uint8_t(local.port);
        const auto tag=Crypto::Hmac(auth_.data(),auth_.size(),packet.data(),packet.size());packet.insert(packet.end(),tag.begin(),tag.end());
        nonce_=nonce;created_=now;sequence_=0;started_=true;return packet;
    }
    bool Accept(trial_peer_route::Endpoint source,const Bytes& packet,uint64_t now,Grant& result){
        if(!started_||source!=server_||now<created_||now-created_>=10000||packet.size()<56||packet.size()>160||
            packet[0]!='X'||packet[1]!='N'||packet[2]!='A'||packet[3]!='T'||packet[4]!=1||
            (packet[5]!=2&&packet[5]!=3)||packet[6]||packet[7]||
            !std::equal(nonce_.begin(),nonce_.end(),packet.begin()+8))return false;
        const auto sequence=Read32(packet.data()+24);if(sequence<=sequence_)return false;
        constexpr uint8_t label[]="XNAT grant v1";Bytes input(label,label+sizeof(label)-1);input.insert(input.end(),nonce_.begin(),nonce_.end());
        const auto key=Crypto::Hmac(auth_.data(),auth_.size(),input.data(),input.size());Bytes plain;
        if(!Crypto::Open(key,packet.data()+28,packet.data(),28,packet.data()+40,packet.size()-40,plain))return false;
        Grant grant;
        if(packet[5]==2){
            if(plain.size()!=6||!Endpoint(plain.data()).Valid())return false;
            grant.registration=true;
        }else{
            if(plain.size()<66||!Nonzero(plain.data(),16)||!Nonzero(plain.data()+16,32)||plain[48]>1||
               !Nonzero(plain.data()+49,3)||!Nonzero(plain.data()+52,3)||plain[55]<1||plain[55]>2||
               plain.size()!=60+size_t(plain[55])*6)return false;
            grant.lifetime_ms=Read32(plain.data()+plain.size()-4);
            if(grant.lifetime_ms<5000||grant.lifetime_ms>30000)return false;
            std::copy_n(plain.begin(),16,grant.id.begin());std::copy_n(plain.begin()+16,32,grant.key.begin());grant.direction=plain[48];
            std::copy_n(plain.begin()+49,3,grant.receive_spi.begin());std::copy_n(plain.begin()+52,3,grant.send_spi.begin());
            for(unsigned i=0;i<plain[55];++i){
                const auto endpoint=Endpoint(plain.data()+56+6*i);
                if(!endpoint.Valid()||endpoint==server_)return false;
                if(std::find(grant.candidates.begin(),grant.candidates.end(),endpoint)==grant.candidates.end())grant.candidates.push_back(endpoint);
            }
        }
        result=std::move(grant);sequence_=sequence;return true;
    }
};
}
