#pragma once
#include "xbe_online_console.h"
#include "kernel/xbe_online_des.h"

namespace trial_online {
inline std::array<uint8_t,20> AccountHmac(const uint8_t* key,size_t key_size,const uint8_t* data,size_t size){
    struct Algorithm {BCRYPT_ALG_HANDLE h=nullptr;~Algorithm(){if(h)BCryptCloseAlgorithmProvider(h,0);}} algorithm;
    trial_des::Check(BCryptOpenAlgorithmProvider(&algorithm.h,BCRYPT_SHA1_ALGORITHM,nullptr,BCRYPT_ALG_HANDLE_HMAC_FLAG));
    ULONG object_size=0,written=0;trial_des::Check(BCryptGetProperty(algorithm.h,BCRYPT_OBJECT_LENGTH,reinterpret_cast<PUCHAR>(&object_size),sizeof object_size,&written,0));
    std::vector<uint8_t> object(object_size);
    struct Hash {BCRYPT_HASH_HANDLE h=nullptr;~Hash(){if(h)BCryptDestroyHash(h);}} hash;
    trial_des::Check(BCryptCreateHash(algorithm.h,&hash.h,object.data(),object_size,const_cast<PUCHAR>(key),ULONG(key_size),0));
    trial_des::Check(BCryptHashData(hash.h,const_cast<PUCHAR>(data),ULONG(size),0));
    std::array<uint8_t,20> result{};trial_des::Check(BCryptFinishHash(hash.h,result.data(),ULONG(result.size()),0));return result;
}
inline void Disk32(uint8_t* p,uint32_t v){for(unsigned i=0;i<4;++i)p[i]=uint8_t(v>>(i*8));}
inline uint32_t Disk32(const uint8_t* p){return uint32_t(p[0])|uint32_t(p[1])<<8|uint32_t(p[2])<<16|uint32_t(p[3])<<24;}
inline std::array<uint8_t,24> AccountWrappingKey(const ConsoleIdentity& console){
    const uint8_t salts[2][16]={{0x2b,0xb8,0xd9,0xef,0xd2,0x04,0x6d,0x9d,0x1f,0x39,0xb1,0x5b,0x46,0x58,0x01,0xd7},
        {0x1e,0x05,0xd7,0x3a,0xa4,0x20,0x6a,0x7b,0xa0,0x5b,0xcd,0xdf,0xad,0x26,0xd3,0xde}};
    auto first=AccountHmac(salts[0],16,console.hdd_key.data(),16),second=AccountHmac(salts[1],16,console.hdd_key.data(),16);
    std::array<uint8_t,24> result{};std::copy_n(first.begin(),4,result.begin());std::copy(second.begin(),second.end(),result.begin()+4);
    trial_des::Parity(result.data(),result.size());return result;
}
inline std::array<uint8_t,108> StoredAccount(const ConsoleIdentity& console,const std::string& name,uint64_t xuid,
    const std::array<uint8_t,16>& key,uint32_t timestamp,const std::array<uint8_t,8>& iv){
    if(name.empty()||name.size()>16||!timestamp)throw std::invalid_argument("Invalid stored account");
    std::array<uint8_t,108> record{};for(unsigned i=0;i<8;++i)record[i]=uint8_t(xuid>>(i*8));
    std::copy(name.begin(),name.end(),record.begin()+12);std::memcpy(record.data()+0x24,"xb.live",7);std::memcpy(record.data()+0x38,"passport.net",12);
    std::copy(key.begin(),key.end(),record.begin()+0x50);Disk32(record.data()+0x60,timestamp);
    const auto digest=AccountHmac(console.hdd_key.data(),16,record.data(),0x64);std::copy_n(digest.begin(),8,record.begin()+0x64);
    auto des=AccountWrappingKey(console);std::array<uint8_t,384> table{};trial_des::KeyTable(1,table.data(),des.data());auto feedback=iv;
    trial_des::Crypt(1,16,record.data()+0x50,record.data()+0x50,table.data(),1,feedback.data());
    SecureZeroMemory(table.data(),table.size());SecureZeroMemory(des.data(),des.size());return record;
}
inline std::vector<uint8_t> AccountDisk(const ConsoleIdentity& console,const GameAccount& account,uint32_t timestamp){
    if(account.xuid.size()!=16||account.gamertag.empty()||account.gamertag.size()>15||!timestamp)throw std::invalid_argument("Invalid disk account");
    const auto xuid_bytes=AccountHex<8>(nlohmann::json{{"xuid",account.xuid}},"xuid");uint64_t xuid=0;
    for(auto byte:xuid_bytes)xuid=xuid<<8|byte;
    std::vector<uint8_t> image(13*512,0),seed(8);
    for(unsigned i=0;i<8;++i)seed[i]=uint8_t(xuid>>(i*8));seed.insert(seed.end(),account.gamertag.begin(),account.gamertag.end());
    const auto digest=AccountHmac(console.hdd_key.data(),16,seed.data(),seed.size());std::array<uint8_t,8> handle{};std::copy_n(digest.begin(),8,handle.begin());
    if(!Disk32(handle.data()))handle[0]=1;
    auto sector=[&](unsigned index,const uint8_t* data,size_t size){
        if(index>4||size>492)throw std::invalid_argument("Invalid config sector");auto* p=image.data()+(8+index)*512;
        Disk32(p,0x79132568);Disk32(p+4,1);Disk32(p+8,1);std::copy_n(data,size,p+12);Disk32(p+508,0xaa550000);
        uint64_t sum=0;for(unsigned i=0;i<512;i+=4){sum+=Disk32(p+i);sum=(sum&0xffffffff)+(sum>>32);}
        sum=(sum&0xffffffff)+(sum>>32);Disk32(p+504,~uint32_t(sum));
    };
    std::array<uint8_t,12> index{};index[0]=1;std::copy(handle.begin(),handle.end(),index.begin()+4);sector(3,index.data(),index.size());
    const auto user=StoredAccount(console,account.gamertag,xuid,account.user_key,timestamp,handle);sector(4,user.data(),user.size());
    constexpr std::array<uint8_t,8> machine_iv{{0x7b,0x35,0xa8,0xb7,0x27,0xed,0x43,0x7a}};
    const auto machine=StoredAccount(console,"SN."+std::string(console.serial.begin(),console.serial.end()),0,account.machine_key,timestamp,machine_iv);sector(1,machine.data(),machine.size());
    std::array<uint8_t,120> legacy{};std::copy_n(user.begin(),28,legacy.begin());
    std::memcpy(legacy.data()+0x30,"xb.live",7);std::memcpy(legacy.data()+0x44,"passport.net",12);
    std::copy(account.user_key.begin(),account.user_key.end(),legacy.begin()+0x5c);Disk32(legacy.data()+0x6c,timestamp);
    constexpr char signing_key[]="Mar/2002 SDK";
    const auto signature=AccountHmac(reinterpret_cast<const uint8_t*>(signing_key),sizeof signing_key,legacy.data(),0x70);
    std::copy_n(signature.begin(),8,legacy.begin()+0x70);sector(2,legacy.data(),legacy.size());return image;
}
inline uint32_t AccountTimestamp(){
    FILETIME time;GetSystemTimeAsFileTime(&time);const uint64_t ticks=uint64_t(time.dwHighDateTime)<<32|time.dwLowDateTime;
    constexpr uint64_t epoch=0x01bf5c72fefb6a60;
    return ticks<=epoch?1:uint32_t(std::min<uint64_t>((ticks-epoch)/20000000,UINT32_MAX));
}
}
