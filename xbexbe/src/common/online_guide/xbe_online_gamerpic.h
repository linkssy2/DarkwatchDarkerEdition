#pragma once
#include "xbe_online_json.h"
#include <filesystem>
#include <fstream>
#include <chrono>
#include <array>
#include <vector>
#include <span>
#include <atomic>

namespace trial_online {
// Local Guide decoration only. No account credential file or service is changed.
class Gamerpics {
    std::filesystem::path path_;
    static std::string Key(std::string user){
        if(user.empty())return "@local";
        if(user.size()>128)throw std::runtime_error("Invalid picture profile");
        for(char& c:user){if(static_cast<unsigned char>(c)<32)throw std::runtime_error("Invalid picture profile");if(c>='A'&&c<='Z')c+=32;}
        return user;
    }
    static bool CustomName(const std::string& name){
        return name.size()>13&&name.size()<=48&&name.rfind("picture-",0)==0&&name.ends_with(".rgba")&&
            name.find_first_not_of("0123456789",8)==name.size()-5;
    }
    std::filesystem::path Directory()const{auto directory=path_;directory+=".images";return directory;}
    static void Replace(const std::filesystem::path& from,const std::filesystem::path& to){
#ifdef _WIN32
        if(!MoveFileExW(from.c_str(),to.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))throw std::runtime_error("Cannot replace picture settings");
#else
        std::filesystem::rename(from,to);
#endif
    }
    static void Write(const std::filesystem::path& path,const char* bytes,size_t size){
        std::ofstream file(path,std::ios::binary);if(!file)throw std::runtime_error("Cannot save picture");
        file.write(bytes,std::streamsize(size));file.close();if(!file)throw std::runtime_error("Cannot save picture");
    }
    nlohmann::json Read()const{
        if(!std::filesystem::exists(path_))return nlohmann::json::object();
        if(std::filesystem::is_symlink(path_)||!std::filesystem::is_regular_file(path_)||std::filesystem::hard_link_count(path_)!=1||std::filesystem::file_size(path_)>16384)
            throw std::runtime_error("Invalid picture settings");
        std::ifstream file(path_,std::ios::binary);if(!file)throw std::runtime_error("Cannot read picture settings");
        std::array<char,16385> buffer{};file.read(buffer.data(),buffer.size());
        if(file.bad()||file.gcount()>16384)throw std::runtime_error("Invalid picture settings");
        auto data=nlohmann::json::parse(buffer.data(),buffer.data()+file.gcount());
        if(!data.is_object()||data.size()>64)throw std::runtime_error("Invalid picture settings");
        for(const auto& [key,value]:data.items()){
            const bool builtin=value.is_number_integer()&&value.get<int64_t>()>=0&&value.get<int64_t>()<9;
            const bool custom=value.is_object()&&value.size()==1&&value.contains("custom")&&value["custom"].is_string()&&CustomName(value["custom"].get<std::string>());
            if(key.empty()||key.size()>128||(!builtin&&!custom))throw std::runtime_error("Invalid picture settings");
        }
        return data;
    }
    bool Save(const std::string& user,const nlohmann::json& choice)const{
        std::filesystem::path temporary;
        try{
            auto data=Read();const auto key=Key(user);const auto old=data.value(key,nlohmann::json{});
            data[key]=choice;if(data.size()>64)return false;
            const auto text=data.dump();if(text.size()>16384)return false;
            temporary=path_;temporary+=".new-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count());
            if(std::filesystem::exists(temporary))return false;
            Write(temporary,text.data(),text.size());Replace(temporary,path_);temporary.clear();
            try{
                bool referenced=false;for(const auto& value:data)referenced|=value==old;
                if(old.is_object()&&!referenced&&!std::filesystem::is_symlink(Directory())){
                    std::error_code ignored;std::filesystem::remove(Directory()/old["custom"].get<std::string>(),ignored);
                }
            }catch(...){} // Cleanup must not turn a committed selection into a failed save.
            return true;
        }catch(...){if(!temporary.empty()){std::error_code ignored;std::filesystem::remove(temporary,ignored);}return false;}
    }
public:
    static constexpr size_t kBytes=64*64*4;
    explicit Gamerpics(std::filesystem::path path="guide-pictures.json"):path_(std::move(path)){}
    int Get(const std::string& user)const{
        try{const auto data=Read();const auto it=data.find(Key(user));return it==data.end()?-1:it->is_object()?9:it->get<int>();}catch(...){return -1;}
    }
    bool Set(const std::string& user,int picture)const{return picture>=0&&picture<9&&Save(user,picture);}
    bool Custom(const std::string& user,std::vector<uint8_t>& output)const{
        try{
            const auto data=Read();const auto it=data.find(Key(user));if(it==data.end()||!it->is_object())return false;
            const auto directory=Directory();const auto path=directory/it->at("custom").get<std::string>();
            if(std::filesystem::is_symlink(directory)||std::filesystem::is_symlink(path)||!std::filesystem::is_regular_file(path)||
               std::filesystem::hard_link_count(path)!=1||std::filesystem::file_size(path)!=kBytes)return false;
            std::vector<uint8_t> bytes(kBytes);std::ifstream file(path,std::ios::binary);
            if(!file.read(reinterpret_cast<char*>(bytes.data()),bytes.size())||file.peek()!=EOF)return false;
            output=std::move(bytes);return true;
        }catch(...){return false;}
    }
    bool SetCustom(const std::string& user,std::span<const uint8_t> pixels)const{
        std::filesystem::path image;
        try{
            if(pixels.size()!=kBytes)return false;
            Read();Key(user); // Validate settings before creating any image.
            const auto directory=Directory();
            if(std::filesystem::is_symlink(directory))return false;
            std::filesystem::create_directory(directory);
            image=directory/("picture-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count())+".rgba");
            if(std::filesystem::exists(image))return false;
            Write(image,reinterpret_cast<const char*>(pixels.data()),pixels.size());
            if(!Save(user,{{"custom",image.filename().string()}}))throw std::runtime_error("Cannot save picture");
            return true;
        }catch(...){if(!image.empty()){std::error_code ignored;std::filesystem::remove(image,ignored);}return false;}
    }
};
inline uint64_t NextPictureRevision(){static std::atomic<uint64_t> revision{0};return ++revision;}
}
