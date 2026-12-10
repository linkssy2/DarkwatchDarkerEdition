#pragma once
#include "xbe_online_account.h"
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <optional>
#include <sstream>

namespace trial_online {
struct ConsoleIdentity {
    std::array<uint8_t,12> serial{};
    std::array<uint8_t,6> mac{};
    std::array<uint8_t,16> hdd_key{},online_key{};
    nlohmann::json ProvisionFields() const {
        auto hex=[](const auto& bytes,const char* separator){
            std::string out;const char* digits="0123456789abcdef";
            for(auto b:bytes){if(!out.empty())out+=separator;out+=digits[b>>4];out+=digits[b&15];}return out;
        };
        return {{"serial_number",std::string(serial.begin(),serial.end())},{"mac_address",hex(mac,":")},
            {"hdd_key",hex(hdd_key,"")},{"online_key",hex(online_key,"")}};
    }
};
inline nlohmann::json ParseProfileFields(const std::string& text){
    if(text.size()>16384||text.find('\0')!=std::string::npos)throw std::invalid_argument("Invalid console profile");
    nlohmann::json fields=nlohmann::json::object();std::istringstream input(text);std::string line;
    while(std::getline(input,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        if(line.empty())continue;
        const auto eq=line.find('=');
        if(eq==std::string::npos||eq==0)throw std::invalid_argument("Invalid console profile");
        const auto name=line.substr(0,eq);
        if(fields.contains(name))throw std::invalid_argument("Duplicate console profile field");
        fields[name]=line.substr(eq+1);
    }
    return fields;
}
inline ConsoleIdentity ParseConsole(const std::string& text){
    auto fields=ParseProfileFields(text);
    const auto serial=AccountText(fields,"serial",12),mac=AccountText(fields,"mac",17);
    if(serial.size()!=12||!std::all_of(serial.begin(),serial.end(),[](char c){return c>='0'&&c<='9';})||mac.size()!=17)
        throw std::invalid_argument("Invalid console identity");
    std::string compact;
    for(size_t i=0;i<mac.size();++i){
        if(i%3==2){if(mac[i]!=':')throw std::invalid_argument("Invalid console address");}
        else compact+=mac[i];
    }
    fields["mac_bytes"]=compact;
    ConsoleIdentity c;std::copy(serial.begin(),serial.end(),c.serial.begin());
    c.mac=AccountHex<6>(fields,"mac_bytes");c.hdd_key=AccountHex<16>(fields,"hdd_key");c.online_key=AccountHex<16>(fields,"online_key");
    if(c.mac[0]&1)throw std::invalid_argument("Console address must be unicast");
    return c;
}
inline std::optional<ConsoleIdentity> LoadConsole(const std::filesystem::path& path){
    if(path.empty())return {};
    if(!path.is_absolute())throw std::invalid_argument("Console profile path must be absolute");
    std::ifstream file(path,std::ios::binary);
    if(!file)throw std::runtime_error("Cannot read selected console profile");
    std::array<char,16385> bytes{};file.read(bytes.data(),bytes.size());
    if(file.bad())throw std::runtime_error("Cannot read selected console profile");
    return ParseConsole(std::string(bytes.data(),size_t(file.gcount())));
}
// Selected once before guest startup. Never generate keys or alter the source profile.
inline const std::optional<ConsoleIdentity>& RuntimeConsole(){
    static const auto identity=[] {
        const auto path=std::getenv("DARKWATCH_XBL_CONSOLE_FILE");
        return LoadConsole(path?std::filesystem::u8path(path):std::filesystem::path{});
    }();
    return identity;
}
}
