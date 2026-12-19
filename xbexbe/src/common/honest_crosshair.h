#pragma once
#include <cstdint>
struct X86Context;

// Keyboard and mouse: the reticle shows its enemy colour only while the
// crosshair line would put a bullet into a hostile actor's hitbox (D7865).
void DarkwatchHonestCrosshair(X86Context& ctx, uint8_t* base);
