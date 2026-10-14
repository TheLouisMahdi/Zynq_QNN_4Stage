
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import unittest
from app.eye_mouth_decode import EyeMouthDecoder


class EyeMouthDecodeTests(unittest.TestCase):
    def test_unknown_until_six_valid_known_neutral_frames(self):
        decoder=EyeMouthDecoder(.5)
        for _ in range(5):self.assertFalse(decoder.add_neutral_frame([0,-70,0]))
        self.assertEqual(decoder.decode([10,-50,0])['mouth'],'UNKNOWN')
        self.assertFalse(decoder.add_neutral_frame([0,-70,0],valid=False))
        self.assertTrue(decoder.add_neutral_frame([0,-70,0]))
        self.assertEqual(decoder.baseline,-70.)

    def test_person_offset_does_not_change_mouth_state_after_neutral_calibration(self):
        for offset in (-70,6):
            decoder=EyeMouthDecoder(.5)
            for _ in range(6):decoder.add_neutral_frame([-5,offset,0])
            self.assertEqual(decoder.decode([-5,offset+11,0])['mouth'],'CLOSED')
            self.assertEqual(decoder.decode([10,offset+12,0])['mouth'],'OPEN')
            self.assertEqual(decoder.decode([10,offset+12,0])['eye'],'CLOSED')

    def test_invalid_or_new_session_does_not_reuse_state(self):
        decoder=EyeMouthDecoder(.5)
        for _ in range(6):decoder.add_neutral_frame([0,0,0])
        self.assertEqual(decoder.decode([0,50,0],valid=False),{'eye':'UNKNOWN','mouth':'UNKNOWN','valid':False})
        decoder.reset();self.assertEqual(decoder.decode([0,50,0])['mouth'],'UNKNOWN')

    def test_reserved_nonzero_float_or_out_of_range_result_is_rejected(self):
        decoder=EyeMouthDecoder(.5)
        for logits in ([0,0,1],[0,128,0],[0,1.2,0],[True,0,0]):
            with self.assertRaises(ValueError):decoder.decode(logits)

    def test_saturated_or_unstable_neutral_pose_is_rejected(self):
        for values in ([126]*6,[-100,0,20,40,60,100]):
            decoder=EyeMouthDecoder(.5)
            with self.assertRaises(ValueError):
                for value in values:decoder.add_neutral_frame([0,value,0])
            self.assertIsNone(decoder.baseline)


if __name__=='__main__':unittest.main()
