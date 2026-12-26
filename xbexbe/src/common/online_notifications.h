#pragma once
#include <cstdint>
namespace input { struct Pad; }
bool DarkwatchOnlineGuideOpen();
void DarkwatchOnlineWindow(void*);
void DarkwatchOnlineFinalize();
#ifdef DARKWATCH_NATIVE_LINUX
struct SDL_Window;
union SDL_Event;
namespace darkwatch { bool OnlineEvent(SDL_Window*,const SDL_Event&); }
#else
bool DarkwatchOnlineMessage(void*,uint32_t,uintptr_t,intptr_t,intptr_t*);
#endif
bool DarkwatchOnlinePad(int,input::Pad&);
void DarkwatchOnlineNotificationsDraw();
