#pragma once
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>
#else
#include <png.h>
#include <cstring>
#include <fstream>
#endif
#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace darkwatch::hd {
struct PngOverride {
    uint32_t native_offset = 0;
    std::string name;
    std::filesystem::path file;
    std::array<uint32_t,4> crop{}; // explicit source-pixel x,y,width,height
    bool contain = false;
};

inline bool LocalPng(const std::filesystem::path& directory, const std::filesystem::path& file) {
    if (file.empty() || file.is_absolute() || file.has_parent_path() || file.filename() != file) return false;
#ifdef _WIN32
    auto extension=file.extension().wstring();
    for(auto& c:extension)if(c>=L'A'&&c<=L'Z')c+=L'a'-L'A';
    if(extension!=L".png")return false;
    const DWORD dir=GetFileAttributesW(directory.c_str()), attr=GetFileAttributesW((directory/file).c_str());
    return dir!=INVALID_FILE_ATTRIBUTES && (dir&FILE_ATTRIBUTE_DIRECTORY) && !(dir&FILE_ATTRIBUTE_REPARSE_POINT) &&
           attr!=INVALID_FILE_ATTRIBUTES && !(attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT));
#else
    auto extension=file.extension().string();
    for(auto& c:extension)if(c>='A'&&c<='Z')c+='a'-'A';
    std::error_code ec;
    return extension==".png" && file.native().find_first_of("\\\0",0,2)==std::string::npos &&
           std::filesystem::is_directory(std::filesystem::symlink_status(directory,ec)) &&
           std::filesystem::is_regular_file(std::filesystem::symlink_status(directory/file,ec));
#endif
}

#ifdef _WIN32
using PngDecoder = IWICImagingFactory*;
#else
using PngDecoder = png_image;
namespace png_detail {
using Pixel = std::array<double,4>;

// Fant interpolates the first partial source pixel and integrates the rest
// of the footprint. Keep both passes unrounded until the final BGRA write.
template<class Read>
inline Pixel Fant(uint32_t x, uint32_t src, uint32_t dst, Read read) {
    uint32_t i=x*src/dst;
    const double fraction=double(x*src%dst)/dst, span=double(src)/dst;
    const double first=std::min(1-fraction,span);
    auto value=read(i);
    if(fraction){
        const auto next=read(std::min(i+1,src-1));
        for(unsigned c=0;c<4;++c)value[c]+=(next[c]-value[c])*fraction;
    }
    for(double& v:value)v*=first;
    for(double remaining=span-first;remaining>0 && ++i<src;remaining-=1){
        const auto sample=read(i);
        for(unsigned c=0;c<4;++c)value[c]+=sample[c]*std::min(1.,remaining);
    }
    for(double& v:value)v/=span;
    return value;
}

inline std::vector<uint8_t> Scale(std::vector<uint8_t>& source,uint32_t stride,
                                  const std::array<uint32_t,4>& crop,uint32_t w,uint32_t h) {
    for(size_t i=0;i<source.size();i+=4)
        for(unsigned c=0;c<3;++c)source[i+c]=uint8_t((source[i+c]*source[i+3]+127)/255);
    std::vector<uint8_t> pixels(size_t(w)*h*4);
    for(uint32_t y=0;y<h;++y)for(uint32_t x=0;x<w;++x){
        auto pixel=Fant(y,crop[3],h,[&](uint32_t row){
            return Fant(x,crop[2],w,[&](uint32_t col){
                const auto* p=source.data()+(size_t(crop[1]+row)*stride+crop[0]+col)*4;
                return Pixel{double(p[0]),double(p[1]),double(p[2]),double(p[3])};
            });
        });
        auto* out=pixels.data()+(size_t(y)*w+x)*4;
        out[3]=uint8_t(pixel[3]+.5);
        // Match WIC's fixed-point PBGRA to straight BGRA conversion.
        const uint32_t reciprocal=out[3]?(255u<<16)/out[3]:0;
        for(unsigned c=0;c<3;++c)out[c]=uint8_t((uint32_t(pixel[c]+.5)*reciprocal)>>16);
    }
    return pixels;
}
} // namespace png_detail
#endif

// Exact aspect is the default. Explicit contain preserves the whole crop,
// uniformly scaled and centered on transparent padding; it never stretches.
inline bool ReadPng(PngDecoder factory, const std::filesystem::path& directory,
                    const PngOverride& item, uint32_t width, uint32_t height,
                    std::vector<uint8_t>& bgra, std::string& reason) {
    auto fail=[&](const char* text){reason=text;return false;};
    if(!width || !height || width>4096 || height>4096)return fail("invalid output extent");
    if(!LocalPng(directory,item.file))return fail("missing PNG or unsafe path");
    std::error_code ec;const auto bytes=std::filesystem::file_size(directory/item.file,ec);
    if(ec || !bytes || bytes>(64u<<20))return fail("PNG file size");
#ifdef _WIN32
    using Microsoft::WRL::ComPtr;
    if(!factory)return fail("invalid output extent");
    ComPtr<IWICBitmapDecoder> decoder;
    if(FAILED(factory->CreateDecoderFromFilename((directory/item.file).c_str(),nullptr,GENERIC_READ,
                  WICDecodeMetadataCacheOnLoad,&decoder)))return fail("PNG decode");
    GUID container{};UINT frames=0;
    if(FAILED(decoder->GetContainerFormat(&container)) || container!=GUID_ContainerFormatPng ||
       FAILED(decoder->GetFrameCount(&frames)) || frames!=1)return fail("not a single PNG frame");
    ComPtr<IWICBitmapFrameDecode> frame;
    UINT source_width=0,source_height=0;
    if(FAILED(decoder->GetFrame(0,&frame)) || FAILED(frame->GetSize(&source_width,&source_height)) ||
       !source_width || !source_height || source_width>4096 || source_height>4096)return fail("PNG dimensions");
#else
    std::vector<uint8_t> encoded(bytes);
    std::ifstream file(directory/item.file,std::ios::binary);
    if(!file.read(reinterpret_cast<char*>(encoded.data()),bytes))return fail("PNG read");
    // libpng otherwise silently returns just the default image of an APNG.
    for(size_t i=8;i+12<=bytes;){
        if(!std::memcmp(encoded.data()+i+4,"acTL",4))return fail("not a single PNG frame");
        if(!std::memcmp(encoded.data()+i+4,"IDAT",4))break;
        i+=12ull+png_get_uint_32(encoded.data()+i);
    }
    struct PngScope{png_image* image;~PngScope(){png_image_free(image);}} scope{&factory};
    if(!png_image_begin_read_from_memory(&factory,encoded.data(),bytes))return fail("PNG decode");
    const uint32_t source_width=factory.width,source_height=factory.height;
    if(!source_width || !source_height || source_width>4096 || source_height>4096)return fail("PNG dimensions");
#endif
    const auto& c=item.crop;
    if(!c[2] || !c[3] || uint64_t(c[0])+c[2]>source_width || uint64_t(c[1])+c[3]>source_height ||
       (!item.contain&&uint64_t(c[2])*height!=uint64_t(c[3])*width))return fail("crop bounds or original aspect mismatch");
    uint32_t scaled_width=width,scaled_height=height;
    if(item.contain){
        if(uint64_t(c[2])*height>uint64_t(c[3])*width)
            scaled_height=std::max(1u,uint32_t(uint64_t(c[3])*width/c[2]));
        else scaled_width=std::max(1u,uint32_t(uint64_t(c[2])*height/c[3]));
    }
#ifdef _WIN32
    ComPtr<IWICBitmapClipper> clip;
    WICRect rect{INT(c[0]),INT(c[1]),INT(c[2]),INT(c[3])};
    if(FAILED(factory->CreateBitmapClipper(&clip)) || FAILED(clip->Initialize(frame.Get(),&rect)))return fail("PNG crop");
    // Resample coverage and premultiplied colour together, then store the runtime's
    // straight BGRA format. Transparent RGB must not bleed into visible edges.
    ComPtr<IWICFormatConverter> premultiplied;
    if(FAILED(factory->CreateFormatConverter(&premultiplied)) ||
       FAILED(premultiplied->Initialize(clip.Get(),GUID_WICPixelFormat32bppPBGRA,WICBitmapDitherTypeNone,
                                      nullptr,0,WICBitmapPaletteTypeCustom)))return fail("PNG alpha conversion");
    ComPtr<IWICBitmapScaler> scaler;
    if(FAILED(factory->CreateBitmapScaler(&scaler)) ||
       FAILED(scaler->Initialize(premultiplied.Get(),scaled_width,scaled_height,WICBitmapInterpolationModeFant)))return fail("PNG resize");
    ComPtr<IWICFormatConverter> straight;
    if(FAILED(factory->CreateFormatConverter(&straight)) ||
       FAILED(straight->Initialize(scaler.Get(),GUID_WICPixelFormat32bppBGRA,WICBitmapDitherTypeNone,
                                 nullptr,0,WICBitmapPaletteTypeCustom)))return fail("PNG output conversion");
    std::vector<uint8_t> pixels(size_t(scaled_width)*scaled_height*4);
    if(FAILED(straight->CopyPixels(nullptr,scaled_width*4,UINT(pixels.size()),pixels.data())))return fail("PNG pixel read");
#else
    factory.format=PNG_FORMAT_BGRA;
    std::vector<uint8_t> source(PNG_IMAGE_SIZE(factory));
    if(!png_image_finish_read(&factory,nullptr,source.data(),0,nullptr))return fail("PNG pixel read");
    auto pixels=png_detail::Scale(source,source_width,c,scaled_width,scaled_height);
#endif
    if(scaled_width!=width||scaled_height!=height){
        std::vector<uint8_t> padded(size_t(width)*height*4,0);
        const uint32_t x=(width-scaled_width)/2,y=(height-scaled_height)/2;
        for(uint32_t row=0;row<scaled_height;++row)std::copy_n(pixels.data()+size_t(row)*scaled_width*4,scaled_width*4,
            padded.data()+(size_t(y+row)*width+x)*4);
        pixels.swap(padded);
    }
    bgra.swap(pixels);reason.clear();return true;
}
} // namespace darkwatch::hd
