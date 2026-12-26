# Kimmy arm v7.3: export for the simulator

v7.3 = v7.2 with the grip opening to 75 deg (was 55) so wide mugs fit inside the fingers. Meshes, masses and the grip point are the same as v7.2; only the grip and fingers_turn limits and the opening table changed.

Same layout as `../sim-export/` (v6), so it can be swapped in.

- `meshes/<link>.stl`: one mesh per link, metres, global frame, model pose (all joints 0, grip 38.5 deg). No per-link offset.
- `arm-sim.json`: masses, centre of mass, inertia, joints (axis points, limits, speeds), grip point, grip opening vs angle, wrist camera (pose, 1280x720, 100 deg), known clash limits, spring notes.
- `parts/<body>.stl` + `parts.json`: visible parts only, one file per part with name, link and colour, decimated to about 96,000 triangles in total for phones. Same frame and pose. Hidden parts (electronics in the box, servos inside housings, belts, small pulleys) are left out.
- `kimmy-arm-v7.2-visible.glb`: the same visible parts in one coloured GLB, one named node per part.
- Full CAD: `../v7/robotonic-arm-v7.2-assembly.step`.

What changed from v6:
- The tool side is 12 mm longer (wire coil chamber at the roll). Roll axis point x 0.262, grip/finger axes x 0.3347, grip point [0.390, 0, 0.414], camera lens x 0.32325.
- New links content: cable covers on turret, upper arm, forearm and wrist; roll chamber; control box hood; v7 PSU, springs and guards.
- New optional link `wheelchair_mount` (fixed under the base; leave out on a table).

All values are estimates from the CAD model and are untested. Printed masses are scaled to the filament estimate.
