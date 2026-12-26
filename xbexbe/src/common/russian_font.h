#pragma once
#include "portuguese_font.h"
#include <initializer_list>

namespace darkwatch::russian_font {
using portuguese_font::Cell;
using portuguese_font::Image;

// А..Я, Ё. Use each sheet's existing advances, baseline and transparent bearings.
inline constexpr unsigned Donor(int index) {
    constexpr char cells[]{
        'A','B','B','E','M','E','W','B','N','N','K','A','M','H','O','H',
        'P','C','T','Y','M','X','H','H','W','W','M','M','B','O','W','R','E'
    };
    return index >= 0 && index < 33 ? cells[index] : 0;
}

inline bool Compose(int index, unsigned width, unsigned height, std::span<const uint8_t> pixels,
                    std::span<const uint8_t> core, Cell cell, bool heading, Image& out) {
    portuguese_font::Rect r;
    // Large's R ends at u=256.25 on a 256-wide sheet. Preserve its fractional
    // bearing for Я and treat the last partial texel as transparent padding.
    if (!Donor(index) || !width || !height || width > 16384 || height > 16384 ||
        pixels.size() != size_t(width) * height * 4 || core.size() != pixels.size() ||
        cell.x0 >= width || cell.y0 >= height ||
        !portuguese_font::Bounds(width+1, height+1, cell, r)) return false;

    // Letterforms shared with Latin use the original art. Mirror N and R for
    // И and Я. Keep the same N and E underneath the two accent marks.
    const bool mirror = index == 8 || index == 9 || index == 31;
    const bool native = mirror || index == 0 || index == 2 || index == 5 || index == 10 ||
        index == 12 || index == 13 || index == 14 || index == 16 || index == 17 ||
        index == 18 || index == 21 || index == 32;
    Image image{r.width, r.height, std::vector<uint8_t>(size_t(r.width) * r.height * 4)};
    unsigned left = r.width, top = r.height, right = 0, bottom = 0;
    uint8_t light = 0;
    uint8_t halo[3]{20,20,20};
    int glow = 0;
    for (unsigned y = 0; y < r.height; ++y) for (unsigned x = 0; x < r.width; ++x) {
        const unsigned sx = r.x + (mirror ? r.width - 1 - x : x);
        if (sx >= width || r.y+y >= height) continue;
        const size_t at = ((r.y + y) * width + sx) * 4;
        // The native glow face has a red outline and an unmodified bright core.
        const int extra = int(pixels[at+3]) - core[at+3];
        if (extra > glow) {
            glow = extra;
            std::memcpy(halo,pixels.data()+at,3);
        }
        if (native) std::memcpy(image.bgra.data() + (y * r.width + x) * 4, pixels.data() + at, 4);
        // Title and Large include an opaque black border in the alpha channel.
        if (core[at + 3] < 112 || (heading && core[at] < 112)) continue;
        left = std::min(left,x); top = std::min(top,y);
        right = std::max(right,x+1); bottom = std::max(bottom,y+1);
        light = std::max(light,core[at]);
    }
    if (right <= left || bottom <= top) return false;
    if (native && index != 9 && index != 32) { out = std::move(image); return true; }

    // Rounded strokes with a slightly narrower horizontal bar, in a ten-unit
    // cap. Let the tails of Д, Ц and Щ hang below the baseline.
    const float cap = float(bottom - top), weight = cap * (heading ? .082f : .101f);
    const float sx = (right - left - 2 * weight) / 10, sy = (cap - 2 * weight) / 10;
    struct Point { float x,y; };
    struct Segment { float x,y,dx,dy,length2,radius; };
    Segment segments[24];
    unsigned n = 0;
    auto stroke = [&](std::initializer_list<Point> path) {
        auto point = [&](Point p) {
            return Point{left + weight + sx * p.x, top + weight + sy * p.y};
        };
        Point a = point(*path.begin());
        for (auto it = path.begin()+1; it != path.end(); ++it) {
            const Point b = point(*it);
            const float dx = b.x - a.x, dy = b.y - a.y;
            segments[n++] = {a.x,a.y,dx,dy,dx*dx+dy*dy,weight*(dy==0 ? .86f : 1.f)};
            a = b;
        }
    };
    switch (index) {
    case 1: // Б
        stroke({{9,0},{0,0},{0,10},{7,10},{9,9.4f},{10,7.5f},{9,5.6f},{7,5},{0,5}}); break;
    case 3: stroke({{0,10},{0,0},{10,0},{10,1.4f}}); break; // Г
    case 4: // Д
        stroke({{0,12},{0,10},{10,10},{10,12}});
        stroke({{1,10},{2.5f,7},{3.5f,0},{8,0},{8,10}}); break;
    case 6: // Ж
        stroke({{0,0},{4,5},{0,10}}); stroke({{10,0},{6,5},{10,10}});
        stroke({{4,5},{6,5}}); stroke({{5,0},{5,10}}); break;
    case 7: // З
        stroke({{.5f,1.4f},{3,0},{7,0},{9,1},{9.5f,2.5f},{8.5f,4},{6,5},{3,5}});
        stroke({{6,5},{9,6},{10,7.5f},{9,9},{7,10},{3,10},{0,8.5f}}); break;
    case 9: stroke({{2.5f,-3.8f},{4,-2.6f},{6,-2.6f},{7.5f,-3.8f}}); break; // Й
    case 11: stroke({{0,10},{1.5f,9.5f},{2.5f,7},{3.5f,0},{10,0},{10,10}}); break; // Л
    case 15: stroke({{0,10},{0,0},{10,0},{10,10}}); break; // П
    case 19: stroke({{0,0},{5.5f,6}}); stroke({{10,0},{4,9},{2,10},{1,10}}); break; // У
    case 20: // Ф
        stroke({{5,0},{5,10}});
        stroke({{3,1.5f},{7,1.5f},{9,2.5f},{10,5},{9,7.5f},{7,8.5f},{3,8.5f},
                {1,7.5f},{0,5},{1,2.5f},{3,1.5f}}); break;
    case 22: stroke({{0,0},{0,10},{10,10},{10,12}}); stroke({{8,0},{8,10}}); break; // Ц
    case 23: stroke({{0,0},{0,4},{1,5},{3,5.5f},{10,5}}); stroke({{10,0},{10,10}}); break; // Ч
    case 24: stroke({{0,0},{0,10},{10,10},{10,0}}); stroke({{5,0},{5,10}}); break; // Ш
    case 25: // Щ
        stroke({{0,0},{0,10},{10,10},{10,12}});
        stroke({{4.4f,0},{4.4f,10}}); stroke({{8.6f,0},{8.6f,10}}); break;
    case 26: // Ъ
        stroke({{0,1},{0,0},{2.5f,0},{2.5f,10},{8,10},{9.5f,9},{10,7.5f},{9.5f,6},{8,5},{2.5f,5}}); break;
    case 27: // Ы
        stroke({{0,0},{0,10},{4.5f,10},{6,9},{6.5f,7.5f},{6,6},{4.5f,5},{0,5}});
        stroke({{10,0},{10,10}}); break;
    case 28: stroke({{0,0},{0,10},{7,10},{9,9.4f},{10,7.5f},{9,5.6f},{7,5},{0,5}}); break; // Ь
    case 29: // Э
        stroke({{0,1.5f},{2.5f,0},{6,0},{9,1.5f},{10,4},{10,6},{9,8.5f},{6,10},{2.5f,10},{0,8.5f}});
        stroke({{3,5},{10,5}}); break;
    case 30: // Ю
        stroke({{0,0},{0,10}}); stroke({{0,5},{3,5}});
        stroke({{5.5f,0},{8,0},{9.5f,2},{10,5},{9.5f,8},{8,10},{5.5f,10},{3.5f,8},{3,5},{3.5f,2},{5.5f,0}}); break;
    case 32: stroke({{2,-3},{2.4f,-3}}); stroke({{7.6f,-3},{8,-3}}); break; // Ё
    default: return false;
    }
    const float border = heading ? .125f*cap : glow ? .14f*cap : 0;
    for (unsigned y = 0; y < r.height; ++y) for (unsigned x = 0; x < r.width; ++x) {
        float edge = cap;
        for (unsigned i = 0; i < n; ++i) {
            const auto& s = segments[i];
            const float px = x+.5f-s.x, py = y+.5f-s.y;
            const float t = std::clamp((px*s.dx + py*s.dy)/s.length2, 0.f, 1.f);
            const float dx = px-t*s.dx, dy = py-t*s.dy;
            edge = std::min(edge, std::sqrt(dx*dx+dy*dy)-s.radius);
        }
        const float alpha = std::clamp(.5f+border-edge, 0.f, 1.f);
        if (!alpha) continue;
        auto* p = image.bgra.data() + (y*r.width+x)*4;
        const float bevel = heading ? std::max(1.f, cap*.06f) : 1.f;
        const float face = border ? std::clamp(.5f-edge/bevel,0.f,1.f) : 1.f;
        const float shade = heading ? std::clamp(.85f - .22f*edge/weight - .12f*(y-float(top))/cap,.7f,1.f) : 1.f;
        if (p[3] && p[0]*p[3] >= (halo[0]+(light*shade-halo[0])*face)*alpha*255) continue;
        for (unsigned c = 0; c < 3; ++c) p[c] = uint8_t(halo[c]+(light*shade-halo[c])*face);
        p[3] = uint8_t(255*alpha+.5f);
    }
    out=std::move(image);
    return true;
}
} // namespace darkwatch::russian_font
