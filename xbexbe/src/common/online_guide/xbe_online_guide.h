#pragma once
#include "xbe_online_json.h"
#include "xbe_online_achievements.h"
#include <algorithm>
#include <chrono>
#include <functional>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
#include "../online_service.h"
#include "../online_system_link.h"
#endif

namespace trial_online {
using Json=nlohmann::json;
struct Failure:std::runtime_error {
    unsigned status;
    Failure(unsigned code,const char* message):std::runtime_error(message),status(code){}
};
inline std::string Text(const Json& j,const char* key,size_t limit=2048){
    const auto i=j.find(key);if(i==j.end()||!i->is_string())return {};
    auto s=i->get<std::string>();
    if(s.size()>limit||s.find('\0')!=std::string::npos)throw Failure(0,"Invalid server response.");
    return s;
}
inline bool HeaderToken(const std::string& s){
    return !s.empty()&&s.size()<=4096&&std::all_of(s.begin(),s.end(),[](unsigned char c){return c>=33&&c<=126;});
}
inline std::string Encode(const std::string& s){
    std::string r;const char* hex="0123456789ABCDEF";
    for(unsigned char c:s){
        if((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='-'||c=='_'||c=='.'||c=='~')r+=char(c);
        else{r+='%';r+=hex[c>>4];r+=hex[c&15];}
    }return r;
}
inline bool MessageValid(const std::string& s){
    if(s.empty()||s.size()>1280||s.find('\0')!=std::string::npos)return false;
    // Match the website's 320 UTF-16 code-unit limit, including emoji.
    size_t units=0;bool visible=false;
    for(size_t p=0;p<s.size();){
        unsigned char c=s[p++];unsigned cp=c,n=0,min=0;
        if(c>=0xc2&&c<=0xdf){cp=c&31;n=1;min=128;}
        else if(c>=0xe0&&c<=0xef){cp=c&15;n=2;min=2048;}
        else if(c>=0xf0&&c<=0xf4){cp=c&7;n=3;min=65536;}
        else if(c>=128)return false;
        if(p+n>s.size())return false;
        while(n--){unsigned char b=s[p++];if((b&192)!=128)return false;cp=(cp<<6)|(b&63);}
        if(cp<min||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff))return false;
        units+=cp>0xffff?2:1;visible|=cp>32;
    }return visible&&units<=320;
}
struct Row {std::string user,text;bool unread=false;uint32_t invite_id=0;std::string title_id;};
inline std::vector<Row> Rows(const Json& j,const char* key,const char* user,const char* text){
    auto it=j.find(key);if(it==j.end()||!it->is_array()||it->size()>2000)throw Failure(0,"Invalid server list.");
    std::vector<Row> rows;
    for(const auto& item:*it){
        if(!item.is_object())throw Failure(0,"Invalid server list.");
        Row row{Text(item,user,128),Text(item,text,4096)};
        if(std::string(key)=="invites"){
            if(row.user.empty())row.user=Text(item,"hostGamertag",128);
            if(row.text.empty())row.text=Text(item,"gameName",4096);
            row.title_id=Text(item,"titleId",8);
            if(!row.title_id.empty()&&(row.title_id.size()!=8||!std::all_of(row.title_id.begin(),row.title_id.end(),[](char c){return (c>='0'&&c<='9')||(c>='A'&&c<='F');})))throw Failure(0,"Invalid invitation title.");
            const auto id=item.find("inviteId");
            if(id!=item.end()){
                if(!id->is_number_integer()||id->get<int64_t>()<=0||id->get<uint64_t>()>UINT32_MAX)throw Failure(0,"Invalid invitation identifier.");
                row.invite_id=id->get<uint32_t>();
            }
        }
        if(row.user.empty()&&std::string(key)=="incoming")row.user=Text(item,"username",128);
        const auto unread=item.find("unread");
        row.unread=unread!=item.end()&&((unread->is_boolean()&&unread->get<bool>())||(unread->is_number_integer()&&unread->get<int64_t>()>0));
        if(Text(item,"kind",32)=="voice")row.text="[Voice message - open xb.live to listen]";
        rows.push_back(std::move(row));
    }return rows;
}
struct View {
    std::string username,code,error,notice,partner;
    bool pending=false,busy=false;
    bool session_created=false;
    bool game_ready=false,restart_game=false;
    std::vector<Achievement> achievements;
    std::vector<std::pair<uint64_t,Achievement>> achievement_unlocks;
    std::string achievement_error;
    uint64_t achievement_revision=0;
    uint64_t sent=0;
    std::vector<Row> friends,requests,conversations,messages,invites;
};
enum class Action {None,SignIn,SignOut,Refresh,Thread,Send,AddFriend,Accept,Decline,HostSession,JoinSession,InviteSession,PrepareGameAccount,Achievements};
struct Command {Action action=Action::None;std::string user,body;};
// Only the worker owns credentials. UI snapshots never contain the session key.
class Account {
public:
    using Request=std::function<Json(const char*,const std::string&,const Json&,const std::string&)>;
    View view;
    explicit Account(Request request,Json console=Json::object()):request_(std::move(request)),console_(std::move(console)){}
    const std::optional<GameAccount>& GuestAccount()const{return guest_;}
    bool Pending()const{return view.pending||!view.username.empty();}
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
    Json RestartSession()const{return {{"username",view.username},{"email",email_},{"sessionKey",session_}};}
    void RestoreSession(const Json& saved,double now){
        Clear();
        try{
            const auto user=Text(saved,"username",128),key=Text(saved,"sessionKey",4096);
            if(user.empty()||!HeaderToken(key))throw Failure(0,"Invalid restart sign-in.");
            session_=key;email_=Text(saved,"email",254);view.username=user;
            Refresh();Achievements(now);
        }catch(...){Clear();throw;}
    }
#endif
    void Execute(const Command& command,double now){
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
        if(native_token_ && !darkwatch::online_service::Owned(native_token_)){native_.reset();native_token_=0;view.session_created=false;}
#endif
        if(command.action==Action::None&&(view.pending?(now<next_&&now<expires_):(view.username.empty()||now<achievement_next_))
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
            && (!native_||now<native_next_)
#endif
            )return;
        view.error.clear();view.notice.clear();
        try{
            switch(command.action){
            case Action::SignOut:Clear();break;
            case Action::SignIn:{
                Clear();auto j=Call("POST","/api/xbl/device/start",Json::object(),false);
                auto code=Text(j,"user_code",32);auto token=Text(j,"poll_token",4096);
                if(code.empty()||!HeaderToken(token)||!std::all_of(code.begin(),code.end(),[](unsigned char c){return (c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='-';}))throw Failure(0,"Invalid sign-in code.");
                interval_=std::clamp(j.at("interval").get<int>(),1,60);
                const int expires=j.at("expires_in").get<int>();
                if(expires<1||expires>3600)throw Failure(0,"Invalid sign-in lifetime.");
                view.code=code;poll_=token;view.pending=true;expires_=now+expires;next_=now+interval_;break;
            }
            case Action::Refresh:Require();Refresh();Achievements(now);break;
            case Action::Achievements:Require();Achievements(now);break;
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
            case Action::PrepareGameAccount:{
                Require();
                // Runtime supplies an existing console identity; the UI never carries keys.
                if(!console_.is_object()||console_.size()!=4)throw Failure(0,"A runtime console identity is required.");
                const auto serial=AccountText(console_,"serial_number",12),mac=AccountText(console_,"mac_address",17);
                if(serial.size()!=12||!std::all_of(serial.begin(),serial.end(),[](char c){return c>='0'&&c<='9';})||mac.size()!=17)
                    throw Failure(0,"Invalid runtime console identity.");
                for(size_t i=0;i<mac.size();++i){
                    const auto c=mac[i];
                    if(i%3==2?c!=':':!((c>='0'&&c<='9')||(c>='a'&&c<='f')||(c>='A'&&c<='F')))
                        throw Failure(0,"Invalid runtime console identity.");
                }
                AccountHex<16>(console_,"hdd_key");AccountHex<16>(console_,"online_key");
                auto body=console_;body["gamertag"]=view.username;body["email"]=email_;body["virtual_network"]=true;
                // Keep the prior validated account on failed provisioning; never auto-retry a write.
                auto account=ParseGameAccount(Call("POST","/api/v1/provision",body),view.username,email_);
                guest_=std::move(account);break;
            }
#else
            case Action::PrepareGameAccount:
#endif
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
            case Action::InviteSession:{
                Require();RequireUser(command.user);
                if(!native_||native_->role!="host"||!darkwatch::online_service::Snapshot()||
                   darkwatch::system_link::Snapshot().lobby_role!=1)throw Failure(0,"Host a waiting lobby before inviting a friend.");
                if(std::none_of(view.friends.begin(),view.friends.end(),[&](const Row& r){return r.user==command.user;}))throw Failure(0,"Choose a friend from your friends list.");
                Call("POST","/api/v1/xrevive/coop/invites",{{"to",command.user},{"titleId","43430016"}});
                view.notice="Invitation sent.";break;
            }
            case Action::HostSession:case Action::JoinSession:{
                Require();
                if(!view.game_ready)throw Failure(0,"Prepare your Xbox Live account and restart before hosting or joining.");
                if(!darkwatch::system_link::Snapshot().can_start)throw Failure(0,"Leave the current session before joining another lobby.");
                const bool host=command.action==Action::HostSession;
                Json body={{"titleId","43430016"},{"transport","xnet-v1"}};
                if(!host){
                    uint64_t id=0;if(command.user.empty()||command.user.size()>10)throw Failure(0,"Invalid invitation.");
                    for(char c:command.user){if(c<'0'||c>'9')throw Failure(0,"Invalid invitation.");id=id*10+unsigned(c-'0');}
                    if(!id||id>UINT32_MAX||std::none_of(view.invites.begin(),view.invites.end(),[&](const Row& r){return r.invite_id==id&&r.title_id=="43430016";}))throw Failure(0,"Refresh and select a Darkwatch invitation.");
                    body["inviteId"]=id;
                }
                native_token_=darkwatch::online_service::Begin();
                if(!native_token_)throw Failure(0,"An online session is already being prepared.");
                try{
                    auto session=ParseNativeSession(Call("POST",host?"/api/v1/xrevive/coop/host":"/api/v1/xrevive/coop/join",body),host?"host":"guest");
                    if(!darkwatch::online_service::Publish(native_token_,session))throw Failure(0,"Session creation was cancelled.");
                    if(!darkwatch::system_link::Start(host?1:2,darkwatch::system_link::MenuMode(),true,native_token_))throw Failure(0,"Return to the multiplayer menu and retry.");
                    native_=std::move(session);native_next_=now;view.session_created=true;
                    darkwatch::system_link::Open();view.notice="Connecting to lobby...";
                }catch(...){if(darkwatch::online_service::Owned(native_token_))darkwatch::online_service::Cancel();native_token_=0;native_.reset();throw;}
                break;
            }
#else
            case Action::InviteSession:case Action::HostSession:case Action::JoinSession:
                throw Failure(0,"Darkwatch gameplay networking is not connected yet.");
#endif
            case Action::Thread:
                Require();RequireUser(command.user);view.partner=command.user;view.messages.clear();Thread();break;
            case Action::Send:
                Require();RequireUser(command.user);
                if(!MessageValid(command.body))throw Failure(0,"Messages must contain 1-320 characters.");
                Call("POST","/api/xbl/messages",{{"to",command.user},{"body",command.body}});
                ++view.sent;view.notice="Message sent.";break;
            case Action::AddFriend:
                Require();RequireUser(command.user);Call("POST","/api/xbl/friends/request",{{"to",command.user}});view.notice="Friend request sent.";break;
            case Action::Accept:case Action::Decline:
                Require();RequireUser(command.user);Call("POST","/api/xbl/friends/respond",{{"from",command.user},{"action",command.action==Action::Accept?"accept":"decline"}});
                view.notice=command.action==Action::Accept?"Friend request accepted.":"Friend request declined.";
                view.requests.erase(std::remove_if(view.requests.begin(),view.requests.end(),[&](const Row& r){return r.user==command.user;}),view.requests.end());break;
            case Action::None:
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
                if(native_ && now>=native_next_ && !darkwatch::online_service::Address().empty()){
                    native_next_=now+2;
                    auto updated=ParseNativeSession(Call("POST","/api/v1/xrevive/coop/state",{{"transport","xnet-v1"},{"titleId","43430016"},{"ticket",native_->ticket},{"xnaddr",darkwatch::online_service::Address()}}),native_->role);
                    if(!darkwatch::online_service::Publish(native_token_,updated))throw Failure(0,"The lobby expired or changed. Host or join again.");
                    native_=std::move(updated);
                }
#endif
                Poll(now);break;
            }
        }catch(const Failure& e){
            if(e.status==401){Clear();view.error="Session expired. Please sign in again.";}
            else{view.error=e.what();if(e.status==429&&view.pending)next_=now+60;}
        }catch(const std::exception&){view.error="Unexpected server response. Please retry.";}
    }
private:
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
    std::optional<NativeSession> native_;uint64_t native_token_=0;double native_next_=0;
#endif
    Request request_;Json console_;std::optional<GameAccount> guest_;std::string session_,poll_,email_;double expires_=0,next_=0;int interval_=5;
    AchievementTracker achievement_tracker_;double achievement_next_=0;
    void Clear(){
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
        if(native_token_&&darkwatch::online_service::Owned(native_token_))darkwatch::system_link::Cancel();
        native_.reset();native_token_=0;
#endif
        view={};guest_.reset();session_.clear();poll_.clear();email_.clear();expires_=next_=0;achievement_tracker_={};achievement_next_=0;}
    void Achievements(double now){
        achievement_next_=now+30;
        try{
            auto rows=ParseAchievements(Call("GET","/api/profile/"+Encode(view.username)+"/achievements"));
            auto unlocked=achievement_tracker_.Observe(rows);
            for(auto& row:unlocked)view.achievement_unlocks.emplace_back(++view.achievement_revision,std::move(row));
            if(view.achievement_unlocks.size()>32)view.achievement_unlocks.erase(view.achievement_unlocks.begin(),view.achievement_unlocks.end()-32);
            view.achievements=std::move(rows);view.achievement_error.clear();
        }catch(const std::exception&){view.achievement_error="Achievements unavailable. Retry to refresh.";}
    }
    void Require(){if(session_.empty())throw Failure(401,"Sign in first.");}
    void RequireUser(const std::string& user){if(user.empty()||user.size()>128||user.find('\0')!=std::string::npos)throw Failure(0,"Enter a valid username.");}
    Json Call(const char* method,const std::string& path,const Json& body=Json::object(),bool auth=true){return request_(method,path,body,auth?session_:std::string{});}
    void Thread(){
        view.messages=Rows(Call("GET","/api/xbl/messages/thread?with="+Encode(view.partner)),"messages","from","body");
        // Opening a conversation is the user's explicit read action.
        Call("POST","/api/xbl/messages/read",{{"with",view.partner}});
    }
    void Refresh(){
        // Retain the last complete snapshot on partial failure.
        auto friends=Rows(Call("GET","/api/xbl/messageable-friends"),"friends","username","displayName");
        auto requests=Rows(Call("GET","/api/xbl/friends/requests"),"incoming","from","displayName");
        auto conversations=Rows(Call("GET","/api/xbl/messages/conversations"),"conversations","partner","lastBody");
        auto invites=Rows(Call("GET","/api/xbl/invites"),"invites","from","game");
        view.friends=std::move(friends);view.requests=std::move(requests);view.conversations=std::move(conversations);view.invites=std::move(invites);
        if(!view.partner.empty())Thread();
    }
    void Poll(double now){
        if(!view.pending){if(!view.username.empty())Achievements(now);return;}
        if(now>=expires_){view.pending=false;view.code.clear();poll_.clear();throw Failure(0,"Sign-in code expired. Start again.");}
        if(now<next_)return;
        next_=now+interval_;
        auto j=Call("POST","/api/xbl/device/poll",{{"poll_token",poll_}},false);
        const auto status=Text(j,"status",32);
        if(status=="pending")return;
        if(status=="slow_down"){interval_=std::min(interval_+5,60);next_=now+interval_;return;}
        if(status=="approved"){
            auto key=Text(j,"sessionKey",4096),user=Text(j,"username",128);
            if(!HeaderToken(key)||user.empty())throw Failure(0,"Approval response is missing the account session.");
            auto email=Text(j,"email",254);
            session_=key;email_=email;view.username=user;view.pending=false;view.code.clear();poll_.clear();
            view.notice="Signed in.";Refresh();Achievements(now);return;
        }
        view.pending=false;view.code.clear();poll_.clear();
        throw Failure(0,status=="denied"?"Sign-in declined. Start again when ready.":"Sign-in ended. Start again.");
    }
};
}
