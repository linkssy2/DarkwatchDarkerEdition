#pragma once
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
#include <mutex>
#include <atomic>
#include <optional>
#include <string>
#include <vector>
#include "online_service.h"
#include "online_lobby.h"

// UI requests cross into the guest only at its normal network tick.
namespace darkwatch::system_link {
enum class Mode { Campaign, Versus };
struct Request { int role; Mode mode; bool service=false; std::optional<lobby::Config> config; };
struct Member { std::string name; bool local=false; };
struct View {
    std::string status = "Choose Host or Join.";
    bool busy = false;
    bool can_start = true;
    int lobby_role = 0;
    bool match_ready = false;
    std::vector<Member> members;
};
inline std::mutex mutex;
inline View view;
inline std::optional<Request> request;
inline bool cancel = false, open = false;
inline Mode menu_mode = Mode::Versus;
inline std::atomic<bool> menu_visible{false};
inline bool live_entry = false;
inline bool start_match = false;
inline std::optional<lobby::Config> host_config;
inline void HostConfig(lobby::Config config){std::lock_guard lock(mutex);host_config=std::move(config);}
inline bool Start(int role, Mode mode, bool service=false, uint64_t service_token=0) {
    std::lock_guard lock(mutex);
    if ((role != 1 && role != 2) || (mode != Mode::Campaign && mode != Mode::Versus) || !view.can_start || request) return false;
    if(service && !online_service::Owned(service_token))return false;
    request = Request{role, mode, service,role==1?host_config:std::nullopt}; host_config.reset(); cancel = false; start_match = false;
    view = {"Waiting for the game...", true, false};
    return true;
}
inline void Cancel() { std::lock_guard lock(mutex); if (view.busy) cancel = true; start_match=false; online_service::Cancel(); lobby::Begin(0,false); }
inline View Snapshot() { std::lock_guard lock(mutex); return view; }
inline void Status(std::string text, bool busy, bool can_start) {
    std::lock_guard lock(mutex); if(text=="Match in progress" || text=="Loading match...") menu_visible=false; view = {std::move(text), busy, can_start}; start_match=false;
}
inline void Lobby(int role, std::vector<Member> members, bool ready) {
    std::lock_guard lock(mutex);
    view.lobby_role=role; view.members=std::move(members);
    view.match_ready=ready && view.members.size()==2;
    if(!view.match_ready)start_match=false;
    view.status=view.members.size()<2?"Waiting for another player...":
        !ready?"Synchronizing players...":role==1?"Players connected. Start when ready.":"Waiting for the host to start...";
}
inline bool StartMatch() {
    std::lock_guard lock(mutex);
    if(cancel || view.lobby_role!=1 || !view.match_ready || !view.busy || start_match)return false;
    start_match=true; return true;
}
inline bool TakeStartMatch() {
    std::lock_guard lock(mutex);const bool value=start_match && !cancel && view.lobby_role==1 && view.match_ready;
    start_match=false;return value;
}
inline std::optional<Request> TakeRequest() {
    std::lock_guard lock(mutex); auto value=request; request.reset(); return value;
}
inline bool TakeCancel() { std::lock_guard lock(mutex); const bool value=cancel; cancel=false; return value; }
inline void Open() { std::lock_guard lock(mutex); open=true; menu_visible=true; }
inline void Open(Mode mode) { std::lock_guard lock(mutex); menu_mode=mode; open=true; menu_visible=true; }
inline Mode MenuMode() { std::lock_guard lock(mutex); return menu_mode; }
inline void XboxLive() { std::lock_guard lock(mutex); live_entry=true; menu_visible=false; }
inline bool TakeXboxLive() { std::lock_guard lock(mutex); bool value=live_entry; live_entry=false; return value; }
inline bool TakeOpen() { std::lock_guard lock(mutex); const bool value=open; open=false; return value; }
}
#endif
