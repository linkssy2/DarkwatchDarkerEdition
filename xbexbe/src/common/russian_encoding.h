#pragma once
#include <cstdint>

namespace darkwatch::russian {
// Unused codes shared by the native fonts. Keep the existing ASCII controls
// and prompt tokens intact. The final slot is Ё.
inline constexpr unsigned char codes[]{
    162,163,164,165,166,167,168,170,171,172,175,177,178,179,180,181,
    182,183,184,185,186,187,188,189,190,195,197,198,208,213,215,216,221
};
constexpr unsigned Encode(uint32_t unicode) {
    if (unicode == 0x401 || unicode == 0x451) return codes[32];
    if (unicode >= 0x410 && unicode <= 0x44F) return codes[(unicode - 0x410) % 32];
    return 0;
}
constexpr int Index(unsigned code) {
    if (code < codes[0] || code > codes[32]) return -1;
    for (int i = 0; i < 33; ++i) if (codes[i] == code) return i;
    return -1;
}
} // namespace darkwatch::russian
