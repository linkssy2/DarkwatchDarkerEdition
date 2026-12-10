// Adapted from SolarCookies/RexLiveless at 885cab97685306890e28e174b33371b2453895a4.
// See README.md for provenance and the host/service adaptation boundaries.
#pragma once
#include <span>
#include <cstdint>
#include "fonts.inc"
namespace rexglue_guide::assets {
enum class Font {kRegular,kSemibold,kLight,kCount};
inline std::span<const uint8_t> FontTtf(Font face){switch(face){case Font::kRegular:return font_regular;case Font::kSemibold:return font_semibold;default:return font_light;}}
}
