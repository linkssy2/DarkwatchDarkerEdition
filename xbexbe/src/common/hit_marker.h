#pragma once
#include <cstdint>
struct X86Context;

// Solo HP subtraction, after native immunity checks.
void DarkwatchDamageEvent(X86Context& ctx, uint8_t* base);
// Overlay: a short X on the screen-centre crosshair after such a hit.
void DarkwatchHitMarkerDraw();
