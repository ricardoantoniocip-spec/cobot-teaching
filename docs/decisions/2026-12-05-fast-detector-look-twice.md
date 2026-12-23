# 2026-12-05 Fast local detector, look twice with a wrist camera, confirm before the first pick

**What**
- Finding an object by name for the assistive arm uses OmDet-Turbo tiny (Apache-2.0). It runs on the laptop, offline, at about 0.6 s per picture on a CPU. LLMDet tiny stays as the slower "accurate" option.
- The wrist camera looks twice: once from a look pose, then from right above what it found.
- A fixed camera with the table marker keeps working as before.
- Before the first pick of an object, the user confirms what the camera found.
- No depth camera and no extra computer for now.

**Why**
- LLMDet took about 5 s per picture on a CPU, too slow for "get me the cup".
- In the twin, the second look brings the wrist camera from 14 mm to 4 mm, and fixed cameras get 2-3 mm, all without depth.
- Small open detectors give their best guess even when the object is not there ("red cup" -> the red carton on take 1). Colour and look-alike checks catch some of these, not all.

**What would change it**
- On real hardware, error above about 10 mm after the second look, or height errors on tall objects -> buy a depth camera (D405).
- The GPU can't hold the detector plus the LLM -> run the LLM on the CPU or buy a small computer.
- A detector with a commercial licence that is better at names -> swap it in with `--model`.

Details: research/2026-12-05-vision-and-voice-local.md, hardware/vision-voice-shopping-list.md.
