from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import hashlib
import json
import re
import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = _PROJECT_ROOT / 'code'
HOST = ROOT / "01_host"
sys.path.insert(0, str(HOST))

from app.host_protocol import HEADER_SIZE, VISUAL_META_SIZE, MessageType  # noqa: E402


def macro(text: str, name: str) -> int:
    m = re.search(rf"^#define\s+{re.escape(name)}\s+([^\s/]+)", text, re.M)
    if not m:
        raise AssertionError(f"missing macro {name}")
    token = m.group(1).rstrip("uUlL")
    return int(token, 0)


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.arm_h = (ROOT / "02_arm_ps/include/network_protocol.h").read_text()
        cls.arm_cfg = (ROOT / "02_arm_ps/include/app_config.h").read_text()
        cls.qnn_h = (_PROJECT_ROOT / 'fpga/source/hls/qnn_core.hpp').read_text()
        cls.release = json.loads((ROOT / "04_system/config/release_config.json").read_text())
        cls.manifest = json.loads((ROOT / "04_system/config/model_manifest.json").read_text())

    def test_protocol_header_and_enum_match(self):
        self.assertEqual(HEADER_SIZE, 64)
        self.assertEqual(macro(self.arm_h, "ZQNN_HEADER_BYTES"), 64)
        pairs = dict(re.findall(r"ZQNN_MSG_([A-Z0-9_]+)\s*=\s*(0x[0-9A-Fa-f]+)", self.arm_h))
        self.assertEqual(set(pairs), set(MessageType.__members__))
        for name, item in MessageType.__members__.items():
            self.assertEqual(int(pairs[name], 16), int(item))
        self.assertEqual(self.release["protocol"]["major"], 1)
        self.assertEqual(self.release["protocol"]["minor"], 0)
        self.assertEqual(self.release["hardware"]["par_mac"], 8)

    def test_payload_and_visual_contract(self):
        self.assertEqual(VISUAL_META_SIZE, 32)
        self.assertEqual(macro(self.arm_cfg, "ZQNN_VISUAL_META_BYTES"), 32)
        self.assertEqual(macro(self.arm_cfg, "ZQNN_MAX_PAYLOAD_BYTES"), 32768)
        host_cfg = json.loads((HOST / "config/project_config.json").read_text())
        self.assertEqual(host_cfg["network"]["max_payload_bytes"], 32768)
        for key in ("release_config", "model_manifest", "accelerator_config"):
            self.assertTrue((HOST / host_cfg[key]).resolve().is_file(), key)
        self.assertEqual(self.release["protocol"]["max_payload_bytes"], 32768)
        self.assertEqual(32 + 64 * 64 * 3, 12320)
        self.assertLessEqual(12320, 32768)
        self.assertLessEqual(
            (ROOT / "04_system/config/config_v1.qcfg").stat().st_size,
            32768,
        )

    def test_model_shape_numeric_contract(self):
        self.assertEqual(self.manifest["input"]["shape"], [64, 64, 3])
        nc = self.manifest["numeric_contract"]
        self.assertEqual(nc["weights"], "int8_symmetric")
        self.assertEqual(nc["activations"], "int8_symmetric")
        self.assertEqual(nc["bias"], "int32")
        self.assertEqual(nc["accumulator"], "int32")
        self.assertEqual(nc["zero_point"], 0)
        self.assertEqual(nc["rounding"], "nearest_ties_away_from_zero")
        self.assertEqual(macro(self.arm_cfg, "ZQNN_INPUT_WIDTH"), 64)
        self.assertEqual(macro(self.arm_cfg, "ZQNN_INPUT_HEIGHT"), 64)
        self.assertEqual(macro(self.arm_cfg, "ZQNN_INPUT_CHANNELS"), 3)
        self.assertEqual(macro(self.qnn_h, "QNN_INPUT_W"), 64)
        self.assertEqual(macro(self.qnn_h, "QNN_INPUT_H"), 64)
        self.assertEqual(macro(self.qnn_h, "QNN_INPUT_C"), 3)
        self.assertEqual(macro(self.arm_cfg, "ZQNN_OUTPUT_CLASSES"), 3)
        self.assertEqual(macro(self.qnn_h, "QNN_OUTPUT_CLASSES"), 3)
        numeric = [layer for layer in self.manifest["layers"] if layer["op"] in ("conv2d", "fc")]
        arm_scale = re.search(r"#define\s+ZQNN_LOGIT_SCALE\s+\(1\.0f\s*/\s*([0-9.]+)f\)", self.arm_cfg)
        self.assertIsNotNone(arm_scale)
        self.assertEqual(numeric[-1]["quant"]["output_scale"], 1.0 / float(arm_scale.group(1)))

    def test_qcfg_v1_crc_and_size(self):
        blob = (ROOT / "04_system/config/config_v1.qcfg").read_bytes()
        magic, version, desc_bytes, config_version, total_bytes, crc, layers, r0, r1 = struct.unpack(
            "<4sHHIIIIII", blob[:32]
        )
        self.assertEqual(magic, b"QCFG")
        self.assertEqual(version, 1)
        self.assertEqual(desc_bytes, 32)
        self.assertEqual(config_version, 1)
        self.assertEqual(total_bytes, len(blob))
        self.assertEqual(layers, 4)
        self.assertEqual((r0, r1), (0, 0))
        self.assertEqual(zlib.crc32(blob[32:]) & 0xFFFFFFFF, crc)
        self.assertEqual(len(blob), macro(self.qnn_h, "QNN_EXPECTED_CONFIG_BYTES"))
        self.assertLessEqual(len(blob), macro(self.qnn_h, "QNN_MAX_CONFIG_BYTES"))

    def test_manifest_weight_hash(self):
        weights = (ROOT / "04_system/config/weights.bin").read_bytes()
        self.assertEqual(hashlib.sha256(weights).hexdigest(), self.manifest["weights_sha256"])
        source = (_PROJECT_ROOT / 'tests/fpga/vectors/model_a/weights.bin').read_bytes()
        self.assertEqual(weights, source)

    def test_dma_and_cache_contract(self):
        accel_h = (ROOT / "02_arm_ps/include/accelerator_runtime.h").read_text()
        accel_c = (ROOT / "02_arm_ps/src/accelerator_runtime.c").read_text()
        vivado = (_PROJECT_ROOT / 'fpga/source/vivado/common.tcl').read_text()
        self.assertIn("aligned(64)", accel_h)
        self.assertIn("Xil_DCacheFlushRange", accel_c)
        self.assertIn("Xil_DCacheInvalidateRange", accel_c)
        self.assertEqual(macro(self.arm_cfg, "ZQNN_DMA_TIMEOUT_US"), 50000)
        self.assertIn("CONFIG.c_include_sg {0}", vivado)
        self.assertIn("CONFIG.c_m_axis_mm2s_tdata_width {64}", vivado)
        self.assertIn("S_AXI_HP0", vivado)

    def test_hls_interface_and_application_agnostic_pl(self):
        accel = (_PROJECT_ROOT / 'fpga/source/hls/qnn_accel.cpp').read_text()
        self.assertIn("#pragma HLS INTERFACE axis port=s_axis", accel)
        self.assertIn("#pragma HLS INTERFACE axis port=m_axis", accel)
        self.assertIn("#pragma HLS INTERFACE s_axilite port=command", accel)
        text = "\n".join(
            p.read_text(errors="ignore").lower()
            for p in (_PROJECT_ROOT / 'fpga/source/hls').glob("qnn_*.[ch]pp")
        )
        self.assertNotIn("fatigue", text)
        self.assertNotIn("drows", text)

    def test_traceability_fields_exist(self):
        for field in ("session_id", "frame_id", "config_version", "timestamp_us"):
            self.assertRegex(self.arm_h, rf"\b{field}\b")
        main = (ROOT / "02_arm_ps/src/main.c").read_text()
        self.assertRegex(main, r"\bjob_id\b")
        self.assertIn("send_invalid_result", main)
        self.assertIn("handle_completion", main)


if __name__ == "__main__":
    unittest.main(verbosity=2)
