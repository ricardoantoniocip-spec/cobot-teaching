# Care home jobs in the simulation (arm v6, 24 Dec 2026)

This is a simulation of an unbuilt design. It uses the free MuJoCo simulator and the CAD export from `arm-full-cad/sim-export` (three-finger gripper, masses estimated from the CAD). The shoulder is capped at 25 deg/s, which hasn't been proven on the bench yet. The design is unchanged.

```
cd product/sim
python -m robotonic_sim jobs                      # table of results
python -m robotonic_sim jobs --video jobs.mp4     # labelled video, 2x speed
```

The scene has the arm on a table and a seated person on its right. Every job goes the same way: approach the object from above, grip it (0.8 s), lift, carry it to the person (slowing down over the last 10 cm, or 2.5 cm/s inside the slow zone near the mouth), hold it for 1.5 s, back out, and go home. The object's weight is on the hand for the whole run, which is the worst case.

| Job | Weight | Result | Time to reach the person | Why / note |
|---|---|---|---|---|
| Cup of water to the mouth | 0.35 kg | works | 18.1 s | 3.2 s of that is the slow approach to the mouth |
| Phone from the table to the hand | 0.20 kg | works | 13.1 s | It can't reach straight down at 44 cm, so the hand comes in at 45°. Lifting a flat phone (a 9 mm edge) is not simulated and is the real risk, so a phone stand or dock would help. |
| TV remote from the far corner to the hand | 0.15 kg | works | 16.9 s | 52 cm out, hand at 40° |
| Glasses case at the edge of reach | 0.10 kg | **fails** | | 2.5 cm out of reach. At table height the arm reaches **54 cm**, and the case was at 56 cm. |
| 1 L water bottle to the hand | 1.05 kg | works | 14.5 s | Tight: the elbow has 1.3 N·m spare and the wrist 1.1 N·m |
| Book from the shelf behind the arm | 0.40 kg | works | 20.0 s | The base turn reaches behind |
| Tin from a shelf 55 cm above the table | 0.40 kg | works | 14.0 s | At 60 cm it still works, at 70 cm it's 1.2 cm short, and at 80 cm it's 11 cm short |
| Remote dropped on the floor | 0.15 kg | **fails** | | 76 cm out of reach. The floor is 75 cm below a table top, or about 50 cm below a wheelchair mount. The arm reaches about 58 cm from its shoulder. |

## What this means for the design (no changes made)

- **The floor is the big gap.** A care home user drops things, and from a table or wheelchair mount the arm can't get there with any hand angle. This backs up the "sliding lift" next step, or a lower mount, or a reacher tool.
- **Table reach is 54 cm.** Anything further away has to be placed closer, or the arm has to be mounted nearer the table centre.
- **Heavier items:** a 1 L bottle is just over the 1 kg design payload, and the elbow is the tightest joint. A full 1.5 L bottle would go past it.
- **Speed:** the shoulder still sets most move times. At 25 deg/s, every job reaches the person in 13 to 20 s.

## What is not simulated

Whether the fingers really hold each object (there is no grip physics), collisions of the arm with the person or the furniture (only "hand into the table" is checked), the springs' real geometry, and servo backlash. The masses are CAD estimates.
