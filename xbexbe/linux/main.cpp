#include "native_renderer.h"
#include <SDL3/SDL.h>
#include <SDL3/SDL_vulkan.h>
#include <openssl/sha.h>
#include <imgui.h>
#include <backends/imgui_impl_sdl3.h>
#include <backends/imgui_impl_vulkan.h>
#include "app/app.h"
#include "app/platform.h"
#include "common/controls.h"
#include "common/online_notifications.h"
#include "core/input.h"
#include "core/log.h"
#include "kernel/kernel.h"
#include "image_symbols.h"
#include <atomic>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <optional>
#include <string>
#include <string_view>
#include <thread>

namespace app {
namespace {
SDL_Window* window;
int instance;
std::atomic<bool> menuPointer{}, applyDisplay{};
std::atomic<platform::Size> drawable{}, desktop{};
std::once_flag firstFrame;
// UiLock protects these requests between the GPU worker and SDL's main loop.
bool refreshUi = true;
decltype(ImGuiPlatformIO::Platform_SetImeDataFn) sdlIme;
std::optional<ImGuiPlatformImeData> pendingIme;
std::optional<std::string> pendingCopy;
std::string paste;

bool Fail(const char* message) {
    LOGE("%s", message);
    std::fprintf(stderr, "Darkwatch: %s\n", message);
    logx::Flush();
    return false;
}
void RefreshDisplay() {
    int width = 0, height = 0;
    if (SDL_GetWindowSizeInPixels(window, &width, &height) && width > 0 && height > 0)
        drawable.store({uint32_t(width), uint32_t(height)});
    auto* mode = SDL_GetDesktopDisplayMode(SDL_GetDisplayForWindow(window));
    desktop.store(mode ? platform::Size{uint32_t(mode->w), uint32_t(mode->h)} : drawable.load());
    InvalidateOutput();
}
void SetDisplay() {
    const auto s = Snapshot();
    const bool full = s.display_mode != DisplayMode::Windowed;
    SDL_DisplayMode requested{};
    const auto display = SDL_GetDisplayForWindow(window);
    bool exclusive = s.display_mode == DisplayMode::Fullscreen && s.width && s.height &&
        SDL_GetClosestFullscreenDisplayMode(display, s.width, s.height, 0, true, &requested);
    if (!SDL_SetWindowFullscreenMode(window, exclusive ? &requested : nullptr) ||
        !SDL_SetWindowFullscreen(window, full))
        LOGE("display: %s", SDL_GetError());
    if (!full && !SDL_SetWindowSize(window, s.width ? int(s.width) : 1280, s.height ? int(s.height) : 720))
        LOGE("window size: %s", SDL_GetError());
    SDL_SyncWindow(window);
    RefreshDisplay();
}
void SyncInput() {
    std::lock_guard lock(UiLock());
    if (pendingIme) {
        sdlIme(ImGui::GetCurrentContext(), ImGui::GetMainViewport(), &*pendingIme);
        pendingIme.reset();
    }
    if (pendingCopy) {
        if (!SDL_SetClipboardText(pendingCopy->c_str())) LOGE("clipboard: %s", SDL_GetError());
        pendingCopy.reset();
    }
    if (refreshUi) {
        ImGui_ImplSDL3_NewFrame();
        refreshUi = false;
    }
    const auto& io = ImGui::GetIO();
    if (!io.WantTextInput || !(SDL_GetWindowFlags(window) & SDL_WINDOW_INPUT_FOCUS)) paste.clear();
    auto flags = SDL_GetWindowFlags(window);
    bool focus = (flags & SDL_WINDOW_INPUT_FOCUS) && !(flags & (SDL_WINDOW_MINIMIZED | SDL_WINDOW_HIDDEN));
    bool active = focus && !io.WantCaptureKeyboard && !io.WantCaptureMouse;
    input::SetForeground(focus);
    input::SetActive(active);
    bool relative = active && !menuPointer.load();
    if (SDL_GetWindowRelativeMouseMode(window) != relative)
        SDL_SetWindowRelativeMouseMode(window, relative);
    bool hidden = active || (focus && (io.MouseDrawCursor || menuPointer.load()));
    if (hidden == SDL_CursorVisible()) hidden ? SDL_HideCursor() : SDL_ShowCursor();
}
bool OpenWindow() {
    if (!SDL_Init(SDL_INIT_VIDEO | SDL_INIT_EVENTS)) return Fail(SDL_GetError());
    const auto* mode = SDL_GetDesktopDisplayMode(SDL_GetPrimaryDisplay());
    const bool fit = mode && Snapshot().display_mode != DisplayMode::Windowed;
    window = SDL_CreateWindow("Darkwatch: Darker Edition", fit ? mode->w : 1280, fit ? mode->h : 720,
                              SDL_WINDOW_VULKAN | SDL_WINDOW_RESIZABLE);
    if (!window) return Fail(SDL_GetError());
    SetDisplay();
    uint32_t count = 0;
    const char* const* extensions = SDL_Vulkan_GetInstanceExtensions(&count);
    if (!extensions || !count) return Fail(SDL_GetError());
    gpu::SetVulkanInstanceExtensions(extensions, count);
    VkInstance vk = gpu::VulkanInstance();
    if (!vk) return Fail("Vulkan instance creation failed.");
    VkSurfaceKHR surface{};
    if (!SDL_Vulkan_CreateSurface(window, vk, nullptr, &surface)) return Fail(SDL_GetError());
    gpu::SetVulkanSurface(vk, surface);
    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    auto& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.ConfigFlags |= ImGuiConfigFlags_NavEnableKeyboard | ImGuiConfigFlags_NavEnableGamepad | ImGuiConfigFlags_NoMouseCursorChange;
    if (!ImGui_ImplSDL3_InitForVulkan(window)) return Fail("SDL UI initialization failed.");
    // ImGui invokes these hooks during rendering. Never synchronously wait on
    // SDL from that thread while holding UiLock. This title has one viewport.
    auto& platform = ImGui::GetPlatformIO();
    sdlIme = platform.Platform_SetImeDataFn;
    if (sdlIme) platform.Platform_SetImeDataFn = [](ImGuiContext*, ImGuiViewport*, ImGuiPlatformImeData* data) {
        pendingIme = *data;
    };
    platform.Platform_SetClipboardTextFn = [](ImGuiContext*, const char* text) { pendingCopy = text; };
    platform.Platform_GetClipboardTextFn = [](ImGuiContext*) { return paste.c_str(); };
    ImGui_ImplSDL3_SetGamepadMode(ImGui_ImplSDL3_GamepadMode_Manual, nullptr, 0);
    input::Init();
    SyncInput();
    if (kGame.window) kGame.window(window);
    return true;
}
void Dispatch(const SDL_Event& e) {
    if (e.type == SDL_EVENT_QUIT || e.type == SDL_EVENT_WINDOW_CLOSE_REQUESTED) kernel::Shutdown(0);
    if (e.type == SDL_EVENT_WINDOW_PIXEL_SIZE_CHANGED || e.type == SDL_EVENT_WINDOW_DISPLAY_CHANGED)
        RefreshDisplay();
    std::lock_guard lock(UiLock());
    // Fetch only on an explicit paste gesture, on the thread owning the window.
    if (e.type == SDL_EVENT_KEY_DOWN && !e.key.repeat && ImGui::GetIO().WantTextInput &&
        ((e.key.key == SDLK_V && (e.key.mod & SDL_KMOD_CTRL)) ||
         (e.key.key == SDLK_INSERT && (e.key.mod & SDL_KMOD_SHIFT)))) {
        char* text = SDL_GetClipboardText();
        paste = text ? text : "";
        SDL_free(text);
    }
    ImGui_ImplSDL3_ProcessEvent(&e);
    if (!darkwatch::OnlineEvent(window, e)) darkwatch::ControlsEvent(window, e);
}
}

void BeginRendererUiFrame() {
    // The presentation clock can run faster or slower than SDL polling.
    // Request one platform refresh, keeping the render thread nonblocking.
    using Clock = std::chrono::steady_clock;
    static auto previous = Clock::now() - std::chrono::milliseconds(16);
    const auto now = Clock::now();
    if (now > previous) ImGui::GetIO().DeltaTime = std::chrono::duration<float>(now - previous).count();
    previous = now;
    refreshUi = true;
}
bool InitVulkanUi(const gpu::VulkanHandles& h) {
    std::lock_guard lock(UiLock());
    if (!h.device || !h.renderPass || !h.descriptorPool || h.imageCount < 2)
        return Fail("Vulkan did not provide a usable swapchain.");
    ImGui_ImplVulkan_InitInfo info{};
    info.Instance = h.instance;
    info.PhysicalDevice = h.physicalDevice;
    info.Device = h.device;
    info.QueueFamily = h.graphicsQueueFamily;
    info.Queue = h.graphicsQueue;
    info.PipelineCache = h.pipelineCache;
    info.DescriptorPool = h.descriptorPool;
    info.RenderPass = h.renderPass;
    info.MinImageCount = h.minImageCount;
    info.ImageCount = h.imageCount;
    info.MSAASamples = h.msaaSamples;
    return ImGui_ImplVulkan_Init(&info) || Fail("Vulkan UI initialization failed.");
}
platform::Size platform::ClientSize() { return drawable.load(); }
platform::Size platform::DesktopSize() { return desktop.load(); }
// The title owns projection and Hor+ corrections, the backend scales pixels only.
float HostAspect() { return 0.f; }
std::recursive_mutex& UiLock() { static std::recursive_mutex mutex; return mutex; }
void* Window() { return window; }
void SetMenuPointer(bool enabled) {
    menuPointer.store(enabled);
    input::SetMenuMode(enabled);
}
void ApplyDisplay() { applyDisplay.store(true); }
void SplashFirstFrame() { std::call_once(firstFrame, [] { LOGR("First guest swap"); }); }
// Linux relaunch uses execv in-place, so no old window waits for a handover.
bool HandingOver() { return false; }
void FinishHandover() {}
bool PreparingShaders() { return false; } // Vulkan caches shaders on demand.
[[noreturn]] void FinishPreparation(int code) { std::_Exit(code); }
int Instance() { return instance; }
std::filesystem::path ExeDir() { return std::filesystem::current_path(); }
void Pace() {
    using namespace std::chrono;
    thread_local auto next = steady_clock::now();
    auto now = steady_clock::now();
    if (auto cap = Snapshot().fps_cap) {
        auto period = nanoseconds(1000000000ull / cap);
        next += period;
        if (next < now - period) next = now;
        std::this_thread::sleep_until(next);
    } else next = now;
    input::AdvanceFrame(duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count());
}

bool FindGame(GameFiles& game) {
    game.dir = ExeDir() / "assets";
    std::ifstream file(game.dir / IMAGE_XBE, std::ios::binary | std::ios::ate);
    if (!file || file.tellg() <= 0 || file.tellg() > 64 * 1024 * 1024)
        return Fail("Missing or invalid assets/default.xbe. Run setup with the original game.");
    game.xbe.resize(size_t(file.tellg()));
    if (!file.seekg(0).read(reinterpret_cast<char*>(game.xbe.data()), game.xbe.size()))
        return Fail("Failed to read assets/default.xbe.");
    unsigned char digest[SHA256_DIGEST_LENGTH];
    if (!SHA256(game.xbe.data(), game.xbe.size(), digest)) return Fail("Could not verify default.xbe.");
    char hex[2 * SHA256_DIGEST_LENGTH + 1];
    for (size_t i = 0; i < sizeof digest; ++i) std::snprintf(hex + i * 2, 3, "%02x", digest[i]);
    return std::string_view(hex) == DW_XBE_SHA256 || Fail("Unsupported default.xbe. Check the original disc.");
}

int Run(int argc, char** argv) {
    bool relaunch = false;
    for (int i = 1; i < argc; ++i) {
        std::string_view arg(argv[i]);
        if (arg == "--relaunched") relaunch = true;
        else if (arg == "--skip-intro") setenv("DARKWATCH_SKIP_INTRO", "1", 1);
        else if (arg == "--instance" && i + 1 < argc) {
            std::string_view value(argv[++i]);
            auto end = value.data() + value.size();
            auto result = std::from_chars(value.data(), end, instance);
            if (result.ec != std::errc{} || result.ptr != end || instance < 0) return 2;
        } else return 2;
    }
    std::string suffix = instance > 1 ? std::to_string(instance) : "";
    logx::Init((ExeDir() / "logs").string(), std::string(kGame.log) + suffix, relaunch);
    GameFiles game;
    if (!FindGame(game)) return 1;
    Load();
    if (kGame.init) kGame.init();
    if (!OpenWindow()) return 1;
    if (!kernel::Boot(std::move(game.xbe), IMAGE_XBE, game.dir.string(), (ExeDir() / ("hdd" + suffix)).string())) {
        Fail("Guest initialization failed.");
        return 1;
    }
    for (;;) {
        SDL_Event event;
        if (SDL_WaitEventTimeout(&event, 8)) {
            Dispatch(event);
            while (SDL_PollEvent(&event)) Dispatch(event);
        }
        if (applyDisplay.exchange(false)) SetDisplay();
        SyncInput();
    }
}
} // namespace app

int main(int argc, char** argv) { return app::Run(argc, argv); }
