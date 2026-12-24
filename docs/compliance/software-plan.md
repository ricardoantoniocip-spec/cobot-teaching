# Software development plan (IEC 62304 structure)

Version 0.1, 24 Dec 2026. Written from public summaries of IEC 62304:2006+A1:2015 (edition 2 is still a draft). Not reviewed by a consultant yet.

## Safety class

Proposed **class B**: a software failure could lead to injury that is not serious, because the hardware stop chain (stop button, hand stop, 0.5 s off-delay timer, relays) cuts servo power without any software. If the review of the stop chain (gap 4) finds that software is needed to prevent serious injury, the safety firmware on the ESP32 moves to class C.

## Software items

| Item | Runs on | Class | Notes |
|---|---|---|---|
| Safety firmware | ESP32 | B (C if needed, see above) | Watchdog on Jetson heartbeat (200 ms), stop inputs, relay drive and read-back, power-on stop-chain self-test, torque caps, event log |
| Safety program | Jetson | B | Stop word, motor current and temperature, position error; own process, highest priority |
| Motion and skills | Jetson | B | Paths, slow zone, keep-out zones, refuses unsafe moves |
| Voice and Kimmy chat | Jetson | A, if it can only pick from the fixed command list and every move passes the checks above | Mute affects chat only, never the stop word |
| Vision | Jetson | A, under the same condition | Confirm before first pick |
| Cloud companion | Cloud | A | No motion commands possible; chat only; opt-in |

## Rules

1. Requirements live in the repo, each with an ID, and each safety requirement links to a hazard in [risk-management-file.md](risk-management-file.md).
2. Every change goes through a pull request with tests. Safety items need a test that shows the hazard control works.
3. Releases are tagged; the version is shown at start-up and written in the event log.
4. Known bugs go in a problem list with their safety impact.
5. Updates must be signed and must not install while the arm moves.

## Third-party software (SOUP)

| Name | Version now | Used for | Class of item using it |
|---|---|---|---|
| LeRobot | 0.6.1 | Servo drivers on the SO-101 | B |
| MuJoCo | 3.3 or newer | Simulation, not on the device | Tools only |
| PyTorch, torchvision, timm, transformers | torch 2.4+, transformers 4.55+ | Object detector | A |
| OmDet-Turbo (omlab/omdet-turbo-swin-tiny-hf) | Hugging Face, Apache-2.0 | Finds objects by name | A |
| OpenCV (contrib) | 4.8+ | Camera, markers | A |
| MediaPipe | 0.10.14+ | Arm tracking from video, not on the device | Tools only |
| NumPy | 1.26+ | Everywhere | B |
| Vosk | vosk-model-small-en-us-0.15 plus small NL and PT models | Stop word | B |
| faster-whisper | Whisper small (CTranslate2) | Speech to text | A |
| Qwen3-1.7B | GGUF, one quantisation (Q8_0 or Q4_K_M) | Chat, command choice | A |
| Piper | voices en_GB alan, nl pim, pt_PT tugao | Kimmy's voice | A |
| ESP32 Arduino core | 3.0.7 | Safety firmware | B |
| SparkFun VL53L5CX library | 1.0.3 | Wrist distance sensor | B |
| pyserial | 3.5 | Laptop link to the safety box | B |

Exact library versions and file hashes are recorded at the first Jetson install (see research/2026-12-23-jetson-ai-architecture.md, PR 66); any change needs a new test run. Each SOUP entry needs a pinned version, its known bugs that matter for safety, and a note on how a failure is caught.

## Not done yet

Safety requirements SR-01 to SR-14 now exist in product/arm/README.md (PR 70). Still to do: full software requirements list, architecture document (the AI plan diagram is a start), unit and integration test plan for the ESP32 firmware, and the problem list.
