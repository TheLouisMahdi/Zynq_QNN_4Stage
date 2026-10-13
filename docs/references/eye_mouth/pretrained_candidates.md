# Ready-Made Eye/Mouth Candidates

Research date: 2026-10-13. Goal: improve the accelerator demonstration using
existing trained weights, without making model training the project's objective.
No candidate below was activated or measured on the board during this search.

| Candidate | Task | Published artifact / result | Recommendation |
| --- | --- | --- | --- |
| Intel open-closed-eye-0001 | Eye open/closed | ONNX 46,164 bytes; 0.0113 M parameters; 0.0014 GFLOPs; publisher reports 95.84% accuracy on its MRL split | First eye-model candidate for a hardware mapping study |
| PINTO OCEC-P | Eye open/closed | Downloadable ONNX; publisher reports 112 KB and F1 0.9924 | Alternative eye model; inspect actual graph before choosing hardware changes |
| PINTO VSDLM-P | Mouth open/closed | Downloadable ONNX; publisher reports 112 KB and F1 0.9502 | First mouth-model candidate |

Reported accuracy/F1 belongs to each publisher's evaluation, not this webcam or
board. F1 is not accuracy. Published CPU latency is not Cortex-A9 timing and
must not be used as this project's accelerator speedup evidence.

## Sources and weights

Intel model description:
https://github.com/openvinotoolkit/open_model_zoo/tree/master/models/public/open-closed-eye-0001
Official download metadata and preprocessing:
https://github.com/openvinotoolkit/open_model_zoo/blob/master/models/public/open-closed-eye-0001/model.yml
ONNX weights:
https://storage.openvinotoolkit.org/repositories/open_model_zoo/public/2022.1/open-closed-eye-0001/open_closed_eye.onnx
The documented input is 1x3x32x32 BGR, output is [open, closed]. The conversion
metadata uses mean 127 and scale 255; verify the exact ONNX input contract when
building an inference adapter. The metadata links an Apache-2.0 license.

OCEC repository (MIT):
https://github.com/PINTO0309/OCEC
Smallest released ONNX:
https://github.com/PINTO0309/OCEC/releases/download/onnx/ocec_p.onnx

VSDLM repository (MIT):
https://github.com/PINTO0309/VSDLM
Smallest released ONNX:
https://github.com/PINTO0309/VSDLM/releases/download/onnx/vsdlm_p.onnx
Despite the speech-related project title, its classifier training labels are
closed/open mouth and its output is an open-mouth probability. Its full demo
also uses a separate detector; that detector is not included in the classifier's
112 KB size. The actual released variant's preprocessing/shapes/operators must
be inspected before hardware mapping. Do not assume a training example describes
every exported variant.

## Relationship to the current accelerator

The frozen FPGA implements a particular 64x64x3 Conv16/32/64 + Pool + GAP + FC3
network and QCFG weight layout. ONNX weights from these candidates cannot simply
replace that configuration. Different shapes, channels, operators and output
contracts require graph mapping, numerical conversion and potentially PL changes.
No direct binary compatibility was established by this search.

Recommended order:
1. Keep existing board deployment and same-model ARM/FPGA timing as the primary
   accelerator deliverable. Do not block it on these application models.
2. Inspect Intel's small eye model first for a minimal hardware adaptation.
3. Inspect VSDLM-P for the mouth application after the eye path is established.
4. Keep image/ROI preparation on the laptop. Clearly identify any classification
   performed on the laptop rather than on FPGA.
5. Compare the SAME deployed numerical model/input on ARM and FPGA. Include DMA
   transfer overhead in a separate end-to-end measurement. Small models do not
   guarantee acceleration when transport overhead dominates.

These classifiers provide state/probability, not a physical opening percentage.
Relative eye/lip opening can be measured with landmarks and user-specific
calibration, using the references in README.md.

Heavy DINOv2/ViT models are excluded from the shortlist to avoid unnecessary
hardware scope. No retraining is proposed as the default path. Quantization may
still require representative calibration images and a numerical/quality check.

Use this saved summary in later tasks. Revisit upstream sources only when a
specific implementation question or version change requires it.
