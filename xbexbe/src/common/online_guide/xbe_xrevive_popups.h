#pragma once
#include <algorithm>
#include <cstdint>
#include <limits>
#include <string>
#include <string_view>
#include <vector>

// Recovered from XRevive 0.4.12's popup serializer. This is display-only;
// account files, signed service notices and join requests are separate protocols.
namespace trial_xrevive {
constexpr size_t MaxFile = 16384;
struct Popup { uint64_t seq=0, at=0; std::string kind, text; };
class Parser {
    std::string_view input;
    size_t pos=0;
    void Space(){while(pos<input.size()&&(input[pos]==' '||input[pos]=='\n'||input[pos]=='\r'||input[pos]=='\t'))++pos;}
    bool Hex(uint32_t& value){
        value=0;
        for(int i=0;i<4;++i){
            if(pos==input.size())return false;
            unsigned c=static_cast<unsigned char>(input[pos++]);
            unsigned v=c>='0'&&c<='9'?c-'0':c>='a'&&c<='f'?c-'a'+10:c>='A'&&c<='F'?c-'A'+10:16;
            if(v==16)return false;value=(value<<4)|v;
        }return true;
    }
    static void Utf8(std::string& out,uint32_t c){
        if(c<0x80)out+=char(c);
        else if(c<0x800){out+=char(0xc0|(c>>6));out+=char(0x80|(c&63));}
        else if(c<0x10000){out+=char(0xe0|(c>>12));out+=char(0x80|((c>>6)&63));out+=char(0x80|(c&63));}
        else {out+=char(0xf0|(c>>18));out+=char(0x80|((c>>12)&63));out+=char(0x80|((c>>6)&63));out+=char(0x80|(c&63));}
    }
public:
    explicit Parser(std::string_view s):input(s){}
    bool Take(char c){Space();if(pos==input.size()||input[pos]!=c)return false;++pos;return true;}
    bool End(){Space();return pos==input.size();}
    bool Number(uint64_t& value){
        Space();value=0;size_t start=pos;
        while(pos<input.size()&&input[pos]>='0'&&input[pos]<='9'){
            unsigned n=input[pos++]-'0';
            if(value>(UINT64_MAX-n)/10)return false;value=value*10+n;
        }
        return pos>start&&(pos-start==1||input[start]!='0');
    }
    bool String(std::string& out,size_t limit){
        if(!Take('"'))return false;out.clear();
        while(pos<input.size()){
            uint32_t c=static_cast<unsigned char>(input[pos++]);
            if(c=='"')return true;
            if(c<32)return false;
            if(c=='\\'){
                if(pos==input.size())return false;c=static_cast<unsigned char>(input[pos++]);
                if(c=='u'){
                    if(!Hex(c))return false;
                    if(c>=0xd800&&c<=0xdbff){
                        if(pos+2>input.size()||input.substr(pos,2)!="\\u")return false;pos+=2;
                        uint32_t low;if(!Hex(low)||low<0xdc00||low>0xdfff)return false;
                        c=0x10000+((c-0xd800)<<10)+(low-0xdc00);
                    }else if(c>=0xdc00&&c<=0xdfff)return false;
                }else if(c=='n'||c=='r'||c=='t'||c=='b'||c=='f')c=' ';
                else if(c!='"'&&c!='\\'&&c!='/')return false;
            }else if(c>=128){
                unsigned more;uint32_t minimum;
                if(c>=0xc2&&c<=0xdf){more=1;minimum=0x80;c&=31;}
                else if(c>=0xe0&&c<=0xef){more=2;minimum=0x800;c&=15;}
                else if(c>=0xf0&&c<=0xf4){more=3;minimum=0x10000;c&=7;}
                else return false;
                for(unsigned i=0;i<more;++i){if(pos==input.size())return false;unsigned next=static_cast<unsigned char>(input[pos++]);if((next&0xc0)!=0x80)return false;c=(c<<6)|(next&63);}
                if(c<minimum||c>0x10ffff||(c>=0xd800&&c<=0xdfff))return false;
            }
            if(c<32||c==127)return false;
            Utf8(out,c);if(out.size()>limit)return false;
        }return false;
    }
};
inline bool Parse(std::string_view text,std::vector<Popup>& out){
    if(text.size()>MaxFile)return false;
    Parser p(text);std::string key;std::vector<Popup> parsed;
    if(!p.Take('{')||!p.String(key,16)||key!="popups"||!p.Take(':')||!p.Take('['))return false;
    if(!p.Take(']')){
        do{
            if(parsed.size()==8||!p.Take('{'))return false;
            Popup item;unsigned seen=0;
            do{
                if(!p.String(key,16)||!p.Take(':'))return false;
                unsigned bit=key=="seq"?1:key=="at"?2:key=="kind"?4:key=="text"?8:0;
                if(!bit||(seen&bit))return false;seen|=bit;
                if(bit==1&&!p.Number(item.seq))return false;
                if(bit==2&&!p.Number(item.at))return false;
                if(bit==4&&!p.String(item.kind,64))return false;
                if(bit==8&&!p.String(item.text,640))return false;
            }while(p.Take(','));
            if(seen!=15||!p.Take('}')||!item.seq||item.kind.empty()||item.text.empty())return false;
            parsed.push_back(std::move(item));
        }while(p.Take(','));
        if(!p.Take(']'))return false;
    }
    if(!p.Take('}')||!p.End())return false;
    out=std::move(parsed);return true;
}
struct Visible { Popup popup; double until=0; };
class Feed {
    uint64_t last=0;
    std::vector<Visible> visible;
public:
    void Accept(std::vector<Popup> rows,uint64_t unix_ms,double steady){
        std::sort(rows.begin(),rows.end(),[](const auto& a,const auto& b){return a.seq<b.seq;});
        for(auto& row:rows){
            // seq is max(next sequence, Unix milliseconds). at is opaque,
            // and the observed writer caller passes zero; it is not an expiry.
            if(row.seq<=last||row.seq>unix_ms+5000)continue;
            last=row.seq;
            if(unix_ms>row.seq&&unix_ms-row.seq>10000)continue;
            if(visible.size()==3)visible.erase(visible.begin());
            visible.push_back({std::move(row),steady+6.0});
        }
    }
    const std::vector<Visible>& Items(double steady){
        std::erase_if(visible,[&](const auto& x){return x.until<=steady;});return visible;
    }
};
}
