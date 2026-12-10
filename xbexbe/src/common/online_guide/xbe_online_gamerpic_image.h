#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <commdlg.h>
#include <wincodec.h>
#include <wrl/client.h>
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
        output=std::move(pixels);return true;
    }catch(...){return false;}
}
inline bool ChooseGamerpicFile(HWND owner,std::filesystem::path& path,bool& cancelled){
    wchar_t name[32768]{};OPENFILENAMEW dialog{};dialog.lStructSize=sizeof(dialog);dialog.hwndOwner=owner;
    dialog.lpstrFilter=L"Pictures (PNG, JPG, BMP)\0*.png;*.jpg;*.jpeg;*.bmp\0\0";
    dialog.lpstrFile=name;dialog.nMaxFile=32768;dialog.lpstrTitle=L"Choose a local Guide picture";
    dialog.Flags=OFN_FILEMUSTEXIST|OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR|OFN_DONTADDTORECENT|OFN_EXPLORER;
    cancelled=false;if(GetOpenFileNameW(&dialog)){path=name;return true;}
    cancelled=CommDlgExtendedError()==0;return false;
}
}
