#pragma once
#include <curl/curl.h>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>

namespace trial_online::linux_http {
struct Response {
    size_t limit;
    std::string body;
    long status = 0;
    static size_t Write(char* data,size_t size,size_t count,void* user) noexcept {
        auto& reply=*static_cast<Response*>(user);
        if(!size||reply.body.size()>reply.limit||count>(reply.limit-reply.body.size())/size)return 0;
        try{reply.body.append(data,size*count);}catch(...){return 0;}
        return size*count;
    }
};

// Only the fixed XB Online endpoints are valid. Never forward a session header on redirect.
inline Response Request(const std::string& path,bool post,std::string_view payload,
                        const std::string& token={},bool dns=false){
    if((dns&&(!post||!token.empty()||path!="/api/v1/dns-query"))||
       (!dns&&!path.starts_with("/api/"))||path.find_first_of("\r\n")!=std::string::npos||
       path.find('\0')!=std::string::npos||token.find_first_of("\r\n")!=std::string::npos||
       token.find('\0')!=std::string::npos)
        throw std::invalid_argument("Invalid online request.");
    static const auto init=curl_global_init(CURL_GLOBAL_DEFAULT);
    if(init!=CURLE_OK)throw std::runtime_error("Cannot initialize XB Online.");
    Response reply{dns?1472u:256u*1024u,{}};
    const auto url=(path.starts_with("/api/v1/")?"https://online.xb.live":"https://xb.live")+path;
    std::unique_ptr<curl_slist,decltype(&curl_slist_free_all)> headers(nullptr,curl_slist_free_all);
    auto header=[&](const char* value){
        auto* list=curl_slist_append(headers.get(),value);
        if(!list)throw std::runtime_error("Cannot allocate online request.");
        headers.release();headers.reset(list);
    };
    header(dns?"Content-Type: application/dns-message":"Content-Type: application/json");
    header(dns?"Accept: application/dns-message":"Accept: application/json");
    if(!token.empty())header(("X-Session-Key: "+token).c_str());
    std::unique_ptr<CURL,decltype(&curl_easy_cleanup)> request(curl_easy_init(),curl_easy_cleanup);
    if(!request)throw std::runtime_error("Cannot connect to XB Online.");
    auto option=[&](CURLoption name,auto value){
        if(curl_easy_setopt(request.get(),name,value)!=CURLE_OK)throw std::runtime_error("Cannot configure online request.");
    };
    option(CURLOPT_URL,url.c_str());
    option(CURLOPT_FOLLOWLOCATION,0L);
    option(CURLOPT_NOSIGNAL,1L);
    option(CURLOPT_CONNECTTIMEOUT_MS,dns?2000L:3000L);
    option(CURLOPT_TIMEOUT_MS,dns?5000L:10000L);
    option(CURLOPT_USERAGENT,"DarkwatchDarkerEdition/Linux");
    option(CURLOPT_HTTPHEADER,headers.get());
    option(CURLOPT_WRITEFUNCTION,Response::Write);
    option(CURLOPT_WRITEDATA,&reply);
    if(post){
        option(CURLOPT_POSTFIELDSIZE_LARGE,static_cast<curl_off_t>(payload.size()));
        option(CURLOPT_POSTFIELDS,payload.data());
    }
    if(curl_easy_perform(request.get())!=CURLE_OK||
       curl_easy_getinfo(request.get(),CURLINFO_RESPONSE_CODE,&reply.status)!=CURLE_OK)
        throw std::runtime_error("Connection failed. Retry when online. A sent message may already have arrived.");
    return reply;
}
}
