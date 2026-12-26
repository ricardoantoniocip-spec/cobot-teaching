# Kimmy arm v7.5 DRAFT: export for the simulator

v7.5 = v7.4 (Gemini 305 at 45 deg, grip opens to 75 deg) with draft finger pads that grip better. It's easy to undo, and v7.4 is kept for comparison. Untested.

What changed from v7.4:
- `thumb` and `fingers` meshes: the pads are 3.5 mm thick (was 2.5) with three 1 mm grooves, so each pad face stands 1 mm further into the grip. The opening table is about 2-3 mm smaller at each angle.
- Pad material TPU 85A (was 95A). No friction value has been measured: see `pads` in arm-sim.json.
- New `grip_force` block: **0.5 N m at the grip servo is the highest safe grip**. At that force the printed fingers and thumb test at strength factors 2.0 and 2.03 against a target of 2. With 60% more, the thumb gear teeth crush (factor 1.26). A stronger grip needs thicker fingers and a stronger thumb gear first.

Everything else is as in v7.4 (see ../sim-export-v7.4/README.md). All values are estimates from the CAD model. Have a qualified person check the design before anything is built or used.

In this repo copy, meshes identical to v7.2 are links to ../sim-export-v7.2/meshes, and controller_box.stl (21 MB, off the arm, not used by the sim) is left out.
