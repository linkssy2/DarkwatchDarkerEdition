#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <vector>
#include <memory>
#include <openssl/bn.h>

namespace trial_rsa {
inline uint32_t Word(const uint8_t* p){uint32_t v;std::memcpy(&v,p,4);return v;}
// Xbox RSA1 headers and integers are little endian. Length includes eight
// workspace bytes; bit length describes the modulus, not that workspace.
inline unsigned Size(const uint8_t* key){
    const auto bits=Word(key+8),bytes=bits/8,exponent=Word(key+16);
    if(Word(key)!=0x31415352||bits<512||bits>4096||bits%8||
       Word(key+4)!=bytes+8||Word(key+12)!=bytes-1||exponent<3||!(exponent&1))return 0;
    return bytes;
}
inline bool Verify(const uint8_t* signature,const uint8_t* key,const uint8_t* digest){
    const unsigned bytes=Size(key);if(!bytes)return false;
    using Big = std::unique_ptr<BIGNUM, decltype(&BN_free)>;
    Big n(BN_lebin2bn(key + 20, bytes, nullptr), BN_free);
    Big e(BN_lebin2bn(key + 16, 4, nullptr), BN_free);
    Big sig(BN_lebin2bn(signature, bytes, nullptr), BN_free);
    Big message(BN_new(), BN_free);
    std::unique_ptr<BN_CTX, decltype(&BN_CTX_free)> ctx(BN_CTX_new(), BN_CTX_free);
    std::vector<uint8_t> encoded(bytes);
    if (!n || !e || !sig || !message || !ctx || !BN_is_odd(n.get()) ||
        BN_num_bits(n.get()) != int(bytes * 8) || BN_cmp(sig.get(), n.get()) >= 0 ||
        !BN_mod_exp(message.get(), sig.get(), e.get(), n.get(), ctx.get()) ||
        BN_bn2binpad(message.get(), encoded.data(), bytes) != int(bytes)) return false;
    // Accept the Xbox SHA-1 encodings: DigestInfo with/without NULL, or raw SHA-1.
    if(encoded[0]!=0||encoded[1]!=1)return false;
    size_t end=2;while(end<encoded.size()&&encoded[end]==0xff)++end;
    if(end<10||end>=encoded.size()||encoded[end++]!=0)return false;
    constexpr uint8_t sha1_null[]={0x30,0x21,0x30,0x09,0x06,0x05,0x2b,0x0e,0x03,0x02,0x1a,0x05,0x00,0x04,0x14};
    constexpr uint8_t sha1[]={0x30,0x1f,0x30,0x07,0x06,0x05,0x2b,0x0e,0x03,0x02,0x1a,0x04,0x14};
    const size_t remaining=encoded.size()-end;
    if(remaining==sizeof sha1_null+20&&!std::memcmp(encoded.data()+end,sha1_null,sizeof sha1_null))end+=sizeof sha1_null;
    else if(remaining==sizeof sha1+20&&!std::memcmp(encoded.data()+end,sha1,sizeof sha1))end+=sizeof sha1;
    else if(remaining!=20)return false;
    return !std::memcmp(encoded.data()+end,digest,20);
}
}
