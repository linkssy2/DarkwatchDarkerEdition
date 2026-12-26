#pragma once
#ifdef DARKWATCH_NATIVE_LINUX
#define STB_IMAGE_STATIC
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#define STBI_ONLY_BMP
#define STBI_MAX_DIMENSIONS 4096
#include <stb_image.h>
#include <memory>
#else
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <commdlg.h>
#include <wincodec.h>
#include <wrl/client.h>
#endif
#include <filesystem>
#include <fstream>
#include <vector>
#include <algorithm>

namespace trial_online {
// Keep only the fitted RGBA pixels; source paths and image metadata are not saved.
inline bool LoadGamerpicImage(const std::filesystem::path& path,std::vector<uint8_t>& output){
    try{
        if(std::filesystem::is_symlink(path)||!std::filesystem::is_regular_file(path))return false;
        const auto length=std::filesystem::file_size(path);if(!length||length>16*1024*1024)return false;
        std::vector<uint8_t> encoded(static_cast<size_t>(length));std::ifstream file(path,std::ios::binary);
        if(!file.read(reinterpret_cast<char*>(encoded.data()),encoded.size())||file.peek()!=EOF)return false;
#ifdef DARKWATCH_NATIVE_LINUX
        int width=0,height=0;
        std::unique_ptr<stbi_uc,decltype(&stbi_image_free)> source(
            stbi_load_from_memory(encoded.data(),int(length),&width,&height,nullptr,STBI_rgb_alpha),stbi_image_free);
        if(!source||width<=0||height<=0||width>4096||height>4096)return false;
        const int side=std::min(width,height),left=(width-side)/2,top=(height-side)/2;
        std::vector<uint8_t> pixels(64*64*4);
        // Use alpha-weighted samples so transparent margins never tint the picture.
        for(int y=0;y<64;++y)for(int x=0;x<64;++x){
            const int x0=x*side/64,y0=y*side/64;
            const int x1=std::max(x0+1,(x+1)*side/64),y1=std::max(y0+1,(y+1)*side/64);
            unsigned rgb[3]{},alpha=0;
            for(int j=y0;j<y1;++j)for(int i=x0;i<x1;++i){
                const auto* p=source.get()+((top+j)*width+left+i)*4;
                for(int c=0;c<3;++c)rgb[c]+=p[c]*p[3];
                alpha+=p[3];
            }
            auto* dst=pixels.data()+(y*64+x)*4;
            if(alpha)for(int c=0;c<3;++c)dst[c]=(rgb[c]+alpha/2)/alpha;
            const int samples=(x1-x0)*(y1-y0);
            dst[3]=(alpha+samples/2)/samples;
        }
#else
        struct Apartment{HRESULT status=CoInitializeEx(nullptr,COINIT_MULTITHREADED);~Apartment(){if(SUCCEEDED(status))CoUninitialize();}} apartment;
        if(FAILED(apartment.status)&&apartment.status!=RPC_E_CHANGED_MODE)return false;
        using Microsoft::WRL::ComPtr;
        ComPtr<IWICImagingFactory> factory;ComPtr<IWICStream> stream;ComPtr<IWICBitmapDecoder> decoder;
        ComPtr<IWICBitmapFrameDecode> frame;GUID format{};UINT frames=0,width=0,height=0;
        if(FAILED(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&factory)))||
           FAILED(factory->CreateStream(&stream))||FAILED(stream->InitializeFromMemory(encoded.data(),DWORD(encoded.size())))||
           FAILED(factory->CreateDecoderFromStream(stream.Get(),nullptr,WICDecodeMetadataCacheOnDemand,&decoder))||
           FAILED(decoder->GetContainerFormat(&format))||(format!=GUID_ContainerFormatPng&&format!=GUID_ContainerFormatJpeg&&format!=GUID_ContainerFormatBmp)||
           FAILED(decoder->GetFrameCount(&frames))||frames!=1||FAILED(decoder->GetFrame(0,&frame))||
           FAILED(frame->GetSize(&width,&height))||!width||!height||width>4096||height>4096)return false;
        const UINT side=std::min(width,height);WICRect square{INT((width-side)/2),INT((height-side)/2),INT(side),INT(side)};
        ComPtr<IWICBitmapClipper> crop;ComPtr<IWICFormatConverter> premultiplied,rgba;ComPtr<IWICBitmapScaler> scaler;
        if(FAILED(factory->CreateBitmapClipper(&crop))||FAILED(crop->Initialize(frame.Get(),&square))||
           FAILED(factory->CreateFormatConverter(&premultiplied))||
           FAILED(premultiplied->Initialize(crop.Get(),GUID_WICPixelFormat32bppPBGRA,WICBitmapDitherTypeNone,nullptr,0,WICBitmapPaletteTypeCustom))||
           FAILED(factory->CreateBitmapScaler(&scaler))||FAILED(scaler->Initialize(premultiplied.Get(),64,64,WICBitmapInterpolationModeFant))||
           FAILED(factory->CreateFormatConverter(&rgba))||
           FAILED(rgba->Initialize(scaler.Get(),GUID_WICPixelFormat32bppRGBA,WICBitmapDitherTypeNone,nullptr,0,WICBitmapPaletteTypeCustom)))return false;
        std::vector<uint8_t> pixels(64*64*4);
        if(FAILED(rgba->CopyPixels(nullptr,64*4,UINT(pixels.size()),pixels.data())))return false;
#endif
        output=std::move(pixels);return true;
    }catch(...){return false;}
}
#ifndef DARKWATCH_NATIVE_LINUX
inline bool ChooseGamerpicFile(HWND owner,std::filesystem::path& path,bool& cancelled){
    wchar_t name[32768]{};OPENFILENAMEW dialog{};dialog.lStructSize=sizeof(dialog);dialog.hwndOwner=owner;
    dialog.lpstrFilter=L"Pictures (PNG, JPG, BMP)\0*.png;*.jpg;*.jpeg;*.bmp\0\0";
    dialog.lpstrFile=name;dialog.nMaxFile=32768;dialog.lpstrTitle=L"Choose a local Guide picture";
    dialog.Flags=OFN_FILEMUSTEXIST|OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR|OFN_DONTADDTORECENT|OFN_EXPLORER;
    cancelled=false;if(GetOpenFileNameW(&dialog)){path=name;return true;}
    cancelled=CommDlgExtendedError()==0;return false;
}
#endif
}
