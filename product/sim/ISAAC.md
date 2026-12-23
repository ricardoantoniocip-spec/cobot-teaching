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

**This is a stand-in.** Joint positions, axes and limits come from the CAD (v4/v5), and the grip point is the three-finger gripper's (208 mm from the wrist pitch). But the shapes are boxes, and the masses are estimates that add up to about 6.3 kg (the CAD says about 6.6 kg). There are no balance springs and the fingers don't move yet. The CAD thread will export one mesh per moving part, with mass properties, into project files `arm-full-cad/sim-export/`. Then `model.py` will load those instead of the boxes.

## First result (stand-in, cup of water or 1 kg in the hand)

| Shoulder cap | Whole cycle | Cup to mouth | Shoulder peak (1 kg) | Elbow peak (1 kg) |
|---|---|---|---|---|
| 15 deg/s (CAD note) | 54.6 s | 27.5 s | 9.8 N·m of 16.7 | 7.2 of 8.8 |
| 30 deg/s | 31.2 s | 16.5 s | 11.0 | 7.2 |
| 45 deg/s | 27.3 s | 14.9 s | 11.7 | 7.2 |

The shoulder's speed sets the pace for almost every move. At the 15 deg/s in the CAD note, the new arm takes over twice as long as the 12.2 s the SO-101 twin needs. Above about 45 deg/s, the 20 cm/s hand limit and the base turn take over. So the RA-1 1:14 shoulder needs to reach about 30–45 deg/s, and that's the first thing to check on the bench. No joint hits its torque limit, even with 1 kg and no springs. With the stiff stand-in servos, the hand lags the plan by up to 13 mm.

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
