# Voice for the assistive arm: how it talks and listens

All offline, on the laptop now, on the arm's own small computer later. No cloud. That's simpler for privacy
(nothing leaves the home) and it keeps working without wifi.

## How a conversation works

```
microphone ──> Vosk, always on ──> "stop" from the PARTIAL result ──> arm holds, robot stops talking
          └──> full sentence ──> rules (later: small LLM picks one fixed command) ──> task
task / safety events ──> short line ──> Piper or Windows voice ──> speaker
```

Three rules keep voice safe near the face:

1. **The robot never says a stop word.** Its own voice, picked up by the microphone, can't stop or start
   anything by accident. "Stopped" is spoken as "Holding still". A test checks every spoken line.
2. **While the robot talks, sentences it hears are ignored** (it would hear itself), **but "stop" never is.**
3. **"Stop" cuts the robot off mid-sentence** (barge-in) and the arm holds at once. Talking never waits for
   motion and motion never waits for talking.

The LLM, when it comes, only picks from a fixed list (fetch, drink, put back, home) and never moves the arm.
The stop word never goes through the LLM.

## What the robot says (built, in the twin demo)

| When | Says |
|---|---|
| Two cups match | "I see a red cup and a blue cup. Which one?" (never guesses) |
| Starting | "Okay, getting your red cup." |
| Cup in hand | "Got it." |
| Entering the slow zone | "Coming to you slowly now." (no surprises near the face) |
| Serving | "Here is your drink. Say thanks when you are done." |
| Stop word | "Holding still." |
| Safety stop | "I have paused for safety. Please ask your carer to check me." |
| Too close to grab | "...Please slide it a little further away from me." |

Short lines, said before each move near the person, so nothing near the face is a surprise. How much
talking people want is a question for the interviews.

## Parts (software)

| Job | Pick | Why | Licence |
|---|---|---|---|
| Stop word + simple commands | [Vosk](https://alphacephei.com/vosk/models) small model, 40 MB | streams on the CPU, gives partial words while you speak | Apache-2.0; English, Dutch and Portuguese small models exist |
| Free sentences (later) | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) small/base, or [Moonshine](https://github.com/moonshine-ai/moonshine) | better accuracy than Vosk for full sentences | MIT (Moonshine's old non-English models are non-commercial) |
| Robot voice | [Piper](https://huggingface.co/rhasspy/piper-voices) (en_US, en_GB, nl_NL, nl_BE, pt_PT, pt_BR voices) | 3.3 s of speech made in 0.13 s, first sound after 40 ms (measured here on a cloud CPU) | piper-tts 1.3+ is GPL-3.0 (the old MIT repo was archived in Oct 2025, [source](https://www.promptquorum.com/power-local-llm/piper-tts-review)); **each voice has its own dataset licence**, check before selling |
| Robot voice, no download | Windows voices via pyttsx3 | works today on the laptop | system voices |
| Nicer voice (later) | [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | very natural, Apache-2.0 | English, Brazilian Portuguese; no Dutch, no European Portuguese |
| Wake word | none for now: push-to-talk, or always listening only for the fixed phrases | openWakeWord's ready models are non-commercial | |

For a product: Vosk for stop + commands, Piper with a voice whose licence allows sale (or record our own
voice and train one), and a short legal check on GPL-3.0 (run Piper as a separate program, or use the old
MIT build).

## Parts (hardware)

- **Microphone: a USB speakerphone with built-in echo cancelling** (the kind used for video calls). It removes
  the robot's own voice from the microphone, so "stop" is heard even while the robot talks. A laptop mic works
  for first tests.
- **A second, hands-free stop that doesn't depend on voice**: the ESP32 big button now; for users who can't
  press, a head or chin switch or sip-and-puff later. A cold, a quiet voice or a noisy room can defeat a stop
  word, so voice must never be the only stop.
- Later on the arm: a small speaker in the base, the mic array near the person, not near the motors.

## Rules from the safety plan

- The robot tells the person it's a machine (EU AI Act Art. 50): the first line after power-on is
  "Hello, I'm the Robotonic arm, a robot helper." (said when `assist` starts).
- No recordings are kept. Audio stays in memory; only the words heard and the robot's answers go in the log.

## Run it (from product/sim)

```powershell
pip install pyttsx3                                  # Windows voices, nothing else needed
python -m so101_sim assist --speak system            # type requests, the twin answers out loud

pip install piper-tts sounddevice vosk               # neural voice + microphone
# voice: huggingface.co/rhasspy/piper-voices  -> en/en_US/lessac/medium/en_US-lessac-medium.onnx (+ .onnx.json)
# words: alphacephei.com/vosk/models          -> vosk-model-small-en-us-0.15
python -m so101_sim assist --speak piper --tts-voice en_US-lessac-medium.onnx --voice vosk-model-small-en-us-0.15
```

Demo video with sound: `python -m so101_sim assist --demo --video demo.mp4 --robot-voice ROBOT.onnx --user-voice YOU.onnx`.

## Test in January (on the laptop, before the arm)

1. **Stop delay**: say "stop" 20 times while the twin carries the cup. Measure from the end of the word to
   "Holding still" on screen (phone video, 60 fps). Target under 0.3 s.
2. **False stops and missed stops**: 10 minutes of normal talk and TV in the room (false stops?), and 20 "stop"s
   at normal, quiet and tired voice (missed?). Laptop mic vs speakerphone.
3. **Barge-in**: say "stop" while the robot is talking. Laptop speakers vs speakerphone.
4. **Dutch and Portuguese**: same with the nl and pt Vosk models and Piper voices ("pare", "stop", "para").
5. **Ask in the interviews**: which voice, how chatty, which stop word, and whether they want it to ask
   before every move or only the first.

## Not done yet

- Not run with a real microphone or speaker (the cloud has neither). The twin demo uses recorded voice lines.
- LLM, wake word and languages: now in Kimmy, see [KIMMY.md](KIMMY.md).
