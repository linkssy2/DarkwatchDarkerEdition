"""Actual alertable wait and APC publication at the predicate/sleep boundary."""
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
#define CHECK(x) do { if(!(x)){std::fprintf(stderr,"line %d: %s\n",__LINE__,#x);std::exit(90);} }while(0)
static bool old_source=false, inject_boundary=false;
static std::promise<void> release_publisher, publisher_entered, publisher_finished;
static std::atomic<bool> waiting{false}, count_first_notify{false};
static std::atomic<unsigned> notify_before_wait{0};
static void PublisherReached(){if(inject_boundary)publisher_entered.set_value();}
static void BeforeWait(){
 if(!inject_boundary)return;
 release_publisher.set_value();publisher_entered.get_future().wait();
 // Old publication can finish while the waiter still holds DispatchLock.
 // In the fixed path the publisher is excluded until real wait unlocks it.
 if(old_source)publisher_finished.get_future().wait();
 inject_boundary=false;
}
struct ObservedCondition {
 std::condition_variable cv;
 void notify_one(){
  if(count_first_notify.exchange(false)&&!waiting.load())++notify_before_wait;
  cv.notify_one();
 }
 template<class Rep,class Period>
 std::cv_status wait_for(std::unique_lock<std::mutex>& lock,std::chrono::duration<Rep,Period> timeout){
  BeforeWait();waiting=true;auto status=cv.wait_for(lock,timeout);waiting=false;return status;
 }
};
alignas(64) static uint8_t memory[0x10000];
uint8_t* kernel::g_base=memory;
static thread_local kernel::ThreadRef active;
static unsigned callbacks=0;
static bool nested=false;
static kernel::ObjectRef callback_timer;
void logx::Write(Level,const char*,...){}
void logx::Flush(){}
namespace kernel {
Thread* Current(){return active.get();}
ThreadRef CurrentRef(){return active;}
void SuspendPoint(){}
void LogGuestStack(X86Context&,int){}
void StartHostThread(const char*,std::function<void(X86Context&)>){CHECK(false);}
}
'''

DRIVER = r'''
namespace kernel {
uint32_t CallGuest(X86Context&,uint32_t routine,const uint32_t* args,size_t count){
 CHECK(count==3&&routine>=10&&routine<=14);++callbacks;
 // Both locks must be released before executing any guest callback.
 CHECK(DispatchLock().try_lock());DispatchLock().unlock();
 CHECK(!Current()->alertable_wait);
 CHECK(Current()->apc_lock.try_lock());Current()->apc_lock.unlock();
 if(routine==10){CHECK(args[0]==101&&args[1]==102&&args[2]==103);
  if(nested){nested=false;QueueApc(*Current(),11,201,202,203);}
 }else if(routine==11){CHECK(args[0]==201&&args[1]==202&&args[2]==203);}
 else if(routine==13){
  CancelTimer(*callback_timer);
  SetTimer(callback_timer,-10000,0,0,CurrentRef(),14,0x4321);
 }
 return 0;
}
}
int main(int argc,char** argv){
 using namespace kernel;CHECK(argc==2);old_source=std::string(argv[1])=="prior";
 active=std::make_shared<Thread>();active->ethread=0x1000;X86Context ctx{};active->ctx=&ctx;
 auto target=active;
 inject_boundary=true;count_first_notify=true;nested=true;
 std::thread publisher([target]{release_publisher.get_future().wait();QueueApc(*target,10,101,102,103);publisher_finished.set_value();});
 CHECK(Wait({},false,INT64_MAX,true)==kUserApc);publisher.join();
 CHECK(callbacks==2&&target->apcs.empty());
 std::printf("predicate/sleep boundary: notifications before wait=%u callbacks=%u\n",notify_before_wait.load(),callbacks);
 // No elapsed-time assertion: old notification is proven before the waiter is
 // registered; the real CV's existing poll eventually drains the queued APC.
 CHECK(notify_before_wait==0);
 QueueApc(*target,12,1,2,3);
 CHECK(Wait({},false,0,false)==kTimeout&&callbacks==2&&target->apcs.size()==1);
 CHECK(Wait({},false,0,true)==kUserApc&&callbacks==3&&target->apcs.empty());
 auto event=std::make_shared<Object>(ObjType::Event);event->signal=1;
 QueueApc(*target,12,1,2,3);
 CHECK(Wait({event},false,0,true)==kWait0&&callbacks==3&&target->apcs.size()==1);
 CHECK(Wait({},false,0,true)==kUserApc&&callbacks==4);
 // Actual TimerLoop calls QueueApc while holding the timer mutex, after its
 // dispatcher scope. Callback can cancel/re-arm a timer without inversion.
 auto timer=std::make_shared<Object>(ObjType::Timer);callback_timer=timer;
 SetTimer(timer,-10000,0,0,target,13,0x1234);
 CHECK(Wait({},false,-50000000,true)==kUserApc&&callbacks>=5&&callbacks<=6);
 if(callbacks==5)CHECK(Wait({},false,-50000000,true)==kUserApc);
 CHECK(callbacks==6);
 // Concurrent publishers preserve each complete tuple and callback ownership.
 std::vector<std::thread> senders;
 for(unsigned j=0;j<8;j++)senders.emplace_back([target]{for(unsigned i=0;i<32;i++)QueueApc(*target,12,i,i,i);});
 for(auto& sender:senders)sender.join();
 CHECK(Wait({},false,0,true)==kUserApc&&callbacks==262&&target->apcs.empty());
 std::puts("actual APC wake, alertable gating, event precedence, nested callbacks, timers and concurrent publishers passed");
 // Existing timer service has process lifetime, as in the production runtime.
 std::fflush(stdout);std::_Exit(0);
}
'''


class ApcWakeTests(unittest.TestCase):
    def test_actual_wait_boundary_and_original_negative_control(self):
        compiler = shutil.which("clang++")
        if not compiler:
            self.skipTest("clang++ required")
        objects = (SDK / "kernel/objects.cpp").read_text(encoding="utf-8")
        self.assertEqual(objects.count("std::condition_variable cv;"), 1)
        objects = objects.replace("std::condition_variable cv;", "ObservedCondition cv;")
        threads = (SDK / "kernel/threads.cpp").read_text(encoding="utf-8")
        queue = function(threads, "void QueueApc(")
        guard = "    std::lock_guard<std::mutex> dispatch(DispatchLock());\n"
        self.assertEqual(queue.count(guard), 1)
        queue = queue.replace("{\n", "{\n    PublisherReached();\n", 1)
        run = function(threads, "bool RunApcs(")
        with tempfile.TemporaryDirectory(prefix="apc-wake-", dir=ROOT / "build") as tmp:
            folder = Path(tmp)
            for name in ("current", "prior"):
                q = queue if name == "current" else queue.replace(guard, "")
                source = HARNESS + objects + "\nnamespace kernel {\n" + q + run + "\n}\n" + DRIVER
                cpp, exe = folder / f"{name}.cpp", folder / f"{name}.exe"
                cpp.write_text(source, encoding="utf-8")
                build = subprocess.run([compiler, "-std=c++20", "-march=x86-64-v2", "-O2", "-fuse-ld=lld",
                                        "-I", str(SDK), str(cpp), "-o", str(exe)],
                                       capture_output=True, text=True, timeout=60)
                self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
                result = subprocess.run([str(exe), name], capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0 if name == "current" else 90, result.stdout + result.stderr)
                self.assertIn("notifications before wait=" + ("0" if name == "current" else "1"), result.stdout)
                print(name + ": " + result.stdout.strip())


if __name__ == "__main__":
    unittest.main()
