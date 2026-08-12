---
description: Measure a room from a 3D scan and draw a dimensioned floor plan
---

Use the `room-plan:room-plan` skill.

Treat any arguments passed to this command — "$ARGUMENTS" — as the scan to work
from: a path to a `.glb` / `.gltf` or a zip containing one. If no scan is given, look
for one in the current directory, and if there is none, ask for a capture before
measuring anything.

Follow the skill's order. In particular do not skip step 6: measure freely, then stop
and confirm the orientation, the openings, what stays and the wall assignment with
the user before drawing anything. The geometry comes from the mesh; what it means
does not.
