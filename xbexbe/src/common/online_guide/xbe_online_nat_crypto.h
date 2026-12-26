#pragma once
#ifdef DARKWATCH_NATIVE_LINUX
#include <climits>
#include <cstdint>
#include <memory>
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/rand.h>
#else
#include <windows.h>
#include <bcrypt.h>
#endif
#include <array>
#include <vector>
#include <stdexcept>

namespace trial_nat {
using Bytes=std::vector<uint8_t>;
struct Crypto {
#ifdef DARKWATCH_NATIVE_LINUX
    static void Random(uint8_t* p,size_t n){
        if(n>INT_MAX||RAND_bytes(p,int(n))!=1)throw std::runtime_error("NAT random generator failed");
    }
    static std::array<uint8_t,32> Hmac(const uint8_t* key,size_t key_size,const uint8_t* data,size_t size){
        std::array<uint8_t,32> out{};unsigned written=0;
        if(key_size>INT_MAX||!HMAC(EVP_sha256(),key,int(key_size),data,size,out.data(),&written)||written!=out.size())
            throw std::runtime_error("NAT HMAC failed");
        return out;
    }
    static bool Open(const std::array<uint8_t,32>& secret,const uint8_t* nonce,const uint8_t* aad,size_t aad_size,
                     const uint8_t* encrypted,size_t size,Bytes& out){
        if(size<16||size>INT_MAX||aad_size>INT_MAX)return false;
        std::unique_ptr<EVP_CIPHER_CTX,decltype(&EVP_CIPHER_CTX_free)> ctx(EVP_CIPHER_CTX_new(),EVP_CIPHER_CTX_free);
        // OpenSSL's AES-GCM default IV length is the protocol's 12 bytes.
        int written=0,final=0;
        Bytes plaintext(size);
        if(!ctx||EVP_DecryptInit_ex(ctx.get(),EVP_aes_256_gcm(),nullptr,secret.data(),nonce)!=1||
           EVP_DecryptUpdate(ctx.get(),nullptr,&written,aad,int(aad_size))!=1||
           EVP_DecryptUpdate(ctx.get(),plaintext.data(),&written,encrypted,int(size-16))!=1||
           EVP_CIPHER_CTX_ctrl(ctx.get(),EVP_CTRL_GCM_SET_TAG,16,const_cast<uint8_t*>(encrypted+size-16))!=1||
           EVP_DecryptFinal_ex(ctx.get(),plaintext.data()+written,&final)!=1||size_t(written+final)!=size-16){
            OPENSSL_cleanse(plaintext.data(),plaintext.size());return false;
        }
        plaintext.resize(size-16);out=std::move(plaintext);return true;
    }
#else
    static void Check(NTSTATUS s){if(s<0)throw std::runtime_error("NAT crypto provider failed");}
    static void Random(uint8_t* p,size_t n){Check(BCryptGenRandom(nullptr,p,ULONG(n),BCRYPT_USE_SYSTEM_PREFERRED_RNG));}
    static std::array<uint8_t,32> Hmac(const uint8_t* key,size_t key_size,const uint8_t* data,size_t size){
        struct Algorithm {BCRYPT_ALG_HANDLE h=nullptr;~Algorithm(){if(h)BCryptCloseAlgorithmProvider(h,0);}} a;
        Check(BCryptOpenAlgorithmProvider(&a.h,BCRYPT_SHA256_ALGORITHM,nullptr,BCRYPT_ALG_HANDLE_HMAC_FLAG));
        struct Hash {BCRYPT_HASH_HANDLE h=nullptr;~Hash(){if(h)BCryptDestroyHash(h);}} h;
        Check(BCryptCreateHash(a.h,&h.h,nullptr,0,const_cast<PUCHAR>(key),ULONG(key_size),0));
        Check(BCryptHashData(h.h,const_cast<PUCHAR>(data),ULONG(size),0));
        std::array<uint8_t,32> out{};Check(BCryptFinishHash(h.h,out.data(),ULONG(out.size()),0));return out;
    }
    static bool Open(const std::array<uint8_t,32>& secret,const uint8_t* nonce,const uint8_t* aad,size_t aad_size,
                     const uint8_t* encrypted,size_t size,Bytes& out){
        if(size<16)return false;
        struct Algorithm {BCRYPT_ALG_HANDLE h=nullptr;~Algorithm(){if(h)BCryptCloseAlgorithmProvider(h,0);}} a;
        Check(BCryptOpenAlgorithmProvider(&a.h,BCRYPT_AES_ALGORITHM,nullptr,0));
        Check(BCryptSetProperty(a.h,BCRYPT_CHAINING_MODE,reinterpret_cast<PUCHAR>(const_cast<wchar_t*>(BCRYPT_CHAIN_MODE_GCM)),sizeof(BCRYPT_CHAIN_MODE_GCM),0));
        struct Key {BCRYPT_KEY_HANDLE h=nullptr;~Key(){if(h)BCryptDestroyKey(h);}} k;
        Check(BCryptGenerateSymmetricKey(a.h,&k.h,nullptr,0,const_cast<PUCHAR>(secret.data()),ULONG(secret.size()),0));
        BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO info;BCRYPT_INIT_AUTH_MODE_INFO(info);
        info.pbNonce=const_cast<PUCHAR>(nonce);info.cbNonce=12;info.pbAuthData=const_cast<PUCHAR>(aad);info.cbAuthData=ULONG(aad_size);
        info.pbTag=const_cast<PUCHAR>(encrypted+size-16);info.cbTag=16;
        Bytes plaintext(size-16);ULONG written=0;
        const auto status=BCryptDecrypt(k.h,const_cast<PUCHAR>(encrypted),ULONG(size-16),&info,nullptr,0,plaintext.data(),ULONG(plaintext.size()),&written,0);
        if(status<0||written!=plaintext.size()){SecureZeroMemory(plaintext.data(),plaintext.size());return false;}
        out=std::move(plaintext);return true;
    }
#endif
};
}
