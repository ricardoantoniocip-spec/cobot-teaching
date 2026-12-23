# The new arm in simulation: MuJoCo now, Isaac Sim later

23 Dec 2026. One table of numbers (`robotonic_sim/model.py`) makes both files:

- `robotonic_arm.urdf`: for Isaac Sim's URDF importer and for the fast IK (`retarget.fastik`)
- `robotonic_arm.xml`: for MuJoCo, with position servos capped at each drive's torque

```
cd product/sim
python -m robotonic_sim export out/     # write both files
python -m robotonic_sim view            # MuJoCo viewer with servo sliders (runs on the laptop)
python -m robotonic_sim check           # MuJoCo vs fast IK hand position (0.0000 mm)
python -m robotonic_sim speed --payload 1.0 --shoulder-speed 30 --video cup.mp4
```

**Model.** All commands use the CAD export (project files `arm-full-cad/sim-export/`: one STL per moving part plus `arm-sim.json` with masses, centres of mass, inertias and joints) when it is there, and `export` copies the meshes next to the URDF. `--cad DIR` points to another copy (on the laptop: download that folder). `--standin` uses the old boxes. The masses are CAD estimates, about 4.8 kg from the turret up. The balance springs act as a shoulder torque assist of 6.5 N·m × sin(shoulder angle). The fingers move: grip is driven, and fingers_turn copies it.

**Shoulder cap: 25 deg/s** (set 23 Dec 2026). That's the CAD thread's estimate for the STS3250 through 1:14, with margin (no-load is about 32 deg/s). It has to be proven on the bench before a real arm uses it. It was 15.

## Result with the CAD parts (23 Dec 2026)

| Shoulder cap | Whole cycle | Cup to mouth | Shoulder peak (1 kg) | Elbow peak (1 kg) |
|---|---|---|---|---|
| 15 deg/s (old) | 54.6 s | 27.5 s | 7.6 N·m of 16.7 | 7.3 of 8.8 |
| **25 deg/s (now)** | **34.7 s** | **18.1 s** | 7.6 | 7.3 |
| 30 deg/s (40T/60T belt) | 31.2 s | 16.5 s | 7.8 | 7.3 |

The shoulder still limits every move except the slow approach to the mouth, which is 3.2 s at 2.5 cm/s. No joint reaches its torque limit with 1 kg. The elbow, at 7.3 of 8.8 N·m, has the least margin. With the stiff stand-in servos, the hand lags the plan by up to 14 mm. The 12.2 s on the SO-101 twin was a different scene (a shorter arm, the cup closer to the mouth), so compare the rows with each other, not with that number.

## Isaac Sim

**Needs** ([NVIDIA requirements](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/requirements.html)): an RTX card with RT cores (RTX 4080 class or better, 16 GB of video memory), 32 GB of RAM, a 50 GB SSD, driver 595.97 or newer, and Windows 11 or Ubuntu 24.04/26.04. Ricardo's laptop (GTX 1650 4 GB, 15 GB RAM) can't run it, so it runs in the cloud.

**Cloud** (prices checked 23 Dec 2026):
- AWS g6e.xlarge (L40S, 32 GB RAM): [$2.33/h Frankfurt, $1.97/h Stockholm](https://aws-pricing.com/g6e.xlarge.html). NVIDIA's [Isaac Sim workstation image](https://aws.amazon.com/marketplace/pp/prodview-bl35herdyozhw) is free. You view it through Amazon DCV or the web viewer.
- NVIDIA Brev, 1x L40S: NVIDIA's [own guide](https://docs.isaacsim.omniverse.nvidia.com/6.3.0/installation/install_advanced_cloud_setup_brev.html). You view it in a Chromium browser on port 8210. Only open ports 49100, 47998 and 8210 to your own IP address, because the stream has no password.
- RunPod L40S: [$1.09/h](https://www.runpod.io/pricing). The WebRTC stream [doesn't work there](https://forums.developer.nvidia.com/t/running-isaac-sim-in-a-browser-on-tcp-only-clouds-runpod-webrtc-livestream-cant-work-heres-a-novnc-approach-that-does/376664), so you'd get a slower noVNC desktop.

**Import the arm** (on the cloud machine, from the Isaac Sim folder, using NVIDIA's own script, [tutorial](https://docs.isaacsim.omniverse.nvidia.com/6.3.0/importer_exporter/import_urdf.html)). Not tested yet:

```
./python.sh standalone_examples/api/isaacsim.asset.importer.urdf/urdf_import.py \
    --urdf robotonic_arm.urdf --usd-path robotonic_arm.usd --fix-base
```

Check `--help` for the joint drive options, and set the drives to position control. Then open the USD, add a table, a cup and a camera on the hand, and press Play.

**What Isaac Sim adds over MuJoCo:** camera images that look real (ray-traced), for training and testing the wrist camera's detector and for marketing renders. It also has ready-made rooms and objects, and Isaac Lab for training many copies of the arm at once on the GPU. For speed, torques, reach and IK, MuJoCo gives the same answers for free and runs on the laptop.
