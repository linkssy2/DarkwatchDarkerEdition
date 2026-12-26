#include "xbe_xrevive_popups.h"
#include <chrono>
#include <thread>
#ifdef DARKWATCH_NATIVE_LINUX
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace trial_xrevive {
#ifdef DARKWATCH_NATIVE_LINUX
inline std::filesystem::path PopupPath(){
    if(const char* file=std::getenv("XREVIVE_POPUP_FILE"))
        return *file=='/'?file:std::filesystem::path{};
    const char* data=std::getenv("XDG_DATA_HOME");
    const char* home=std::getenv("HOME");
    std::filesystem::path root;
    if(data&&*data=='/')root=data;
    else if(home&&*home=='/')root=std::filesystem::path(home)/".local/share";
    else return {};
    return root/"com.teraflopping.xrevive/game-popups.json";
}
inline bool Read(const std::filesystem::path& path,std::vector<Popup>& rows){
    const int directory=open(path.parent_path().c_str(),O_RDONLY|O_CLOEXEC|O_DIRECTORY|O_NOFOLLOW);
    if(directory<0)return false;
    const int file=openat(directory,path.filename().c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    close(directory);
    if(file<0)return false;
    struct stat info{};
    char bytes[MaxFile+1];
    const bool valid=fstat(file,&info)==0&&S_ISREG(info.st_mode)&&info.st_uid==geteuid()&&
        info.st_size>0&&info.st_size<=off_t(MaxFile);
    const auto count=valid?read(file,bytes,sizeof bytes):-1;
    close(file);
    return valid&&count==info.st_size&&Parse(std::string_view(bytes,count),rows);
}
#else
inline std::wstring PopupPath(){
    wchar_t buffer[32768];SetLastError(ERROR_SUCCESS);
    DWORD n=GetEnvironmentVariableW(L"XREVIVE_POPUP_FILE",buffer,32768);
    std::wstring path;
    if(!n&&GetLastError()==ERROR_ENVVAR_NOT_FOUND){
        n=GetEnvironmentVariableW(L"LOCALAPPDATA",buffer,32768);
        if(!n||n>=32768)return {};
        path=std::wstring(buffer,n)+L"\\com.teraflopping.xrevive";
        const DWORD attributes=GetFileAttributesW(path.c_str());
        if(attributes==INVALID_FILE_ATTRIBUTES||!(attributes&FILE_ATTRIBUTE_DIRECTORY)||
            (attributes&FILE_ATTRIBUTE_REPARSE_POINT))return {};
        path+=L"\\game-popups.json";
    }else{
        if(!n||n>=32768)return {};
        path.assign(buffer,n);
    }
    if(path.size()<4||path.size()>=32768||
        !((path[0]>=L'A'&&path[0]<=L'Z')||(path[0]>=L'a'&&path[0]<=L'z'))||
        path[1]!=L':'||(path[2]!=L'\\'&&path[2]!=L'/')||path.find(L':',2)!=std::wstring::npos)return {};
    const UINT type=GetDriveTypeW(path.substr(0,3).c_str());
    if(type!=DRIVE_FIXED&&type!=DRIVE_REMOVABLE&&type!=DRIVE_RAMDISK)return {};
    return path;
}
inline bool Read(const std::wstring& path,std::vector<Popup>& rows){
    HANDLE file=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
        nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
    if(file==INVALID_HANDLE_VALUE)return false;
    BY_HANDLE_FILE_INFORMATION info{};LARGE_INTEGER size{};
    bool ok=GetFileType(file)==FILE_TYPE_DISK&&GetFileInformationByHandle(file,&info)&&
        !(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))&&
        GetFileSizeEx(file,&size)&&size.QuadPart>0&&size.QuadPart<=MaxFile;
    std::string text;
    if(ok){
        text.resize(static_cast<size_t>(size.QuadPart));DWORD count=0;
        ok=ReadFile(file,text.data(),static_cast<DWORD>(text.size()),&count,nullptr)&&count==text.size();
    }
    CloseHandle(file);
    return ok&&Parse(text,rows);
}
#endif
class Reader {
    std::mutex mutex;
    std::vector<Popup> rows;
    std::jthread worker;
public:
    Reader(){
        try{
            const auto path=PopupPath();if(path.empty())return;
            worker=std::jthread([this,path](std::stop_token stop){
                while(!stop.stop_requested()){
                    try{
                        std::vector<Popup> fresh;
                        if(Read(path,fresh)){std::lock_guard lock(mutex);rows=std::move(fresh);}
                    }catch(const std::exception&){/* Optional notifications fail closed. */}
                    std::this_thread::sleep_for(std::chrono::milliseconds(250));
                }
            });
        }catch(const std::exception&){/* Thread creation must not prevent offline play. */}
    }
    std::vector<Popup> Take(){std::lock_guard lock(mutex);std::vector<Popup> result;result.swap(rows);return result;}
};
inline void Draw(Feed& feed,double now){
    const auto* view=ImGui::GetMainViewport();
    if(view->Size.x<120||view->Size.y<100)return;
    const float scale=std::clamp(view->Size.y/720.f,.75f,2.f);
    const float pad=12*scale,width=std::min(360*scale,view->Size.x-24*scale);
    const float font_size=16*scale;
    ImFont* font=ImGui::GetFont();auto* draw=ImGui::GetForegroundDrawList();
    float x=view->Pos.x+view->Size.x-width-pad,y=view->Pos.y+pad;
    draw->PushClipRect(view->Pos,{view->Pos.x+view->Size.x,view->Pos.y+view->Size.y},true);
    for(const auto& item:feed.Items(now)){
        const auto& text=item.popup.text;
        float text_height=font->CalcTextSizeA(font_size,FLT_MAX,width-2*pad,text.c_str()).y;
        float height=std::min(text_height+font_size+3*pad,view->Size.y/3-pad);
        if(y+height>view->Pos.y+view->Size.y-pad)break;
        draw->AddRectFilled({x,y},{x+width,y+height},IM_COL32(20,23,22,235),6*scale);
        draw->AddRectFilled({x,y},{x+3*scale,y+height},IM_COL32(231,109,32,255));
        draw->PushClipRect({x+pad,y+pad},{x+width-pad,y+height-pad},true);
        draw->AddText(font,font_size,{x+pad,y+pad},IM_COL32(245,157,71,255),"XB ONLINE");
        draw->AddText(font,font_size,{x+pad,y+2*pad+font_size},IM_COL32(240,240,235,255),text.c_str(),nullptr,width-2*pad);
        draw->PopClipRect();y+=height+8*scale;
    }
    draw->PopClipRect();
}
}
static void TrialXrevivePopupsUi(){
    static trial_xrevive::Reader reader;
    static trial_xrevive::Feed feed;
    using namespace std::chrono;
    const double steady=duration<double>(steady_clock::now().time_since_epoch()).count();
    const auto epoch=duration_cast<milliseconds>(system_clock::now().time_since_epoch()).count();
    if(epoch>0)feed.Accept(reader.Take(),static_cast<uint64_t>(epoch),steady);
    trial_xrevive::Draw(feed,steady);
}
