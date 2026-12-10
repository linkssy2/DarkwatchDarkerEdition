#pragma once
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
#include "online_guide/xbe_online_session.h"
#include <chrono>
#include <mutex>
#include <optional>
namespace darkwatch::online_service {
using Clock=std::chrono::steady_clock;
struct Lease {trial_online::NativeSession session;uint64_t generation=0;Clock::time_point expires;};
inline std::mutex mutex;
inline uint64_t generation=0;
inline std::optional<Lease> lease;
inline bool pending=false;
inline std::string address;
inline uint64_t Begin(){std::lock_guard lock(mutex);if(pending||lease)return 0;pending=true;address.clear();return ++generation;}
inline void Cancel(){std::lock_guard lock(mutex);++generation;pending=false;lease.reset();address.clear();}
inline bool Publish(uint64_t token,trial_online::NativeSession value,Clock::time_point now=Clock::now()){
    std::lock_guard lock(mutex);
    if(token!=generation||(!pending&&!lease))return false;
    if(lease&&(now>=lease->expires||value.generation!=lease->session.generation||value.kid!=lease->session.kid||
        value.key!=lease->session.key||value.role!=lease->session.role||value.relay!=lease->session.relay)){
        ++generation;pending=false;lease.reset();address.clear();return false;
    }
    value.ticket.clear();lease=Lease{std::move(value),token,now+std::chrono::seconds(10)};pending=false;return true;
}
inline std::optional<Lease> Snapshot(Clock::time_point now=Clock::now()){
    std::lock_guard lock(mutex);
    if(lease&&now>=lease->expires){++generation;lease.reset();address.clear();}
    return lease;
}
inline bool Owned(uint64_t token){std::lock_guard lock(mutex);return token==generation&&(pending||lease.has_value());}
inline void Address(std::string value){std::lock_guard lock(mutex);if(lease)address=std::move(value);}
inline std::string Address(){std::lock_guard lock(mutex);return address;}
}
#endif
