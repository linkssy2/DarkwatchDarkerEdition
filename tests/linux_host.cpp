// Host contracts only. No translated game entry point or external services.
#include <cassert>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>
#include <openssl/evp.h>
#include <SDL3/SDL.h>
#include "app/app.h"
#include "common/controls.h"
#include "kernel/disc.h"
#include "kernel/kernel.h"
#include "xbe/xbe.h"
#include "xbe_online_public_key.h"
#include "xbe_online_rsa.h"

namespace fs = std::filesystem;
namespace app {
const GameInfo kGame{};
int Instance() { return 3; }
Settings Snapshot() { return {}; }
bool Widescreen() { return false; }
bool PreparingShaders() { return false; }
[[noreturn]] void FinishPreparation(int) { std::abort(); }
fs::path ExeDir() { return fs::current_path() / "Testing/user-data"; }
std::recursive_mutex& UiLock() { static std::recursive_mutex lock; return lock; }
}
namespace dispatch { uint32_t HostThunk(X86Func* fn); }
void TestXnet();

static void TestMedia(const fs::path& media) {
    std::string error;
    auto game = media;
    if (fs::is_regular_file(media)) {
        auto disc = std::make_unique<kernel::Disc>();
        assert(disc->Open(media, error));
        kernel::MountDisc(std::move(disc));
        game = "Testing/media-root";
    }
    kernel::MountDefaults(game.string(), "Testing/mount-data");
    std::vector<uint8_t> bytes;
    assert(kernel::ReadGameFile("d:/DeFaUlT.XbE", bytes));
    assert(bytes.size() == 5021696);
    xbe::Image image;
    assert(image.Parse(std::move(bytes), error));
    assert(image.header_size >= 0x104 && image.header_size <= image.file.size());
    const uint32_t length = image.header_size - 0x104;
    uint8_t digest[20];
    auto sha = EVP_MD_CTX_new();
    assert(sha && EVP_DigestInit_ex(sha, EVP_sha1(), nullptr));
    assert(EVP_DigestUpdate(sha, &length, sizeof(length)));
    assert(EVP_DigestUpdate(sha, image.file.data() + 0x104, length));
    assert(EVP_DigestFinal_ex(sha, digest, nullptr));
    EVP_MD_CTX_free(sha);
    assert(trial_rsa::Verify(image.file.data() + 4, trial_rsa::RetailPublicKey.data(), digest));
    digest[4] ^= 1;
    assert(!trial_rsa::Verify(image.file.data() + 4, trial_rsa::RetailPublicKey.data(), digest));
    assert(kernel::ReadGameFile("D:\\DaRkWaTcH.UiX", bytes) && !bytes.empty());
    assert(!kernel::ReadGameFile("D:\\MissingFileForHostTest", bytes));
    std::puts("PASS native media mount, mixed-case Xbox paths, XBE signature and modified digest");
}

static void GuestThread(X86Context& ctx, uint8_t* base) {
    auto* thread = kernel::Current();
    assert(thread && thread->ctx == &ctx && base == mem::Base());
    assert(ctx.fs_base == thread->kpcr && kernel::R32(ctx.fs_base + 0x28) == thread->ethread);
    assert(kernel::R32(thread->ethread + 0x28) == thread->tls);
    assert(kernel::R32(ctx.esp + 4) == 0x12345678);
    assert(kernel::SetIrql(2) == 0 && kernel::SetIrql(0) == 2);
    kernel::Return(ctx, 0x2345, 1);
}

static void TestKernel() {
    assert(mem::Init());
    kernel::g_base = mem::Base();
    const uint32_t physical = mem::AllocContiguous(4096, 0, UINT32_MAX, 4096);
    assert(physical >= mem::kContiguousBase + mem::kKernelDataSize);
    const uint32_t alias = mem::kWriteCombineBase + mem::PhysicalFromVirtual(physical);
    kernel::W32(physical, 0x12345678);
    assert(kernel::R32(alias) == 0x12345678);
    kernel::W32(alias, 0x87654321);
    assert(kernel::R32(physical) == 0x87654321);
    mem::FreeContiguous(physical);
    uint32_t addr = 0, size = 4096;
    assert(!mem::AllocateVirtual(addr, size, mem::kMemCommit, 4) && mem::IsCommitted(addr));
    kernel::W32(addr, 37);
    assert(!mem::FreeVirtual(addr, size, mem::kMemDecommit) && !mem::IsCommitted(addr));
    assert(!mem::AllocateVirtual(addr, size, mem::kMemCommit, 4) && !kernel::R32(addr));
    assert(!mem::FreeVirtual(addr, size, mem::kMemRelease));
    auto thread = kernel::CreateThread(0x20000, 0x100, 0, dispatch::HostThunk(GuestThread), 0x12345678, true);
    kernel::StartThread(thread);
    assert(kernel::Wait({thread}, false, 0, false) == kernel::kTimeout);
    kernel::Resume(*thread);
    assert(kernel::Wait({thread}, false, -20'000'000, false) == kernel::kWait0 && thread->exit_code == 0x2345);
    std::puts("PASS native RAM aliases, page decommit, suspended pthread, guest TLS, dispatch and IRQL");
}

static void TestPaths() {
    const fs::path data = "Testing/file-system";
    const auto root = data / "E" / "UDATA" / "43430016";
    fs::create_directories(root / "MiXeD Profile");
    auto save = root / "MiXeD Profile" / "ProFile.Dat";
    assert(std::ofstream(save) << "save");
    kernel::MountDefaults((data / "assets").string(), data.string());
    assert(kernel::CreateSymbolicLink(R"(\??\U:)", R"(\Device\Harddisk0\Partition1\UData\43430016)"));
    assert(kernel::ResolvePath("u:/Mixed Profile/profile.dat", 0) == save.string());
    std::vector<uint8_t> bytes;
    assert(kernel::ReadGameFile(R"(U:\MIXED PROFILE\PROFILE.DAT)", bytes));
    assert(std::string(bytes.begin(), bytes.end()) == "save");
    assert(kernel::ResolvePath("U:/Mixed Profile/new.dat", 0) == (save.parent_path() / "new.dat").string());
    std::puts("PASS mixed-case profile directory, existing save and new file under Xbox U:");
}

static void TestGamepad(SDL_Window* window) {
    int count = 0;
    SDL_free(SDL_GetGamepads(&count));
    if (count) {
        std::puts("SKIP virtual input isolation with physical controllers present");
        return;
    }
    input::SetCoopKeyboard(true);
    auto pump = [&] {
        SDL_Event event;
        while (SDL_PollEvent(&event)) darkwatch::ControlsEvent(window, event);
    };
    SDL_VirtualJoystickDesc desc{};
    SDL_INIT_INTERFACE(&desc);
    desc.type = SDL_JOYSTICK_TYPE_GAMEPAD;
    desc.nbuttons = SDL_GAMEPAD_BUTTON_COUNT;
    desc.naxes = SDL_GAMEPAD_AXIS_COUNT;
    const auto id = SDL_AttachVirtualJoystick(&desc);
    assert(id);
    pump();
    auto* joystick = SDL_GetJoystickFromID(id);
    assert(joystick && input::Poll(1, false).connected);
    assert(SDL_SetJoystickVirtualButton(joystick, SDL_GAMEPAD_BUTTON_SOUTH, true));
    pump();
    assert(input::Poll(1, false).analog[0] == 255 && !input::Poll(0, false).analog[0]);
    assert(SDL_DetachVirtualJoystick(id));
    pump();
    assert(!input::Poll(1, false).connected && input::Poll(0, false).connected);
    input::SetCoopKeyboard(false);
    std::puts("PASS virtual SDL gamepad hotplug, keyboard P1 and controller P2 ownership");
}

static void TestControls() {
    SDL_SetHint(SDL_HINT_VIDEO_DRIVER, "dummy");
    assert(SDL_Init(SDL_INIT_VIDEO));
    auto* window = SDL_CreateWindow("input-test", 640, 480, SDL_WINDOW_HIDDEN);
    assert(window);
    input::Init();
    assert(darkwatch::ControlsApply(darkwatch::ControlsDefaults()));
    SDL_Event event{};
    auto deliver = [&](uint32_t type) { event.type = type; darkwatch::ControlsEvent(window, event); };
    deliver(SDL_EVENT_WINDOW_FOCUS_GAINED);
    input::AdvanceFrame(1000);
    event.key.scancode = SDL_SCANCODE_W;
    event.key.down = true;
    deliver(SDL_EVENT_KEY_DOWN);
    event.key.down = false;
    deliver(SDL_EVENT_KEY_UP);
    event.motion.xrel = 2.5f;
    event.motion.yrel = -1.5f;
    deliver(SDL_EVENT_MOUSE_MOTION);
    deliver(SDL_EVENT_MOUSE_MOTION);
    input::AdvanceFrame(2000);
    assert(input::PcActionDown(input::PcAction::MoveForward));
    const auto frame = input::GetMouseSnapshot();
    assert(frame.dx == 5 && frame.dy == -3);
    input::AdvanceFrame(3000);
    assert(!input::PcActionDown(input::PcAction::MoveForward));
    darkwatch::ControlsBeginCapture();
    event = {};
    event.key.scancode = SDL_SCANCODE_F1;
    event.key.down = true;
    deliver(SDL_EVENT_KEY_DOWN);
    assert(darkwatch::ControlsTakeCapture() == darkwatch::kCaptureReserved);
    event.key.scancode = SDL_SCANCODE_LEFTBRACKET;
    deliver(SDL_EVENT_KEY_DOWN);
    assert(darkwatch::ControlsTakeCapture() == 0xdb && darkwatch::ControlsKeyName(0xdb) == "[");
    input::SetMenuMode(true);
    event = {};
    event.button.x = 44;
    event.button.y = 88;
    event.button.button = SDL_BUTTON_LEFT;
    event.button.down = true;
    deliver(SDL_EVENT_MOUSE_BUTTON_DOWN);
    auto pointer = input::GetPointerSnapshot();
    assert(pointer.left_presses == 1 && pointer.left_x == 44 && pointer.left_y == 88 && pointer.left_width == 640);
    TestGamepad(window);
    darkwatch::ControlsBeginCapture();
    deliver(SDL_EVENT_WINDOW_FOCUS_LOST);
    assert(!input::GetPointerSnapshot().active && darkwatch::ControlsTakeCapture() == darkwatch::kCaptureCancelled);
    SDL_FlushEvents(SDL_EVENT_FIRST, SDL_EVENT_LAST);
    event = {};
    event.type = SDL_EVENT_QUIT;
    assert(SDL_PushEvent(&event));
    input::Poll(0, false);
    assert(SDL_HasEvent(SDL_EVENT_QUIT));
    SDL_DestroyWindow(window);
    SDL_Quit();
    std::puts("PASS SDL input edges, relative motion, binding capture, pointer, focus and event ownership");
}

int main(int argc, char** argv) {
    if (argc == 3 && std::string(argv[1]) == "--mount") {
        TestMedia(argv[2]);
        return 0;
    }
    if (argc >= 2 && std::string(argv[1]) == "--relaunch-check") {
        if (argc == 6) {
            const int lock = open(".", O_RDONLY | O_DIRECTORY);
            assert(lock >= 3 && !flock(lock, LOCK_EX | LOCK_NB));
            assert(!setenv("DARKWATCH_DATA_LOCK_FD", std::to_string(lock).c_str(), 1));
            kernel::Relaunch(fs::path(argv[0]).filename().c_str());
        }
        assert(argc == 7 && std::string(argv[2]) == "--instance" && std::string(argv[3]) == "3");
        assert(std::string(argv[4]) == "test path" && !*argv[5] && std::string(argv[6]) == "--relaunched");
        int check = open(".", O_RDONLY | O_DIRECTORY);
        assert(check >= 3 && flock(check, LOCK_EX | LOCK_NB) == -1 && errno == EWOULDBLOCK);
        close(check);
        std::puts("PASS execv preserves setup lock, instance, spaces and empty arguments");
        return 0;
    }
    assert(argc == 1);
    TestPaths();
    TestKernel();
    TestControls();
    TestXnet();
    std::fflush(stdout);
    std::_Exit(0); // The runtime owns detached workers until process exit.
}
