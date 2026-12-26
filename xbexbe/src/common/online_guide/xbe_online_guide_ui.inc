#include "xbe_online_guide.h"
#include "xbe_online_guide_input.h"
#ifdef DARKWATCH_PRIVATE_ONLINE
#include "xbe_online_console.h"
#include "xbe_online_account_disk.h"
#include "xbe_online_restart.h"
#endif
#ifdef DARKWATCH_NATIVE_LINUX
#include "xbe_online_linux_http.h"
#else
#include <winhttp.h>
#include <shellapi.h>
#endif
#include <condition_variable>
#include <thread>
namespace trial_online {
#ifdef DARKWATCH_PRIVATE_ONLINE
inline bool InstalledAccount(const View& view){
    const auto installed=std::getenv("DARKWATCH_XBL_ACCOUNT_NAME");
    return installed&&!view.username.empty()&&AccountEqual(installed,view.username);
}
inline std::string StageGameAccount(const GameAccount& account){
    const char* selected=std::getenv("DARKWATCH_XBL_SETUP_DIR");
    if(!selected||!*selected||!RuntimeConsole())throw std::runtime_error("Launch through the private Darkwatch online runner to prepare Xbox Live.");
    const auto directory=std::filesystem::u8path(selected);
    if(!directory.is_absolute()||!std::filesystem::is_directory(directory)||
       (GetFileAttributesW(directory.c_str())&FILE_ATTRIBUTE_REPARSE_POINT))throw std::runtime_error("Invalid online setup directory.");
    const auto disk=AccountDisk(*RuntimeConsole(),account,AccountTimestamp());
    std::string hex;hex.reserve(disk.size()*2);constexpr char digits[]="0123456789abcdef";
    for(auto b:disk){hex+=digits[b>>4];hex+=digits[b&15];}
    Json request={{"serial",std::string(RuntimeConsole()->serial.begin(),RuntimeConsole()->serial.end())},
        {"gamertag",account.gamertag},{"guest_ip",account.guest_ip},{"disk",hex}};
    const auto target=directory/L"pending.json";
    const auto temporary=directory/(L"pending-"+std::to_wstring(GetCurrentProcessId())+L".tmp");
    HANDLE file=CreateFileW(temporary.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(file==INVALID_HANDLE_VALUE)throw std::runtime_error("Cannot stage game account.");
    const auto text=request.dump();DWORD written=0;
    const bool good=WriteFile(file,text.data(),DWORD(text.size()),&written,nullptr)&&written==text.size()&&FlushFileBuffers(file);
    CloseHandle(file);
    if(!good||!MoveFileExW(temporary.c_str(),target.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){
        DeleteFileW(temporary.c_str());throw std::runtime_error("Cannot save game account. Please retry.");
    }
    return text;
}
inline void CancelStagedAccount(const std::string& staged){
    if(staged.empty())return;
    const auto directory=RestartPath().parent_path();
    const auto path=directory/L"pending.json";
    if(!std::filesystem::exists(path))return;
    if(std::filesystem::file_size(path)>32768)throw Failure(0,"Online setup changed; close and review the private installation.");
    std::ifstream file(path,std::ios::binary);std::string contents((std::istreambuf_iterator<char>(file)),{});file.close();
    if(contents!=staged)throw Failure(0,"Online setup changed; existing files were preserved.");
    if(!DeleteFileW(path.c_str()))throw Failure(0,"Could not cancel staged online setup. Please retry.");
    const auto resume=RestartPath();if(std::filesystem::exists(resume)&&!DeleteFileW(resume.c_str()))
        throw Failure(0,"Setup cancelled; could not remove the protected restart session.");
}
#endif
#ifndef DARKWATCH_NATIVE_LINUX
struct Internet {
    HINTERNET handle=nullptr;
    explicit Internet(HINTERNET h):handle(h){if(!h)throw Failure(0,"Cannot connect to XB Online.");}
    ~Internet(){WinHttpCloseHandle(handle);}
    Internet(const Internet&)=delete;
    operator HINTERNET()const{return handle;}
};
#endif
inline Json Http(const char* method,const std::string& path,const Json& body,const std::string& token){
    bool native=false;
#ifdef DARKWATCH_PRIVATE_ONLINE
    native=(path=="/api/v1/provision"||path=="/api/v1/xrevive/coop/host"||path=="/api/v1/xrevive/coop/join"||
        path=="/api/v1/xrevive/coop/state"||path=="/api/v1/xrevive/coop/invites")&&std::strcmp(method,"POST")==0&&!token.empty();
#endif
    const bool achievements=path.rfind("/api/profile/",0)==0&&path.size()>26&&path.ends_with("/achievements")&&std::strcmp(method,"GET")==0;
    if((!native&&!achievements&&path.rfind("/api/xbl/",0)!=0)||path.find_first_of("\r\n")!=std::string::npos||path.find('\0')!=std::string::npos||(!token.empty()&&!HeaderToken(token)))throw Failure(0,"Invalid online request.");
#ifdef DARKWATCH_NATIVE_LINUX
    const bool post=std::strcmp(method,"POST")==0;
    if(!post&&std::strcmp(method,"GET")!=0)throw Failure(0,"Invalid online request.");
    linux_http::Response response{};
    try{response=linux_http::Request(path,post,post?body.dump():std::string{},token);}
    catch(const std::exception&){throw Failure(0,"Connection failed. Retry when online. A sent message may already have arrived.");}
    const auto status=response.status;
    const auto& text=response.body;
#else
    Internet session(WinHttpOpen(L"DarkwatchDarkerEdition/0.8.3",WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,WINHTTP_NO_PROXY_NAME,WINHTTP_NO_PROXY_BYPASS,0));
    WinHttpSetTimeouts(session,3000,3000,5000,5000);
    Internet connection(WinHttpConnect(session,native?L"online.xb.live":L"xb.live",INTERNET_DEFAULT_HTTPS_PORT,0));
    const std::wstring verb(method,method+std::strlen(method)),route(path.begin(),path.end());
    Internet request(WinHttpOpenRequest(connection,verb.c_str(),route.c_str(),nullptr,WINHTTP_NO_REFERER,WINHTTP_DEFAULT_ACCEPT_TYPES,WINHTTP_FLAG_SECURE));
    DWORD policy=WINHTTP_OPTION_REDIRECT_POLICY_NEVER;
    if(!WinHttpSetOption(request,WINHTTP_OPTION_REDIRECT_POLICY,&policy,sizeof policy))throw Failure(0,"Cannot secure online request.");
    std::wstring headers=L"Content-Type: application/json\r\nAccept: application/json\r\n";
    if(!token.empty())headers+=L"X-Session-Key: "+std::wstring(token.begin(),token.end())+L"\r\n";
    const std::string payload=verb==L"POST"?body.dump():std::string{};
    if(!WinHttpSendRequest(request,headers.c_str(),DWORD(headers.size()),payload.empty()?nullptr:const_cast<char*>(payload.data()),DWORD(payload.size()),DWORD(payload.size()),0)||!WinHttpReceiveResponse(request,nullptr))throw Failure(0,"Connection failed. Retry when online. A sent message may already have arrived.");
    DWORD status=0,size=sizeof status;
    if(!WinHttpQueryHeaders(request,WINHTTP_QUERY_STATUS_CODE|WINHTTP_QUERY_FLAG_NUMBER,WINHTTP_HEADER_NAME_BY_INDEX,&status,&size,WINHTTP_NO_HEADER_INDEX))throw Failure(0,"Cannot read server status.");
#endif
    if(status<200||status>=300){
        throw Failure(status,status==429?"XB Online is busy. Wait before retrying.":status==403?"XB Online declined this action. Check your account or friendship on xb.live.":"XB Online request failed. Please retry.");
    }
#ifndef DARKWATCH_NATIVE_LINUX
    std::string text;char buffer[4096];DWORD read=0;
    const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(10);
    do{
        if(std::chrono::steady_clock::now()>deadline||!WinHttpReadData(request,buffer,sizeof buffer,&read))throw Failure(0,"Server response timed out.");
        if(text.size()+read>256*1024)throw Failure(0,"Server response is too large.");
        text.append(buffer,read);
    }while(read);
#endif
    if(text.empty())return Json::object();
    auto result=Json::parse(text,nullptr,false);
    if(!result.is_object())throw Failure(0,"Invalid server response.");
    return result;
}
class Client {
    std::mutex mutex_;std::condition_variable wake_;
    View view_;Command command_;bool queued_=false;uint64_t generation_=0;
    std::string staged_;
    std::jthread worker_;
public:
    explicit Client(Account::Request request=Http):worker_([this,request=std::move(request)](std::stop_token stop){
        Account account([&](const char* method,const std::string& path,const Json& body,const std::string& token){
            if(stop.stop_requested())throw Failure(0,"Online connection stopped.");
            return request(method,path,body,token);

#ifdef DARKWATCH_PRIVATE_ONLINE
        },RuntimeConsole()?RuntimeConsole()->ProvisionFields():Json::object());
        const auto resume=std::getenv("DARKWATCH_XBL_RESUME");
        if(resume&&std::strcmp(resume,"1")==0){
            try{
                const auto saved=TakeRestartSession();
                if(!saved.empty())account.RestoreSession(saved,std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count());
                account.view.game_ready=InstalledAccount(account.view);
            }catch(const std::exception&){account.view.error="Sign in again to finish online setup.";}
            std::lock_guard lock(mutex_);view_=account.view;
        }
#else
        });
#endif
        while(!stop.stop_requested()){
            Command command;uint64_t generation;
            {std::unique_lock lock(mutex_);wake_.wait_for(lock,std::chrono::milliseconds(250),[&]{return queued_||stop.stop_requested();});
             if(stop.stop_requested())break;generation=generation_;
             if(queued_){command=std::move(command_);queued_=false;}else if(!account.Pending())continue;}
            const double now=std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
            account.Execute(command,now);
            std::lock_guard lock(mutex_);
            if(generation!=generation_||stop.stop_requested())continue;
#ifdef DARKWATCH_PRIVATE_ONLINE
            account.view.game_ready=InstalledAccount(account.view);
            if((command.action==Action::JoinSession||command.action==Action::HostSession)&&account.view.error.empty()&&account.view.session_created)
                trial_online_lobby_open=true;
            // Expired authentication must not leave a previously staged login active.
            if(account.view.username.empty()&&!staged_.empty()){
                try{CancelStagedAccount(staged_);staged_.clear();}
                catch(const std::exception& e){account.view.error=e.what();}
            }
            if(command.action==Action::PrepareGameAccount&&account.GuestAccount()&&account.view.error.empty()){
                try{
                    staged_=StageGameAccount(*account.GuestAccount());
                    try{SaveRestartSession(account.RestartSession());}
                    catch(...){CancelStagedAccount(staged_);staged_.clear();throw;}
                    account.view.restart_game=true;
                    account.view.notice="Account prepared. Close the game; the private runner will activate it and reopen.";
                }catch(const std::exception&){account.view.error="Could not stage online setup. Existing account files were preserved.";}
            }
#endif
            view_=account.view;view_.busy=false;
        }
    }){}
    ~Client(){worker_.request_stop();wake_.notify_all();}
    View Snapshot(){std::lock_guard lock(mutex_);return view_;}
    bool Submit(Command command){
        std::lock_guard lock(mutex_);
        if(command.action==Action::SignOut){
#ifdef DARKWATCH_PRIVATE_ONLINE
            darkwatch::online_service::Cancel();
            try{CancelStagedAccount(staged_);staged_.clear();}
            catch(const std::exception& e){view_.error=e.what();return false;}
#endif
            ++generation_;view_={};
        }
        else if(view_.busy||queued_)return false;
        view_.busy=true;queued_=true;command_=std::move(command);wake_.notify_all();return true;
    }
};
inline Client& GuideClient(){static Client client;return client;}
}
#include "xbe_rex_guide_ui.inc"
