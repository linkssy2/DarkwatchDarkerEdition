"""Compile the production popup renderer against Darkwatch's pinned ImGui."""
from pathlib import Path
import os, shutil, subprocess, tempfile, unittest
ROOT=Path(__file__).resolve().parents[1]
class OnlineMenu(unittest.TestCase):
    def test_production_navigation(self):
        self.build_and_run(True)

    def build_and_run(self, private):
        imgui=ROOT/'build/xbexbe/_deps/imgui-src'
        self.assertTrue((imgui/'imgui.cpp').is_file())
        with tempfile.TemporaryDirectory(prefix='online-guide-test-',dir=ROOT/'build') as tmp:
            exe=Path(tmp)/'test.exe'
            command=[shutil.which('clang++'),'-std=c++20','-O1','-fuse-ld=lld',
                '-I'+str(imgui),'-I'+str(ROOT/'xbexbe/src'),'-I'+str(ROOT/'xbexbe/src/common/online_guide'),
                str(ROOT/'tests/online_menu_fixture.cpp')]
            command += [str(imgui/name) for name in ('imgui.cpp','imgui_draw.cpp','imgui_tables.cpp','imgui_widgets.cpp')]
            command += ['-lwinhttp','-lshell32','-lcomdlg32','-lwindowscodecs','-lole32','-o',str(exe)]
            if private:
                command += ['-DDARKWATCH_PRIVATE_ONLINE','-I'+str(ROOT/'third_party/XboxXBERecomp/runtime'),'-lbcrypt','-lcrypt32']
            run=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            run=subprocess.run([str(exe)],capture_output=True,text=True,timeout=60)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            print(run.stdout.strip())
if __name__=='__main__': unittest.main()
