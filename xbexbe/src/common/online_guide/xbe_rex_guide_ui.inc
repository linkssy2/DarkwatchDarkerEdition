// Host/service adapter for the actual pinned RexLiveless drawing implementation.
#include "rexliveless/guide_common.h"
#include "xbe_online_gamerpic.h"
#include "xbe_online_gamerpic_image.h"
#include "../online_system_link.h"
#ifdef DARKWATCH_PRIVATE_ONLINE
#include "../character_selection.h"
#include "../character_runtime.h"
#endif
#include <deque>

uint64_t TrialGuidePictureTexture(const uint8_t* rgba,size_t bytes,uint64_t revision);
#include "rexliveless/ui.inc"

namespace rexglue_guide {
inline void OpenGuideUrl(const std::string& url){
#ifdef DARKWATCH_NATIVE_LINUX
    auto* address=SDL_strdup(url.c_str());
    if(address&&!SDL_RunOnMainThread([](void* data){
        SDL_OpenURL(static_cast<const char*>(data));
        SDL_free(data);
    },address,false))SDL_free(address);
#else
    ShellExecuteA(nullptr,"open",url.c_str(),nullptr,nullptr,SW_SHOWNORMAL);
#endif
}
class GuideDialog {
    friend struct GuideFixture;
    trial_online::View state_;
    std::deque<Toast> toasts_;std::string toast_user_;uint64_t toast_revision_=0;
    void DrawToasts(ImDrawList*,float);
    std::function<bool(trial_online::Command)> submit_;
    Screen screen_=Screen::kGuide;
    std::vector<Page> stacks_[4],signin_stack_{{PageKind::kSignInHome,"Sign in"}};
    std::vector<int> blades_{0,1,2,3};int blade_=2,user_=0;
    ListView list_;ImVec2 display_{};
    float slide_=0,time_=0,last_wheel_=0,opened_=0;
    bool allow_downloads_=false,blurred_=false,pad_=false;
    uint64_t epoch_=0;
    trial_online::Gamerpics pictures_{DarkwatchGuideDataPath() / "guide-pictures.json"};
    int picture_=-1;bool picture_loaded_=false;
    std::string picture_error_;
    std::vector<uint8_t> custom_picture_;uint64_t picture_revision_=0;
    struct PictureImport{std::atomic<bool> done{false};bool cancelled=false,loaded=false;std::vector<uint8_t> pixels;};
    std::shared_ptr<PictureImport> picture_import_;
    std::vector<std::pair<int,std::pair<ImVec2,ImVec2>>> blade_hits_;
    struct LegendHint {char button;std::string key,label;};
    struct Entry {std::string title;std::string recipient;char value[1281]{};int kind=0;bool focus=true;uint64_t sent=0;};
    std::optional<Entry> entry_;

    std::vector<Page>& Stack(){return screen_==Screen::kSignIn?signin_stack_:stacks_[blade_];}
    Page& Current(){return Stack().back();}
    float BladeSeeThrough()const{return 1.f;}
    float StripSeeThrough()const{return 1.f;}
    // RexGlass is optional upstream; this host uses its original flat-panel fallback.
    bool GlassPanel(ImDrawList*,ImVec2,ImVec2,float,ImU32,float,float,ImDrawFlags=0,bool=true,bool=true){return false;}
    void BladeShadow(ImDrawList*,ImVec2,ImVec2,float,float,float);
    void DrawGuide(ImDrawList*,float);void DrawSignIn(ImDrawList*,float);
    void DrawHeader(ImDrawList*,ImVec2,ImVec2,float);
    void DrawPictureGrid(ImDrawList*,ImVec2,ImVec2,float);
    void DrawRing(ImDrawList*,ImVec2,float,int,float,float);
    void DrawRing(ImDrawList* dl,ImVec2 c,float a,bool lit){DrawRing(dl,c,a,lit?user_:-1,ui::Px(17),ui::Px(4.5f));}
    float DrawHints(ImDrawList*,ImVec2,const std::vector<LegendHint>&,float);
    void DrawList(ImDrawList*,ImVec2,ImVec2,float);
    void DrawList(ImDrawList*,ListView&,std::vector<Page>&,ImVec2,ImVec2,float,float);
    float RowHeight(const Row&,float)const;
    void DrawRow(ImDrawList*,const Row&,ImVec2,ImVec2,bool,float,std::pair<ImVec2,ImVec2>*);
    std::string BladeLabel(int b)const{
        return b==0?"Friends":b==1?"Messages":b==3?"Invites":state_.username.empty()?"XB Online":state_.username;
    }
    void DrawBladeIcon(ImDrawList* dl,int b,ImVec2 c,float a){
        if(b==2)DrawRing(dl,c,a,!state_.username.empty());
        else ui::DrawGlyph(dl,b==0?ui::Glyph::kPeople:b==1?ui::Glyph::kBell:ui::Glyph::kInvite,c,ui::Px(40),ui::WithAlpha(ui::color::kText,a));
    }
    void DrawLegend(ImDrawList* dl,ImVec2 p,float a){
        const float x=DrawHints(dl,p,{{'A',"Enter","Select"},{'B',"Esc",Stack().size()>1||screen_==Screen::kSignIn?"Back":"Close"}},a);
        if(screen_==Screen::kGuide)ui::Caps(dl,ui::Semibold(),ui::Px(14),{x,p.y-ui::Px(8)},ui::WithAlpha(ui::color::kTextDim,a),pad_?"LB / RB  Switch":"Q / E  Switch",ui::Px(1.2f));
    }
    void DrawDisclaimer(ImDrawList* dl,ImVec2 p0,ImVec2 p1,float a){
        const char* text="Darkwatch: Darker Edition  /  XB Online  /  Guide UI by RexLiveless";
        const auto sz=ui::Measure(ui::Regular(),ui::Px(15),text);
        ui::Text(dl,ui::Regular(),ui::Px(15),{(p0.x+p1.x-sz.x)*.5f,p1.y+ui::Px(62)},ui::WithAlpha(ui::color::kTextDim,a),text);
    }
    void Push(PageKind kind,const std::string& title,const std::string& arg={}){Stack().push_back({kind,title,arg});slide_=1;}
    void Back(){
        if(entry_){entry_.reset();return;}
        if(Stack().size()>1){Stack().pop_back();slide_=-1;}
        else if(screen_==Screen::kSignIn){screen_=Screen::kGuide;slide_=-1;}
        else TrialOnlineGuideSetOpen(false);
    }
    void Switch(int delta){blade_=std::clamp(blade_+delta,0,3);slide_=float(delta>0?1:-1);}
    bool Submit(trial_online::Action action,const std::string& user={},const std::string& body={}){return submit_({action,user,body});}
    void SignIn(){screen_=Screen::kSignIn;signin_stack_={{PageKind::kSignInHome,"Sign in"}};slide_=1;}
    void EnterText(const char* title,int kind,const std::string& recipient={}){entry_.emplace();entry_->title=title;entry_->kind=kind;entry_->recipient=recipient;entry_->sent=state_.sent;}
    void Conversation(const std::string& user){
        if(Submit(trial_online::Action::Thread,user))Push(PageKind::kConversation,user,user);
    }
    void OpenPictures(){Push(PageKind::kGamerpics,"Choose Guide Picture");Current().selected=std::max(0,picture_);picture_error_.clear();}
    void ChoosePicture(int picture){
        if(pictures_.Set(state_.username,picture)){picture_=picture;custom_picture_.clear();picture_revision_=0;picture_error_.clear();Back();}
        else picture_error_="Could not save. Your previous Guide picture is unchanged.";
    }
    void ApplyCustomPicture(std::vector<uint8_t> pixels){
        if(pictures_.SetCustom(state_.username,pixels)){
            custom_picture_=std::move(pixels);picture_revision_=trial_online::NextPictureRevision();picture_=9;picture_error_.clear();if(Current().kind==PageKind::kGamerpics)Back();
        }else picture_error_="Could not save. Your previous Guide picture is unchanged.";
    }
    void ChooseCustomPicture(){
        if(picture_import_)return;
        auto request=std::make_shared<PictureImport>();picture_import_=request;picture_error_.clear();
#ifdef DARKWATCH_NATIVE_LINUX
        using Pending=std::shared_ptr<PictureImport>;
        auto* pending=new(std::nothrow) Pending(request);
        if(!pending||!SDL_RunOnMainThread([](void* data){
            static constexpr SDL_DialogFileFilter filters[]={{"Pictures","png;jpg;jpeg;bmp"}};
            SDL_ShowOpenFileDialog([](void* data,const char* const* files,int){
                std::unique_ptr<Pending> guard(static_cast<Pending*>(data));
                auto& result=**guard;
                result.cancelled=files&&!files[0];
                try{if(files&&files[0])result.loaded=trial_online::LoadGamerpicImage(files[0],result.pixels);}catch(...){}
                result.done.store(true,std::memory_order_release);
            },data,static_cast<SDL_Window*>(app::Window()),filters,1,nullptr,false);
        },pending,false)){
            delete pending;picture_import_.reset();picture_error_="Could not open the picture chooser. Please retry.";
        }
#else
        const auto owner=static_cast<HWND>(ImGui::GetMainViewport()->PlatformHandleRaw);
        try{std::thread([request,owner]{
            try{std::filesystem::path path;if(trial_online::ChooseGamerpicFile(owner,path,request->cancelled))request->loaded=trial_online::LoadGamerpicImage(path,request->pixels);}catch(...){}
            request->done.store(true,std::memory_order_release);
        }).detach();}catch(...){picture_import_.reset();picture_error_="Could not open the picture chooser. Please retry.";}
#endif
    }
    void BuildRows(){
        using A=trial_online::Action;
        auto& rows=list_.rows;std::vector<std::string> old_keys;for(const auto& r:rows)old_keys.push_back(r.label+"\n"+r.sub+"\n"+r.text);rows.clear();
        auto text=[&](const std::string& value){Row r;r.text=value;rows.push_back(std::move(r));};
        auto row=[&](const std::string& title,const std::string& sub,std::function<void()> action,bool network=false){
            Row r;r.label=title;r.sub=sub;r.activate=std::move(action);r.disabled=network&&state_.busy;rows.push_back(std::move(r));
        };
        const Page page=Current();

        if(page.kind==PageKind::kAchievements){
            if(!state_.achievement_error.empty())text(state_.achievement_error);
            row("Refresh achievements","Updates from XB Online",[this]{Submit(A::Achievements);},true);
            row("Preview notification","Test the popup; no achievement is awarded",[this]{
                if(toasts_.size()<8){Toast t;t.glyph=ui::Glyph::kTrophy;t.line1="Achievement preview";
                    t.line2="Click or press F10 to view achievements";toasts_.push_back(std::move(t));}
                TrialOnlineGuideSetOpen(false);
            });
            row("View on XB Online","Open your online profile",[user=state_.username]{OpenGuideUrl("https://xb.live/u/"+trial_online::Encode(user));});
            unsigned earned=0,points=0;for(const auto& a:state_.achievements)if(a.earned){++earned;points+=a.points;}
            text(std::to_string(earned)+" / "+std::to_string(state_.achievements.size())+" unlocked - "+std::to_string(points)+" G");
            for(const auto& a:state_.achievements){
                row(a.name,(a.earned?"Unlocked - ":"Locked - ")+std::to_string(a.points)+" G - "+a.group,[]{});
                rows.back().sub+="\n"+a.description;
            }
            if(state_.achievements.empty()&&state_.achievement_error.empty())text("No achievements returned by XB Online.");
            return;
        }
        if(page.kind==PageKind::kGamerpics){
            for(int i=0;i<9;++i)row("Picture "+std::to_string(i+1),"",[this,i]{ChoosePicture(i);});
            row("Choose custom...","PNG, JPG or BMP",[this]{ChooseCustomPicture();});rows.back().disabled=bool(picture_import_);
            auto& current=Current();current.selected=std::clamp(current.selected,0,9);return;
        }
        if(!state_.error.empty())text(state_.error);
        if(!state_.notice.empty())text(state_.notice);
        if(page.kind==PageKind::kSignInHome){
            if(state_.pending){
                row(state_.code,"Select to copy your sign-in code",[code=state_.code]{ImGui::SetClipboardText(code.c_str());});
                row("Continue in browser","Approve this device on xb.live",[code=state_.code]{OpenGuideUrl("https://xb.live/link?code="+trial_online::Encode(code));});
                row("Cancel sign-in","",[this]{Submit(A::SignOut);},true);
            }else{
                row(state_.busy?"Connecting...":"Sign in to XB Online","Use your existing account. No XRevive installation needed.",[this]{Submit(A::SignIn);},true);
                row("Create an account","Sign up securely on xb.live, then return here to sign in",[]{OpenGuideUrl("https://xb.live/xb-online");});
                text("Approve the connection in your browser. Your password stays on xb.live.");
            }
        }else if(page.kind==PageKind::kCredits){
            text("Guide UI: SolarCookies / RexLiveless");text("Original blade, row, font, ring and glyph rendering adapted for Darkwatch: Darker Edition.");
            text("Selawik fonts: Microsoft, SIL Open Font License.");text("XB Online account connection: Darkwatch: Darker Edition.");
            text("Not affiliated with Microsoft. Online game joining is not available in this candidate.");
        }else if(state_.username.empty()){
            row("Sign In","Connect with your friends on XB Online",[this]{SignIn();});
            row("Friends","Sign in to view your friends",[this]{SignIn();});
            row("Messages","Sign in to read and send messages",[this]{SignIn();});
            row("Game invitations","Sign in to view received invitations",[this]{SignIn();});
            row("Guide picture","Choose a picture saved on this PC",[this]{OpenPictures();});
            row("Credits","RexLiveless Guide UI",[this]{Push(PageKind::kCredits,"Credits");});
        }else if(page.kind==PageKind::kHome){
            row(state_.username,"Connected to XB Online",[]{});
            row("Guide picture","Choose a picture saved for this account on this PC",[this]{OpenPictures();});
            row("Achievements","View your XB Online progress",[this]{Push(PageKind::kAchievements,"Achievements");Submit(A::Achievements);});
            row("Friends",std::to_string(state_.friends.size())+" friends",[this]{blade_=0;});
            row("Messages",std::to_string(state_.conversations.size())+" conversations",[this]{blade_=1;});
            row("Invites",std::to_string(state_.invites.size())+" received",[this]{blade_=3;});
#ifdef DARKWATCH_PRIVATE_ONLINE
            if(state_.restart_game)text("Close the game to activate online setup; the private runner will reopen it.");
            else if(!state_.game_ready)row("Prepare Xbox Live account","Private online setup; restart required",[this]{Submit(A::PrepareGameAccount);},true);
            else text("Xbox Live account installed for this session.");
#endif
            row("Refresh","",[this]{Submit(A::Refresh);},true);
            row("Sign Out","This account is signed in for this game session",[this]{Submit(A::SignOut);},true);
            row("Credits","",[this]{Push(PageKind::kCredits,"Credits");});
        }else if(page.kind==PageKind::kFriends){
            row("Add Friend","Enter an XB Online username",[this]{EnterText("Add Friend",1);},true);
            row("Friend Requests",std::to_string(state_.requests.size())+" incoming",[this]{Push(PageKind::kRequests,"Friend Requests");});
            row("Refresh","",[this]{Submit(A::Refresh);},true);
            for(const auto& f:state_.friends)row(f.user,f.text,[this,user=f.user]{Conversation(user);},true);
            if(state_.friends.empty())text("No friends to display.");
        }else if(page.kind==PageKind::kRequests){
            for(const auto& r:state_.requests)row(r.user,r.text,[this,user=r.user]{Push(PageKind::kAccount,user,user);});
            if(state_.requests.empty())text("No pending friend requests.");
        }else if(page.kind==PageKind::kAccount){
            row("Accept Friend Request",page.arg,[this,user=page.arg]{if(Submit(A::Accept,user))Back();},true);
            row("Decline Friend Request",page.arg,[this,user=page.arg]{if(Submit(A::Decline,user))Back();},true);
        }else if(page.kind==PageKind::kMessages){
            row("New Conversation","Enter a friend's username",[this]{EnterText("New Conversation",2);},true);
            row("Refresh","",[this]{Submit(A::Refresh);},true);
            for(const auto& c:state_.conversations){row(c.user,c.text,[this,user=c.user]{Conversation(user);},true);rows.back().unread=c.unread;}
            if(state_.conversations.empty())text("No conversations yet.");
        }else if(page.kind==PageKind::kConversation){
#ifdef DARKWATCH_PRIVATE_ONLINE
            if(state_.session_created&&darkwatch::system_link::Snapshot().lobby_role==1)
                row("Invite to Lobby",page.arg,[this,user=page.arg]{Submit(A::InviteSession,user);},true);
#endif
            row("Write Message","",[this,user=page.arg]{EnterText("Message to ",3,user);},true);
            row("Refresh Conversation","",[this,user=page.arg]{Submit(A::Thread,user);},true);
            if(state_.partner==page.arg)for(const auto& m:state_.messages)text(m.user+": "+m.text);
        }else if(page.kind==PageKind::kNotifications){
            row("Refresh Invitations","",[this]{Submit(A::Refresh);},true);
            for(const auto& i:state_.invites){
#ifdef DARKWATCH_PRIVATE_ONLINE
                if(i.invite_id&&i.title_id=="43430016")
                    row("Join "+i.user+"'s lobby","Uses the online mode selected in Multiplayer",[this,id=i.invite_id]{Submit(A::JoinSession,std::to_string(id));},true);
                else
#endif
                    text(i.user+" invited you to "+i.text);
            }
            if(state_.invites.empty())text("No invitations to display.");
        }
        std::vector<std::string> new_keys;for(const auto& r:rows)new_keys.push_back(r.label+"\n"+r.sub+"\n"+r.text);
        if(old_keys!=new_keys)list_.row_hits.clear();
        auto& current=Current();current.selected=std::clamp(current.selected,0,std::max(0,int(rows.size())-1));
        if(!rows.empty()&&!rows[current.selected].Selectable())for(size_t i=0;i<rows.size();++i)if(rows[i].Selectable()){current.selected=int(i);break;}
    }
    void Input(){
        if(entry_||picture_import_)return;
        if(trial_online_guide_back.exchange(false)){Back();return;}
        if(screen_==Screen::kGuide){
            if(ImGui::IsKeyPressed(ImGuiKey_Q)||ImGui::IsKeyPressed(ImGuiKey_PageUp)||ImGui::IsKeyPressed(ImGuiKey_GamepadL1,false)){Switch(-1);return;}
            if(ImGui::IsKeyPressed(ImGuiKey_E)||ImGui::IsKeyPressed(ImGuiKey_PageDown)||ImGui::IsKeyPressed(ImGuiKey_GamepadR1,false)){Switch(1);return;}
            for(const auto& [b,rect]:blade_hits_)if(ImGui::IsMouseClicked(0)&&ImGui::IsMouseHoveringRect(rect.first,rect.second,false)){Switch(b-blade_);return;}
        }
        auto& page=Current();const int count=int(list_.rows.size());
        const bool grid=page.kind==PageKind::kGamerpics;
        const bool down=ImGui::IsKeyPressed(ImGuiKey_DownArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadDown);
        const bool up=ImGui::IsKeyPressed(ImGuiKey_UpArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadUp);
        int direction=down?(grid?3:1):up?(grid?-3:-1):0;
        if(grid){
            if(ImGui::IsKeyPressed(ImGuiKey_LeftArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadLeft))direction=-1;
            if(ImGui::IsKeyPressed(ImGuiKey_RightArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadRight))direction=1;
        }
        if(grid&&down&&page.selected>=6)direction=9-page.selected;
        if(grid&&up&&page.selected==9)direction=-3;
        if(direction){for(int i=page.selected+direction;i>=0&&i<count;i+=direction)if(list_.rows[i].Selectable()){page.selected=i;page.free_scroll=false;break;}}
        bool activate=ImGui::IsKeyPressed(ImGuiKey_Enter)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);
        if(ImGui::GetIO().MouseWheel){HoldScroll(page);page.scroll_goal-=ImGui::GetIO().MouseWheel*ui::Px(56);}
        for(size_t i=0;i<list_.row_hits.size()&&i<list_.rows.size();++i){
            const auto& r=list_.row_hits[i];
            if(r.second.y>r.first.y&&list_.rows[i].Selectable()&&ImGui::IsMouseHoveringRect(r.first,r.second,false)){
                if(ImGui::GetIO().MouseDelta.x||ImGui::GetIO().MouseDelta.y||ImGui::IsMouseClicked(0)){page.selected=int(i);HoldScroll(page);}
                activate|=ImGui::IsMouseClicked(0);
            }
        }
        if(ImGui::IsMouseClicked(1)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight,false)){Back();return;}
        if(activate&&page.selected>=0&&page.selected<count){const Row selected=list_.rows[page.selected];if(!selected.disabled&&selected.activate)selected.activate();}
    }
    void TextEntry(){
        if(!entry_)return;
        if(trial_online_guide_back.exchange(false)){entry_.reset();return;}
        if(entry_->kind==3&&state_.sent!=entry_->sent){entry_.reset();return;}
        const auto s=ui::S();
        ImGui::SetNextWindowPos({display_.x*.5f,display_.y*.5f},ImGuiCond_Always,{.5f,.5f});
        ImGui::SetNextWindowSize({ui::Px(650),ui::Px(320)},ImGuiCond_Always);
        ImGui::PushStyleColor(ImGuiCol_WindowBg,ImGui::ColorConvertU32ToFloat4(ui::color::kBlade));
        ImGui::PushStyleColor(ImGuiCol_Button,ImGui::ColorConvertU32ToFloat4(ui::color::kGreen));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding,{ui::Px(22),ui::Px(22)});
        ImGui::PushFont(ui::Regular());
        ImGui::Begin("##GuideText",nullptr,ImGuiWindowFlags_NoTitleBar|ImGuiWindowFlags_NoResize|ImGuiWindowFlags_NoSavedSettings);
        ImGui::SetWindowFontScale(ui::Px(24)/ui::Regular()->FontSize);
        auto& e=*entry_;ImGui::TextWrapped("%s%s",e.title.c_str(),e.recipient.c_str());
        if(!state_.error.empty())ImGui::TextWrapped("%s",state_.error.c_str());
        ImGui::BeginDisabled(state_.busy);
        if(e.focus){ImGui::SetKeyboardFocusHere();e.focus=false;}
        ImGui::InputTextMultiline("##Text",e.value,e.kind==3?sizeof e.value:129,{ -1,ui::Px(95)});
        ImGui::TextDisabled(e.kind==3?"Up to 320 characters":"XB Online username");
        ImGui::BeginDisabled(e.kind==3?!trial_online::MessageValid(e.value):!e.value[0]);
        bool done=false;
        if(ImGui::Button(e.kind==3?"Send Message":"Continue",{ui::Px(230),ui::Px(44)})){
            if(e.kind==3)Submit(trial_online::Action::Send,e.recipient,e.value);
            else if(e.kind==1)done=Submit(trial_online::Action::AddFriend,e.value);
            else{Conversation(e.value);done=true;}
        }
        ImGui::EndDisabled();ImGui::EndDisabled();ImGui::SameLine();if(ImGui::Button("Cancel",{ui::Px(130),ui::Px(44)}))done=true;
        ImGui::End();ImGui::PopFont();ImGui::PopStyleVar();ImGui::PopStyleColor(2);if(done)entry_.reset();
    }
public:
    void Notifications(const trial_online::View& state){

        display_=ImGui::GetIO().DisplaySize;
        ui::SetScale(std::clamp(std::min(display_.y/1080.f,display_.x/1920.f),.5f,4.f));
        if(toast_user_!=state.username){toast_user_=state.username;toast_revision_=state.achievement_revision;toasts_.clear();}
        for(const auto& [revision,a]:state.achievement_unlocks)if(revision>toast_revision_){
            toast_revision_=revision;
            if(toasts_.size()<8){Toast t;t.glyph=ui::Glyph::kTrophy;t.line1="Achievement unlocked";t.line2=std::to_string(a.points)+"G - "+a.name;toasts_.push_back(std::move(t));}
        }
        if(trial_online_achievement_open.exchange(false)&&!state.username.empty()){
            screen_=Screen::kGuide;blade_=2;stacks_[2]={{PageKind::kHome,"XB Online"},{PageKind::kAchievements,"Achievements"}};
            TrialOnlineGuideSetOpen(true);
        }
        DrawToasts(ImGui::GetForegroundDrawList(),ImGui::GetIO().DeltaTime);
    }
    GuideDialog(){stacks_[0]={{PageKind::kFriends,"Friends"}};stacks_[1]={{PageKind::kMessages,"Messages"}};stacks_[2]={{PageKind::kHome,"XB Online"}};stacks_[3]={{PageKind::kNotifications,"Invites"}};}
    void Frame(const trial_online::View& state,std::function<bool(trial_online::Command)> submit){
        if(trial_online_lobby_open.exchange(false)){TrialOnlineGuideSetOpen(false);return;}
        if(epoch_!=trial_online_guide_epoch.load()){epoch_=trial_online_guide_epoch;opened_=0;list_.row_hits.clear();blade_hits_.clear();entry_.reset();}
        if(state_.username!=state.username){
            auto pictures=pictures_;*this=GuideDialog();pictures_=std::move(pictures);epoch_=trial_online_guide_epoch.load();
        }
        state_=state;if(!picture_loaded_){
            picture_=pictures_.Get(state_.username);picture_loaded_=true;
            if(picture_==9&&pictures_.Custom(state_.username,custom_picture_))picture_revision_=trial_online::NextPictureRevision();
        }
        if(trial_online_invites_open.exchange(false)){screen_=Screen::kGuide;blade_=3;}
        if(picture_import_&&picture_import_->done.load(std::memory_order_acquire)){
            auto request=std::move(picture_import_);
            if(request->loaded)ApplyCustomPicture(std::move(request->pixels));
            else if(!request->cancelled)picture_error_="Cannot load this picture. Use a PNG, JPG or BMP up to 16 MB and 4096 pixels.";
        }
        submit_=std::move(submit);display_=ImGui::GetIO().DisplaySize;pad_=!xbox_KeyboardMode();
        ui::SetScale(std::clamp(std::min(display_.y/1080.f,display_.x/1920.f),.5f,4.f));
        time_+=ImGui::GetIO().DeltaTime;opened_+=ImGui::GetIO().DeltaTime;
        slide_*=std::max(0.f,1.f-ImGui::GetIO().DeltaTime*14.f);
        if(screen_==Screen::kSignIn&&!state_.username.empty())screen_=Screen::kGuide;
        BuildRows();Input();BuildRows();
        auto* dl=ImGui::GetForegroundDrawList();const float a=Ease(opened_/.18f);
        dl->AddRectFilled({0,0},display_,ui::WithAlpha(ui::color::kBackdrop,a));
        if(screen_==Screen::kSignIn)DrawSignIn(dl,a);else DrawGuide(dl,a);
        TextEntry();
    }
};
}
#include "rexliveless/draw_list.inc"
#include "rexliveless/draw.inc"
#include "rexliveless/achievement_toasts.inc"
static void TrialOnlineGuideUi(){
    static rexglue_guide::GuideDialog dialog;
    auto& client=trial_online::GuideClient();
    const auto snapshot=client.Snapshot();
    if(TrialOnlineGuideOpen())dialog.Frame(snapshot,[&](trial_online::Command command){return client.Submit(std::move(command));});
    dialog.Notifications(snapshot);
}
