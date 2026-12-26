#pragma once
#include <atomic>
#include <cstdint>
#include <mutex>
inline std::atomic<bool> trial_online_achievement_open=false;
inline std::atomic<bool> trial_online_lobby_open=false;
inline std::atomic<bool> trial_online_invites_open=false;
inline std::mutex trial_online_toast_mutex;
inline bool trial_online_toast_visible=false,trial_online_toast_pressed=false;
inline float trial_online_toast_bounds[4]{};
inline void TrialOnlineToastBounds(bool visible,float x0=0,float y0=0,float x1=0,float y1=0){
    std::lock_guard lock(trial_online_toast_mutex);trial_online_toast_visible=visible;
    trial_online_toast_bounds[0]=x0;trial_online_toast_bounds[1]=y0;trial_online_toast_bounds[2]=x1;trial_online_toast_bounds[3]=y1;
}
inline std::atomic<bool> trial_online_guide_open=false;
inline std::atomic<bool> trial_online_guide_back=false;
inline std::atomic<uint64_t> trial_online_guide_epoch=0;
inline bool TrialOnlineGuideOpen(){return trial_online_guide_open.load();}
void TrialGraphicsInputChanged();
inline void TrialOnlineGuideSetOpen(bool open){
    if(trial_online_guide_open.exchange(open)!=open){
        if(open){std::lock_guard lock(trial_online_toast_mutex);if(trial_online_toast_visible)trial_online_achievement_open=true;}
        trial_online_guide_back=false;++trial_online_guide_epoch;TrialGraphicsInputChanged();
    }
}
inline bool TrialOnlineGuidePointer(bool down,float x,float y){
    bool consume;
    {
        std::lock_guard lock(trial_online_toast_mutex);
        if(down)trial_online_toast_pressed=trial_online_toast_visible&&x>=trial_online_toast_bounds[0]&&y>=trial_online_toast_bounds[1]&&x<trial_online_toast_bounds[2]&&y<trial_online_toast_bounds[3];
        consume=trial_online_toast_pressed;
        if(!down)trial_online_toast_pressed=false;
    }
    if(consume&&down){trial_online_achievement_open=true;TrialOnlineGuideSetOpen(true);}
    return consume;
}
// Called before ImGui and the co-op pause keyboard gate; never eats Alt+F4.
inline bool TrialOnlineGuideHotkey(uint32_t msg,uintptr_t key,intptr_t position){
    if(msg==0x8){std::lock_guard lock(trial_online_toast_mutex);trial_online_toast_pressed=false;}
    if(msg==0x201||msg==0x202)
        return TrialOnlineGuidePointer(msg==0x201,int16_t(position&0xffff),int16_t((position>>16)&0xffff));
    if((msg==0x100||msg==0x104)&&key==0x79){
        if(!(uint64_t(position)&(1ull<<30))){
            {std::lock_guard lock(trial_online_toast_mutex);if(trial_online_toast_visible&&!TrialOnlineGuideOpen())trial_online_achievement_open=true;}
            TrialOnlineGuideSetOpen(!TrialOnlineGuideOpen());
        }
        return true;
    }
    if((msg==0x101||msg==0x105)&&key==0x79)return true;
    if(TrialOnlineGuideOpen()&&msg==0x100&&key==0x1b){if(!(uint64_t(position)&(1ull<<30)))trial_online_guide_back=true;return true;}
    return false;
}
