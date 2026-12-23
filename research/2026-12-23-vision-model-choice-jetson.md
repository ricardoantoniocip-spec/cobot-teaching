# Which model finds "the glass" on the Jetson? (23 Dec 2026)

Question: what is the best and most efficient way for Kimmy to find a named thing ("get me the glass") and give its position in robot mm, all on the Jetson Orin Nano Super 8 GB, next to Kimmy's voice and LLM? Open models from Hugging Face and NVIDIA, commercial licence only.

## Answer

**Keep OmDet-Turbo tiny as the one detector.** It finds cups best of all five models we tested, it is the fastest that also has a usable score cut-off, it is small (115 M parameters, about 0.5 GB on the GPU), and it is Apache-2.0. The software around it is now finished for the twin, and ready for the real wrist camera.

Backup, if real photos show misses: OWLv2 base. It was the most accurate overall in our test, but 5 times slower on a CPU, and our code does not support it yet (small job).

## Test 1: real photos (COCO, find by name)

Each model was asked for one name per photo. 30 photos that have the thing and 30 that don't, per name (15 for remote control). "Found" = the best box matches the real one, with the score cut-off set so that at most 10 % of the empty photos give a false alarm. 4-core cloud CPU; times are rough because runs shared the CPU.

| Model | Licence | Params | Found (all) | Cup | Bottle | Bowl | Remote | s per photo (CPU) |
|---|---|---|---|---|---|---|---|---|
| **OmDet-Turbo tiny** (our default) | Apache-2.0 | 115 M | 75 % | **100 %** | 87 % | 57 % | 40 % | **0.46** |
| OWL-ViT B/32 | Apache-2.0 | 153 M | 78 % | 83 % | 87 % | 70 % | 67 % | 0.25 |
| OWLv2 B/16 | Apache-2.0 | 155 M | **91 %** | 97 % | 87 % | 90 % | 93 % | 2.2 |
| LLMDet tiny (our "accurate") | Apache-2.0 | 173 M | 81 % | 93 % | 90 % | 60 % | 80 % | 3.4 |
| MM-Grounding-DINO tiny | Apache-2.0 | 173 M | 43 % | 53 % | 40 % | 37 % | 40 % | 3.3 |

Small sample (about 26-30 photos per name), so differences under about 10 points are noise. On cups and bottles, the things Kimmy fetches, OmDet-Turbo and OWLv2 tie. Script and raw numbers: research/2026-12-23-vision-bench/.

Model pages: [OmDet-Turbo](https://huggingface.co/omlab/omdet-turbo-swin-tiny-hf), [OWL-ViT B/32](https://huggingface.co/google/owlvit-base-patch32), [OWLv2](https://huggingface.co/google/owlv2-base-patch16-ensemble), [LLMDet tiny](https://huggingface.co/iSEE-Laboratory/llmdet_tiny), [MM-Grounding-DINO tiny](https://huggingface.co/openmmlab-community/mm_grounding_dino_tiny_o365v1_goldg).

## NVIDIA options (not run here, published numbers)

| Option | What it is | Speed on Jetson | Licence | Verdict |
|---|---|---|---|---|
| NV-Grounding-DINO (TAO) | Grounding DINO Swin-T, find by name | Orin Nano 8 GB: 3.36 FPS (batch 4, FP16); AGX Orin: 11.94 FPS ([NGC](https://catalog.ngc.nvidia.com/orgs/nvidia/teams/tao/models/grounding_dino)) | NVIDIA Open Model License, commercial use allowed ([model card](https://docs.api.nvidia.com/nim/reference/nvidia-nv-grounding-dino)) | Good later option. Only runs with TAO or TensorRT, and it is bigger. |
| NanoOWL | OWL-ViT with TensorRT | AGX Orin 95 FPS (B/32); Orin Nano "TBD" ([GitHub](https://github.com/NVIDIA-AI-IOT/nanoowl)) | Apache-2.0 | The fast path if we ever switch to OWL. |
| RF-DETR nano (Roboflow) | Fixed 80 COCO classes (cup, bottle, wine glass, bowl) | 6.8 ms on Orin Nano Super, TensorRT FP16; COCO 48.4 AP ([Roboflow](https://roboflow.com/blog/best-vision-models-for-edge-deployment-2)) | Apache-2.0 | Very fast but only fixed names, no "my blue mug". Weights host blocked in this cloud, so not tested here. |

Excluded again: YOLO-World and YOLOE (AGPL), HaMeR and WiLoR (non-commercial). "Open Face" models are for faces; Kimmy finds objects, and we never test on a real face (mouth marker only).

## Memory on the Jetson (8 GB shared)

Estimates, not measured on a Jetson yet:

| Part | GB |
|---|---|
| Linux + desktop off | ~1.5 |
| Kimmy voice + LLM (Vosk, faster-whisper small, Qwen3 1.7B Q8, Piper) | ~3.0 |
| OmDet-Turbo, PyTorch CUDA FP16 | ~0.5 |
| Free | ~3 |

OmDet-Turbo has no official TensorRT export, so on the Jetson it runs in plain PyTorch on the GPU (FP16). Expect well under 1 s per look; we time it on the day the Jetson arrives.

## Test 2: the v4 arm's wrist camera in the twin

`python -m so101_sim vision-test --layouts 6` puts a red cup, blue cup and yellow bottle in 6 layouts and looks with the v4 camera (OV9732, 100° lens, URDF from the CAD numbers).

- First look from the look pose: found 18/18, median 23 mm, worst 76 mm.
- Then the arm moves the camera right above each thing and looks again (up to 3 times): **found 18/18, median 2 mm, worst 5 mm.**
- Fixed today: straight from above a cup is just a round top, so the detector was less sure and lost 3 of 18. Now it accepts a weaker box of the same colour near the middle of the picture, where it expects the thing.

Twin things are plain cylinders, so the twin tests the geometry, not how well the detector knows a real cup. Pictures: project files vision/2026-12-23/.

## What still needs the real camera (from 7 January)

1. Real cups and glasses on his table: does OmDet-Turbo find them? (A glass is the hardest: see-through.)
2. Lens calibration with a printed checkerboard (`python -m retarget.find calibrate-camera`).
3. Wrist calibration: where the camera really sits (`calibrate-wrist`).
4. Speed and memory on the Jetson with Kimmy running.
5. Kitchen light, glare and clutter.

## How to run it

- Twin: `python -m so101_sim vision-test` (the real test), and `python -m so101_sim assist --detector` (Kimmy's "get my red cup" demo with the detector on the twin's top camera instead of colour blobs; only a smoke test).
- Seen in the smoke test: the yellow SO-101 itself was called "yellow bottle", and the arm hid the blue cup. On the real arm: look before the arm is in the picture, and drop boxes on the arm (to do once the real camera is on).
- Real SO-101 with wrist camera: `python -m so101_sim assist --port COM4 --webcam 1 --camera camera.json --wrist wrist_camera.json`.
- Kimmy: `python -m so101_sim kimmy --port COM4 --webcam 1 --camera camera.json --wrist wrist_camera.json` (or `kimmy --detector` in the twin). In code, `vision.real_finder(...)` is the `finder=`; it returns the same `Seen` list as before.
