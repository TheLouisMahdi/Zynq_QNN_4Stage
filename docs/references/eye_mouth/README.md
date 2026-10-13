# Eye and Mouth References

Saved on 2026-10-13 for the eye/mouth opening task. These are reference documents,
not executable models or evidence that the current FPGA deployment is complete.

## Saved documents

| File | Purpose | Original source |
| --- | --- | --- |
| `Soukupova_Cech_2016_Eye_Blink_Detection.pdf` | Soukupova and Cech, *Real-Time Eye Blink Detection using Facial Landmarks*, 2016. Defines the eye aspect ratio (EAR), used to describe eye opening. | https://cmp.felk.cvut.cz/ftp/articles/cech/Soukupova-CVWW-2016.pdf |
| `MediaPipe_Blendshape_V2_Model_Card.pdf` | Official Google model card. Describes the landmark-based blendshape model, coefficient outputs, intended use, and limitations. This is a model card, not a research paper. | https://storage.googleapis.com/mediapipe-assets/Model%20Card%20Blendshape%20V2.pdf |

## Implementation documentation

Ready-made classifier shortlist, download links, and FPGA compatibility limits:
[pretrained_candidates.md](pretrained_candidates.md).

- Face Landmarker overview and downloadable model:
  https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker
- Official Python guide:
  https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker/python
- Official output names, including eyeBlinkLeft, eyeBlinkRight, and jawOpen:
  https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/python/vision/face_landmarker.py

## Agreed interpretation

- Use facial landmarks to locate eyes and lips and measure relative opening.
- EAR is an eye-opening ratio. A lip-gap-to-mouth-width ratio is a proposed
  project measurement; it is not presented here as a result of the EAR paper.
- A displayed opening percentage requires person-specific open/closed reference
  values. It is not a classification probability or an accuracy percentage.
- Blendshape coefficients describe facial expressions; jawOpen is not a direct
  measurement of lip separation. Geometric lip measurements better match that
  particular requirement.
- Invalid, missing, or stale observations must produce UNKNOWN.
- MediaPipe execution on the laptop does not establish FPGA inference. The
  current fixed FPGA network needs its own compatible weights and integration.
- No claim of greater than 80% accuracy follows from these references alone.

## Reuse policy

These sources were already consulted during the initial investigation. Use this
README as the short reference in subsequent work. Do not re-download or re-read
the documents on every task. Revisit a document only when a specific formula,
model limitation, implementation question, or conflicting result requires it.
Check live documentation only when an API/version change is relevant.

For newly used papers, save a legally accessible copy in this folder and add its
title, source URL, and concrete role to this README. Do not collect unrelated
papers. Local file hashes are recorded in reference_hashes.json.
