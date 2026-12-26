#pragma once
#include <array>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <vector>
#include <climits>
#include <memory>
#include <openssl/evp.h>
#include <openssl/crypto.h>

namespace trial_des {
inline void Parity(uint8_t* key,size_t size){
    for(size_t i=0;i<size;++i){
        unsigned b=key[i]&0xfe,ones=0;
        for(unsigned v=b;v;v>>=1)ones+=v&1;
        key[i]=uint8_t(b|((ones&1)^1));
    }
}
// Title-local HLE table: callers pass it only to the paired kernel exports.
// Not a byte-compatible retail DES schedule; do not expose it to inline DES code.
inline void KeyTable(unsigned cipher,void* table,const void* key){
    std::array<uint8_t,24> copy{};
    std::memcpy(copy.data(),key,cipher?24:8);
    std::memset(table,0,cipher?384:128);
    auto p=static_cast<uint8_t*>(table);
    std::memcpy(p,"UCD1",4);p[4]=cipher?24:8;
    std::memcpy(p+8,copy.data(),p[4]);
    OPENSSL_cleanse(copy.data(),copy.size());
}
inline void Crypt(unsigned cipher,size_t size,void* output,const void* input,const void* table,unsigned encrypt,uint8_t* feedback){
    if(size%8||size>INT_MAX)throw std::invalid_argument("Invalid Xbox DES block length");
    if(!size)return;
    const auto p=static_cast<const uint8_t*>(table);
    if(std::memcmp(p,"UCD1",4)||p[4]!=(cipher?24:8))throw std::invalid_argument("Uninitialized Xbox DES table");
    // EDE with the same key in all three positions is single DES. This keeps
    // both modes on EVP without changing the process-wide provider settings.
    std::array<uint8_t,24> key{};
    for (unsigned i = 0; i < 3; ++i) std::memcpy(key.data()+8*i, p+8+(cipher ? 8*i : 0), 8);
    std::unique_ptr<EVP_CIPHER_CTX,decltype(&EVP_CIPHER_CTX_free)> ctx(EVP_CIPHER_CTX_new(), EVP_CIPHER_CTX_free);
    const auto* algorithm = feedback ? EVP_des_ede3_cbc() : EVP_des_ede3_ecb();
    const bool initialized = ctx && EVP_CipherInit_ex(ctx.get(), algorithm, nullptr, key.data(), feedback, encrypt != 0) == 1;
    OPENSSL_cleanse(key.data(),key.size());
    if (!initialized || !EVP_CIPHER_CTX_set_padding(ctx.get(), 0)) throw std::runtime_error("Xbox DES provider failed");

    std::array<uint8_t,8> last{};
    if(feedback) std::memcpy(last.data(),static_cast<const uint8_t*>(input)+size-8,8);
    // Stage the result so failure cannot publish plaintext or partially update feedback.
    std::vector<uint8_t> result(size + EVP_MAX_BLOCK_LENGTH);
    int written=0, tail=0;
    if (!EVP_CipherUpdate(ctx.get(), result.data(), &written, static_cast<const uint8_t*>(input), int(size)) ||
        !EVP_CipherFinal_ex(ctx.get(), result.data()+written, &tail) || size_t(written)+tail != size) {
        OPENSSL_cleanse(result.data(),result.size());
        throw std::runtime_error("Incomplete Xbox DES output");
    }
    if(feedback){if(encrypt)std::memcpy(last.data(),result.data()+size-8,8);std::memcpy(feedback,last.data(),8);}
    std::memmove(output,result.data(),size);
    OPENSSL_cleanse(result.data(),result.size());
}
}
