// Adapted from SolarCookies/RexLiveless at 885cab97685306890e28e174b33371b2453895a4.
// See README.md for provenance and the host/service adaptation boundaries.
namespace rexglue_guide {
using namespace ui;
void GuideDialog::BladeShadow(ImDrawList* dl, ImVec2 p0, ImVec2 p1, float round, float spread, float a) {
  if (!blurred_) return Shadow(dl, p0, p1, round, spread, a);
  constexpr int kRings = 12;
  const float step = spread / kRings;
  for (int i = 0; i < kRings; ++i) {
    const float d = (float(i) + 0.5f) * step;
    const float t = d / spread;
    const float alpha = a * (1.0f - t) * (1.0f - t) * 0.45f;
    dl->AddRect(ImVec2(p0.x - d, p0.y - d * 0.6f), ImVec2(p1.x + d, p1.y + d), IM_COL32(0, 0, 0, int(alpha * 255)),
                round + d, 0, step + 0.5f);
  }
}

void GuideDialog::DrawGuide(ImDrawList* dl, float a) {
  const float w = Px(820), h = Px(470), strip = Px(52);
  const ImVec2 c(display_.x * 0.5f, display_.y * 0.5f + Px(12) + (1.0f - a) * Px(16));
  const ImVec2 p0(std::floor(c.x - w * 0.5f), std::floor(c.y - h * 0.5f));
  const ImVec2 p1(p0.x + w, p0.y + h);
  const float round = Px(12);
  blade_hits_.clear();

  auto side = [&](int b, int level, bool left) {
    const float inset = Px(9) * float(level);
    const float x_out = left ? p0.x - strip * float(level) : p1.x + strip * float(level);
    // They tuck under the open blade, unless it's see-through: then they
    // stop at its edge, rounded only on the outside.
    const bool see_through = blurred_;
    const float tuck = see_through ? 0.0f : round * 2;
    const ImVec2 b0(left ? x_out : p1.x - tuck, p0.y + inset);
    const ImVec2 b1(left ? p0.x + tuck : x_out, p1.y - inset);
    const ImDrawFlags corners = !see_through ? ImDrawFlags_None
                                : left       ? ImDrawFlags_RoundCornersLeft
                                             : ImDrawFlags_RoundCornersRight;
    // As glass they're frosted panes of their own colour, rounded only on the outside.
    const ImU32 fill = level == 1 ? color::kSideBlade : color::kSideBladeFar;
    const ImDrawFlags outside = left ? ImDrawFlags_RoundCornersLeft : ImDrawFlags_RoundCornersRight;
    if (!GlassPanel(dl, b0, b1, Px(10), fill, 0.62f, a, see_through ? outside : ImDrawFlags_RoundCornersAll)) dl->AddRectFilled(b0, b1, WithAlpha(fill, a), Px(10), corners);
    const float lx = left ? x_out + strip * 0.5f : x_out - strip * 0.5f;
    const std::string label = BladeLabel(b);
    TextVertical(dl, Regular(), Px(26), ImVec2(lx, (b0.y + b1.y) * 0.5f), WithAlpha(color::kSideText, a), label);
    blade_hits_.push_back({b, {ImVec2(left ? x_out : x_out - strip, b0.y), ImVec2(left ? x_out + strip : x_out, b1.y)}});
  };
  for (int b = 0; b < blade_; ++b) side(b, blade_ - b, true);
  for (int b = int(blades_.size()) - 1; b > blade_; --b) side(b, b - blade_, false);

  // Open blade.
  if (!GlassPanel(dl, p0, p1, round, color::kBlade, 0.5f, a)) {
    BladeShadow(dl, p0, p1, round, Px(28), a);
    dl->AddRectFilled(p0, p1, WithAlpha(color::kBlade, a * BladeSeeThrough()), round);
  }

  const ImVec2 s0(p0.x + Px(9), p0.y + Px(9)), s1(p0.x + Px(9) + Px(72), p1.y - Px(9));
  // The strip sits on the blade's glass, so it shows the blade rather than the game.
  if (!GlassPanel(dl, s0, s1, Px(8), color::kBladeStrip, 0.45f, a, 0, false, false)) dl->AddRectFilled(s0, s1, WithAlpha(color::kBladeStrip, a * StripSeeThrough()), Px(8));
  const ImVec2 icon_c((s0.x + s1.x) * 0.5f, s0.y + Px(38));
  DrawBladeIcon(dl, blade_, icon_c, a);
  const std::string label = BladeLabel(blade_);
  TextVertical(dl, Regular(), Px(30), ImVec2(icon_c.x, (icon_c.y + Px(40) + s1.y) * 0.5f),
               WithAlpha(color::kText, a), label);

  const ImVec2 l0(s1.x + Px(12), p0.y + Px(14)), l1(p1.x - Px(14), p1.y - Px(14));
  if(Current().kind==PageKind::kGamerpics)DrawPictureGrid(dl,l0,l1,a);else DrawList(dl, l0, l1, a);

  DrawHeader(dl, p0, p1, a);
  DrawLegend(dl, ImVec2(p0.x + Px(20), p1.y + Px(34)), a);
  DrawDisclaimer(dl, p0, p1, a);
}

void GuideDialog::DrawRing(ImDrawList* dl, ImVec2 c, float a, int lit_player, float radius, float width) {
  constexpr int kQuarterOfPlayer[4] = {0, 1, 3, 2};
  const int lit_quarter = lit_player >= 0 && lit_player < 4 ? kQuarterOfPlayer[lit_player] : -1;
  const float gap = 0.2f + width / radius;  // radians between quarters' centrelines
  for (int q = 0; q < 4; ++q) {
    const float start = -kPi + q * kPi * 0.5f + gap * 0.5f;
    const float end = start + kPi * 0.5f - gap;
    const ImU32 seg = WithAlpha(q == lit_quarter ? color::kGreenLight : color::kText, a);
    dl->PathArcTo(c, radius, start, end, 24);
    dl->PathStroke(seg, 0, width);
    for (float t : {start, end}) {
      dl->AddCircleFilled(ImVec2(c.x + std::cos(t) * radius, c.y + std::sin(t) * radius), width * 0.5f, seg, 12);
    }
  }
}

void GuideDialog::DrawPictureGrid(ImDrawList* dl,ImVec2 p0,ImVec2 p1,float a){
  Text(dl,Semibold(),Px(24),p0,WithAlpha(color::kText,a),"Choose Guide Picture");
  TextFit(dl,Regular(),Px(16),{p0.x,p0.y+Px(30)},WithAlpha(color::kTextDim,a),
      picture_import_?"Opening your local picture...":picture_error_.empty()?"Saved on this PC only; does not change your xb.live picture.":picture_error_,p1.x-p0.x);
  list_.row_hits.assign(10,{});const float step=Px(108),size=Px(92);
  const float left=(p0.x+p1.x-step*3+Px(16))*.5f,top=p0.y+Px(64);
  for(int i=0;i<9;++i){
    const ImVec2 lo(left+(i%3)*step,top+(i/3)*step),hi(lo.x+size,lo.y+size);
    if(i==Current().selected)dl->AddRect({lo.x-Px(4),lo.y-Px(4)},{hi.x+Px(4),hi.y+Px(4)},WithAlpha(color::kGreenLight,a),Px(5),0,Px(3));
    if(!Gamerpic(dl,i,lo,hi,a)){dl->AddRectFilled(lo,hi,WithAlpha(color::kBladeStrip,a));Text(dl,Regular(),Px(18),lo,WithAlpha(color::kText,a),std::to_string(i+1));}
    list_.row_hits[i]={lo,hi};
  }
  const ImVec2 lo(left,top+Px(324)),hi(left+Px(308),top+Px(366));
  dl->AddRectFilled(lo,hi,WithAlpha(Current().selected==9?color::kGreen:color::kRow,a),Px(5));
  Text(dl,Semibold(),Px(21),{lo.x+Px(18),lo.y+Px(8)},WithAlpha(color::kText,a),"Choose custom...");
  list_.row_hits[9]={lo,hi};
}

void GuideDialog::DrawHeader(ImDrawList* dl, ImVec2 p0, ImVec2 p1, float a) {
  // Gamerpic above the blade.
  const ImVec2 pic_c((p0.x + p1.x) * 0.5f, p0.y - Px(48));
  const float r = Px(30);
  dl->AddCircleFilled(pic_c, r + Px(3), WithAlpha(IM_COL32(255, 255, 255, 230), a), 48);
  dl->AddCircleFilled(pic_c, r, WithAlpha(IM_COL32(90, 100, 115, 255), a), 48);
  const ImVec2 lo{pic_c.x-r,pic_c.y-r},hi{pic_c.x+r,pic_c.y+r};
  const uint64_t custom=picture_==9&&!custom_picture_.empty()?TrialGuidePictureTexture(custom_picture_.data(),custom_picture_.size(),picture_revision_):0;
  if(custom)CircleImage(dl,ImTextureID(custom),lo,hi,{0,0},{1,1},a);
  else if(!Gamerpic(dl,picture_,lo,hi,a,true))
    DrawGlyph(dl, Glyph::kPeople, pic_c, Px(40), WithAlpha(color::kText, a));
  // Clock.
  const std::string clock = Clock();
  const ImVec2 cs = Measure(Regular(), Px(26), clock);
  Text(dl, Regular(), Px(26), ImVec2(p1.x - cs.x - Px(4), p0.y - Px(48) - cs.y * 0.5f), WithAlpha(color::kText, a), clock);
}

float GuideDialog::DrawHints(ImDrawList* dl, ImVec2 pos, const std::vector<LegendHint>& hints, float a) {
  float x = pos.x;
  const float y = pos.y;
  for (const LegendHint& h : hints) {
    if (pad_) {
      FaceButton(dl, ImVec2(x + Px(12), y), Px(12), h.button);
      x += Px(30);
    } else {
      const ImVec2 ks = Measure(Semibold(), Px(14), h.key);
      dl->AddRect(ImVec2(x, y - Px(12)), ImVec2(x + ks.x + Px(14), y + Px(12)), WithAlpha(color::kText, a), Px(4), 0, Px(1.5f));
      Text(dl, Semibold(), Px(14), ImVec2(x + Px(7), y - ks.y * 0.5f), WithAlpha(color::kText, a), h.key);
      x += ks.x + Px(22);
    }
    Caps(dl, Semibold(), Px(14), ImVec2(x, y - Px(8)), WithAlpha(color::kText, a), h.label, Px(1.2f));
    x += CapsWidth(Semibold(), Px(14), h.label, Px(1.2f)) + Px(30);
  }
  return x;
}

void GuideDialog::DrawSignIn(ImDrawList* dl, float a) {
  const float w = Px(720), h = Px(470);
  const ImVec2 c(display_.x * 0.5f, display_.y * 0.5f + (1.0f - a) * Px(16));
  const ImVec2 p0(std::floor(c.x - w * 0.5f), std::floor(c.y - h * 0.5f)), p1(p0.x + w, p0.y + h);
  if (!GlassPanel(dl, p0, p1, Px(12), color::kBlade, 0.5f, a)) {
    BladeShadow(dl, p0, p1, Px(12), Px(28), a);
    dl->AddRectFilled(p0, p1, WithAlpha(color::kBlade, a * BladeSeeThrough()), Px(12));
  }

  const ImVec2 s0(p0.x + Px(9), p0.y + Px(9)), s1(p0.x + Px(81), p1.y - Px(9));
  if (!GlassPanel(dl, s0, s1, Px(8), color::kBladeStrip, 0.45f, a, 0, false, false)) dl->AddRectFilled(s0, s1, WithAlpha(color::kBladeStrip, a * StripSeeThrough()), Px(8));
  const ImVec2 icon_c((s0.x + s1.x) * 0.5f, s0.y + Px(38));
  // The player signing in, lit on the ring.
  DrawRing(dl, icon_c, a, true);
  TextVertical(dl, Regular(), Px(30), ImVec2(icon_c.x, (icon_c.y + Px(40) + s1.y) * 0.5f), WithAlpha(color::kText, a),
               "Sign In");
  const ImVec2 l0(s1.x + Px(12), p0.y + Px(14)), l1(p1.x - Px(14), p1.y - Px(14));
  // Title over the list on the root page.
  if (signin_stack_.size() == 1) {
    Text(dl, Light(), Px(34), ImVec2(l0.x + Px(14), l0.y), WithAlpha(color::kText, a), "XB Online");
    Text(dl, Regular(), Px(19), ImVec2(l0.x + Px(16), l0.y + Px(44)), WithAlpha(color::kTextDim, a),
         "Your friends, messages and invitations in Darkwatch.");
    DrawList(dl, ImVec2(l0.x, l0.y + Px(84)), l1, a);
  } else {
    DrawList(dl, l0, l1, a);
  }
  DrawLegend(dl, ImVec2(p0.x + Px(20), p1.y + Px(34)), a);
  DrawDisclaimer(dl, p0, p1, a);
}

}
