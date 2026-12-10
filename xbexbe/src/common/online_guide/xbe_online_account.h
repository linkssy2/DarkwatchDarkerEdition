#pragma once
#include "xbe_online_json.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <stdexcept>
#include <string>

namespace trial_online {
// Guest credentials are distinct from the Guide's browser session and UI View.
struct GameAccount {
    std::string gamertag,email,xuid,guest_ip;
    std::array<uint8_t,16> user_key{},machine_key{};
};
inline bool AccountAlnum(unsigned char c){
    return (c>='0'&&c<='9')||(c>='A'&&c<='Z')||(c>='a'&&c<='z');
}
inline bool AccountEqual(std::string a,std::string b){
    auto lower=[](unsigned char c){return char(c>='A'&&c<='Z'?c+32:c);};
    std::transform(a.begin(),a.end(),a.begin(),lower);
    std::transform(b.begin(),b.end(),b.begin(),lower);
    return a==b;
}
inline std::string AccountText(const nlohmann::json& j,const char* name,size_t maximum){
    auto i=j.find(name);
    if(i==j.end()||!i->is_string())throw std::invalid_argument("Missing game account field");
    auto s=i->get<std::string>();
    if(s.size()>maximum||std::any_of(s.begin(),s.end(),[](unsigned char c){return c<32||c==127;}))
        throw std::invalid_argument("Invalid game account field");
    return s;
}
template<size_t N> inline std::array<uint8_t,N> AccountHex(const nlohmann::json& j,const char* name){
    auto s=AccountText(j,name,N*2);
    if(s.size()!=N*2)throw std::invalid_argument("Invalid game account key");
    auto nibble=[](unsigned char c)->unsigned {
        if(c>='0'&&c<='9')return c-'0';
        if(c>='a'&&c<='f')return c-'a'+10;
        if(c>='A'&&c<='F')return c-'A'+10;
        throw std::invalid_argument("Invalid game account key");
    };
    std::array<uint8_t,N> result{};
    for(size_t i=0;i<N;++i)result[i]=uint8_t(nibble(s[2*i])*16+nibble(s[2*i+1]));
    if(std::all_of(result.begin(),result.end(),[](uint8_t c){return c==0;}))throw std::invalid_argument("Empty game account key");
    return result;
}
inline GameAccount ParseGameAccount(const nlohmann::json& j,const std::string& user,const std::string& email){
    auto success=j.find("success");
    if(!j.is_object()||success==j.end()||!success->is_boolean()||!success->get<bool>())
        throw std::invalid_argument("Game account provisioning failed");
    GameAccount a;
    a.gamertag=AccountText(j,"gamertag",15);a.email=AccountText(j,"email",254);
    if(a.gamertag.empty()||!AccountAlnum(a.gamertag.front())||!AccountAlnum(a.gamertag.back())||
       !std::all_of(a.gamertag.begin(),a.gamertag.end(),[](unsigned char c){return c==' '||AccountAlnum(c);})||
       !AccountEqual(a.gamertag,user)||!AccountEqual(a.email,email))throw std::invalid_argument("Game account does not match sign-in");
    const auto xuid=AccountHex<8>(j,"xuid");
    if(xuid!=AccountHex<8>(j,"user_xuid"))throw std::invalid_argument("Game account identifiers disagree");
    a.xuid=AccountText(j,"xuid",16);
    a.user_key=AccountHex<16>(j,"user_client_master_key");a.machine_key=AccountHex<16>(j,"machine_account_key");
    a.guest_ip=AccountText(j,"guest_ip",15);
    const std::string prefix="192.168.77.";
    if(a.guest_ip.compare(0,prefix.size(),prefix)!=0)throw std::invalid_argument("Invalid game network address");
    const auto tail=a.guest_ip.substr(prefix.size());unsigned last=0;
    if(tail.empty()||tail.size()>3||(tail.size()>1&&tail.front()=='0'))throw std::invalid_argument("Invalid game network address");
    for(char c:tail){if(c<'0'||c>'9')throw std::invalid_argument("Invalid game network address");last=last*10+unsigned(c-'0');}
    if(last<2||last>254)throw std::invalid_argument("Invalid game network address");
    return a;
}
}
