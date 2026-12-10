// Adapted from SolarCookies/RexLiveless at 885cab97685306890e28e174b33371b2453895a4.
// See README.md for provenance and the host/service adaptation boundaries.
namespace rexglue_guide {

using namespace ui;


namespace {

// Small caps no wider than max_width, cut short with "..." if need be.
std::string FitCaps(std::string text, float max_width) {
  if (CapsWidth(Semibold(), Px(14), text, Px(1.2f)) <= max_width) return text;
  while (text.size() > 1 && CapsWidth(Semibold(), Px(14), text + "...", Px(1.2f)) > max_width) {
    text.pop_back();
    while (!text.empty() && (static_cast<unsigned char>(text.back()) & 0xC0) == 0x80) text.pop_back();  // whole UTF-8 characters
  }
  return text + "...";
}

}  // namespace

void GuideDialog::DrawList(ImDrawList* dl, ImVec2 l0, ImVec2 l1, float a) {
  DrawList(dl, list_, Stack(), l0, l1, a, slide_);
}

float GuideDialog::RowHeight(const Row& row, float width) const {
  if (row.header) return Px(44);
  if (!row.text.empty()) return Regular()->CalcTextSizeA(Px(22), FLT_MAX, width - Px(36), row.text.c_str()).y + Px(14);
  if (row.picture_aspect > 0.0f) {
    const float h = (width - Px(36)) / row.picture_aspect;
    return (row.picture_height > 0.0f ? std::min(h, Px(row.picture_height)) : h) + Px(12);
  }
  if (row.progress) return Px(76);
  return row.sub.empty() ? Px(56) : Px(72);
}

void GuideDialog::DrawList(ImDrawList* dl, ListView& v, std::vector<Page>& stack, ImVec2 l0, ImVec2 l1, float a,
                           float slide) {
  Page& page = stack.back();
  v.row_hits.clear();
  v.slider_hits.clear();
  v.inner_hits.clear();

  v.scroll_bar = {};  // (a grid or gallery page has none)
  // Pictures download only once the page stops moving (a list scrolled
  // through would want each row's on the way); until then, what's here.
  if (ImGui::GetIO().MouseWheel != 0.0f) last_wheel_ = time_;
  allow_downloads_ = true;
  const float slide_x = slide * Px(60);
  const float ca = a * (1.0f - std::min(1.0f, std::abs(slide)) * 0.9f);
  dl->PushClipRect(l0, l1, true);

  float y = l0.y;
  if (stack.size() > 1) {
    Text(dl, Light(), Px(30), ImVec2(l0.x + Px(14) + slide_x, y), WithAlpha(color::kText, ca), page.title);
    y += Px(46);
  }
  // Row heights, then scroll so the selection stays in view. Lists rows share
  // what the others leave of the view.
  const float view = l1.y - y;
  std::vector<float> heights;
  float fixed = 0.0f;
  int fills = 0;
  for (const Row& r : v.rows) {
    heights.push_back(r.lists ? 0.0f : RowHeight(r, l1.x - l0.x));
    fixed += heights.back();
    fills += r.lists ? 1 : 0;
  }
  float total = fixed;
  for (size_t i = 0; i < v.rows.size(); ++i) {
    if (!v.rows[i].lists) continue;
    heights[i] = std::max(Px(260), (view - fixed) / float(fills));
    total += heights[i];
  }
  float sel_top = 0.0f;
  for (int i = 0; i < page.selected && i < int(heights.size()); ++i) sel_top += heights[i];
  const float sel_h = page.selected < int(heights.size()) ? heights[page.selected] : 0.0f;
  float follow = page.scroll;
  if (sel_top < follow) follow = sel_top;
  if (sel_top + sel_h > follow + view) follow = sel_top + sel_h - view;
  const float target = ScrollTowards(page, follow, total - view);
  allow_downloads_ = !v.dragging_scroll && time_ - last_wheel_ > 0.25f && std::abs(target - page.scroll) < Px(4);
  if (page.free_scroll && !heights.empty() && (sel_top < target - 1.0f || sel_top + sel_h > target + view + 1.0f)) {
    // Scrolled off by the mouse: the selection moves to the nearest row on
    // screen, so pad and keys go on from what's shown.
    float top = 0.0f;
    int first = -1, last = -1;
    for (int i = 0; i < int(heights.size()); ++i) {
      if (v.rows[size_t(i)].Selectable() && top >= target - 1.0f && top + heights[i] <= target + view + 1.0f) {
        if (first < 0) first = i;
        last = i;
      }
      top += heights[i];
    }
    if (first >= 0) page.selected = sel_top < target ? first : last;
  }

  // Rows scroll under the page's title and header, not over them.
  dl->PushClipRect(ImVec2(l0.x, y), l1, true);
  float ry = y - page.scroll;
  for (size_t i = 0; i < v.rows.size(); ++i) {
    const Row& row = v.rows[i];
    const ImVec2 r0(l0.x + slide_x, ry), r1(l1.x + slide_x, ry + heights[i] - Px(2));
    v.row_hits.push_back({ImVec2(r0.x, std::max(r0.y, y)), ImVec2(r1.x, std::min(r1.y, l1.y))});
    std::pair<ImVec2, ImVec2> slider{};
    DrawRow(dl, row, r0, r1, int(i) == page.selected, ca, &slider);
    v.slider_hits.push_back(slider);
    ry += heights[i];
  }
  v.scroll_bar = {};
  if (total > view) {
    // Scroll bar: its knob is dragged with the mouse (HandleInput), the track
    // clicked to jump.
    const float bar_w = Px(8);
    const float bar_h = std::max(Px(40), view * view / total);
    const float bar_y = y + (view - bar_h) * std::clamp(page.scroll / (total - view), 0.0f, 1.0f);
    const ImVec2 t0(l1.x - bar_w, y), t1(l1.x, l1.y);
    v.scroll_bar = {.hit0 = ImVec2(t0.x - Px(14), t0.y), .hit1 = ImVec2(t1.x + Px(6), t1.y), .top = y,
                   .bottom = l1.y, .knob_y = bar_y, .knob_h = bar_h, .max = total - view, .shown = true};
    const bool hot = v.dragging_scroll || ImGui::IsMouseHoveringRect(v.scroll_bar.hit0, v.scroll_bar.hit1, false);
    dl->AddRectFilled(t0, t1, WithAlpha(IM_COL32(0, 0, 0, 40), ca), bar_w * 0.5f);
    dl->AddRectFilled(ImVec2(t0.x, bar_y), ImVec2(t1.x, bar_y + bar_h),
                      WithAlpha(hot ? color::kGreenLight : color::kTextDim, ca * (hot ? 1.0f : 0.7f)), bar_w * 0.5f);

  }
  dl->PopClipRect();
  dl->PopClipRect();
}

void GuideDialog::DrawRow(ImDrawList* dl, const Row& row, ImVec2 r0, ImVec2 r1, bool selected, float a,
                          std::pair<ImVec2, ImVec2>* slider) {
  // Rows that aren't picked.
  if (row.header) {
    Caps(dl, Semibold(), Px(14), ImVec2(r0.x + Px(18), r1.y - Px(24)), WithAlpha(color::kTextDim, a), row.label, Px(1.2f));
    return;
  }
  if (!row.text.empty()) {
    dl->AddText(Regular(), Px(22), ImVec2(r0.x + Px(18), r0.y + Px(6)), WithAlpha(row.text_color.value_or(color::kTextDim), a),
                row.text.c_str(), nullptr, r1.x - r0.x - Px(36));
    return;
  }
  if (row.picture_aspect > 0.0f) {
    // As big as fits, keeping its shape, in the middle.
    const float w = r1.x - r0.x - Px(36), h = r1.y - r0.y - Px(10);
    const float pw = std::min(w, h * row.picture_aspect), ph = pw / row.picture_aspect;
    const ImVec2 i0(std::floor(r0.x + Px(18) + (w - pw) * 0.5f), r0.y + Px(4)), i1(i0.x + pw, i0.y + ph);
    if (row.picture) Image(dl, row.picture, i0, i1, WithAlpha(color::kWhite, a), Px(6));
    else dl->AddRectFilled(i0, i1, WithAlpha(IM_COL32(0, 0, 0, 90), a), Px(6));
    return;
  }
  if (row.progress) {
    const float x0 = r0.x + Px(18), x1 = r1.x - Px(18);
    float label_w = x1 - x0;
    if (!row.detail.empty()) {
      const std::string detail = FitCaps(row.detail, (x1 - x0) * 0.5f);
      const float dw = CapsWidth(Semibold(), Px(14), detail, Px(1.2f));
      Caps(dl, Semibold(), Px(14), ImVec2(x1 - dw, r0.y + Px(18)), WithAlpha(color::kTextDim, a), detail, Px(1.2f));
      label_w -= dw + Px(18);
    }
    TextFit(dl, Regular(), Px(26), ImVec2(x0, r0.y + Px(8)), WithAlpha(color::kText, a), row.label, label_w);
    // The track, and how much is done along it; unknown, a quarter of it sweeping across.
    const float bh = Px(10), by = r1.y - Px(24);
    dl->AddRectFilled(ImVec2(x0, by), ImVec2(x1, by + bh), WithAlpha(color::kTextDim, a * 0.35f), bh * 0.5f);
    float f0 = 0.0f, f1 = std::clamp(*row.progress, 0.0f, 1.0f);
    if (*row.progress < 0.0f) {
      const float sweep = std::fmod(time_ * 0.6f, 1.0f) * 1.25f - 0.25f;
      f0 = std::max(sweep, 0.0f);
      f1 = std::min(sweep + 0.25f, 1.0f);
    }
    if (f1 > f0) dl->AddRectFilled(ImVec2(x0 + (x1 - x0) * f0, by), ImVec2(x0 + (x1 - x0) * f1, by + bh), WithAlpha(color::kGreen, a), bh * 0.5f);
    return;
  }
  if (selected) {
    dl->AddRectFilled(r0, r1, WithAlpha(color::kGreen, a), Px(6));
    dl->AddRectFilledMultiColor(r0, ImVec2(r1.x, (r0.y + r1.y) * 0.5f), WithAlpha(IM_COL32(255, 255, 255, 26), a),
                                WithAlpha(IM_COL32(255, 255, 255, 26), a), 0, 0);
  }
  const ImU32 text = WithAlpha(row.disabled ? color::kTextDim : color::kText, a);
  const ImU32 dim = WithAlpha(selected ? color::kSelectedSub : color::kTextDim, a);
  float x = r0.x + Px(18);
  const float h = r1.y - r0.y;
  const float cy = (r0.y + r1.y) * 0.5f;

  if (row.swatch) {
    const float s = Px(30);
    dl->AddRectFilled(ImVec2(x, cy - s * 0.5f), ImVec2(x + s, cy + s * 0.5f), WithAlpha(*row.swatch, a), Px(6));
    dl->AddRect(ImVec2(x, cy - s * 0.5f), ImVec2(x + s, cy + s * 0.5f), WithAlpha(IM_COL32(255, 255, 255, 90), a),
                Px(6), 0, Px(1.5f));
    x += s + Px(16);
  }
  // Right side: avatars, glyph, detail.
  float right = r1.x - Px(18);
  if (row.slider) {
    // Track, the filled part, and a knob at the value.
    const float w = Px(220), bh = Px(8);
    const ImVec2 b0(right - w, cy - bh * 0.5f), b1(right, cy + bh * 0.5f);
    const ImU32 fill = WithAlpha(selected ? color::kWhite : color::kGreen, a);
    dl->AddRectFilled(b0, b1, WithAlpha(selected ? color::kWhite : color::kTextDim, a * 0.35f), bh * 0.5f);
    const float fx = b0.x + w * std::clamp(*row.slider, 0.0f, 1.0f);
    dl->AddRectFilled(b0, ImVec2(fx, b1.y), fill, bh * 0.5f);
    dl->AddCircleFilled(ImVec2(fx, cy), Px(11), fill, 20);
    if (slider) *slider = {ImVec2(b0.x - Px(12), r0.y), ImVec2(b1.x + Px(12), r1.y)};
    right -= w + Px(28);
  }
  if (row.toggle) {
    // A switch: the knob to the right and the track filled when it's on.
    const bool on = *row.toggle;
    const float tw = Px(56), th = Px(30);
    const ImVec2 t0(right - tw, cy - th * 0.5f), t1(right, cy + th * 0.5f);
    const ImU32 track = selected ? color::kWhite : on ? color::kGreen : color::kTextDim;
    dl->AddRectFilled(t0, t1, WithAlpha(track, a * (on ? 1.0f : 0.35f)), th * 0.5f);
    const ImVec2 knob(on ? t1.x - th * 0.5f : t0.x + th * 0.5f, cy);
    dl->AddCircleFilled(knob, th * 0.5f - Px(4), WithAlpha(on && selected ? color::kGreen : color::kWhite, a), 20);
    right -= tw + Px(18);
  }
  if (row.glyph) {
    DrawGlyph(dl, *row.glyph, ImVec2(right - Px(16), cy), Px(32), text);
    right -= Px(44);
  }
  if (row.unread) {
    dl->AddCircleFilled(ImVec2(right - Px(6), cy), Px(5), WithAlpha(selected ? color::kWhite : color::kGreenLight, a));
    right -= Px(20);
  }
  if (!row.detail.empty()) {
    // (At most half the row, so the label shows.)
    const float arrow = Px(6);
    const std::string detail = FitCaps(row.detail, (r1.x - r0.x) * 0.5f);
    const float dw = CapsWidth(Semibold(), Px(14), detail, Px(1.2f));
    if (row.step) {
      // Arrows either side: left and right change it.
      const ImU32 col = WithAlpha(selected ? color::kWhite : color::kTextDim, a);
      dl->AddTriangleFilled(ImVec2(right - arrow, cy - arrow), ImVec2(right - arrow, cy + arrow), ImVec2(right, cy), col);
      right -= arrow + Px(10);
      const float lx = right - dw - Px(10);
      dl->AddTriangleFilled(ImVec2(lx, cy - arrow), ImVec2(lx, cy + arrow), ImVec2(lx - arrow, cy), col);
    }
    Caps(dl, Semibold(), Px(14), ImVec2(right - dw, cy - Px(8)), dim, detail, Px(1.2f));
    right -= dw + Px(18) + (row.step ? arrow + Px(10) : 0.0f);
  }

  const float max_w = right - x;
  if (row.sub.empty()) {
    TextFit(dl, Regular(), Px(30), ImVec2(x, cy - Px(19)), text, row.label, max_w);
  } else {
    TextFit(dl, Regular(), Px(27), ImVec2(x, r0.y + h * 0.5f - Px(29)), text, row.label, max_w);
    TextFit(dl, Regular(), Px(19), ImVec2(x, r0.y + h * 0.5f + Px(4)), dim, row.sub, max_w);
  }
}


} // namespace rexglue_guide
