#pragma once
#include <array>
#include <cstdint>
#include <cstdio>

namespace trial_guest_net {
// Numeric transport outcomes only. This interface cannot accept credentials,
// endpoints, user identities or packet contents.
class Diagnostics {
public:
    enum Counter {UdpSent,UdpReceived,DnsReply,DnsFailure,RegistrationSent,NatReceived,
                  DirectSent,RelayedSent,SendError,ReceiveError,BindError,Count};
    explicit Diagnostics(bool enabled):enabled_(enabled){}
    bool Enabled()const{return enabled_&&remaining_!=0;}
    void Reset(uint64_t now){counts_={};started_=now;last_report_=now;registration_started_=false;
        registered_=false;peers_=direct_=0;reported_=timed_out_=false;last_error_=0;}
    void Add(Counter counter){if(enabled_)++counts_[counter];}
    void Error(Counter counter,int error){if(enabled_){Add(counter);last_error_=error;}}
    void Registration(uint64_t now){
        if(!enabled_)return;
        Add(RegistrationSent);
        if(!registration_started_){registration_started_=true;registration_at_=now;timed_out_=false;}
    }
    const char* Poll(uint64_t now,bool registered,size_t peers,size_t direct,uint64_t queue_drops){
        if(!enabled_||!remaining_)return nullptr;
        const bool timeout=registration_started_&&!registered&&now>=registration_at_&&now-registration_at_>=10000;
        const bool changed=!reported_||registered!=registered_||peers!=peers_||direct!=direct_||timeout!=timed_out_;
        if(registered)registration_started_=false;
        if(!changed&&(now<last_report_||now-last_report_<10000))return nullptr;
        --remaining_;reported_=true;last_report_=now;registered_=registered;peers_=peers;direct_=direct;timed_out_=timeout;
        std::snprintf(line_,sizeof(line_),
            "Network diagnostics: elapsed_ms=%llu udp_tx=%llu udp_rx=%llu dns_reply=%llu dns_failure=%llu "
            "nat_registration_tx=%llu nat_rx=%llu registered=%u peers=%zu direct=%zu direct_tx=%llu relay_fallback_tx=%llu "
            "send_errors=%llu receive_errors=%llu bind_errors=%llu last_socket_error=%d queue_drops=%llu registration_timeout=%u",
            static_cast<unsigned long long>(now>=started_?now-started_:0),Value(UdpSent),Value(UdpReceived),Value(DnsReply),Value(DnsFailure),
            Value(RegistrationSent),Value(NatReceived),unsigned(registered),peers,direct,Value(DirectSent),Value(RelayedSent),
            Value(SendError),Value(ReceiveError),Value(BindError),last_error_,static_cast<unsigned long long>(queue_drops),unsigned(timeout));
        return line_;
    }
private:
    unsigned long long Value(Counter counter)const{return static_cast<unsigned long long>(counts_[counter]);}
    bool enabled_,reported_=false,registered_=false,registration_started_=false,timed_out_=false;
    unsigned remaining_=3600; // At most3600 summaries per process, in addition to the launcher's byte cap.
    std::array<uint64_t,Count> counts_{};
    uint64_t started_=0,last_report_=0,registration_at_=0;
    size_t peers_=0,direct_=0;
    int last_error_=0;
    char line_[1024]{};
};
}
