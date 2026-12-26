// Native Linux Guide host checks. No live account or browser interaction.
#undef NDEBUG
#include <cassert>
#include "common/online_notifications.cpp"

namespace fs = std::filesystem;
static fs::path directory;
static bool active=true, pointer=false;
static unsigned polls=0, cursors=0;
namespace darkwatch {
void DrawMenuCursor(){++cursors;}
}
namespace input {
void SetActive(bool enabled){active=enabled;}
DeviceSnapshot GetLastDevice(){return {1,true,ControllerFamily::Xbox};}
Pad Poll(int port,bool notify){
    assert(!notify&&port>=0&&port<4);
    polls|=1u<<port;
    Pad result{};result.connected=true;return result;
}
}
namespace app {
fs::path ExeDir(){return directory;}
void* Window(){return nullptr;}
void SetMenuPointer(bool enabled){pointer=enabled;}
}
bool DarkwatchOnlineMenuVisible(){return false;}
void DarkwatchGraphicsWindow(void*){}
void DarkwatchGraphicsReleasePad(){}
uint64_t TrialGuidePictureTexture(const uint8_t*,size_t,uint64_t){return 0;}

static void Controls(){
    ImGui::CreateContext();
    auto& io=ImGui::GetIO();io.IniFilename=nullptr;io.DisplaySize={1280,720};
    io.ConfigFlags|=ImGuiConfigFlags_NavEnableGamepad;
    DarkwatchOnlineWindow(nullptr);io.Fonts->Build();DarkwatchOnlineFinalize();
    auto key=[](SDL_Keycode key,bool repeat=false){
        SDL_Event event{};event.type=SDL_EVENT_KEY_DOWN;event.key.down=true;
        event.key.key=key;event.key.repeat=repeat;
        return darkwatch::OnlineEvent(nullptr,event);
    };
    assert(!key(SDLK_W)&&key(SDLK_F10)&&key(SDLK_F10,true)&&key(SDLK_W));
    assert(DarkwatchOnlineGuideOpen()&&!active);
    auto frame=[](){ImGui::NewFrame();DarkwatchOnlineNotificationsDraw();ImGui::Render();};
    frame();frame();assert(pointer&&cursors==2&&polls==15&&ImGui::GetDrawData()->TotalVtxCount>0);
    assert(key(SDLK_ESCAPE)&&trial_online_guide_back);frame();
    assert(!DarkwatchOnlineGuideOpen()&&cursors==2&&!key(SDLK_W));
    for(int i=0;i<4;++i){
        input::Pad p{};p.connected=true;p.analog[0]=255;
        assert(DarkwatchOnlinePad(i,p)&&p.connected&&!p.analog[0]);
        assert(!DarkwatchOnlinePad(i,p));
    }
    ImGui::DestroyContext();
}

static void LocalFiles(){
    std::vector<trial_xrevive::Popup> rows;
    const auto path=directory/"game-popups.json";
    std::ofstream(path)<<R"({"popups":[{"seq":1,"at":0,"kind":"info","text":"Hello"}]})";
    assert(trial_xrevive::Read(path,rows)&&rows.size()==1&&rows.front().text=="Hello");
    const auto link=directory/"link";
    fs::create_symlink(path,link);
    assert(!trial_xrevive::Read(link,rows));
    std::ofstream(path)<<std::string(trial_xrevive::MaxFile+1,'x');
    assert(!trial_xrevive::Read(path,rows));
    std::vector<uint8_t> pixels;
    assert(!trial_online::LoadGamerpicImage(path,pixels));
    // Three BGR pixels, with green at the centre of the square crop.
    unsigned char bmp[66]{'B','M',66};bmp[10]=54;bmp[14]=40;bmp[18]=3;bmp[22]=1;
    bmp[26]=1;bmp[28]=24;bmp[34]=12;bmp[54]=bmp[58]=bmp[62]=255;
    std::ofstream(path,std::ios::binary).write(reinterpret_cast<char*>(bmp),sizeof bmp);
    assert(!trial_online::LoadGamerpicImage(link,pixels));
    assert(trial_online::LoadGamerpicImage(path,pixels)&&pixels.size()==64*64*4);
    for(size_t i=0;i<pixels.size();i+=4)
        assert(!pixels[i]&&pixels[i+1]==255&&!pixels[i+2]&&pixels[i+3]==255);
    fs::remove(link);fs::remove(path);
}

int main(){
    char temp[]="/tmp/darkwatch-linux-guide-XXXXXX";
    assert(mkdtemp(temp));directory=temp;
    setenv("XREVIVE_POPUP_FILE","",1);
    trial_online::linux_http::Response response{256*1024,std::string(256*1024-1,'x')};char byte='!';
    assert(trial_online::linux_http::Response::Write(&byte,1,1,&response)==1);
    assert(trial_online::linux_http::Response::Write(&byte,1,1,&response)==0);
    try{trial_online::Http("GET","/api/xbl/invalid",{},"bad\r\nheader");assert(false);}
    catch(const trial_online::Failure& e){assert(!e.status);}
    LocalFiles();Controls();
    fs::remove(directory);
    std::puts("PASS native Guide, F10, Escape, four pad gates, popup files, gamerpic crop, response bounds");
}
