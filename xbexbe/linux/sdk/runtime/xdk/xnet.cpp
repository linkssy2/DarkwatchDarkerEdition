// System link on Linux sockets. The game reaches the network only through the XNet winsock thunks, replaced
// here. The title's XNet object stays null, so the XNet calls not replaced (Live QoS and the like) fail with
// WSANOTINITIALISED on their own. Local XOnline account enumeration has a separate lifetime; unreplaced
// Live calls still see a null title object and fail with XONLINE_E_NOT_INITIALIZED.
// Addresses: an XNADDR's ina is the peer's real IPv4, so secure addresses map to IPs one to one.
// With --instance N the game binds 127.0.0.N and a broadcast goes to the other loopback instances.
// Join IP (a host past the LAN): the system link search's broadcasts also go to that address, and the host's
// broadcasts (a LAN discovery may answer every search with one, to 255.255.255.255) go to the public addresses
// that have reached it. With one peer (co-op) a LAN address in an XNADDR, which only means something on its
// owner's LAN, stands for the peer's public one: the join address on the client, the address its packets come
// from on the host. Ports a NAT rewrote are answered on the port the peer's packets came from.
#include <arpa/inet.h>
#include <cerrno>
#include <chrono>
#include <netdb.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <openssl/rand.h>

#include "app/app.h"
#include "xdk/hle.h"
#ifdef DARKWATCH_PRIVATE_ONLINE
#include "common/online_guide/xbe_online_guest_net.h"

// Native Live must share the original XNet object across every guest socket API.
#undef HLE_STDCALL
#define HLE_STDCALL(name, nargs) \
    X86_EXTERN_FUNC(GUEST_ORIG(name)); \
    HLE_ABI_(hle_abi_##name, hle_args_##name, #name, ::hle::Map{}, \
        !hle_abi_##name::map.mapped || hle_abi_##name::map.n == (nargs)) \
    static uint32_t hle_##name(X86Context& ctx,const hle_args_##name& a); \
    X86_FUNC(GUEST(name)) { \
        if constexpr(HAS_##name) { \
            if(trial_guest_net::Enabled()) { \
                trial_guest_net::BindCurrentThread(); \
                GUEST_ORIG(name)(ctx,base);return; \
            } \
        } \
        const uint32_t result=hle_##name(ctx,hle_args_##name{ctx}); \
        kernel::Return(ctx,result,hle_abi_##name::map.mapped?hle_abi_##name::map.pops:(nargs)); \
    } \
    static uint32_t hle_##name([[maybe_unused]] X86Context& ctx,[[maybe_unused]] const hle_args_##name& a)

#endif

using kernel::HostPtr;
using kernel::R32;
using kernel::W32;

namespace {

// XNADDR: ina, inaOnline, wPortOnline, abEnet[6], abOnline[20]
constexpr uint32_t kXnAddrSize = 0x24;
constexpr uint32_t kXnAddrEnet = 0x0A;
// WSAOVERLAPPED: Internal, InternalHigh, Offset, OffsetHigh, hEvent
constexpr uint32_t kOvlStatus = 0x00;
constexpr uint32_t kOvlBytes = 0x04;
constexpr uint32_t kOvlEvent = 0x10;
constexpr uint32_t kOvlPending = 0x103;
// XNDNS: iStatus, cina, aina[8]
constexpr uint32_t kXnDnsSize = 0x28;
// fd_set: fd_count, fd_array[64]
constexpr uint32_t kFdSetMax = 64;

constexpr uint32_t kSocketError = 0xFFFFFFFF;
constexpr uint32_t kLinkUp = 0x01 | 0x02 | 0x08;          // active, 100 Mbps, full duplex
constexpr uint32_t kXnAddrEthernet = 0x02 | 0x04;         // ethernet, static address
// The guest sees 32-bit Winsock numbers regardless of the Linux ABI.
constexpr int INVALID_SOCKET = -1;
constexpr int WSA_OPERATION_ABORTED = 995, WSA_IO_INCOMPLETE = 996, WSA_IO_PENDING = 997;
constexpr int WSAEINVAL = 10022, WSAEWOULDBLOCK = 10035, WSAENOTSOCK = 10038;
constexpr int WSAESOCKTNOSUPPORT = 10044, WSAEAFNOSUPPORT = 10047, WSAETIMEDOUT = 10060;
constexpr int WSAHOST_NOT_FOUND = 11001;
static_assert(sizeof(sockaddr_in) == 16);
constexpr int kLoopbackInstances = 8;

struct Socket {
    int s = INVALID_SOCKET;
    bool udp = false;
    bool nonblocking = false;  // the guest's FIONBIO; the host socket is always nonblocking
    uint16_t port = 0;         // bound, network order
};

struct Span {
    uint32_t ptr, len;
};

// the byte count and flags pointers are only written when the call completes at once, as in Winsock:
// a title may pass its flags on the stack
struct PendingRecv {
    uint32_t sock, ovl, from, fromlen;
    std::vector<Span> spans;  // copied: the title's WSABUF array may live on its stack
};

std::mutex g_lock;
std::unordered_map<uint32_t, Socket> g_sockets;
uint32_t g_next_socket = 0x100;
std::vector<PendingRecv> g_pending;

std::once_flag g_init;
int g_instance = 0;
uint32_t g_local = 0;  // network order
std::array<uint8_t, 8> g_kid{};
std::unordered_map<uint32_t, std::array<uint8_t, kXnAddrSize>> g_peers;

thread_local uint32_t t_error = 0;

std::atomic<uint32_t> g_remote{0};  // the last public address a packet came from
std::mutex g_nat_lock;
std::unordered_map<uint64_t, uint16_t> g_nat;  // (peer address, our port) -> the port its packets come from
std::vector<uint32_t> g_public;                // public addresses packets came from, the latest last
constexpr size_t kMaxPublic = 8;

std::string Ip(uint32_t a) {
    char s[32];
    std::snprintf(s, sizeof(s), "%u.%u.%u.%u", a & 0xFF, (a >> 8) & 0xFF, (a >> 16) & 0xFF, a >> 24);
    return s;
}
std::string Addr(const sockaddr_in& a) { return Ip(a.sin_addr.s_addr) + ":" + std::to_string(ntohs(a.sin_port)); }

bool Private(uint32_t a) {
    uint8_t b0 = a & 0xFF, b1 = (a >> 8) & 0xFF;
    return b0 == 10 || b0 == 127 || (b0 == 172 && (b1 & 0xF0) == 16) || (b0 == 192 && b1 == 168) ||
           (b0 == 169 && b1 == 254);
}

uint64_t NatKey(uint32_t address, uint16_t port) { return uint64_t(address) << 16 | port; }

// the F10 join address, resolved when it changes; 0 for none
uint32_t JoinAddress() {
    static std::mutex m;
    static std::string last;
    static uint32_t address = 0;
    std::string text;
    {
        std::lock_guard<std::recursive_mutex> ui(app::UiLock());
        text = app::Snapshot().join_ip;
    }
    text.erase(0, text.find_first_not_of(" \t"));
    text.erase(text.find_last_not_of(" \t") + 1);
    std::lock_guard<std::mutex> lock(m);
    if (text == last) return address;
    last = text;
    address = 0;
    addrinfo hints{};
    hints.ai_family = AF_INET;
    addrinfo* res = nullptr;
    if (!text.empty() && getaddrinfo(text.c_str(), nullptr, &hints, &res) == 0) {
        address = reinterpret_cast<sockaddr_in*>(res->ai_addr)->sin_addr.s_addr;
        freeaddrinfo(res);
    }
    if (!text.empty()) LOGI("xnet: join %s -> %s", text.c_str(), address ? Ip(address).c_str() : "not found");
    return address;
}

uint32_t PrimaryAddress() {
    uint32_t addr = htonl(INADDR_LOOPBACK);
    int s = ::socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    sockaddr_in to{};
    to.sin_family = AF_INET;
    to.sin_port = htons(53);
    to.sin_addr.s_addr = htonl(0x08080808);  // no packet is sent: connect only picks the route
    sockaddr_in me{};
    socklen_t len = sizeof(me);
    if (s != INVALID_SOCKET && ::connect(s, reinterpret_cast<sockaddr*>(&to), sizeof(to)) == 0 &&
        ::getsockname(s, reinterpret_cast<sockaddr*>(&me), &len) == 0 && me.sin_addr.s_addr)
        addr = me.sin_addr.s_addr;
    if (s != INVALID_SOCKET) ::close(s);
    return addr;
}

void Pump();

void Init() {
    std::call_once(g_init, [] {
        g_instance = app::Instance();
        g_local = g_instance ? htonl(0x7F000000u | uint32_t(g_instance)) : PrimaryAddress();
        LOGI("xnet: %s address %s", g_instance ? "loopback instance" : "LAN", Ip(g_local).c_str());
        std::thread(Pump).detach();
    });
}

uint32_t Fail(int err) {
    t_error = uint32_t(err);
    return kSocketError;
}
int HostError(int e = errno) {
    switch (e) {
        case 0: return 0;
        case EINTR: return 10004;
        case EPERM: case EACCES: return 10013;
        case EFAULT: return 10014;
        case EMFILE: case ENFILE: return 10024;
        case EAGAIN: case EINPROGRESS: return WSAEWOULDBLOCK;
        case EALREADY: return 10037;
        case EBADF: case ENOTSOCK: return WSAENOTSOCK;
        case EDESTADDRREQ: return 10039;
        case EMSGSIZE: return 10040;
        case EPROTOTYPE: return 10041;
        case ENOPROTOOPT: return 10042;
        case EPROTONOSUPPORT: return 10043;
        case ESOCKTNOSUPPORT: return WSAESOCKTNOSUPPORT;
        case EOPNOTSUPP: return 10045;
        case EAFNOSUPPORT: return WSAEAFNOSUPPORT;
        case EADDRINUSE: return 10048;
        case EADDRNOTAVAIL: return 10049;
        case ENETDOWN: return 10050;
        case ENETUNREACH: return 10051;
        case ENETRESET: return 10052;
        case ECONNABORTED: return 10053;
        case ECONNRESET: return 10054;
        case ENOBUFS: case ENOMEM: return 10055;
        case EISCONN: return 10056;
        case ENOTCONN: return 10057;
        case EPIPE: case ESHUTDOWN: return 10058;
        case ETIMEDOUT: return WSAETIMEDOUT;
        case ECONNREFUSED: return 10061;
        case EHOSTDOWN: return 10064;
        case EHOSTUNREACH: return 10065;
        default: return WSAEINVAL;
    }
}

Socket Find(uint32_t sock) {
    std::lock_guard<std::mutex> lock(g_lock);
    auto it = g_sockets.find(sock);
    return it == g_sockets.end() ? Socket{} : it->second;
}

sockaddr_in GuestAddr(uint32_t va) {
    sockaddr_in a{};
    std::memcpy(&a, HostPtr(va), sizeof(a));
    return a;
}

void Signal(uint32_t event) {
    if (!event) return;
    if (auto o = kernel::FromHandle(event)) kernel::SetEvent(*o);
}

bool Wait(int s, bool write, int ms) {
    pollfd p{s, short(write ? POLLOUT : POLLIN), 0};
    return ::poll(&p, 1, ms) > 0;
}

std::vector<Span> Spans(uint32_t bufs, uint32_t count) {
    std::vector<Span> v;
    for (uint32_t i = 0; i < count; i++) v.push_back({R32(bufs + 8 * i + 4), R32(bufs + 8 * i)});
    return v;
}

// one datagram into guest buffers: bytes, or -1 with err
int Recv(uint32_t sock, int s, const std::vector<Span>& spans, uint32_t from, uint32_t fromlen, int& err) {
    thread_local std::vector<uint8_t> buf(65536);
    sockaddr_in src{};
    socklen_t sl = sizeof(src);
    int n = ::recvfrom(s, reinterpret_cast<char*>(buf.data()), int(buf.size()), 0, reinterpret_cast<sockaddr*>(&src), &sl);
    if (n < 0) {
        const auto socket = g_sockets.find(sock);
        bool stale = socket != g_sockets.end() && socket->second.udp && (errno == ECONNREFUSED || errno == ECONNRESET);
        err = stale ? WSAEWOULDBLOCK : HostError();
        if (err != WSAEWOULDBLOCK) LOG_FIRST(20, "xnet: recv %X failed (%d)", sock, err);
        return -1;
    }
    int done = 0;
    for (const Span& sp : spans) {
        int c = std::min<int>(n - done, int(sp.len));
        if (c <= 0) break;
        std::memcpy(HostPtr(sp.ptr), buf.data() + done, size_t(c));
        done += c;
    }
    if (done < n) LOG_FIRST(10, "xnet: %d byte datagram cut to %d", n, done);
    uint32_t peer = src.sin_addr.s_addr;
    if (peer != g_local && !Private(peer)) {
        if (g_remote.exchange(peer) != peer) LOGI("xnet: peer %s", Addr(src).c_str());
        auto it = g_sockets.find(sock);
        std::lock_guard<std::mutex> lock(g_nat_lock);
        if (it != g_sockets.end() && it->second.port) g_nat[NatKey(peer, it->second.port)] = src.sin_port;
        std::erase(g_public, peer);
        g_public.push_back(peer);
        if (g_public.size() > kMaxPublic) g_public.erase(g_public.begin());
    }
    if (from) std::memcpy(HostPtr(from), &src, sizeof(src));
    if (fromlen) W32(fromlen, sizeof(src));
    return done;
}

int SendOnce(int s, const uint8_t* data, int len, const sockaddr_in* to) {
    if (!to) return ::send(s, reinterpret_cast<const char*>(data), len, MSG_NOSIGNAL);
    sockaddr_in d = *to;
    if (d.sin_addr.s_addr == INADDR_BROADCAST) {
        std::vector<sockaddr_in> also;
        if (uint32_t join = JoinAddress()) {
            also.push_back(d);
            also.back().sin_addr.s_addr = join;
        }
        {
            std::lock_guard<std::mutex> lock(g_nat_lock);
            for (uint32_t peer : g_public) {
                also.push_back(d);
                also.back().sin_addr.s_addr = peer;
                if (auto it = g_nat.find(NatKey(peer, d.sin_port)); it != g_nat.end()) also.back().sin_port = it->second;
            }
        }
        for (const sockaddr_in& a : also)
            ::sendto(s, reinterpret_cast<const char*>(data), len, MSG_NOSIGNAL, reinterpret_cast<const sockaddr*>(&a), sizeof(a));
    } else {
        std::lock_guard<std::mutex> lock(g_nat_lock);
        auto it = g_nat.find(NatKey(d.sin_addr.s_addr, d.sin_port));
        if (it != g_nat.end()) d.sin_port = it->second;
    }
    if (g_instance && d.sin_addr.s_addr == INADDR_BROADCAST) {
        for (int i = 1; i <= kLoopbackInstances; i++) {
            if (i == g_instance) continue;
            d.sin_addr.s_addr = htonl(0x7F000000u | uint32_t(i));
            ::sendto(s, reinterpret_cast<const char*>(data), len, MSG_NOSIGNAL, reinterpret_cast<sockaddr*>(&d), sizeof(d));
        }
        return len;
    }
    return ::sendto(s, reinterpret_cast<const char*>(data), len, MSG_NOSIGNAL, reinterpret_cast<const sockaddr*>(&d), sizeof(d));
}

// An implicit bind to loopback normally chooses 127.0.0.1 for every process.
// Preserve an instance's address even if its first outbound packet precedes bind().
bool BindInstance(uint32_t sock, int s, const sockaddr_in& to) {
    if (!g_instance || (to.sin_addr.s_addr != INADDR_BROADCAST && (ntohl(to.sin_addr.s_addr) >> 24) != 127))
        return true;
    std::lock_guard lock(g_lock);
    const auto it = g_sockets.find(sock);
    if (it == g_sockets.end() || it->second.s != s) {
        errno = EBADF;
        return false;
    }
    if (it->second.port) return true;
    sockaddr_in local{};
    socklen_t length = sizeof(local);
    if (::getsockname(s, reinterpret_cast<sockaddr*>(&local), &length)) return false;
    if (!local.sin_port) {
        local.sin_addr.s_addr = g_local;
        if (::bind(s, reinterpret_cast<sockaddr*>(&local), sizeof(local)) ||
            ::getsockname(s, reinterpret_cast<sockaddr*>(&local), &length)) return false;
    }
    it->second.port = local.sin_port;
    return true;
}

int Send(uint32_t sock, int s, const uint8_t* data, int len, const sockaddr_in* to) {
    if (to && !BindInstance(sock, s, *to)) return -1;
    int n = SendOnce(s, data, len, to);
    if (n < 0) {
        const int err = errno;
        LOG_FIRST(20, "xnet: send %X failed (%d)", sock, HostError(err));
        errno = err;
    }
    return n;
}

std::vector<uint8_t> Gather(uint32_t bufs, uint32_t count) {
    std::vector<uint8_t> v;
    for (const Span& sp : Spans(bufs, count)) {
        auto p = static_cast<const uint8_t*>(HostPtr(sp.ptr));
        v.insert(v.end(), p, p + sp.len);
    }
    return v;
}

void Complete(uint32_t ovl, uint32_t status, uint32_t bytes) {
    W32(ovl + kOvlBytes, bytes);
    W32(ovl + kOvlStatus, status);
    Signal(R32(ovl + kOvlEvent));
}

// with g_lock held: false while no datagram is waiting
bool TryComplete(PendingRecv& p) {
    auto it = g_sockets.find(p.sock);
    if (it == g_sockets.end()) {
        Complete(p.ovl, WSAENOTSOCK, 0);
        return true;
    }
    int err = 0;
    int n = Recv(p.sock, it->second.s, p.spans, p.from, p.fromlen, err);
    if (n < 0 && err == WSAEWOULDBLOCK) return false;
    Complete(p.ovl, n < 0 ? uint32_t(err) : 0, n < 0 ? 0 : uint32_t(n));
    return true;
}

void Pump() {
    std::vector<pollfd> sockets;
    for (;;) {
        sockets.clear();
        {
            std::lock_guard lock(g_lock);
            for (const auto& p : g_pending) {
                const auto it = g_sockets.find(p.sock);
                if (it != g_sockets.end()) sockets.push_back({it->second.s, POLLIN, 0});
            }
        }
        if (sockets.empty() || ::poll(sockets.data(), sockets.size(), 2) <= 0) {
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
            continue;
        }
        std::lock_guard lock(g_lock);
        // All sockets are nonblocking. Re-read the pending list after poll,
        // since close/cancel may have completed a request in the meantime.
        std::erase_if(g_pending, [](PendingRecv& request) { return TryComplete(request); });
    }
}

void OwnXnAddr(uint8_t* x) {
    std::memset(x, 0, kXnAddrSize);
    std::memcpy(x, &g_local, 4);
    // Microsoft's OUI, then the address's last three bytes
    const uint8_t mac[6] = {0x00, 0x50, 0xF2, uint8_t(g_local >> 8), uint8_t(g_local >> 16), uint8_t(g_local >> 24)};
    std::memcpy(x + kXnAddrEnet, mac, 6);
}

bool Random(uint32_t va, uint32_t n) {
    return n <= INT_MAX && RAND_bytes(static_cast<uint8_t*>(HostPtr(va)), int(n)) == 1;
}

}  // namespace

namespace xnet {

void CloseSockets() {
    std::lock_guard<std::mutex> lock(g_lock);
    for (auto& [id, socket] : g_sockets) ::close(socket.s);
    g_sockets.clear();
    g_pending.clear();
}

}  // namespace xnet

HLE_STDCALL(XNetStartup, 1) {
    Init();
    return 0;
}
HLE_STDCALL(WSAStartup, 2) {
    Init();
    if (a[1]) {
        std::memset(HostPtr(a[1]), 0, 400);
        W32(a[1], 0x02020202);  // wVersion, wHighVersion
    }
    return 0;
}
HLE_STDCALL(XNetGetEthernetLinkStatus, 0) { return kLinkUp; }
namespace {

std::mutex g_online_lock;
uint32_t g_online_refs = 0;
// shortcut: offline enumeration only; add stored accounts, heap/tasks and network startup before Live services.
constexpr uint32_t kOnlineNotInitialized = 0x80150005;
constexpr uint32_t kOnlineInvalidArgument = 0x80070057;
constexpr uint32_t kOnlineUsersSize = 0x700;

bool OnlineSpan(uint32_t address, uint32_t size) {
    uint64_t end = uint64_t(address) + size;
    if (!address || end > (uint64_t(1) << 32)) return false;
    for (uint64_t page = address & ~(mem::kPage - 1u); page < end; page += mem::kPage)
        if (!mem::IsCommitted(uint32_t(page))) return false;
    return true;
}

}  // namespace

HLE_STDCALL(XOnlineStartup, 1) {
    std::lock_guard<std::mutex> lock(g_online_lock);
    // Original optional params contain a heap limit, and only the first startup reads them.
    if (!g_online_refs && a[0] && !OnlineSpan(a[0], 4)) return kOnlineInvalidArgument;
    if (g_online_refs == UINT32_MAX) return 0x8007000E;
    ++g_online_refs;
    return 0;
}
HLE_STDCALL(XOnlineCleanup, 0) {
    std::lock_guard<std::mutex> lock(g_online_lock);
    if (!g_online_refs) return kOnlineNotInitialized;
    --g_online_refs;
    return 0;
}
HLE_STDCALL(XOnlineGetUsers, 2) {
    std::lock_guard<std::mutex> lock(g_online_lock);
    if (!g_online_refs) return kOnlineNotInitialized;
    if (!OnlineSpan(a[0], kOnlineUsersSize) || !OnlineSpan(a[1], 4)) return kOnlineInvalidArgument;
    std::memset(HostPtr(a[0]), 0, kOnlineUsersSize);
    W32(a[1], 0);
    return 0;
}
HLE_STDCALL(WSAGetLastError, 0) { return t_error; }

HLE_STDCALL(XNetRandom, 2) {
    return Random(a[0], a[1]) ? 0 : 10055;
}
HLE_STDCALL(XNetCreateKey, 2) {
    if (!Random(a[0], 8) || !Random(a[1], 16)) return 10055;
    kernel::G<uint8_t>(a[0]) &= 0x0F;
    return 0;
}
HLE_STDCALL(XNetRegisterKey, 2) {
    std::lock_guard<std::mutex> lock(g_lock);
    std::memcpy(g_kid.data(), HostPtr(a[0]), 8);
    return 0;
}
HLE_STDCALL(XNetUnregisterKey, 1) { return 0; }

HLE_STDCALL(XNetGetTitleXnAddr, 1) {
    Init();
    OwnXnAddr(static_cast<uint8_t*>(HostPtr(a[0])));
    return kXnAddrEthernet;
}
HLE_STDCALL(XNetXnAddrToInAddr, 3) {
    uint32_t ina = R32(a[0]);
    if (!ina) return WSAEINVAL;
    if (ina != g_local && Private(ina) && !g_instance) {
        uint32_t join = JoinAddress(), remote = g_remote;
        if (join && !Private(join)) ina = join;
        else if (remote) ina = remote;
    }
    {
        std::lock_guard<std::mutex> lock(g_lock);
        std::memcpy(g_peers[ina].data(), HostPtr(a[0]), kXnAddrSize);
    }
    W32(a[2], ina);
    return 0;
}
HLE_STDCALL(XNetInAddrToXnAddr, 3) {
    uint32_t ina = a[0];
    uint8_t x[kXnAddrSize];
    std::lock_guard<std::mutex> lock(g_lock);
    auto it = g_peers.find(ina);
    if (!ina || ina == g_local) {
        OwnXnAddr(x);
    } else if (it != g_peers.end()) {
        std::memcpy(x, it->second.data(), kXnAddrSize);
    } else {
        std::memset(x, 0, kXnAddrSize);
        std::memcpy(x, &ina, 4);
    }
    if (a[1]) std::memcpy(HostPtr(a[1]), x, kXnAddrSize);
    if (a[2]) std::memcpy(HostPtr(a[2]), g_kid.data(), 8);
    return 0;
}

HLE_STDCALL(XNetDnsLookup, 3) {
    std::string name = kernel::ReadCString(a[0], 256);
    uint32_t dns = mem::AllocSystem(kXnDnsSize);
    std::memset(HostPtr(dns), 0, kXnDnsSize);
    addrinfo hints{};
    hints.ai_family = AF_INET;
    addrinfo* res = nullptr;
    uint32_t count = 0;
    if (getaddrinfo(name.c_str(), nullptr, &hints, &res) == 0) {
        for (addrinfo* r = res; r && count < 8; r = r->ai_next)
            W32(dns + 8 + 4 * count++, reinterpret_cast<sockaddr_in*>(r->ai_addr)->sin_addr.s_addr);
        freeaddrinfo(res);
    }
    W32(dns, count ? 0 : WSAHOST_NOT_FOUND);
    W32(dns + 4, count);
    W32(a[2], dns);
    LOGI("xnet: dns %s -> %u addresses", name.c_str(), count);
    Signal(a[1]);
    return 0;
}
HLE_STDCALL(XNetDnsRelease, 1) {
    if (a[0]) mem::FreeSystem(a[0]);
    return 0;
}

static uint32_t AddSocket(int s, bool udp) {
    std::lock_guard<std::mutex> lock(g_lock);
    uint32_t id = g_next_socket;
    g_next_socket += 4;
    g_sockets[id] = {s, udp, false, 0};
    return id;
}

HLE_STDCALL(socket, 3) {
    Init();
    uint32_t af = a[0], type = a[1];  // the protocol: UDP, or VDP, which is UDP between two copies of this
    if (af != AF_INET) return Fail(WSAEAFNOSUPPORT);
    bool udp = type == SOCK_DGRAM;
    if (!udp && type != SOCK_STREAM) return Fail(WSAESOCKTNOSUPPORT);
    int s = ::socket(AF_INET, int(type) | SOCK_NONBLOCK | SOCK_CLOEXEC, udp ? IPPROTO_UDP : IPPROTO_TCP);
    if (s == INVALID_SOCKET) return Fail(HostError());
    return AddSocket(s, udp);
}
HLE_STDCALL(closesocket, 1) {
    std::lock_guard<std::mutex> lock(g_lock);
    auto it = g_sockets.find(a[0]);
    if (it == g_sockets.end()) return Fail(WSAENOTSOCK);
    for (size_t i = 0; i < g_pending.size();) {
        if (g_pending[i].sock == a[0]) {
            // Closing a socket completes its receives before guest teardown waits on their events.
            Complete(g_pending[i].ovl, WSA_OPERATION_ABORTED, 0);
            g_pending.erase(g_pending.begin() + ptrdiff_t(i));
        } else
            i++;
    }
    ::close(it->second.s);
    g_sockets.erase(it);
    return 0;
}
HLE_STDCALL(shutdown, 2) {
    Socket k = Find(a[0]);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    return ::shutdown(k.s, int(a[1])) == 0 ? 0 : Fail(HostError());
}
HLE_STDCALL(ioctlsocket, 3) {
    std::lock_guard<std::mutex> lock(g_lock);
    auto it = g_sockets.find(a[0]);
    if (it == g_sockets.end()) return Fail(WSAENOTSOCK);
    if (a[1] == 0x8004667Eu /* FIONBIO */) {
        it->second.nonblocking = R32(a[2]) != 0;
        return 0;
    }
    if (a[1] != 0x4004667Fu) return Fail(WSAEINVAL); // FIONREAD
    int v = 0;
    if (::ioctl(it->second.s, FIONREAD, &v) != 0) return Fail(HostError());
    W32(a[2], uint32_t(v));
    return 0;
}
namespace {
int SocketOption(uint32_t level, uint32_t option, int& native_level) {
    if (level == IPPROTO_TCP && option == 1) {
        native_level = IPPROTO_TCP;
        return TCP_NODELAY;
    }
    if (level == IPPROTO_IP && (option == 3 || option == 4)) {
        native_level = IPPROTO_IP;
        return option == 3 ? IP_TOS : IP_TTL;
    }
    if (level != 0xffff) return -1;
    native_level = SOL_SOCKET;
    switch (option) {
        case 0x0004: return SO_REUSEADDR;
        case 0x0008: return SO_KEEPALIVE;
        case 0x0010: return SO_DONTROUTE;
        case 0x0020: return SO_BROADCAST;
        case 0x0080: return SO_LINGER;
        case 0x0100: return SO_OOBINLINE;
        case 0x1001: return SO_SNDBUF;
        case 0x1002: return SO_RCVBUF;
        case 0x1004: return SO_RCVLOWAT;
        case 0x1005: return SO_SNDTIMEO;
        case 0x1006: return SO_RCVTIMEO;
        case 0x1007: return SO_ERROR;
        case 0x1008: return SO_TYPE;
        default: return -1;
    }
}
}  // namespace

HLE_STDCALL(setsockopt, 5) {
    Socket k = Find(a[0]);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    int level;
    const int option = SocketOption(a[1], a[2], level);
    if (option < 0) return Fail(10042);
    if (!a[3] || a[4] < 4) return Fail(10014);
    uint32_t value = R32(a[3]);
    if (level == SOL_SOCKET && option == SO_LINGER) {
        linger l{int(value & 0xffff), int(value >> 16)};
        return ::setsockopt(k.s, level, option, &l, sizeof(l)) ? Fail(HostError()) : 0;
    }
    if (level == SOL_SOCKET && (option == SO_SNDTIMEO || option == SO_RCVTIMEO)) {
        timeval t{value / 1000, (value % 1000) * 1000};
        return ::setsockopt(k.s, level, option, &t, sizeof(t)) ? Fail(HostError()) : 0;
    }
    return ::setsockopt(k.s, level, option, &value, sizeof(value)) ? Fail(HostError()) : 0;
}
HLE_STDCALL(getsockopt, 5) {
    Socket k = Find(a[0]);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    int level;
    const int option = SocketOption(a[1], a[2], level);
    if (option < 0) return Fail(10042);
    if (!a[3] || !a[4] || R32(a[4]) < 4) return Fail(10014);
    uint32_t value = 0;
    if (level == SOL_SOCKET && option == SO_LINGER) {
        linger l{};
        socklen_t len = sizeof(l);
        if (::getsockopt(k.s, level, option, &l, &len)) return Fail(HostError());
        value = uint32_t(l.l_onoff) | (uint32_t(l.l_linger) << 16);
    } else if (level == SOL_SOCKET && (option == SO_SNDTIMEO || option == SO_RCVTIMEO)) {
        timeval t{};
        socklen_t len = sizeof(t);
        if (::getsockopt(k.s, level, option, &t, &len)) return Fail(HostError());
        value = uint32_t(t.tv_sec * 1000 + t.tv_usec / 1000);
    } else {
        socklen_t len = sizeof(value);
        if (::getsockopt(k.s, level, option, &value, &len)) return Fail(HostError());
        if (level == SOL_SOCKET && option == SO_ERROR) value = HostError(value);
    }
    W32(a[3], value);
    W32(a[4], sizeof(value));
    return 0;
}
HLE_STDCALL(getsockname, 3) {
    Socket k = Find(a[0]);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    sockaddr_in me{};
    socklen_t len = sizeof(me);
    if (::getsockname(k.s, reinterpret_cast<sockaddr*>(&me), &len) != 0) return Fail(HostError());
    std::memcpy(HostPtr(a[1]), &me, sizeof(me));
    W32(a[2], sizeof(me));
    return 0;
}
HLE_STDCALL(bind, 3) {
    Socket k = Find(a[0]);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    sockaddr_in at = GuestAddr(a[1]);
    if (g_instance && at.sin_addr.s_addr == INADDR_ANY) at.sin_addr.s_addr = g_local;
    if (::bind(k.s, reinterpret_cast<sockaddr*>(&at), sizeof(at)) != 0) {
        int e = HostError();
        LOGW("xnet: bind %X to %s failed (%d)", a[0], Addr(at).c_str(), e);
        return Fail(e);
    }
    LOGI("xnet: bind %X to %s", a[0], Addr(at).c_str());
    sockaddr_in me{};
    socklen_t len = sizeof(me);
    ::getsockname(k.s, reinterpret_cast<sockaddr*>(&me), &len);
    std::lock_guard<std::mutex> lock(g_lock);
    if (auto it = g_sockets.find(a[0]); it != g_sockets.end()) it->second.port = me.sin_port;
    return 0;
}
HLE_STDCALL(connect, 3) {
    Socket k = Find(a[0]);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    sockaddr_in to = GuestAddr(a[1]);
    if (!BindInstance(a[0], k.s, to)) return Fail(HostError());
    if (::connect(k.s, reinterpret_cast<sockaddr*>(&to), sizeof(to)) == 0) return 0;
    int e = HostError();
    if (e != WSAEWOULDBLOCK || k.nonblocking) return Fail(e);
    if (!Wait(k.s, true, 10000)) return Fail(WSAETIMEDOUT);
    int err = 0;
    socklen_t len = sizeof(err);
    if (::getsockopt(k.s, SOL_SOCKET, SO_ERROR, &err, &len)) return Fail(HostError());
    return err ? Fail(HostError(err)) : 0;
}
HLE_STDCALL(listen, 2) {
    Socket k = Find(a[0]);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    return ::listen(k.s, int(a[1])) == 0 ? 0 : Fail(HostError());
}
HLE_STDCALL(accept, 3) {
    for (;;) {
        Socket k = Find(a[0]);
        if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
        sockaddr_in from{};
        socklen_t len = sizeof(from);
        int s = ::accept4(k.s, reinterpret_cast<sockaddr*>(&from), &len, SOCK_NONBLOCK | SOCK_CLOEXEC);
        if (s != INVALID_SOCKET) {
            if (a[1]) std::memcpy(HostPtr(a[1]), &from, sizeof(from));
            if (a[2]) W32(a[2], sizeof(from));
            LOGI("xnet: accept %X from %s", a[0], Addr(from).c_str());
            return AddSocket(s, false);
        }
        int e = HostError();
        if (e != WSAEWOULDBLOCK || k.nonblocking) return Fail(e);
        Wait(k.s, false, 50);
    }
}
HLE_STDCALL(select, 5) {
    const uint32_t guest[] = {a[1], a[2], a[3]};
    constexpr short events[] = {POLLIN, POLLOUT, POLLPRI};
    std::array<pollfd, kFdSetMax * 3> sockets{};
    uint32_t ids[3 * kFdSetMax], count[3]{};
    unsigned n = 0;
    for (unsigned i = 0; i < 3; ++i) {
        if (!guest[i]) continue;
        count[i] = R32(guest[i]);
        if (count[i] > kFdSetMax) return Fail(WSAEINVAL);
        for (unsigned j = 0; j < count[i]; ++j) {
            ids[n] = R32(guest[i] + 4 + 4 * j);
            Socket k = Find(ids[n]);
            if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
            sockets[n++] = {k.s, events[i], 0};
        }
    }
    timespec timeout{};
    if (a[4]) {
        timeout.tv_sec = int32_t(R32(a[4]));
        timeout.tv_nsec = int64_t(int32_t(R32(a[4]+4))) * 1000;
    } else if (!n) return Fail(WSAEINVAL);
    if (::ppoll(sockets.data(), n, a[4] ? &timeout : nullptr, nullptr) < 0) return Fail(HostError());
    for (unsigned j = 0; j < n; ++j)
        if (sockets[j].revents & POLLNVAL) return Fail(WSAENOTSOCK);
    unsigned total = 0;
    n = 0;
    for (unsigned i = 0; i < 3; ++i) {
        if (!guest[i]) continue;
        unsigned ready = 0;
        for (unsigned j = 0; j < count[i]; ++j, ++n) {
            if (sockets[n].revents & (events[i] | POLLERR | (i == 0 ? POLLHUP : 0)))
                W32(guest[i] + 4 + 4 * ready++, ids[n]);
        }
        W32(guest[i], ready);
        total += ready;
    }
    return total;
}

HLE_STDCALL(recvfrom, 6) {
    std::vector<Span> spans{{a[1], a[2]}};
    for (;;) {
        Socket k = Find(a[0]);
        if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
        int err = 0;
        int n;
        {
            std::lock_guard<std::mutex> lock(g_lock);
            n = Recv(a[0], k.s, spans, a[4], a[5], err);
        }
        if (n >= 0) return uint32_t(n);
        if (err != WSAEWOULDBLOCK || k.nonblocking) return Fail(err);
        Wait(k.s, false, 50);
    }
}
// stream sockets; a reset connection is an error here, not a stale port unreachable reply
HLE_STDCALL(recv, 4) {
    for (;;) {
        Socket k = Find(a[0]);
        if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
        int n = ::recv(k.s, static_cast<char*>(HostPtr(a[1])), a[2], a[3] & (MSG_OOB | MSG_PEEK));
        if (n >= 0) return uint32_t(n);
        int e = HostError();
        if (e != WSAEWOULDBLOCK || k.nonblocking) return Fail(e);
        Wait(k.s, false, 50);
    }
}
HLE_STDCALL(send, 4) {
    for (;;) {
        Socket k = Find(a[0]);
        if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
        int n = ::send(k.s, static_cast<const char*>(HostPtr(a[1])), a[2], (a[3] & (MSG_OOB | MSG_DONTROUTE)) | MSG_NOSIGNAL);
        if (n >= 0) return uint32_t(n);
        int e = HostError();
        if (e != WSAEWOULDBLOCK || k.nonblocking) return Fail(e);
        Wait(k.s, true, 50);
    }
}
HLE_STDCALL(sendto, 6) {
    Socket k = Find(a[0]);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    sockaddr_in to{};
    if (a[4]) to = GuestAddr(a[4]);
    int n = Send(a[0], k.s, static_cast<const uint8_t*>(HostPtr(a[1])), int(a[2]), a[4] ? &to : nullptr);
    return n < 0 ? Fail(HostError()) : uint32_t(n);
}

namespace {

uint32_t SendOverlapped(uint32_t sock, uint32_t bufs, uint32_t count, uint32_t sent, uint32_t to_va, uint32_t ovl) {
    Socket k = Find(sock);
    if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
    auto data = Gather(bufs, count);
    sockaddr_in to{};
    if (to_va) to = GuestAddr(to_va);
    int n = Send(sock, k.s, data.data(), int(data.size()), to_va ? &to : nullptr);
    if (n < 0) return Fail(HostError());
    if (sent) W32(sent, uint32_t(n));
    if (ovl) Complete(ovl, 0, uint32_t(n));
    return 0;
}

uint32_t RecvOverlapped(uint32_t sock, uint32_t bufs, uint32_t count, uint32_t received, uint32_t flags, uint32_t from,
                        uint32_t fromlen, uint32_t ovl) {
    PendingRecv p{sock, ovl, from, fromlen, Spans(bufs, count)};
    for (;;) {
        Socket k = Find(sock);
        if (k.s == INVALID_SOCKET) return Fail(WSAENOTSOCK);
        std::unique_lock<std::mutex> lock(g_lock);
        int err = 0;
        int n = Recv(sock, k.s, p.spans, from, fromlen, err);
        if (n >= 0) {
            if (received) W32(received, uint32_t(n));
            if (flags) W32(flags, 0);
            if (ovl) Complete(ovl, 0, uint32_t(n));
            return 0;
        }
        if (err != WSAEWOULDBLOCK) return Fail(err);
        if (ovl) {
            W32(ovl + kOvlStatus, kOvlPending);
            if (auto o = kernel::FromHandle(R32(ovl + kOvlEvent))) kernel::ResetEvent(*o);
            g_pending.push_back(std::move(p));
            return Fail(WSA_IO_PENDING);
        }
        if (k.nonblocking) return Fail(err);
        lock.unlock();
        Wait(k.s, false, 50);
    }
}

}  // namespace

HLE_STDCALL(WSARecvFrom, 9) { return RecvOverlapped(a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]); }
HLE_STDCALL(WSARecv, 7) { return RecvOverlapped(a[0], a[1], a[2], a[3], a[4], 0, 0, a[5]); }
HLE_STDCALL(WSASendTo, 9) { return SendOverlapped(a[0], a[1], a[2], a[3], a[5], a[7]); }
HLE_STDCALL(WSASend, 7) { return SendOverlapped(a[0], a[1], a[2], a[3], 0, a[5]); }

HLE_STDCALL(WSAGetOverlappedResult, 5) {
    uint32_t ovl = a[1];
    for (;;) {
        {
            std::lock_guard<std::mutex> lock(g_lock);
            auto it = std::find_if(g_pending.begin(), g_pending.end(), [&](const PendingRecv& p) { return p.ovl == ovl; });
            if (it == g_pending.end() || TryComplete(*it)) {
                if (it != g_pending.end()) g_pending.erase(it);
                uint32_t status = R32(ovl + kOvlStatus);
                if (status == kOvlPending) {
                    t_error = WSA_IO_INCOMPLETE;
                    return 0;
                }
                if (a[2]) W32(a[2], R32(ovl + kOvlBytes));
                if (a[4]) W32(a[4], 0);
                if (status) {
                    t_error = status;
                    return 0;
                }
                return 1;
            }
        }
        if (!a[3]) {
            t_error = WSA_IO_INCOMPLETE;
            return 0;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
}
HLE_STDCALL(WSACancelOverlappedIO, 1) {
    std::lock_guard<std::mutex> lock(g_lock);
    for (size_t i = 0; i < g_pending.size();) {
        if (g_pending[i].sock == a[0]) {
            Complete(g_pending[i].ovl, WSA_OPERATION_ABORTED, 0);
            g_pending.erase(g_pending.begin() + ptrdiff_t(i));
        } else {
            i++;
        }
    }
    return 0;
}
