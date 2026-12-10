#pragma once
#include "xbe_online_json.h"
#include "xbe_online_peer_route.h"
#include "../online_session_url.h"
#include <algorithm>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <string>

namespace trial_online {
// XRevive 0.4.12: native.rs parser 140A6EF20 and handoff writer 140A71980.
// The service ticket stays in the account worker, never in the runtime record.
struct NativeSession {
    std::string relay, ticket, role, generation, kid, key, peer;
};
inline std::string SessionText(const nlohmann::json& j,const char* field,size_t limit){
    auto it=j.find(field);
    if(it==j.end()||!it->is_string())throw std::invalid_argument("Missing native session field");
    auto s=it->get<std::string>();
    if(s.empty()||s.size()>limit||!std::all_of(s.begin(),s.end(),[](unsigned char c){return c>=33&&c<=126;}))
        throw std::invalid_argument("Invalid native session field");
    return s;
}
inline bool SessionHex(const std::string& s,size_t size){
    return s.size()==size&&std::all_of(s.begin(),s.end(),[](char c){return (c>='0'&&c<='9')||(c>='a'&&c<='f');});
}
inline bool SessionRelay(const std::string& s){
    // The native branch additionally requires a unicast IPv4 socket address (140A70355).
    try{return trial_peer_route::Parse(s).Valid();}catch(const std::invalid_argument&){return false;}
}
inline NativeSession ParseNativeSession(const nlohmann::json& j,const std::string& role){
    if(!j.is_object()||(role!="host"&&role!="guest")||SessionText(j,"titleId",8)!="43430016"||SessionText(j,"transport",16)!="xnet-v1")
        throw std::invalid_argument("Wrong native title or transport");
    NativeSession s{SessionText(j,"relay",259),SessionText(j,"ticket",64),SessionText(j,"role",5),
        SessionText(j,"generation",32),SessionText(j,"xnkid",16),SessionText(j,"xnkey",32),{}};
    if(s.role!=role||!SessionRelay(s.relay)||!SessionHex(s.ticket,64)||!SessionHex(s.generation,32)||!SessionHex(s.kid,16)||!SessionHex(s.key,32))
        throw std::invalid_argument("Invalid native session");
    auto peer=j.find("peerXnaddr");
    if(peer!=j.end()&&!peer->is_null()){
        s.peer=SessionText(j,"peerXnaddr",72);
        if(!SessionHex(s.peer,72))throw std::invalid_argument("Invalid peer XNADDR");
    }
    return s;
}
inline void SessionInstance(const std::string& id,uint64_t sequence){
    if(!sequence||id.empty()||id.size()>128||!std::all_of(id.begin(),id.end(),[](unsigned char c){return c>=33&&c<=126;}))
        throw std::invalid_argument("Invalid session instance");
}
inline std::string NativeSessionRecord(const NativeSession& s,const std::string& instance,uint64_t sequence,uint64_t unix_seconds){
    SessionInstance(instance,sequence);
    // Validate again at the serialization boundary; callers cannot inject another record.
    nlohmann::json j={{"titleId","43430016"},{"transport","xnet-v1"},{"relay",s.relay},{"ticket",s.ticket},
        {"role",s.role},{"generation",s.generation},{"xnkid",s.kid},{"xnkey",s.key}};
    if(!s.peer.empty())j["peerXnaddr"]=s.peer;
    ParseNativeSession(j,s.role);
    if(unix_seconds>std::numeric_limits<uint64_t>::max()-10)throw std::invalid_argument("Invalid session clock");
    return "XNS1 "+instance+" "+std::to_string(sequence)+" "+s.role+" "+s.generation+" "+s.kid+" "+s.key+" "+
        (s.peer.empty()?"-":s.peer)+" "+s.relay+" "+std::to_string(unix_seconds+10)+"\n";
}
inline std::string NativeSessionClear(const std::string& instance,uint64_t sequence){
    SessionInstance(instance,sequence);return "XNS0 "+instance+" "+std::to_string(sequence)+"\n";
}
inline darkwatch::OnlineSessionUrlFields NativeSessionPeer(const NativeSession& session){
    // Same 36/8/16-byte native join contract as the title's StationURL decoder.
    darkwatch::OnlineSessionUrlFields fields;
    if(!darkwatch::online_session_url_detail::DecodeHex(session.peer,fields.address)||
       !darkwatch::online_session_url_detail::DecodeHex(session.kid,fields.key_id)||
       !darkwatch::online_session_url_detail::DecodeHex(session.key,fields.key))
        throw std::invalid_argument("Native peer is not ready");
    return fields;
}
}
