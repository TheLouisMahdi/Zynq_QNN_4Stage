"""Decode FPGA INT8-derived logits; no neural inference runs in this module.

Mouth calibration requires six known closed-lip frames of the current person.
Scores can drift across people/crop/lighting. Reset calibration when that
context changes; failed or missing calibration produces UNKNOWN, not CLOSED.
"""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
from dataclasses import dataclass, field
import math
import numbers
import statistics


def validate_logits(logits):
    if len(logits)!=3 or any(isinstance(x,bool) or not isinstance(x,numbers.Integral) or not -128<=x<=127 for x in logits):
        raise ValueError('Expected three signed INT8-derived integer logits')
    if logits[2]!=0:raise ValueError('Reserved FPGA output must be zero')


def sigmoid(logit):
    return 1/(1+math.exp(-float(logit)/32))


@dataclass
class EyeMouthDecoder:
    eye_closed_threshold: float
    mouth_logit_margin: int = 12
    neutral_samples: int = 6
    baseline: float | None = None
    _neutral: list = field(default_factory=list,repr=False)

    def __post_init__(self):
        if not 0<self.eye_closed_threshold<1 or self.mouth_logit_margin<=0 or self.neutral_samples<3:
            raise ValueError('Invalid eye threshold or neutral mouth calibration policy')

    def reset(self):
        self.baseline=None;self._neutral.clear()

    @classmethod
    def from_manifest(cls,manifest):
        if manifest.get('task')!='eye_mouth_state_v1':raise ValueError('Expected eye/mouth model')
        decision=manifest['mouth_decision']
        if decision['mode']!='neutral_baseline_logit_delta':raise ValueError('Unsupported mouth decision mode')
        return cls(float(manifest['heads'][0]['threshold']),int(decision['margin_logit_units']),int(decision['neutral_samples']))

    def add_neutral_frame(self,logits,*,valid=True):
        """Call only while the user holds known closed lips; invalid frames do not count."""
        if not valid:return False
        validate_logits(logits)
        if self.baseline is not None:return True
        self._neutral.append(int(logits[1]))
        if len(self._neutral)<self.neutral_samples:return False
        baseline=float(statistics.median(self._neutral))
        # Saturated/highly inconsistent neutral scores cannot provide a usable
        # higher open threshold in the signed INT8 output range.
        if baseline+self.mouth_logit_margin>=127 or max(self._neutral)-min(self._neutral)>64:
            self._neutral.clear();raise ValueError('Unstable or saturated closed-lip baseline; recalibrate')
        self.baseline=baseline;return True

    def decode(self,logits,*,valid=True):
        if not valid:return {'eye':'UNKNOWN','mouth':'UNKNOWN','valid':False}
        validate_logits(logits)
        eye_probability=sigmoid(logits[0])
        result={'eye':'CLOSED' if eye_probability>=self.eye_closed_threshold else 'OPEN',
                'eye_closed_probability':eye_probability,'mouth':'UNKNOWN','valid':True,
                'mouth_calibrated':self.baseline is not None}
        if self.baseline is not None:
            residual=float(logits[1])-self.baseline
            result.update(mouth='OPEN' if residual>=self.mouth_logit_margin else 'CLOSED',
                          mouth_logit_delta=residual,
                          mouth_relative_score=sigmoid(residual),
                          mouth_relative_threshold=sigmoid(self.mouth_logit_margin))
        return result
