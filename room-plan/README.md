# room-plan

Measure a real room from a phone scan, then lay it out to scale.

You scan the room with a LiDAR or photogrammetry app and export `.glb`. This works
out how big it actually is, which wall can take a 210 cm sideboard, which opening is
a window and which is a door to the floor, and what furniture is already in the way.
Then it draws a dimensioned plan and builds a sheet you can hand to someone.

```
/floor-plan scan.glb
```

## Why not just read the numbers off the app

Because the obvious numbers are wrong in ways that look right.

- **The bounding box overstates the room.** One real scan's box read 4.87 × 7.89 m
  against a true 4.50 × 5.60 m, inflated by the drift you leave while walking and by
  the capture sitting 1.25° off its own export axes.
- **A top-down projection is a solid blob**, because floor, furniture and ceiling all
  land on top of each other. Measurements come off horizontal cut planes instead,
  with the interior flood-filled, which also discards the drift outside the room.
- **Floor area is the wrong question.** Furniture fits against a wall, so what matters
  is the longest uninterrupted run on each wall, at furniture height and above it.
- **A window and a door look identical in plan.** Both are a recess. What separates
  them is the height at which the opening starts, which also gives you the sill.

## What you get

- `MEASUREMENTS.txt`, `WALLS.txt`: wall-to-wall dimensions, clear height, per-wall
  clear runs, openings, existing furniture, each with the method that produced it
- `floorplan.svg` and a 3x `.png`: a dimensioned plan with the measured shell, the
  proposed furniture, the existing furniture that stays, door swings, sight lines and
  circulation
- `plan.html`: a self-contained sheet pairing a photograph of the room with the
  target and the plan, ready to publish
- `ROOM.md`: what was measured and what it forces on the plan

## Requirements

- **Python 3**, standard library only. No numpy, no imaging package.
- **Headless Chrome** to rasterise the SVG. The SVG itself needs nothing.
- **A `.glb` / `.gltf` scan at real-world scale.** Polycam, Scaniverse and anything
  built on Apple RoomPlan export this.

## What it cannot do

- **Verify absolute scale.** That is inherited from the capture app and cannot be
  checked from the file. Every figure scales linearly from it, so one wall measured
  by hand validates the whole sheet. The skill asks for that measurement and says why.
- **Tell you what anything means.** Which opening is the balcony door, which wall the
  television goes on, which furniture stays: none of that is in the mesh. The skill
  measures, then stops and asks, because guessing it is where this goes wrong.
- **Survey to the millimetre.** Scan warp is real: one capture's floor was flat to
  13 cm and its ceiling to 24 cm. Figures are quoted to ±5 cm and should be.
