# Holiday study guide, 15 Dec 2026 - 7 Jan 2027

Page version: https://claude.ai/artifact/8TYiQbXNUUcUMrZGM99w58

Phone only, about 3-5 hours a week. Seven topics, each tied to your arm. Do them in the week order below; skip anything that feels like work on a beach day.

## Week by week

- **15-21 Dec, Flight + LLMs:** Karpathy talk on the plane. 3Blue1Brown transformer lesson. Quiz on LLMs and the voice plan.
- **22-28 Dec, Christmas, light:** ACT page, SmolVLA blog, one podcast episode. Quiz on evaluation (your 4/20 result).
- **29 Dec-4 Jan, Vision + IK:** Camera and calibration videos. Modern Robotics ch 4-6, a few short videos a day.
- **5-7 Jan, Arm, joints, gears:** Gear calcs by hand in a notebook. Sketch joints and the camera mount. Write the CAD to-do list for 8 Jan.

## How to use Claude on holiday

- Download videos and PDFs on hotel Wi-Fi before the flight.
- Ask me: "Quiz me on <topic> from the holiday guide, 5 questions, one at a time, harder if I get them right." Voice works too.
- Ask me: "Explain <concept> using my SO-101 as the example."
- Answer in your own words; I'll mark it and add the gaps to learning/progress.md when you're back.
- Keep one paper page per topic: three things you learned, one question for the arm redesign.

## 1. LLMs and AI agents

*For: Voice + planner (laptop, later Jetson)*

**Why it matters:** Your voice plan is: speech to text, an LLM turns "get me the red cup" into a short plan of robot skills (find, pick, bring, stop), then the arm runs them. You need to know what an LLM is good at (language, choosing a skill) and what it must never do (move joints directly, or be the stop button).

**Core concepts**

- Tokens, next-token prediction and the context window. Why an LLM can sound sure and still be wrong.
- Pre-training vs fine-tuning vs prompting. For Robotonic you only prompt; you don't train an LLM.
- Tool use (function calling): the LLM picks from a fixed list like find(object), pick(), bring_to_mouth_marker(), stop(). Your code checks every call before the arm moves.
- Workflows vs agents: a fixed pipeline you control is safer than an open-ended agent for a medical-ish device.
- Latency budget: speech to text + LLM + vision can take seconds, so the stop word must bypass the LLM (keyword spotter or ESP32 button, under 0.3 s).

**Free resources (phone friendly)**

- [Andrej Karpathy, Intro to Large Language Models (1 h talk)](https://www.youtube.com/watch?v=zjkBMFhNj_g) (Video, good on the plane)
- [3Blue1Brown, Transformers explained visually](https://www.3blue1brown.com/lessons/gpt) (Video + text)
- [Anthropic, Building effective agents](https://www.anthropic.com/research/building-effective-agents) (Article, 15 min)

**Ask Claude to quiz you**

- Why should the stop word never go through the LLM?
- Give me a skill list for 'bring me a drink'. Which calls must the code refuse?
- What is the difference between a workflow and an agent, and which fits Robotonic now?
- What happens if the user's sentence names an object the detector can't find?

## 2. Machine learning and robot learning

*For: ACT and SmolVLA via LeRobot*

**Why it matters:** Your own ACT policy scored 4/20 in the twin at 20k steps. To improve it you need to know what the model learns, why more and more varied demos help, and how to measure progress honestly. This is also Tess's next lesson: evaluation.

**Core concepts**

- Supervised learning: inputs (images + joint angles), targets (next actions), loss, gradient descent. Train vs validation split.
- Behaviour cloning and its main weakness: small errors push the robot into states it never saw in the demos.
- ACT: predicts a chunk of ~50-100 future actions at once and blends them, which smooths motion and reduces drift.
- VLAs (SmolVLA): a vision-language model plus an action head, so one model can follow "pick the red cup". Needs more data and compute than ACT.
- Evaluation: fixed start positions, at least 20 trials, report the success rate with its uncertainty. 4/20 means roughly 8% to 42% (95% interval), so 4/20 vs 6/20 is not yet a real difference.
- Failure taxonomy: sort failed trials into missed grasp, dropped, wrong place, collision, timeout. Fix the biggest group first.

**Free resources (phone friendly)**

- [3Blue1Brown, Neural networks series (chapters 1-4)](https://www.3blue1brown.com/topics/neural-networks) (Video + text)
- [Hugging Face, Robot learning tutorial (LeRobot)](https://huggingface.co/spaces/lerobot/robot-learning-tutorial) (Long read, do in parts)
- [ACT / ALOHA project page (Tony Zhao et al.)](https://tonyzhaozh.github.io/aloha/) (Short page + videos)
- [Hugging Face blog, SmolVLA](https://huggingface.co/blog/smolvla) (Article)

**Ask Claude to quiz you**

- Explain action chunking to a production engineer in three sentences.
- My policy scored 4/20. Design a fair 20-trial test for the next model.
- Why does behaviour cloning drift, and what does ACT do about it?
- When would I pick SmolVLA over ACT for the assistive arm?

## 3. Vision systems

*For: Wrist cam + OmDet-Turbo find-by-name*

**Why it matters:** `find look --object "red cup"` turns a name into a position in mm. Every mm of error there becomes a missed grasp. Knowing the camera model and calibration lets you tell whether an error comes from the detector, the calibration or the arm.

**Core concepts**

- Pinhole camera model: focal length, principal point, pixel to ray. Lens distortion and why you calibrate it.
- Intrinsics vs extrinsics. Hand-eye calibration: where the wrist camera sits relative to the gripper (the transform you get from FK).
- Depth from one camera is ambiguous. You fix it with the table marker, by looking twice from two poses, or with the VL53L5CX ToF sensor.
- Open-vocabulary detection (OmDet-Turbo): text prompt in, boxes + scores out. Thresholds, false positives, confirm before the first pick.
- Error budget: detector box error + calibration error + arm repeatability. Measure each part separately.

**Free resources (phone friendly)**

- [Shree Nayar, First Principles of Computer Vision (camera, calibration, stereo)](https://fpcv.cs.columbia.edu/) (Short videos + notes)
- [Hugging Face, Computer vision course](https://huggingface.co/learn/computer-vision-course) (Read selected units)
- [OmDet-Turbo model docs](https://huggingface.co/docs/transformers/model_doc/omdet-turbo) (Reference)

**Ask Claude to quiz you**

- Walk me from a pixel in the wrist image to a point in robot mm. Which transforms do I need?
- Why does looking twice from two poses fix depth?
- My cup is found 15 mm off. List the three likely sources and how I'd test each.
- What is hand-eye calibration and how often must I redo it?

## 4. Kinematics and IK

*For: SO-101 now, 0.5 m arm next*

**Why it matters:** Your minor covered this, so this is a refresh with the newer screw-theory view. Your own IK solver once stalled at a joint limit (33 mm miss where a 0.1 mm answer existed), and the new arm's link lengths decide what it can reach at a table and a mouth height.

**Core concepts**

- Forward kinematics with DH vs product of exponentials (screw axes). Same answer, PoE is easier to set up from CAD.
- Jacobian: joint speeds to tool speed. Singularities are where it loses rank: arm stretched out, wrist axes aligned.
- Numerical IK: Newton-Raphson and damped least squares. Why damping helps near singularities, and why joint limits can trap the solver.
- Workspace and dexterity: reachable vs reachable in the needed orientation (cup upright at the mouth marker).
- 5-DoF limits (SO-101): you can't set all 6 pose values, so choose which orientation to give up.

**Free resources (phone friendly)**

- [Modern Robotics videos (Kevin Lynch), chapters 4-6](https://hades.mech.northwestern.edu/index.php/Modern_Robotics_Videos) (2-6 min videos)
- [Modern Robotics book, free PDF](https://hades.mech.northwestern.edu/index.php/Modern_Robotics) (Book)

**Ask Claude to quiz you**

- Why can damped least squares get stuck at a joint limit, and two ways to fix it?
- Where are the singularities of a 5-DoF SO-101-style arm?
- For 0.5 m reach, how would I split upper arm and forearm length, and why?
- Explain the Jacobian transpose and what it tells me about torque at the tool.

## 5. Arm design, dynamics and control

*For: 0.5 m reach, 1 kg payload*

**Why it matters:** You already know the static torques (shoulder ~8 Nm, 12 Nm with margin). The next step is to see how mass, speed and stiffness trade off, and what makes an arm safe next to a face. These decide the redesign spec you sketch on paper.

**Core concepts**

- Static torque: payload + link + motor masses times lever arm. Every gram at the wrist costs the most torque at the shoulder, so put motors close to the base.
- Gravity compensation with springs (your concept render): fewer Nm needed from the shoulder and less sag.
- Dynamics: inertia and acceleration torque on top of gravity. Why slow moves need far less torque than fast ones.
- Control: position PID inside the servo, what the gains do, and why stiff position control is unsafe near people. Torque limits and current sensing as safety.
- Stiffness and deflection: printed links bend. Deflection at the tip adds to vision error, like the ~4° shoulder sag you saw.
- Safety basics: speed and force limits, slow zone, a hardware stop that cuts power, never test near a real face.

**Free resources (phone friendly)**

- [Modern Robotics videos, chapter 8 (dynamics) and 11 (force control)](https://hades.mech.northwestern.edu/index.php/Modern_Robotics_Videos) (Videos)
- [The Robot Brains podcast (Pieter Abbeel)](https://shows.acast.com/the-robot-brains) (Podcast, for walks)

**Ask Claude to quiz you**

- Move 200 g of motor from the elbow to the shoulder: how much shoulder torque do I save at full reach?
- Size a spring to cancel half the shoulder gravity torque. What changes with angle?
- Why is a stiff position-controlled arm risky near a person, and what can I do with STS servos?
- Estimate tip deflection of a 250 mm PETG tube link under 1 kg.

## 6. Joints and actuators

*For: STS3215 / STS3250 + RA-1*

**Why it matters:** You decided to keep the STS servos and add the RA-1 gearbox, with STS3250 on shoulder, elbow and wrist pitch as the likely upgrade. Each joint choice sets torque, speed, backlash, back-drivability and cost.

**Core concepts**

- Servo spec sheets: stall torque vs rated torque, speed, voltage. Design to rated (often about a third of stall), not stall.
- Gear ratio trade: torque up, speed down, reflected inertia up by ratio squared, back-drivability lost at high ratios.
- Output encoder (AS5600) after the gearbox: measures the real joint angle, so backlash and slip show up.
- Bearings and load paths: the gearbox should carry torque, not the arm's bending load. Use a big bearing at the output.
- Drive types: planetary, cycloidal, harmonic, capstan, belt. Backlash, efficiency, size and printability.
- Wiring and power: 12 V for STS3250, 7.4 V for STS3215, common ground, peak current at stall.

**Free resources (phone friendly)**

- [How To Mechatronics, best 3D-printed drive for robotics](https://howtomechatronics.com/how-it-works/what-is-the-best-3d-printed-drive-for-your-next-robotic-project/) (Article + video)
- [RR1 robot arm, split-ring planetary assembly log](https://hackaday.io/project/196907-rr1-real-robot-one-revision-2/log/241677-advanced-assembly-of-a-split-ring-planetary-gearbox) (Build log)

**Ask Claude to quiz you**

- STS3250 with 1:14 on the shoulder: what output torque at rated and at stall, with 80% efficiency?
- Why does reflected inertia scale with ratio squared, and why does it matter for safety?
- Where should the AS5600 magnet sit on the RA-1, and what does it tell me that the servo can't?
- Planetary vs cycloidal vs capstan for the shoulder: pick one and defend it.

## 7. Gear calculations

*For: RA-1: m1.5, 12/30/72, 1:7*

**Why it matters:** RA-1 is your own design, so you should be able to check every number by hand before printing: ratio, sizes, whether it assembles, and whether a printed tooth survives shoulder torque.

**Core concepts**

- Module and pitch diameter: d = m x z. RA-1: sun 18 mm, planet 45 mm, ring 108 mm (ring tip about 105 mm, your envelope).
- Planetary geometry: z_ring = z_sun + 2 x z_planet (72 = 12 + 60). Ratio with ring fixed: 1 + z_ring / z_sun = 1 + 72/12 = 7.
- Assembly condition: (z_sun + z_ring) / number of planets must be a whole number. 84 / 3 = 28, so 3 planets fit evenly.
- Pressure angle (25° on RA-1), undercut on small pinions, profile shift. Why 12 teeth is near the limit.
- Tooth strength: Lewis bending formula, face width, and a rough allowable stress for PLA/PETG. Spur vs herringbone.
- Backlash, efficiency per stage (printed: guess 80-90%), and how stages multiply.

**Free resources (phone friendly)**

- [KHK Gear Technical Reference (free PDF)](https://khkgears.us/media/izojpong/gear_guide1.pdf) (PDF, read the planetary and strength parts)
- [How To Mechatronics, 3D-printed drives (planetary section)](https://howtomechatronics.com/how-it-works/what-is-the-best-3d-printed-drive-for-your-next-robotic-project/) (Article)

**Ask Claude to quiz you**

- Check RA-1: ratio, centre distance sun-planet, and the assembly condition with 3 and with 4 planets.
- Run a Lewis bending check on the sun tooth at 12 Nm output. What face width do I need in PETG?
- What does a 25° pressure angle give me over 20°, and what does it cost?
- Two RA-1 stages vs RA-1 plus a 1:2 belt: compare ratio, efficiency, backlash and size.

## Sources checked 2026-12-14

All links above were found by web search or fetched on 2026-12-14. YouTube and some sites could not be opened from the cloud sandbox, so those were checked through search results only.
