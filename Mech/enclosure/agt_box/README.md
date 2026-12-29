# AGT target box - Blender scripts

Run `build_all.py` (Blender 4.5 or newer): Scripting tab, Open, Run Script.
Keep all files in one folder. Output: the collection "AGT box" and one STL per part in `stl/`.
The report (sizes, checks, drilling table for the aluminium sheet) is printed to the system
console, so start Blender from a terminal to see it. For the part colours: Solid view,
Viewport Shading, Color: Object.

All dimensions are in `agt_common.py`. Those marked [M] are not measured yet.
Edit, save, run `build_all.py` again. Set `PARTS = ("core",)` to build one module.
Objects in "AGT box" are replaced on every run; do manual edits on a copy outside it.

## v42 (2026-12-27): electronics bay with the real boards
Acquisition board rev2 (turned a quarter, mics along the left wall) and control board rev1 from the EasyEDA files.
Changed printed parts: tray (rear posts moved, tab under them), top (cable slots open to the rear) and
bay_cover (tongues in those slots). Core and bottom are unchanged. New in the report: collisions between boards,
plugs, cables and printed parts, and whether the tray slides out.

## v43 (2026-12-27): M8 spark socket from the CDM803 datasheet
Changed printed part: bay_cover only (cut-out with two flats). The spark board sits 8 mm inside the cover.
Assembly: open the knock-out, put the socket in from OUTSIDE, tighten the nut from inside, and only THEN solder the
spark board on (H7 upwards). With the board soldered on first, the nut can not be fitted.

## v44 (2026-12-27): Hall sensor tab goes in from above
Changed printed part: top only. Slot in the shelf above the rails, right side, just behind the front wall. Feed the cable
down the slot plug first and out through the opening into the bay, then slide the tab down the rails, sensor side toward
the front. Put a piece of tape over the slot: it keeps the tab down and dust out.

## v45 (2026-12-27): top module prints with support in one place only
Changed printed part: top only. 45 degree ramps under the M4 blocks and the rear corner posts; a divider and an opening
on the left too, like on the right. Only the wall behind the paper channel still needs support.

## v46 (2026-12-28): no free corner over the partition openings
Changed printed part: top only. The two openings in the wall behind the paper now reach the side wall, the floor and the
shelf. In v45 the narrow rim round each had one corner in free air when printed face down, and a few strands fell there.

## Printing (the STLs are already turned)
| Part | Qty | Orientation | Supports |
|---|---|---|---|
| core | 1 | front face down | under the four mic pockets |
| top | 1 | front face down | ONLY in the paper channel (the middle 100 mm, open at both ends); block them everywhere else |
| roll_arm | 2 | flat | none |
| bay_cover, motor_cover | 1 each | outside face down | none |
| bottom | 1 | floor down | none expected |
| mic_insert_C | 4 | front down, with a brim | under the screw ear |
| mic_insert_B | (4) | front down | under the screw ear; alternative, facing forward |
| others | see report | as exported | brake_arm and pinch_arm: check in the slicer |

## Test prints (do these first), in stl/test
Use the same filament, layer height, walls and SUPPORT SETTINGS as for the real modules, and print
them as exported: supports and the printing direction change the holes. TEST = False skips them.
Run build_all.py again after changing a hole size, then the cut pieces follow.
| Part | What it is | What to try |
|---|---|---|
| test_gauge | holes in steps, standing in the plate and lying in the wall; the underlined size is the one used now | M3 and M4 inserts, mask pin, 5 and 8 mm rod, 625 bearing, countersunk M3 |
| test_corner | the real upper left corner of the core, supports under the mic pocket | mic_insert_C with a capsule, mask pin, M5 bolt, M3 insert |
| test_motor | the real right front corner of the bottom module | motor with hub and hub_adapter, 625 bearing, roller shaft, motor_cover, M4 insert |

Sizes are changed in agt_common.py: M3_INSERT, M4_INSERT, PIN_FIT, ROD_CLR (lying 8 mm rod) and
PIVOT_CLR (lying 5 mm rod). The bearing seat and the standing rod holes are set where they are cut.
Standing and lying inserts share one size, so note the best size for each.

## Drawings for laser cutting (made on every run, mm)
- `alu_sheet_3mm.dxf`: the aluminium sheet seen from the shooter, origin in the window centre.
- `tripod_plate_3mm.dxf`: the plate under the T-nut, seen from above. Measure the T-nut first.

## Bought parts
- 8 mm steel rod: 2 x 196 mm (paper guides), 140 mm (spindle), 92 mm (pinch)
- 5 mm steel rod: 117 mm (roller shaft), 108 mm (pinch pivot), 86 mm (brake pivot)
- 2 x 625, 2 x 608, 4 x O-ring 15 x 3, torsion springs from Clas Ohlson 31-2132: 1 thick (1.2 mm wire), 2 thin (0.7 mm)
- 4 x M5 x 25 hex bolts + wing nuts, 8 x M4 screws + heat-set inserts, M3 inserts and screws
- 3 x M3 x 16 cap screws as spring pegs, M3 heat-set inserts for the peg holes you use
- 5 x M2 x 8 cap screws + nuts, 2 x M3 x 8 grub screws (hub adapter)
- 2 x steel dowel pins 6 x 14 mm (mask pins), 3 mm metal plate 64 x 60 mm, 1/4"-20 UNC T-nut (barrel up to 8 mm long), 4 x M3 x 12 countersunk screws from below (90 deg head) with nuts on top of the plate

- Foam strip 1.5-2 mm thick for the 1 mm grooves: 10 mm wide (top, bottom), 6 and 10 mm (core)

## Assembly order that matters
- Insert C: solder the cable to short pins (about 3 mm), insulate them, feed the cable in from
  the front, bend the pins, then push the capsule with its sleeve in from the window side.
  The capsule face ends up level with the sleeve and points at the window centre.
- Changing insert: set MIC_INSERT in `agt_common.py` and use the printed mic positions in the solver.
- Mask pins: clean the hole with a 5.5 mm drill by hand, press in from the front with a clamp, 4 mm
  left standing. Glue only if loose. Push out through the 2 mm hole at the back.
- Roller shaft goes in from the right, through the motor opening, before the motor.
- Motor: leave the aluminium hub on. Press two M3 heat-set inserts into `hub_adapter`, then bolt it
  to the hub with M2 x 8 cap screws, nuts behind the hub plate (M2.5 does not fit there).
  Slide motor, hub and adapter in from the right as one unit, onto the roller shaft, wire box
  pointing backwards. File a small flat on the roller shaft for the M3 grub screws.
- Alignment: the adapter has the same diameter as the hub plate. Set the edges flush all round
  before tightening the M2 screws; they cannot be reached once the motor is in. Then fit the motor
  with its two screws loose, tighten the grub screws from above (turn the roller to reach each),
  turn the roller by hand until it runs freely, and tighten the two motor screws last.
- Pinch spring: ONE thick spring on the pivot rod, on either side of the arm. One leg rests on the
  printed rest, pointing backwards, the other goes under the M3 peg screw. Start in the lower
  hole (firm). Choose the side where the leg on the arm ends up next to the arm.
- Brake springs: one thin spring on each side, on the collars, with a brake_spacer outside it. The
  long leg rests on the shelf pointing forwards, the short one goes under the peg. Start in the
  front hole (firm). If the paper is hard to pull, use the rear hole or only one spring.
- Tripod: the build report lists the holes in the plate. Put the T-nut in the FRONT hole first, the
  box balances a little in front of it. Bend off any spikes, then screw or epoxy the flange to the
  plate. The barrel must end level with or just inside the underside of the floor.
- Rubber feet: four stick-on feet, at least 4 mm high, in the round recesses. They stop the box from
  sliding and give the paper room underneath.
- Paper: there is no tear edge. Pull the tail forward under the box and tear it against the lower
  edge of the aluminium sheet, or pinch it with both hands and tear. File that edge smooth, also the
  rest of the sheet: no burrs.
- Motor cover: last, four M3 x 8 screws into heat-set inserts in the right side wall. Take it off to
  reach the two motor screws.
- Cables: lay each mic cable in the beam behind its mic, through the opening into the frame round
  the rear, and press it in past the tabs. All four go to the slot at the top LEFT, then forward along
  the left wall to J1-J4 on the acquisition board; lower right goes along the bottom. The motor and
  temperature cables come up on the RIGHT (control board). The build report lists the route lengths:
  add about 100 mm to each, so the tray can slide out while they are plugged in.
- Temperature probe: push it in from the right, so its cable end points right. The cable goes over the
  edge of the frame into the top channel and to the right slot.
  Put the connectors through the slots first, they do not fit past the tabs.
- Pivot rods go in through the small holes in the left side wall.
- Power: the USB-C connector sits on the control board and comes out through the bay cover. Fit the
  bay cover AFTER the tray. To get at the boards: unplug the USB, take out the four cover screws,
  unplug the spark cable, slide the tray out about 100 mm, then unplug mic, motor and temperature cables.
- Tray: the front edge goes in under two lips on the front wall, the fingers on the bay cover hold
  the rear edge down. Put thin foam tape (about 0.5 mm) under the fingers if anything rattles.
- Status LED: right-angle 3 mm LED on the right edge of the control board. Glue a piece of 5 mm clear
  acrylic rod, 12 mm long, into the hole in the right side; sand its ends for an even light.
- control_board_outline.dxf: board outline, M3 holes, USB centre line and LED axis for the PCB
  program. Seen from above, bay cover at the top of the drawing.
- Roll arms: put the brake arm and its rod in FIRST (the arms block the rod's way in). Then screw
  each arm to the shelf from above with two M3 x 16 in heat-set inserts. Stick a piece of 1.5-2 mm
  foam on the front end of the top beams. Press a knob on one end of the spindle, the other one
  after the roll and spacers are in place.
- Roll: lower the spindle into the slots, then push it back and down under the hooks. To take it
  out, lift it a little forward first. The hooks stop the brake from lifting an empty roll.
- Mic inserts: they come out backwards: straight back about 30 mm, then in towards the middle to pass the frame.
- Aluminium sheet: 216 x 448 mm with 12 mm corner radius, see the build report for the holes. Take
  the mask and wing nuts off before repainting, and keep paint out of the pin holes and off the
  back where it presses on the mask.
- Colours: the same colour for core, top and bottom, an accent colour for roll_arm, spindle_knob,
  bay_cover, motor_cover, brake_arm and pinch_arm.
- Guide rods go in from the right and stop at the left wall; tape or cap the right end.
