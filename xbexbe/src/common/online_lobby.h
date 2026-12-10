#pragma once
#include <cstdint>
#include <mutex>
#include <optional>
#include <string>
#include <vector>
#include <algorithm>

namespace darkwatch::lobby {
struct Map {std::string key,label;uint32_t modes=0;};
struct Config {
    std::string level;
    uint32_t mode=0,players=2,time=~0u,score=~0u;
    bool teams=false;
    uint32_t difficulty=1;
    bool operator==(const Config&)const=default;
};
inline constexpr const char* difficulties[]{"GREENHORN","COWBOY","SHOOTIST","DEADEYE"};
inline constexpr uint32_t times[]{~0u,5,10,15,30};
inline constexpr uint32_t kills[]{~0u,5,10,15,25,50};
inline constexpr uint32_t scores[]{~0u,3,5,10,15,20,25};
inline constexpr const char* modes[]{"CO-OP","DEATHMATCH","TEAM DEATHMATCH","CAPTURE THE FLAG","SOUL HUNTER","TEAM SOUL HUNTER"};
struct State {
    int role=0;bool active=false,locked=false,ready=false,dirty=false;
    Config config;std::vector<Map> maps;std::optional<Config> pending;
    std::optional<uint32_t> pending_difficulty;
    uint32_t revision=0,hash=0,peer_revision=0,peer_hash=0,peer_ready=0;
};
inline State state;
inline std::mutex mutex;
inline uint32_t Hash(const Config& c){
    uint32_t h=2166136261u;for(unsigned char ch:c.level)h=(h^ch)*16777619u;
    for(auto v:{c.mode,c.players,c.time,c.score,uint32_t(c.teams),c.difficulty})for(unsigned i=0;i<4;++i)h=(h^((v>>(i*8))&255))*16777619u;
    return h?h:1;
}
inline bool Valid(const State& s,const Config& c){
    if(c.difficulty>3||(c.mode&&c.difficulty!=1)||c.mode>5||c.players!=2||((s.config.mode==0)!=(c.mode==0)))return false;
    if(c.teams!=(c.mode==2||c.mode==3||c.mode==5))return false;
    auto contains=[](const auto& a,uint32_t v){return std::find(std::begin(a),std::end(a),v)!=std::end(a);};
    if(!contains(times,c.time)||!(c.mode<=2?contains(kills,c.score):contains(scores,c.score)))return false;
    return std::any_of(s.maps.begin(),s.maps.end(),[&](const Map& m){return m.key==c.level&&(m.modes&(1u<<c.mode));});
}
inline void Begin(int role,bool versus){std::lock_guard lock(mutex);state={};state.role=role;state.active=role!=0;state.config.mode=versus?1:0;}
inline State Snapshot(){std::lock_guard lock(mutex);return state;}
inline void Catalog(std::vector<Map> maps){std::lock_guard lock(mutex);state.maps=std::move(maps);}
inline void Observe(Config c){
    std::lock_guard lock(mutex);if(!state.active)return;
    if(!Valid(state,c)){
        if(state.hash||state.ready||state.peer_ready){state.hash=0;state.ready=false;state.peer_ready=0;state.dirty=true;}
        return;
    }
    const auto hash=Hash(c);if(hash!=state.hash){state.config=std::move(c);state.hash=hash;state.ready=false;state.dirty=true;if(state.role==1)++state.revision;}
}
inline bool Change(Config c){
    std::lock_guard lock(mutex);if(state.role!=1||!state.active||state.locked||!Valid(state,c))return false;
    state.pending=std::move(c);state.ready=false;state.peer_ready=0;state.dirty=true;return true;
}
inline std::optional<Config> TakeChange(){std::lock_guard lock(mutex);auto value=std::move(state.pending);state.pending.reset();return value;}
inline std::optional<uint32_t> TakeDifficulty(){std::lock_guard lock(mutex);auto value=state.pending_difficulty;state.pending_difficulty.reset();return value;}
inline bool Agreed(const State& s){return s.active&&!s.pending&&!s.pending_difficulty&&s.hash&&s.revision&&s.peer_hash==s.hash&&s.peer_revision==s.revision;}
inline bool ToggleReady(){std::lock_guard lock(mutex);if(state.locked||!Agreed(state))return false;state.ready=!state.ready;state.dirty=true;return true;}
inline bool Ready(){std::lock_guard lock(mutex);return Agreed(state)&&state.ready&&state.peer_ready==state.revision;}
inline void Invalidate(){std::lock_guard lock(mutex);state.ready=false;state.peer_ready=0;state.dirty=true;if(state.role==1)++state.revision;}
inline void Lock(){std::lock_guard lock(mutex);state.locked=true;}
inline bool Tick(){std::lock_guard lock(mutex);bool dirty=state.dirty;state.dirty=false;return dirty;}
inline void Write(uint32_t* p){std::lock_guard lock(mutex);p[0]=state.revision;p[1]=state.hash;p[2]=state.ready?state.revision:0;p[3]=state.config.difficulty;}
inline void Receive(const uint32_t* p){
    std::lock_guard lock(mutex);if(!state.active||state.locked)return;
    if(p[0]<state.peer_revision)return;
    if(p[3]>3||(state.config.mode&&p[3]!=1)||(state.role==1&&p[3]!=state.config.difficulty)){
        state.peer_hash=state.peer_ready=0;state.dirty=true;return;
    }
    if(state.role==2 && p[3]!=state.config.difficulty){
        state.pending_difficulty=p[3];state.ready=false;state.dirty=true;
    }
    if(state.role==2&&p[0]>state.revision){state.revision=p[0];state.ready=false;state.dirty=true;}
    if(state.peer_hash!=p[1]||state.peer_revision!=p[0])state.dirty=true;
    state.peer_revision=p[0];state.peer_hash=p[1];state.peer_ready=p[2]==p[0]?p[2]:0;
}
}
