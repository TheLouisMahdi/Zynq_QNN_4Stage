
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str((_PROJECT_ROOT / 'code/04_system/final')))
from patch_board_bsp import patch_phy, MARKER
from launch_live import verify_deployed_arm
from evidence import sha
import launch_live


class DeploymentToolsTests(unittest.TestCase):
    def test_launcher_defaults_to_live_webcam_and_forwards_explicit_source(self):
        for flags,expected in (([],['--camera','0']),(['--camera','2'],['--camera','2']),
                               (['--camera-url','rtsp://camera/video'],['--camera-url','rtsp://camera/video'])):
            with patch.object(sys,'argv',['launch_live.py','--skip-program',*flags]), \
                 patch.object(launch_live,'preflight',return_value={'board':'192.168.1.10','port':5000}), \
                 patch.object(launch_live,'wait_port'), \
                 patch.object(launch_live.subprocess,'run',side_effect=AssertionError('Unexpected JTAG')), \
                 patch.object(launch_live.subprocess,'call',return_value=0) as call:
                self.assertEqual(launch_live.main(),0)
                command=call.call_args.args[0]
                self.assertIn('--live',command)
                self.assertIn('--autostart',command)
                position=command.index(expected[0]);self.assertEqual(command[position:position+2],expected)

    def test_webcam_preflight_does_not_program_board_or_open_camera(self):
        with patch.object(sys,'argv',['launch_live.py','--preflight','--camera','0']), \
             patch.object(launch_live,'preflight',return_value={'files':'PASS'}), \
             patch.object(launch_live,'wait_port',side_effect=AssertionError('Unexpected network access')), \
             patch.object(launch_live.subprocess,'run',side_effect=AssertionError('Unexpected JTAG')), \
             patch.object(launch_live.subprocess,'call',side_effect=AssertionError('Unexpected GUI/camera')):
            self.assertEqual(launch_live.main(),0)

    def test_bad_webcam_index_is_rejected_before_board_access(self):
        with patch.object(sys,'argv',['launch_live.py','--camera','-1']), \
             patch.object(launch_live,'preflight') as preflight, self.assertRaises(SystemExit):
            launch_live.main()
        preflight.assert_not_called()

    def source(self, folder, text):
        path = Path(folder)/'ps7_cortexa9_0/libsrc/lwip213_v1_1/src/contrib/ports/xilinx/netif/xemacpsif_physpeed.c'
        path.parent.mkdir(parents=True); path.write_text(text); return path

    def test_bsp_patch_is_idempotent_and_includes_detection_and_dispatch(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.source(folder, '#define PHY_REALTEK_IDENTIFIER 0x1c\n'
                               'if ((phy_reg != PHY_ADI_IDENTIFIER)) {}\n'
                               'if (phy_identity == PHY_TI_IDENTIFIER) {}\n')
            patch_phy(Path(folder)); once = path.read_bytes(); patch_phy(Path(folder))
            self.assertEqual(once, path.read_bytes())
            self.assertEqual(path.read_text().count(MARKER), 1)
            self.assertIn('zqnn_jl2121_speed(xemacpsp, phy_addr)', path.read_text())
            self.assertIn('(phy_reg != PHY_JL2121_IDENTIFIER)', path.read_text())

    def test_unknown_sdk_layout_is_rejected_without_partial_write(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.source(folder, '#define PHY_REALTEK_IDENTIFIER 0x1c\nunknown SDK source\n')
            original = path.read_bytes()
            with self.assertRaises(ValueError): patch_phy(Path(folder))
            self.assertEqual(path.read_bytes(), original)

    def test_extracted_release_needs_runtime_artifacts_without_sdk_build_tree(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            names = ['artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/zqnn_arm_ps.elf',
                     'fpga/builds/system_p8_idx32/zqnn_system_wrapper.bit',
                     'fpga/builds/system_p8_idx32/zqnn_system.xsa', 'code/02_arm_ps/src/main.c']
            hashes = {}
            for name in names:
                path = root/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'fixture')
                hashes[name] = sha(path)
            build = {'status': 'PASS', 'backend': 'REAL', 'files': dict(hashes)}
            build['files']['artifacts/vitis/arm_ps_p8_idx32/headless_bsp/ps7_cortexa9_0/lib/libxil.a'] = 'absent-build-only'
            verify_deployed_arm(build, {'files': hashes}, root)
            (root/'code/02_arm_ps/src/main.c').write_bytes(b'changed')
            with self.assertRaises(ValueError): verify_deployed_arm(build, {'files': hashes}, root)


if __name__ == '__main__': unittest.main()
