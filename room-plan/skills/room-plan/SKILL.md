---
name: room-plan
description: >-
  Use when a room has to be laid out or checked against reality: furniture that must fit, an
  interior-design brief to validate, "will this sofa work", "how big is this room", a floor
  plan, or when the user hands over a 3D scan (.glb / .gltf / a zip of one) of a room.
  Measures the real shell from the scan (dimensions, per-wall clear runs, windows vs doors,
  existing furniture), confirms the semantics with the user, then draws a dimensioned scaled
  plan and publishes a plan sheet.
---

# room-plan

Two halves, and **the second one is where this goes wrong**:

1. **Measure** the shell from the scan. Deterministic, and the scripts do it.
2. **Interpret** it. Which opening is a balcony door, which wall the television is on,
   which furniture stays. **None of that is in the mesh.**

Every error in the session that produced this skill came from step 2 being guessed
instead of asked: a mirrored plan, the TV on the wrong wall, a window that was a
balcony door, a single door leaf that was two, and a table that was never accounted
for. The geometry was right the whole time. So: measure freely, then **stop and
confirm before drawing**.

This skill owns the shell and the fit. It does not own taste or money.

| Question | Owner |
|---|---|
| How big, which wall is usable, where are the openings, what is already in it | **this skill** |
| What it should look like, what to buy, what to sell | the room's own brief document |
| Can we afford it | the user, and whatever tracks their budget |

Keep everything for one room in a `<room>-scan/` folder next to the scan: the
`.glb`, the raw tool output, the drawing, the page, and a `ROOM.md` recording what
was measured. That folder is the deliverable, not the conversation.

The tools ship with this skill. Set this once, then the commands below work as
written:

```bash
SKILLDIR="${CLAUDE_PLUGIN_ROOT}/skills/room-plan"
```

## 0. Get a scan

Tell the user, in these terms:

> Scan the room with a phone LiDAR / photogrammetry app and export **.glb** (glTF
> binary) at real-world scale. Walk the whole perimeter slowly, include the ceiling
> and the floor, and do not rush the corners. Then send the file (a zip is fine).

Requirements that actually matter: **.glb or .gltf**, real-world scale, the whole
room in one capture. Polycam, Scaniverse and anything built on Apple RoomPlan all
export this. Ask which app they used and note it in `ROOM.md`, because the absolute
scale is inherited from it and cannot be checked from the file.

A RoomPlan-based export may carry **named nodes** (`Wall`, `Window`, `Door`). If so,
read them and skip most of the measuring. A raw photogrammetry mesh carries nothing,
which is the case to assume.

No scan available? Steps 1 to 5 can be replaced by hand measurements. Steps 6 to 9
are unchanged and still carry most of the value.

## 1. Ingest and look

```bash
unzip -o <export>.zip -d <room>-scan/
python3 "$SKILLDIR/scripts/glb_inspect.py" <room>-scan/scan.glb
```

Check for node names, `extras`, node transforms. If the meshes are unnamed with
identity transforms, everything below has to be derived from geometry.

## 2. Measure the shell

```bash
python3 "$SKILLDIR/scripts/measure.py" scan.glb | tee MEASUREMENTS.txt
```

Gives wall-to-wall dimensions, clear height, floor area, and three independent
cross-checks. Also writes `outline.svg` / `.png` of the flood-filled interior.

**Never quote the raw bounding box.** In one real scan it read 4.87 × 7.89 m
against a true 4.50 × 5.60 m: inflated by walking drift outside the room and by the
scan sitting 1.25° off its own export axes. `measure.py` reports the rotation it
found; everything downstream works in the room's own frame.

## 3. Walk the walls

```bash
python3 "$SKILLDIR/scripts/walls.py" scan.glb 1.20 2.00 2.60
```

Per wall: the **longest uninterrupted flush run**, plus recesses and protrusions.
This, not floor area, is what decides whether a 210 cm console fits.

Read three heights together. A feature at 1.20 m but not 2.00 m is furniture you can
move. A feature at both, gone by 2.60 m, is a door. Present at 2.60 m too, it is a
window. Low cuts (0.10 to 0.60 m) are useless for walls: furniture breaks the closed
outline and the flood fill collapses.

## 4. Tell windows from doors, and find the sill

```bash
python3 "$SKILLDIR/scripts/openings.py" scan.glb
```

Both read as a recess in plan, so plan alone cannot separate them. This walks up the
wall in 10 cm bands: an opening with geometry behind the wall plane from 0.00 m
reaches the floor and is a **door**; one that starts at 0.60 m is a **window with a
0.60 m sill**. The sill number is worth having anyway, since it decides what can go
underneath.

Edit `WALL_Z` and `OPENINGS` at the top of the script to the wall and spans from
step 3.

## 5. Find what is already in the room

```bash
python3 "$SKILLDIR/scripts/furniture.py" scan.glb
```

Area-weighted height histogram, then **connected components per peak**. The
components matter: a height peak is not an object. Without splitting, a dining table
merges with a windowsill board into one nonsense 6 m "piece".

Expect ~0.75 m (tables, sideboards), ~0.40 m (sofa seats, coffee tables), ~0.50 m
(console tops). Anything the user wants to keep becomes a hard constraint on the
layout, so surface it now rather than after drawing.

Do not try to profile individual objects along a wall by slicing at many heights.
It was tried; a photogrammetry mesh fragments into too many partial surfaces to
cluster reliably.

## 6. Stop. Confirm before drawing.

Present the measured numbers and ask for these five, explicitly:

1. **Orientation.** "The door is in the corner of a 4.50 m wall, 17 cm from the
   corner. Standing in the doorway, is the window wall ahead of you?" Get the plan's
   handedness from the user, not from the axes.
2. **Which opening is which.** Confirm the door/window call from step 4, and ask
   whether any door is a **double door** (it halves the swept floor, and it changed
   one real layout).
3. **What stays.** Every piece from step 5, in or out.
4. **Wall assignment.** Which wall takes the television / bed / desk. Existing
   cabling usually decides it, and the user knows.
5. **One tape measurement** of any single wall. Absolute scale is inherited from the
   capture app and cannot be verified from the file. Every figure scales linearly
   from it, so one honest measurement validates the lot. Say this plainly.

## 7. Draw the plan

```bash
cp "$SKILLDIR/templates/floorplan.py" <room>-scan/floorplan.py
```

Fill in the measured block (each constant names the tool that produced it) and the
layout block, then:

```bash
cd <room>-scan
python3 floorplan.py floorplan.svg
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
"$CHROME" --headless --disable-gpu --screenshot=floorplan.png \
  --window-size=<w>,<h> --force-device-scale-factor=3 --hide-scrollbars floorplan.svg
```

**Then Read the PNG and look at it.** Every label collision, mirrored axis and
dimension line drawn inside the room was invisible in the source and obvious in the
render. Iterate until it is clean. Render at scale factor 1 while iterating and 3 for
the deliverable.

The SVG is the master and is resolution-independent; the PNG is for phones and print
(3x is about 280 DPI at A4 width).

## 8. Publish the sheet

Copy `"$SKILLDIR/templates/build_page.py"` and fill in its two REPLACE blocks. It inlines
the SVG so the page can never disagree with the drawing, and base64-inlines a
`current-room.jpg` / `target-design.jpg` pair above it.

Then `Artifact` the html. Verify **both themes** first by writing preview wrappers
with `data-theme="light"` and `="dark"` and rendering each: headless Chrome defaults
to a dark OS preference, so an un-stamped page renders dark and a naive "light"
check silently tests the same state twice. Compare the two PNGs' md5 to prove they
differ.

## 9. Record it

`<room>-scan/ROOM.md`: the box, the four walls, the chosen layout, the open items,
and what the measurements force on the brief. This is the durable artifact; the chat
is not. Cross-link it from the room's brief.

## Traps

- **Handedness.** glTF is right-handed with +Y up, so a true view from above with +X
  drawn to the right must have **+Z pointing down the page**. Both axes up mirrors
  the room, which is the view from under the floor. It looks entirely plausible.
- **Area-weight everything.** Photogrammetry vertex density is wildly uneven, so
  counting vertices lets a noisy 10 cm² patch outvote a wall. Weight by triangle area.
- **Cut planes, never projections.** Projected top-down, floor, furniture and ceiling
  collapse into one solid blob. A horizontal cut at 1.20 m (the architectural cut
  height) plus a flood fill of the interior gives a crisp outline and discards drift
  outside the room for free.
- **Ceilings beat floors.** Furniture obstructs the floor and the walls. Nothing
  obstructs the ceiling.
- **Scan warp is real.** Floor flat to 13 cm and ceiling to 24 cm in the worked
  example, so quote ±5 cm and never a millimetre.
- **Environment.** The scripts are pure standard library, no numpy and no imaging
  package, because neither can be assumed to be installed (`zlib` writes the PNGs).
  Rasterising the SVG needs a headless browser, and Chrome is the one assumed here.
- **Shell aliases bite on macOS.** `zsh` with `noclobber` makes `cat > existing.py`
  fail with "file exists", so use a file-writing tool or `>|`. Where `cp` is aliased
  to `cp -i` and `rm` to `trash`, a scripted overwrite hangs on a prompt and a delete
  of a missing path exits non-zero: use `/bin/cp -f` and `/bin/rm`.
