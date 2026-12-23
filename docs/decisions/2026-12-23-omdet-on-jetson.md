# 2026-12-23 Keep OmDet-Turbo as Kimmy's one object finder on the Jetson

**What**
- Kimmy finds things by name ("get me the glass") with OmDet-Turbo tiny (Apache-2.0), in PyTorch on the Jetson GPU (FP16).
- The v4 wrist camera looks from the look pose, then from right above the thing, until the position stops moving.
- OWLv2 is the backup. NV-Grounding-DINO (NVIDIA, commercial OK) and RF-DETR nano stay as later options.
- The user still confirms before the first pick of a thing.

**Why**
- On real photos (COCO) OmDet-Turbo found 100 % of cups and 87 % of bottles at 10 % false alarms, at 0.46 s on a CPU. Only OWLv2 was better overall (91 % vs 75 %), and it was 5 times slower; on cups and bottles they tie.
- Small: 115 M parameters, about 0.5 GB, leaving about 3 GB free next to Kimmy's voice and LLM.
- In the twin with the v4 camera: 18/18 found, 2 mm median, 5 mm worst after looking closer.

**What would change it**
- Real cups or glasses missed more than 1 in 5 tries -> add OWLv2 (or NanoOWL with TensorRT).
- More than 1 s per look on the Jetson -> NV-Grounding-DINO or NanoOWL with TensorRT.
- Only fixed household names needed -> RF-DETR nano (6.8 ms on Orin Nano Super).

Details: research/2026-12-23-vision-model-choice-jetson.md.
