// Adapted from SolarCookies/RexLiveless at 885cab97685306890e28e174b33371b2453895a4.
// See README.md for provenance and the host/service adaptation boundaries.
#include "ui.h"
#include "gamerpics.inc"




#include <algorithm>
#include <array>
#include <cctype>
#include <cfloat>
#include <cmath>



namespace rexglue_guide::ui {
namespace {

// The atlas can't be re-rasterised at draw time (no dynamic font textures),
// so each face is baked twice and drawn from the closer size.
constexpr float kUiPi = 3.14159265f;
// Frames a replaced texture is kept: more than a renderer keeps in flight.
constexpr int kRetireFrames = 4;
constexpr float kSmallBake = 28.0f;
constexpr float kLargeBake = 56.0f;

// (Not "small"/"large": windows.h defines small as a macro.)
struct Face {
  ImFont* low = nullptr;
  ImFont* high = nullptr;
};
Face g_faces[size_t(assets::Font::kCount)];
float g_scale = 1.0f;
ImFontAtlas* picture_atlas=nullptr;
int picture_rects[9]{};
bool pictures_ready=false;

// Marks which baked font a public ImFont* stands for, so drawing can swap in
// the other bake by size.
const Face* FaceOf(ImFont* font) {
  for (const Face& face : g_faces) {
    if (face.low == font || face.high == font) return &face;
  }
  return nullptr;
}

ImFont* Pick(ImFont* font, float size) {
  const Face* face = FaceOf(font);
  if (!face || !face->low || !face->high) return font;
  return size <= kSmallBake * 1.15f ? face->low : face->high;
}

}  // namespace

void ConfigureFonts(ImFontAtlas* atlas) {
  picture_atlas=atlas;pictures_ready=false;
  for(int& rect:picture_rects)rect=atlas->AddCustomRectRegular(64,64);
  // Latin-1, the on-screen keyboard's Œœ Šš Ÿ and €, and dashes and ellipses.
  static const ImWchar kRanges[] = {0x0020, 0x00FF, 0x0152, 0x0153, 0x0160, 0x0161, 0x0178, 0x0178,
                                    0x2013, 0x2026, 0x20AC, 0x20AC, 0};
  for (size_t i = 0; i < size_t(assets::Font::kCount); ++i) {
    const auto ttf = assets::FontTtf(assets::Font(i));
    for (float size : {kSmallBake, kLargeBake}) {
      ImFontConfig config;
      config.FontDataOwnedByAtlas = false;
      config.OversampleH = 2;
      config.OversampleV = 1;
      config.PixelSnapH = false;
      ImFont* font = atlas->AddFontFromMemoryTTF(const_cast<uint8_t*>(ttf.data()), int(ttf.size()),
                                                 size, &config, kRanges);
      (size == kSmallBake ? g_faces[i].low : g_faces[i].high) = font;
    }
  }
}

bool FinalizeGamerpics(){
  if(!picture_atlas||picture_atlas->Locked||picture_atlas->TexID)return false;
  unsigned char* pixels=nullptr;int width=0,height=0;picture_atlas->GetTexDataAsRGBA32(&pixels,&width,&height);
  if(!pixels||width<=0||height<=0)return false;
  for(int i=0;i<9;++i){
    if(picture_rects[i]>=picture_atlas->CustomRects.Size)return false;
    const auto* rect=picture_atlas->GetCustomRectByIndex(picture_rects[i]);
    if(!rect->IsPacked()||rect->Width!=64||rect->Height!=64||int(rect->X)+64>width||int(rect->Y)+64>height)return false;
    for(int y=0;y<64;++y)std::memcpy(pixels+(size_t(rect->Y+y)*width+rect->X)*4,gamerpics[i]+y*64*4,64*4);
  }
  picture_atlas->TexPixelsUseColors=true;pictures_ready=true;return true;
}
void CircleImage(ImDrawList* dl,ImTextureID texture,ImVec2 min,ImVec2 max,ImVec2 uv0,ImVec2 uv1,float alpha){
  const ImVec2 center{(min.x+max.x)*.5f,(min.y+max.y)*.5f};const float radius=std::min(max.x-min.x,max.y-min.y)*.5f;
  if(radius<=0)return;
  dl->PushTextureID(texture);const int first=dl->VtxBuffer.Size;
  dl->PathArcTo(center,radius,0,2*kUiPi*47/48,47);dl->PathFillConvex(WithAlpha(color::kWhite,alpha));
  for(int i=first;i<dl->VtxBuffer.Size;++i){auto& vertex=dl->VtxBuffer[i];
    vertex.uv={uv0.x+(uv1.x-uv0.x)*std::clamp((vertex.pos.x-min.x)/(max.x-min.x),0.f,1.f),
               uv0.y+(uv1.y-uv0.y)*std::clamp((vertex.pos.y-min.y)/(max.y-min.y),0.f,1.f)};}
  dl->PopTextureID();
}
bool Gamerpic(ImDrawList* dl,int index,ImVec2 min,ImVec2 max,float alpha,bool circle){
  if(!pictures_ready||index<0||index>=9||picture_atlas!=ImGui::GetIO().Fonts)return false;
  const auto* rect=picture_atlas->GetCustomRectByIndex(picture_rects[index]);ImVec2 uv0,uv1;
  picture_atlas->CalcCustomRectUV(rect,&uv0,&uv1);
  if(circle)CircleImage(dl,picture_atlas->TexID,min,max,uv0,uv1,alpha);
  else dl->AddImageRounded(picture_atlas->TexID,min,max,uv0,uv1,WithAlpha(color::kWhite,alpha),Px(5));return true;
}

ImFont* Regular() {
  return g_faces[size_t(assets::Font::kRegular)].high;
}
ImFont* Semibold() {
  return g_faces[size_t(assets::Font::kSemibold)].high;
}
ImFont* Light() {
  return g_faces[size_t(assets::Font::kLight)].high;
}

float S() {
  return g_scale;
}

void SetScale(float scale) {
  g_scale = scale;
}

ImU32 WithAlpha(ImU32 col, float alpha) {
  const float a = float((col >> IM_COL32_A_SHIFT) & 0xFF) * std::clamp(alpha, 0.0f, 1.0f);
  return (col & ~IM_COL32_A_MASK) | (ImU32(a + 0.5f) << IM_COL32_A_SHIFT);
}

ImVec2 Measure(ImFont* font, float size, std::string_view text) {
  // Never ImGui::GetFont(): that is the host's default (e.g. a recomp's own UI font).
  font = Pick(font ? font : Regular(), size);
  return font->CalcTextSizeA(size, FLT_MAX, 0.0f, text.data(), text.data() + text.size());
}

void Text(ImDrawList* dl, ImFont* font, float size, ImVec2 pos, ImU32 col, std::string_view text) {
  font = Pick(font ? font : Regular(), size);
  dl->AddText(font, size, ImVec2(std::floor(pos.x), std::floor(pos.y)), col, text.data(),
              text.data() + text.size());
}

void TextFit(ImDrawList* dl, ImFont* font, float size, ImVec2 pos, ImU32 col,
             std::string_view text, float max_width) {
  if (Measure(font, size, text).x <= max_width) {
    Text(dl, font, size, pos, col, text);
    return;
  }
  std::string clipped(text);
  while (!clipped.empty() && Measure(font, size, clipped + "...").x > max_width) {
    clipped.pop_back();
    // Don't leave half of a UTF-8 sequence behind.
    while (!clipped.empty() && (static_cast<unsigned char>(clipped.back()) & 0xC0) == 0x80) {
      clipped.pop_back();
    }
    if (!clipped.empty() && static_cast<unsigned char>(clipped.back()) >= 0xC0) clipped.pop_back();
  }
  Text(dl, font, size, pos, col, clipped + "...");
}

void TextVertical(ImDrawList* dl, ImFont* font, float size, ImVec2 center, ImU32 col,
                  std::string_view text) {
  const ImVec2 extent = Measure(font, size, text);
  const int first = dl->VtxBuffer.Size;
  Text(dl, font, size, ImVec2(center.x - extent.x * 0.5f, center.y - extent.y * 0.5f), col, text);
  // Turn 90 degrees clockwise about the centre: (x, y) -> (-y, x).
  for (int i = first; i < dl->VtxBuffer.Size; ++i) {
    ImVec2& p = dl->VtxBuffer[i].pos;
    const float dx = p.x - center.x;
    const float dy = p.y - center.y;
    p = ImVec2(center.x - dy, center.y + dx);
  }
}

std::string Upper(std::string_view text) {
  std::string out(text);
  for (char& c : out) {
    if (static_cast<unsigned char>(c) < 0x80) c = char(std::toupper(static_cast<unsigned char>(c)));
  }
  return out;
}

float CapsWidth(ImFont* font, float size, std::string_view text, float spacing) {
  const std::string upper = Upper(text);
  return Measure(font, size, upper).x + spacing * float(std::max<size_t>(upper.size(), 1) - 1);
}

void Caps(ImDrawList* dl, ImFont* font, float size, ImVec2 pos, ImU32 col, std::string_view text,
          float spacing) {
  const std::string upper = Upper(text);
  float x = pos.x;
  size_t i = 0;
  while (i < upper.size()) {
    // Step one UTF-8 character at a time.
    size_t len = 1;
    const unsigned char c = static_cast<unsigned char>(upper[i]);
    if (c >= 0xF0) len = 4;
    else if (c >= 0xE0) len = 3;
    else if (c >= 0xC0) len = 2;
    const std::string_view ch(upper.data() + i, std::min(len, upper.size() - i));
    Text(dl, font, size, ImVec2(x, pos.y), col, ch);
    x += Measure(font, size, ch).x + spacing;
    i += len;
  }
}

void Shadow(ImDrawList* dl, ImVec2 min, ImVec2 max, float rounding, float spread, float alpha) {
  constexpr int kSteps = 8;
  for (int i = kSteps; i >= 1; --i) {
    const float t = float(i) / kSteps;
    const float grow = spread * t;
    const float a = alpha * (1.0f - t) * (1.0f - t) * 0.35f;
    dl->AddRectFilled(ImVec2(min.x - grow, min.y - grow * 0.6f), ImVec2(max.x + grow, max.y + grow),
                      IM_COL32(0, 0, 0, int(a * 255)), rounding + grow);
  }
}

void FaceButton(ImDrawList* dl, ImVec2 center, float radius, char letter) {
  ImU32 col = color::kButtonA;
  switch (letter) {
    case 'B': col = color::kButtonB; break;
    case 'X': col = color::kButtonX; break;
    case 'Y': col = color::kButtonY; break;
    default: break;
  }
  dl->AddCircleFilled(center, radius, col, 32);
  // A soft highlight across the top, as on the 360 buttons.
  dl->AddCircleFilled(ImVec2(center.x, center.y - radius * 0.28f), radius * 0.62f,
                      IM_COL32(255, 255, 255, 34), 32);
  dl->AddCircle(center, radius, IM_COL32(0, 0, 0, 70), 32, std::max(1.0f, radius * 0.08f));
  const char text[2] = {letter, 0};
  const float size = radius * 1.35f;
  const ImVec2 extent = Measure(Semibold(), size, text);
  Text(dl, Semibold(), size, ImVec2(center.x - extent.x * 0.5f, center.y - extent.y * 0.52f),
       color::kWhite, text);
}

void DrawGlyph(ImDrawList* dl, Glyph glyph, ImVec2 c, float s, ImU32 col) {
  const float t = std::max(1.5f, s * 0.08f);  // stroke
  switch (glyph) {
    case Glyph::kBell: {
      const float w = s * 0.62f;
      dl->PathArcTo(ImVec2(c.x, c.y - s * 0.08f), w * 0.5f, kUiPi, 2 * kUiPi, 16);
      dl->PathLineTo(ImVec2(c.x + w * 0.5f, c.y + s * 0.22f));
      dl->PathLineTo(ImVec2(c.x + w * 0.62f, c.y + s * 0.3f));
      dl->PathLineTo(ImVec2(c.x - w * 0.62f, c.y + s * 0.3f));
      dl->PathLineTo(ImVec2(c.x - w * 0.5f, c.y + s * 0.22f));
      dl->PathStroke(col, ImDrawFlags_Closed, t);
      dl->AddCircleFilled(ImVec2(c.x, c.y + s * 0.4f), s * 0.07f, col);
      dl->AddCircleFilled(ImVec2(c.x, c.y - s * 0.42f), s * 0.05f, col);
      break;
    }
    case Glyph::kPeople: {
      for (float dx : {-0.18f, 0.2f}) {
        const ImVec2 head(c.x + dx * s, c.y - s * 0.16f);
        dl->AddCircleFilled(head, s * 0.15f, col, 20);
        dl->PathArcTo(ImVec2(head.x, c.y + s * 0.38f), s * 0.24f, kUiPi, 2 * kUiPi, 16);
        dl->PathFillConvex(col);
      }
      break;
    }
    case Glyph::kAddPerson: {
      const ImVec2 head(c.x - s * 0.1f, c.y - s * 0.16f);
      dl->AddCircleFilled(head, s * 0.16f, col, 20);
      dl->PathArcTo(ImVec2(head.x, c.y + s * 0.4f), s * 0.27f, kUiPi, 2 * kUiPi, 16);
      dl->PathFillConvex(col);
      const ImVec2 p(c.x + s * 0.3f, c.y - s * 0.05f);
      dl->AddLine(ImVec2(p.x - s * 0.13f, p.y), ImVec2(p.x + s * 0.13f, p.y), col, t * 1.3f);
      dl->AddLine(ImVec2(p.x, p.y - s * 0.13f), ImVec2(p.x, p.y + s * 0.13f), col, t * 1.3f);
      break;
    }
    case Glyph::kTrophy: {
      const float w = s * 0.46f;
      dl->PathLineTo(ImVec2(c.x - w * 0.5f, c.y - s * 0.36f));
      dl->PathLineTo(ImVec2(c.x + w * 0.5f, c.y - s * 0.36f));
      dl->PathArcTo(ImVec2(c.x, c.y - s * 0.12f), w * 0.5f, 0.0f, kUiPi, 16);
      dl->PathFillConvex(col);
      dl->AddCircle(ImVec2(c.x - w * 0.55f, c.y - s * 0.2f), s * 0.11f, col, 16, t);
      dl->AddCircle(ImVec2(c.x + w * 0.55f, c.y - s * 0.2f), s * 0.11f, col, 16, t);
      dl->AddRectFilled(ImVec2(c.x - s * 0.05f, c.y + s * 0.1f), ImVec2(c.x + s * 0.05f, c.y + s * 0.28f),
                        col);
      dl->AddRectFilled(ImVec2(c.x - s * 0.2f, c.y + s * 0.28f), ImVec2(c.x + s * 0.2f, c.y + s * 0.38f),
                        col, s * 0.03f);
      break;
    }
    case Glyph::kCrate: {
      const ImVec2 a(c.x - s * 0.36f, c.y - s * 0.32f), b(c.x + s * 0.36f, c.y + s * 0.36f);
      dl->AddRect(a, b, col, s * 0.04f, 0, t);
      dl->AddLine(ImVec2(a.x, a.y + s * 0.2f), ImVec2(b.x, a.y + s * 0.2f), col, t);
      dl->AddLine(ImVec2(a.x, b.y - s * 0.2f), ImVec2(b.x, b.y - s * 0.2f), col, t);
      dl->AddLine(ImVec2(a.x, a.y + s * 0.2f), ImVec2(b.x, b.y - s * 0.2f), col, t);
      break;
    }
    case Glyph::kInvite: {
      const ImVec2 a(c.x - s * 0.4f, c.y - s * 0.26f), b(c.x + s * 0.4f, c.y + s * 0.3f);
      dl->AddRect(a, b, col, s * 0.04f, 0, t);
      dl->AddLine(a, ImVec2(c.x, c.y + s * 0.04f), col, t);
      dl->AddLine(ImVec2(b.x, a.y), ImVec2(c.x, c.y + s * 0.04f), col, t);
      break;
    }
    case Glyph::kInfo: {
      dl->AddCircle(c, s * 0.4f, col, 32, t);
      dl->AddCircleFilled(ImVec2(c.x, c.y - s * 0.18f), s * 0.05f, col);
      dl->AddLine(ImVec2(c.x, c.y - s * 0.04f), ImVec2(c.x, c.y + s * 0.22f), col, t * 1.2f);
      break;
    }
    case Glyph::kCheck: {
      dl->AddPolyline(std::array<ImVec2, 3>{ImVec2(c.x - s * 0.3f, c.y), ImVec2(c.x - s * 0.08f, c.y + s * 0.22f),
                                            ImVec2(c.x + s * 0.32f, c.y - s * 0.24f)}
                          .data(),
                      3, col, 0, t * 1.4f);
      break;
    }
  }
}

void Spinner(ImDrawList* dl, ImVec2 center, float radius, float time, ImU32 col) {
  constexpr int kDots = 8;
  for (int i = 0; i < kDots; ++i) {
    const float a = float(i) / kDots * 2.0f * kUiPi;
    const float phase = std::fmod(time * 1.4f - float(i) / kDots + 1.0f, 1.0f);
    dl->AddCircleFilled(ImVec2(center.x + std::cos(a) * radius, center.y + std::sin(a) * radius),
                        radius * 0.16f, WithAlpha(col, 0.25f + 0.75f * (1.0f - phase)), 12);
  }
}

// On a 24-unit grid, all white: the systems' logos (assets/icons), Windows'
// panes drawn, and iOS by name.
void Image(ImDrawList* dl, ImTextureID tex, ImVec2 min, ImVec2 max, ImU32 tint, float rounding) {
  if (!tex) return;
  if (rounding > 0.0f) {
    dl->AddImageRounded(tex, min, max, ImVec2(0, 0), ImVec2(1, 1), tint, rounding);
  } else {
    dl->AddImage(tex, min, max, ImVec2(0, 0), ImVec2(1, 1), tint);
  }
}

} // namespace rexglue_guide::ui
