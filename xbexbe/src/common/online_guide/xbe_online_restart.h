#pragma once
#include "xbe_online_guide.h"
#include <windows.h>
#include <wincrypt.h>
#include <filesystem>
#include <fstream>
#include <ctime>
#pragma comment(lib,"crypt32.lib")

namespace trial_online {
// One-use, OS-user-bound handoff, not a persistent login or plaintext token cache.
inline std::filesystem::path RestartPath(){
    const auto dir=std::getenv("DARKWATCH_XBL_SETUP_DIR");
    if(!dir||!*dir)return {};
    const auto root=std::filesystem::u8path(dir);
    if(!root.is_absolute()||!std::filesystem::is_directory(root)||
       (GetFileAttributesW(root.c_str())&FILE_ATTRIBUTE_REPARSE_POINT))throw Failure(0,"Invalid restart directory.");
    return root/L"guide-restart.bin";
}
inline void SaveRestartSession(Json saved){
    const auto path=RestartPath();if(path.empty())throw Failure(0,"Missing restart directory.");
    saved["expires"]=std::time(nullptr)+300;
    auto plain=saved.dump();DATA_BLOB input{DWORD(plain.size()),reinterpret_cast<BYTE*>(plain.data())},output{};
    const bool ok=CryptProtectData(&input,L"Darkwatch Guide restart",nullptr,nullptr,nullptr,CRYPTPROTECT_UI_FORBIDDEN,&output);
    SecureZeroMemory(plain.data(),plain.size());
    if(!ok)throw Failure(0,"Could not protect restart sign-in.");
    const auto temp=path.wstring()+L".tmp";
    HANDLE file=CreateFileW(temp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    DWORD written=0;
    const bool wrote=file!=INVALID_HANDLE_VALUE&&WriteFile(file,output.pbData,output.cbData,&written,nullptr)&&written==output.cbData&&FlushFileBuffers(file);
    if(file!=INVALID_HANDLE_VALUE)CloseHandle(file);
    LocalFree(output.pbData);
    if(!wrote||!MoveFileExW(temp.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){
        DeleteFileW(temp.c_str());throw Failure(0,"Could not save restart sign-in.");
    }
}
inline Json TakeRestartSession(){
    const auto path=RestartPath();if(path.empty()||!std::filesystem::exists(path))return {};
    if((GetFileAttributesW(path.c_str())&FILE_ATTRIBUTE_REPARSE_POINT)||std::filesystem::file_size(path)>16384)
        throw Failure(0,"Invalid restart sign-in file.");
    std::ifstream file(path,std::ios::binary);std::string encrypted((std::istreambuf_iterator<char>(file)),{});file.close();
    if(!DeleteFileW(path.c_str()))throw Failure(0,"Could not consume restart sign-in.");
    DATA_BLOB input{DWORD(encrypted.size()),reinterpret_cast<BYTE*>(encrypted.data())},output{};
    if(!CryptUnprotectData(&input,nullptr,nullptr,nullptr,nullptr,CRYPTPROTECT_UI_FORBIDDEN,&output))throw Failure(0,"Could not restore sign-in.");
    const auto* text=reinterpret_cast<const char*>(output.pbData);
    Json saved=Json::parse(text,text+output.cbData,nullptr,false);
    SecureZeroMemory(output.pbData,output.cbData);LocalFree(output.pbData);
    if(!saved.is_object()||!saved.contains("expires")||!saved["expires"].is_number_integer()||
       saved["expires"].get<int64_t>()<std::time(nullptr)||saved["expires"].get<int64_t>()>std::time(nullptr)+300)
        throw Failure(0,"Restart sign-in expired. Sign in again.");
    return saved;
}
}
