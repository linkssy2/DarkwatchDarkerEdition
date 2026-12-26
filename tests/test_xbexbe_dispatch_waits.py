"""Exercise the dispatcher's signal handoff independently of host scheduling order."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_xbexbe_io_apc import function, ROOT, SDK


HARNESS = r'''
#include <cstdio>
#include <cstdlib>
#include <future>
#include "kernel/kernel.h"
#define CHECK(x) do { if(!(x)){std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::_Exit(90);} }while(0)
static std::mutex resume;
static std::atomic<unsigned> wakes{0};
static thread_local std::promise<void>* entered;
struct ObservedCondition {
    std::condition_variable cv;
    void notify_one(){++wakes;cv.notify_one();}
    template<class Rep,class Period>
    std::cv_status wait_for(std::unique_lock<std::mutex>& lock,std::chrono::duration<Rep,Period> timeout){
        if(entered){entered->set_value();entered=nullptr;}
        auto status=cv.wait_for(lock,timeout);
        // Let the producer run again before the waiting thread can check its predicate.
        lock.unlock();
        {std::lock_guard gate(resume);}
        lock.lock();
        return status;
    }
};
static thread_local kernel::ThreadRef active;
static thread_local X86Context context;
alignas(64) static uint8_t memory[0x10000];
uint8_t* kernel::g_base=memory;
void logx::Write(Level,const char*,...){}
void logx::Flush(){}
namespace kernel {
Thread* Current(){return active.get();}
ThreadRef CurrentRef(){return active;}
void SuspendPoint(){}
void LogGuestStack(X86Context&,int){}
void StartHostThread(const char*,std::function<void(X86Context&)>){CHECK(false);}
uint32_t CallGuest(X86Context&,uint32_t routine,const uint32_t* args,size_t count){
    CHECK(count==3 && routine==9 && args[0]==Current()->ethread);
    CHECK(DispatchLock().try_lock());DispatchLock().unlock();
    return 0;
}
}
'''

DRIVER = r'''
using namespace kernel;
using namespace std::chrono_literals;
static ThreadRef MakeThread(){
    static std::atomic<unsigned> id{1};
    auto thread=std::make_shared<Thread>();thread->ethread=id++;return thread;
}
static auto Block(std::vector<ObjectRef> objs,bool all=false,ThreadRef target=nullptr){
    std::promise<void> start;auto ready=start.get_future();
    auto future=std::async(std::launch::async,[=,started=std::move(start)]() mutable {
        active=target ? target : MakeThread();active->ctx=&context;entered=&started;
        return Wait(objs,all,-50000000,bool(target));
    });
    CHECK(ready.wait_for(2s)==std::future_status::ready);
    return future;
}
static uint32_t Result(std::future<uint32_t>& f){
    CHECK(f.wait_for(2s)==std::future_status::ready);return f.get();
}
int main(){
    active=MakeThread();
    auto a=std::make_shared<Object>(ObjType::Event),b=std::make_shared<Object>(ObjType::Event);
    a->guest=0x400;
    std::unique_lock gate(resume);
    auto first=Block({b,a}),second=Block({a}),unrelated=Block({b});
    CHECK(SetEvent(*a)==0);
    CHECK(Wait({a},false,0,false)==kTimeout);
    CHECK(wakes==1 && R32(0x404)==0);
    gate.unlock();CHECK(Result(first)==kWait0+1);
    SetEvent(*a);CHECK(Result(second)==kWait0);
    SetEvent(*b);CHECK(Result(unrelated)==kWait0 && wakes==3);

    // An older incomplete wait-all never reserves a partial set.
    auto all=Block({a,b},true),one=Block({a});
    SetEvent(*a);CHECK(Result(one)==kWait0);
    SetEvent(*a);CHECK(Wait({a},false,0,false)==kWait0);
    SetEvent(*b);SetEvent(*a);CHECK(Result(all)==kWait0);
    CHECK(!a->signal && !b->signal && a->waiters.empty() && b->waiters.empty());
    SetEvent(*a);SetEvent(*b);CHECK(Wait({b,a},false,0,false)==kWait0 && a->signal);ResetEvent(*a);

    // Reset before either manual-reset waiter resumes. Pulse must leave no stored signal.
    gate.lock();a->notification=true;
    auto m1=Block({a}),m2=Block({a});SetEvent(*a);CHECK(ResetEvent(*a)==1);
    gate.unlock();CHECK(Result(m1)==kWait0 && Result(m2)==kWait0);
    m1=Block({a});m2=Block({a});PulseEvent(*a);
    CHECK(Result(m1)==kWait0 && Result(m2)==kWait0 && Wait({a},false,0,false)==kTimeout);
    a->notification=false;
    auto t=MakeThread();auto exiting=Block({t});
    MarkExited(*t,123);CHECK(Result(exiting)==kWait0 && t->exit_code==123 && Wait({t},false,0,false)==kWait0);

    auto s=std::make_shared<Object>(ObjType::Semaphore);s->limit=2;
    uint32_t status;auto s1=Block({s}),s2=Block({s});
    ReleaseSemaphore(*s,3,status);CHECK(status==kSemaphoreLimitExceeded);
    ReleaseSemaphore(*s,2,status);CHECK(status==kSuccess && Result(s1)==kWait0 && Result(s2)==kWait0);
    auto m=std::make_shared<Object>(ObjType::Mutant);m->signal=1;
    CHECK(Wait({m},false,0,false)==kWait0 && Wait({m},false,0,false)==kWait0);
    auto next=MakeThread();auto acquiring=Block({m},false,next);
    ReleaseMutant(*m,status);CHECK(status==kSuccess && m->owner==active->ethread);
    ReleaseMutant(*m,status);CHECK(Result(acquiring)==kWait0 && m->owner==next->ethread && m->recursion==1);

    auto owner=MakeThread(),idle=MakeThread();
    auto apc=Block({a},false,owner),other=Block({b},false,idle);
    wakes=0;QueueApc(*owner,9,owner->ethread,0,0);
    CHECK(Result(apc)==kUserApc && wakes==1 && a->waiters.empty() && !owner->alertable_wait);
    SetEvent(*b);CHECK(Result(other)==kWait0);
    CHECK(Wait({a},false,-10000,true)==kTimeout && !active->alertable_wait && a->waiters.empty());
    auto timer=std::make_shared<Object>(ObjType::Timer);auto timeout=Block({timer});
    SetTimer(timer,-10000,0,0);CHECK(Result(timeout)==kWait0 && !timer->signal && timer->waiters.empty());

    // Multiple publishers and consumers on one semaphore. Every permit is consumed exactly once.
    s->limit=4096;
    std::vector<std::thread> workers;
    for(int i=0;i<4;++i)workers.emplace_back([s]{
        active=MakeThread();for(int j=0;j<512;++j)CHECK(Wait({s},false,-50000000,false)==kWait0);
    });
    for(int i=0;i<4;++i)workers.emplace_back([s]{
        uint32_t result;for(int j=0;j<512;++j){ReleaseSemaphore(*s,1,result);CHECK(result==kSuccess);}
    });
    for(auto& w:workers)w.join();
    CHECK(!s->signal && s->waiters.empty());
    std::puts("FIFO, targeted wakes, wait-any/all, reset, pulse, exit, mutant, APC, timer and 2048 permits passed");
    std::fflush(stdout);std::_Exit(0); // Timer service lives until process shutdown.
}
'''


class DispatchWaitTests(unittest.TestCase):
    def test_actual_dispatch_and_unreserved_wake_negative_control(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        objects = (SDK / "kernel/objects.cpp").read_text(encoding="utf-8")
        objects = objects.replace("std::condition_variable cv;", "ObservedCondition cv;")
        threads = (SDK / "kernel/threads.cpp").read_text(encoding="utf-8")
        callbacks = "".join(function(threads, name) for name in ("void MarkExited(", "void QueueApc(", "bool RunApcs("))
        wake = "if (!w->done && w->TryEnd()) w->cv.notify_one();"
        self.assertEqual(objects.count(wake), 1)
        with tempfile.TemporaryDirectory(prefix="dispatch-", dir=ROOT / "build") as tmp:
            for mode in ("unreserved", "current"):
                src = objects if mode == "current" else objects.replace(wake, "w->cv.notify_one();")
                cpp, exe = Path(tmp) / f"{mode}.cpp", Path(tmp) / f"{mode}.exe"
                cpp.write_text(HARNESS + src + "\nnamespace kernel {\n" + callbacks + "}\n" + DRIVER, encoding="utf-8")
                result = subprocess.run([compiler, "-std=c++20", "-march=x86-64-v2", "-O2", "-fuse-ld=lld",
                                         "-I", str(SDK), str(cpp), "-o", str(exe)], capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
                if mode == "unreserved":
                    self.assertEqual(result.returncode, 90, result.stdout + result.stderr)
                    self.assertIn("Wait({a},false,0,false)==kTimeout", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                print(mode, (result.stdout + result.stderr).strip())


if __name__ == "__main__":
    unittest.main()
