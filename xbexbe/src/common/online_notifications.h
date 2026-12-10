#pragma once
#include <cstdint>
namespace input { struct Pad; }
bool DarkwatchOnlineGuideOpen();
void DarkwatchOnlineWindow(void*);
void DarkwatchOnlineFinalize();
bool DarkwatchOnlineMessage(void*,uint32_t,uintptr_t,intptr_t,intptr_t*);
bool DarkwatchOnlinePad(int,input::Pad&);
void DarkwatchOnlineNotificationsDraw();
