#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <functional>
#include <stdexcept>
#include <vector>

namespace trial_ethernet {
using Bytes=std::vector<uint8_t>;
inline uint16_t Be16(const uint8_t* p){return uint16_t(uint16_t(p[0])<<8|p[1]);}
inline uint32_t Be32(const uint8_t* p){return uint32_t(Be16(p))<<16|Be16(p+2);}
inline void Put16(uint8_t* p,uint16_t v){p[0]=uint8_t(v>>8);p[1]=uint8_t(v);}
inline void Put32(uint8_t* p,uint32_t v){Put16(p,uint16_t(v>>16));Put16(p+2,uint16_t(v));}
inline uint32_t Sum(const uint8_t* p,size_t n,uint32_t sum=0){
    while(n>=2){sum+=Be16(p);p+=2;n-=2;}if(n)sum+=uint16_t(*p)<<8;
    while(sum>>16)sum=(sum&65535)+(sum>>16);return sum;
}
struct Datagram {uint32_t destination;uint16_t source_port,destination_port;Bytes payload;};
// Ethernet framing only. Socket ownership and guest callback execution stay on their owners.
class Bridge {
    std::array<uint8_t,6> mac_;
    const std::array<uint8_t,6> router_mac_{{2,0,0,0,0,1}};
    uint32_t ip_,router_;
    uint16_t identification_=0;
    const char* rejection_="none";
    bool Reject(const char* reason){rejection_=reason;return false;}
    std::function<void(Bytes)> receive_;
    std::function<void(Datagram)> send_;
    void Dhcp(const uint8_t* data,size_t size){
        if(size<240||data[0]!=1||data[1]!=1||data[2]!=6||Be32(data+236)!=0x63825363||
           !std::equal(mac_.begin(),mac_.end(),data+28))return;
        unsigned kind=0;uint32_t requested=0,server=0;
        for(size_t i=240;i<size;){
            const auto code=data[i++];if(code==255)break;if(code==0)continue;
            if(i==size)return;const size_t n=data[i++];if(n>size-i)return;
            if(code==53){if(n!=1||kind)return;kind=data[i];}
            if(code==50){if(n!=4)return;requested=Be32(data+i);}
            if(code==54){if(n!=4)return;server=Be32(data+i);}
            i+=n;
        }
        if(kind!=1&&kind!=3)return;
        if(server&&server!=router_)return;
        // Do not acknowledge an address other than the service-assigned address.
        if(kind==3&&((requested&&requested!=ip_)||(Be32(data+12)&&Be32(data+12)!=ip_)))return;
        Bytes response(240,0);response[0]=2;response[1]=1;response[2]=6;
        std::copy(data+4,data+12,response.begin()+4);std::copy(data+28,data+44,response.begin()+28);
        Put32(response.data()+16,ip_);Put32(response.data()+20,router_);Put32(response.data()+236,0x63825363);
        response.insert(response.end(),{53,1,uint8_t(kind==1?2:5)});
        auto option=[&](uint8_t code,uint32_t value){response.push_back(code);response.push_back(4);const auto i=response.size();response.resize(i+4);Put32(response.data()+i,value);};
        option(54,router_);option(1,0xffffff00);option(3,router_);option(6,router_);option(51,86400);response.push_back(255);
        receive_(Udp(router_,67,68,response,true));
    }
public:
    Bridge(std::array<uint8_t,6> mac,uint32_t ip,std::function<void(Bytes)> receive,std::function<void(Datagram)> send)
        :mac_(mac),ip_(ip),router_((ip&0xffffff00)|1),receive_(std::move(receive)),send_(std::move(send)){
        if((ip&0xffffff00)!=0xc0a84d00||(ip&255)<2||(ip&255)>254||(mac[0]&1)||
           std::all_of(mac.begin(),mac.end(),[](uint8_t v){return !v;})||mac==router_mac_||!receive_||!send_)
            throw std::invalid_argument("Invalid guest Ethernet configuration");
    }
    Bytes Udp(uint32_t source,uint16_t source_port,uint16_t destination_port,const Bytes& payload,bool broadcast=false){
        if(payload.size()>1472)throw std::invalid_argument("Guest UDP exceeds Ethernet MTU");
        Bytes frame(42+payload.size(),0);
        if(broadcast)std::fill_n(frame.begin(),6,255);else std::copy(mac_.begin(),mac_.end(),frame.begin());
        std::copy(router_mac_.begin(),router_mac_.end(),frame.begin()+6);Put16(frame.data()+12,0x800);
        auto* ip=frame.data()+14;ip[0]=0x45;Put16(ip+2,uint16_t(frame.size()-14));Put16(ip+4,++identification_);
        ip[8]=64;ip[9]=17;Put32(ip+12,source);Put32(ip+16,broadcast?0xffffffff:ip_);Put16(ip+10,uint16_t(~Sum(ip,20)));
        auto* udp=ip+20;Put16(udp,source_port);Put16(udp+2,destination_port);Put16(udp+4,uint16_t(payload.size()+8));
        std::copy(payload.begin(),payload.end(),frame.begin()+42);
        uint16_t checksum=uint16_t(~Sum(udp,payload.size()+8,Sum(ip+12,8)+17+uint32_t(payload.size()+8)));
        Put16(udp+6,checksum?checksum:0xffff);return frame;
    }
    const char* Rejection() const{return rejection_;}
    bool Transmit(const uint8_t* frame,size_t size){
        rejection_="none";
        if(!frame||size<14||size>1514||!std::equal(mac_.begin(),mac_.end(),frame+6))return Reject("frame-or-source-mac");
        const auto type=Be16(frame+12);const auto* p=frame+14;const auto n=size-14;
        if(type==0x806){
            if(n<28||Be16(p)!=1||Be16(p+2)!=0x800||p[4]!=6||p[5]!=4||Be16(p+6)!=1||
               !std::equal(mac_.begin(),mac_.end(),p+8))return Reject("arp-format-or-operation");
            const uint32_t sender=Be32(p+14),target=Be32(p+24);
            if((sender&&sender!=ip_)||!target||target==0xffffffff)return Reject("arp-source-or-target");
            if(target==ip_)return true; // Address-conflict probe: never claim the guest's own address.
            Bytes reply(42,0);std::copy(mac_.begin(),mac_.end(),reply.begin());std::copy(router_mac_.begin(),router_mac_.end(),reply.begin()+6);
            Put16(reply.data()+12,0x806);std::copy(p,p+8,reply.begin()+14);Put16(reply.data()+20,2);
            std::copy(router_mac_.begin(),router_mac_.end(),reply.begin()+22);Put32(reply.data()+28,target);
            std::copy(mac_.begin(),mac_.end(),reply.begin()+32);Put32(reply.data()+38,sender);receive_(std::move(reply));return true;
        }
        if(type!=0x800||n<20||(p[0]>>4)!=4)return Reject("unsupported-ether-type");
        const size_t header=(p[0]&15)*4,total=Be16(p+2);
        if(header<20||header>n||total<header+8||total>n||Sum(p,header)!=65535||p[9]!=17||
           (Be16(p+6)&0x3fff))return Reject("ipv4-header-checksum-protocol-or-fragment"); // Fragment reassembly is not supported by this UDP bridge.
        const auto* udp=p+header;const size_t length=Be16(udp+4);
        if(length<8||length!=total-header)return Reject("udp-length");
        if(Be16(udp+6)&&Sum(udp,length,Sum(p+12,8)+17+uint32_t(length))!=65535)return Reject("udp-checksum");
        const uint32_t source=Be32(p+12),destination=Be32(p+16);
        const auto sport=Be16(udp),dport=Be16(udp+2);
        if(sport==68&&dport==67&&(source==0||source==ip_)){
            Dhcp(udp+8,length-8);return true;
        }
        if(source!=ip_||!sport||!dport||!destination||destination==0xffffffff||(destination>>28)==14)return Reject("udp-source-or-destination");
        send_({destination,sport,dport,Bytes(udp+8,udp+length)});return true;
    }
};
}
