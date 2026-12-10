#pragma once
#if defined(DARKWATCH_PRIVATE_ONLINE) || defined(DARKWATCH_ONLINE)
#include "online_system_link.h"
namespace darkwatch::native_setup {
bool Begin(system_link::Mode mode, bool service);
std::optional<bool> TakeCompleted();
}
struct X86Context;
void DarkwatchOnlineNativeSetupTick(const X86Context&, uint8_t*);
#endif
