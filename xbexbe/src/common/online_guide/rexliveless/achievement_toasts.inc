// Adapted from pinned RexLiveless guide_popups.cpp; achievement glyph and Guide link only.
namespace rexglue_guide {
using namespace ui;
void GuideDialog::DrawToasts(ImDrawList* dl, float dt) {
  TrialOnlineToastBounds(false);
  if (toasts_.empty()) return;
  Toast& t = toasts_.front();
  t.t += dt;
  if (t.t >= kToastTime) {
    toasts_.pop_front();
    return;
  }
  const float in = Ease(t.t / 0.3f);
  const float out = 1.0f - std::clamp((t.t - (kToastTime - 0.4f)) / 0.4f, 0.0f, 1.0f);
  const float a = in * out;
  const float h = Px(76);
  const float text_w = std::max(Measure(Semibold(), Px(24), t.line1).x, Measure(Regular(), Px(20), t.line2).x);
  const float w = std::min(display_.x-Px(24),std::max(Px(420), text_w + h + Px(48)));
  const ImVec2 p0(std::floor((display_.x - w) * 0.5f), std::floor(display_.y - Px(150) + (1.0f - in) * Px(30)));
  const ImVec2 p1(p0.x + w, p0.y + h);
  if (!GlassPanel(dl, p0, p1, h * 0.5f, color::kPopup, 0.6f, a)) {
    Shadow(dl, p0, p1, h * 0.5f, Px(20), a);
    dl->AddRectFilled(p0, p1, WithAlpha(color::kPopup, a), h * 0.5f);
    dl->AddRect(p0, p1, WithAlpha(IM_COL32(255, 255, 255, 30), a), h * 0.5f, 0, Px(1.5f));
  }
  const ImVec2 ic(p0.x + h * 0.5f, p0.y + h * 0.5f);
  const float r = h * 0.5f - Px(9);
  if (t.ring_player >= 0) {
    // A sign-in: the Ring of Light around the gamerpic, the player's quarter lit.
    DrawRing(dl, ic, a, t.ring_player, r + Px(4), Px(3.5f));
  } else {
    dl->AddCircleFilled(ic, r + Px(3), WithAlpha(color::kGreen, a), 40);
  }
  dl->AddCircleFilled(ic, r, WithAlpha(IM_COL32(40, 48, 58, 255), a), 40);
  DrawGlyph(dl, t.glyph.value_or(Glyph::kTrophy), ic, r * 1.3f, WithAlpha(color::kText, a));
  const auto origin=ImGui::GetMainViewport()->Pos;
  TrialOnlineToastBounds(true,p0.x-origin.x,p0.y-origin.y,p1.x-origin.x,p1.y-origin.y);
  dl->PushClipRect({p0.x+h,p0.y},{p1.x-Px(16),p1.y},true);
  Text(dl, Semibold(), Px(24), ImVec2(p0.x + h + Px(8), p0.y + Px(10)), WithAlpha(color::kText, a), t.line1);
  Text(dl, Regular(), Px(20), ImVec2(p0.x + h + Px(8), p0.y + Px(40)), WithAlpha(color::kTextDim, a), t.line2);
  dl->PopClipRect();
}

}
