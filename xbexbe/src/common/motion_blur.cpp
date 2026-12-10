#include "cpu/x86_ops.h"
#include "graphics_view.h"

X86_EXTERN_FUNC(__imp__sub_001F9C7F);

// MotionBlur's render virtual (vtable 0x43D214 + 0x18) blends the previous
// framebuffer. Its update/destructor remain native, so timers and ownership
// survive toggling. ScreenGlow and the other post effects have separate draws.
X86_FUNC(sub_001F9C7F) {
    if (!darkwatch::view::Snapshot().motion_blur) {
        ctx.esp += 8; // Native thiscall ret 4: return address and camera argument.
        return;
    }
    __imp__sub_001F9C7F(ctx, base);
}
