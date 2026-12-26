#include <arpa/inet.h>
#include <cassert>
#include <cstdio>
#include "xdk/hle.h"

namespace dispatch { uint32_t HostThunk(X86Func* fn); }
X86_EXTERN_FUNC(GUEST(socket));
X86_EXTERN_FUNC(GUEST(bind));
X86_EXTERN_FUNC(GUEST(connect));
X86_EXTERN_FUNC(GUEST(getsockname));
X86_EXTERN_FUNC(GUEST(setsockopt));
X86_EXTERN_FUNC(GUEST(ioctlsocket));
X86_EXTERN_FUNC(GUEST(select));
X86_EXTERN_FUNC(GUEST(WSASendTo));
X86_EXTERN_FUNC(GUEST(WSARecvFrom));
X86_EXTERN_FUNC(GUEST(WSAGetLastError));
X86_EXTERN_FUNC(GUEST(WSAGetOverlappedResult));
X86_EXTERN_FUNC(GUEST(closesocket));

void TestXnet() {
    using namespace kernel;
    X86Context ctx{};
    ctx.esp = mem::AllocStack(0x10000);
    auto call = [&](X86Func* fn, std::initializer_list<uint32_t> args) {
        return CallGuest(ctx, dispatch::HostThunk(fn), args);
    };
    const uint32_t server = call(GUEST(socket), {AF_INET, SOCK_DGRAM, 0});
    const uint32_t client = call(GUEST(socket), {AF_INET, SOCK_DGRAM, 0});
    assert(server != UINT32_MAX && client != UINT32_MAX && server != client);
    const uint32_t buf = mem::AllocSystem(512);
    const auto addr = buf, from = buf + 16, len = buf + 32, opt = buf + 36;
    const auto pair = buf + 40, data = buf + 56, ovl = buf + 64, transferred = buf + 84;
    const auto ready = buf + 88, timeout = buf + 96;
    W16(addr, AF_INET);
    W32(opt, 1);
    assert(!call(GUEST(setsockopt), {client, 0xffff, 0x20, opt, 4})); // SO_BROADCAST
    assert(!call(GUEST(ioctlsocket), {server, 0x8004667e, opt})); // FIONBIO
    assert(!call(GUEST(bind), {server, addr, 16}));
    W32(len, 16);
    assert(!call(GUEST(getsockname), {server, addr, len}));
    assert(R16(addr + 2) && R32(addr + 4) == htonl(0x7f000003));
    auto event = std::make_shared<Object>(ObjType::Event);
    const uint32_t handle = NewHandle(event);
    W32(ovl + 16, handle);
    W32(pair, 4);
    W32(pair + 4, data);
    W32(pair + 8, 4);
    W32(pair + 12, data + 4);
    W32(data, 0x12345678);
    auto receive = [&] {
        return call(GUEST(WSARecvFrom), {server, pair + 8, 1, transferred, 0, from, len, ovl, 0});
    };
    auto send = [&] {
        return call(GUEST(WSASendTo), {client, pair, 1, 0, 0, addr, 16, 0, 0});
    };
    assert(receive() == UINT32_MAX && call(GUEST(WSAGetLastError), {}) == 997);
    assert(!send());
    assert(Wait({event}, false, -20'000'000, false) == kWait0);
    assert(call(GUEST(WSAGetOverlappedResult), {server, ovl, transferred, 0, 0}) == 1);
    assert(R32(transferred) == 4 && R32(data + 4) == R32(data) && R32(from + 4) == R32(addr + 4));
    assert(!send());
    W32(ready, 1);
    W32(ready + 4, server);
    W32(timeout, 2);
    assert(call(GUEST(select), {0, ready, 0, 0, timeout}) == 1);
    assert(R32(ready) == 1 && R32(ready + 4) == server);
    assert(!call(GUEST(ioctlsocket), {server, 0x4004667f, opt}) && R32(opt) == 4); // FIONREAD
    assert(!receive());
    assert(receive() == UINT32_MAX);
    assert(!call(GUEST(closesocket), {server}));
    assert(Wait({event}, false, -20'000'000, false) == kWait0 && R32(ovl) == 995);
    assert(!call(GUEST(closesocket), {client}));
    const uint32_t connected = call(GUEST(socket), {AF_INET, SOCK_DGRAM, 0});
    assert(connected != UINT32_MAX && !call(GUEST(connect), {connected, addr, 16}));
    assert(!call(GUEST(getsockname), {connected, from, len}));
    assert(R16(from + 2) && R32(from + 4) == R32(addr + 4));
    assert(!call(GUEST(closesocket), {connected}));
    assert(CloseHandle(handle));
    mem::FreeStack(ctx.esp);
    mem::FreeSystem(buf);
    std::puts("PASS XNet guest loopback UDP, WSA pending/completion, select, ioctl and cancellation");
}
