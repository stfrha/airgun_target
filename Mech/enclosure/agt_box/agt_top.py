"""Top module: electronics bay, roll seat, brake arm, power-bank shelf.
Print front face down."""
from agt_common import *

def logo(kind, zm):
    """Logo on the bay cover, 1 mm deep grooves: a target moving from right to left, seen from behind.
    u = to the right for someone looking at the cover (so u = -x), v = up from the middle.
    Returns the grooves and a function that says where there must be no vents."""
    y0, y1 = D-1, D+E
    def ring(u, d, w, cuts=()):
        s = Solid("g", cyl("y", (-u, zm), d, y0, y1))
        s.cut(cyl("y", (-u, zm), d-2*w, y0-1, y1+1), *cuts)
        return s
    def disc(u, d):
        return Solid("g", cyl("y", (-u, zm), d, y0, y1))
    def bar(u0, u1, v, w):                                      # horizontal line with round ends
        return Solid("g", prism("y", hull(circle((-u0, zm+v), w), circle((-u1, zm+v), w)), y0, y1))
    if kind == "lines":                                         # target rings with three lines behind
        g = [ring(0, d, 1.6) for d in (34, 23.5, 13)] + [disc(0, 4)]
        g += [bar(17.5, 38, 9.5, 2.2), bar(21, 50, 0, 2.2), bar(17.5, 32, -9.5, 2.2)]
        return g, lambda u, v: -23 < u < (46 if v > 5 else 57 if v > -5 else 40)
    if kind == "sight":                                         # black dot in a sight ring, lines cross the ring
        gap = [box(-30, 0, y0-1, y1+1, zm-8.2, zm+8.2)]
        g = [ring(0, 34, 2.4, gap), disc(0, 16)]
        g += [bar(8.5, 31, 5.5, 2.2), bar(11.5, 45, 0, 2.2), bar(8.5, 26, -5.5, 2.2)]
        return g, lambda u, v: -23 < u < (52 if abs(v) < 5 else 39 if v > 0 else 33)
    if kind == "slice":                                         # rings as "lines", lines slice in as in "sight"
        L = ((6.5, 8.5, 33.0), (0.0, 11.5, 28.5), (-6.5, 8.5, 20.5))   # (height, start, end), longest on top
        gap = 6.5 + 1.1 + 1.8                                   # rings stop 1.8 mm short of the outer lines
        cut = lambda: [box(-32, -3, y0-1, y1+1, zm-gap, zm+gap)]
        g = [ring(0, 34, 1.6, cut()), ring(0, 23.5, 1.6, cut()), ring(0, 13, 1.6), disc(0, 4)]
        g += [bar(u0, u1, v, 2.2) for v, u0, u1 in L]
        return g, lambda u, v: -23 < u < (24 if v > 12 else 36 if v > 3 else 28 if v > -4 else 25)
    if kind == "waves":                                         # target with three upright arcs behind it
        g = [ring(0, d, 1.6) for d in (34, 23.5, 13)] + [disc(0, 4)]
        for k, (u, w, h) in enumerate(((6.5, 2.4, 13.5), (12.5, 1.9, 10.5), (18, 1.4, 7.5))):
            g.append(ring(u, 34, w, [box(-u-1, 40, y0-1, y1+1, zm-30, zm+30), box(-60, 60, y0-1, y1+1, zm+h, zm+30),
                                     box(-60, 60, y0-1, y1+1, zm-30, zm-h)]))
        return g, lambda u, v: -23 < u < 41
    raise ValueError(kind)

def build():
    clear("top")
    z0 = CORE_H
    s = Solid("top", box(-W/2, W/2, 0, D, z0, BAY_Z0))
    s.add(box(-W/2, W/2, 0, WALL, z0, SHELF_Z),                 # front wall
          box(-W/2, W/2, PART_Y, PART_Y+WALL, z0, SHELF_Z),     # wall behind the paper
          box(-W/2, W/2, PART_Y, D, BAY_Z1, SHELF_Z))           # bay roof = shelf
    for k in (-1, 1):
        s.add(box(k*XI, k*W/2, 0, D, z0, SHELF_Z))
        for y in JOIN_Y:
            s.add(box(k*88, k*(XI+1), y-5, y+5, BAY_Z0-1, BAY_Z0+12),
                  prism("z", [(k*88, y-4.9), (k*(XI+1), y-4.9), (k*(XI+1), y-15)], BAY_Z0-1, BAY_Z0+12))   # 45 deg, no support
        s.add(box(k*88, k*(XI+1), 131, D-WALL, BAY_Z0-1, BAY_Z1+1),
              prism("z", [(k*88, 131.1), (k*(XI+1), 131.1), (k*(XI+1), 121)], BAY_Z0-1, BAY_Z1+1),       # 45 deg, no support
              # fins: front stop for the power bank, bearings for the brake arm
              prism("x", [(75, SHELF_Z-1), (101, SHELF_Z-1), (101, SHELF_Z+25)],
                    k*FIN_X-2.5, k*FIN_X+2.5))
    for k in (-1, 1):                                           # seats for the roll arms
        s.add(box(k*(GUIDE_X+4.5), k*(XI+1), 1, PART_Y+1, BAY_Z1, SHELF_Z),
              box(k*(ARM_X0-1), k*(ARM_X1+1), 1, PART_Y+1, SHELF_Z-13, SHELF_Z),
              prism("x", [(80, SHELF_Z-1), (91, SHELF_Z-11.5), (102, SHELF_Z-11.5), (102, SHELF_Z-1)],
                    k*(ARM_X0-1), k*(ARM_X1+1)))
    for k in (-1, 1):
        for y in ARM_BOLTS:
            s.cut(cyl("z", (k*(ARM_X0+ARM_X1)/2, y), M3_INSERT, SHELF_Z-11, SHELF_Z+E))
    for x, z in STUDS_TOP:
        s.add(box(math.copysign(85.5, x), math.copysign(XI+1, x), 0, STUD_L, z-8, z+8))

    s.cut(box(-GUIDE_X, GUIDE_X, LIP, PART_Y-1, z0-E, BAY_Z0+E),        # paper slot
          box(-GUIDE_X-4, GUIDE_X+4, LIP, WALL+E, BAY_Z0, SHELF_Z+E),   # thin front here
          cyl("x", (BRAKE_Y, BRAKE_Z), PIVOT_D+PIVOT_CLR, -FIN_X-5, FIN_X+5))
    zb = BAY_Z0 + TRAY_T + STANDOFF + PCB_T                     # top of the boards
    zl = zb + LED_H
    s.add(prism("z", [(XI+1, LED_Y-15), (XI+1, LED_Y+5), (LED_TIP+0.5, LED_Y+5), (LED_TIP+0.5, LED_Y-5)], zl-5, zl+5))
    s.cut(cyl("x", (LED_Y, zl), LED_D, LED_TIP, W/2+E))         # light pipe to the right side
    grooves, _ = logo(BAY_LOGO, SIDE_LOGO[1])                   # the same logo on the right side, ahead of the LED
    turn = Matrix(((0, 1, 0, W/2-D), (-1, 0, 0, SIDE_LOGO[0]), (0, 0, 1, 0), (0, 0, 0, 1)))
    for g in grooves:
        me = g.ob.data.copy(); old = g.ob.data
        bpy.data.objects.remove(g.ob); bpy.data.meshes.remove(old)
        me.transform(turn); s.cut(me)
    for k in (-1, 1):
        for y in JOIN_Y:
            s.cut(cyl("z", (k*JOIN_X, y), M4_INSERT, z0-E, BAY_Z0+9))
        for z in (BAY_Z0+4.5, BAY_Z1-4.5):
            s.cut(cyl("y", (k*COVER_X, z), M3_INSERT, D-WALL-8, D-WALL+E))
        s.cut(box(k*CABLE_X[k][0], k*CABLE_X[k][1], CABLE_Y[0], D+E, z0-E, BAY_Z0+E),     # open to the rear: the tray slides
                                                                  # out over cables that are still plugged in
              box(k*45, k*71, 105, 109, BAY_Z1-E, SHELF_Z+E),           # strap slots
              box(k*45, k*71, 138, 142, BAY_Z1-E, SHELF_Z+E))
    for k in (-1, 1):
        s.cut(box(k*54, k*95, -E, RECESS, FOAM_TOP_Z-FOAM_W/2, FOAM_TOP_Z+FOAM_W/2))
    for x, z in STUDS_TOP:
        s.cut(*stud(x, z))
    # Cover sensor compartment, right of the paper channel (see HALL_* in agt_common.py)
    bw, bh, bt = HALL_BOARD
    yb = WALL + HALL_GAP                                        # board's chip-side face
    # Dividers on both sides of the paper channel: keep the cable loop (right) and dust off, and carry the wall behind
    # the paper when the module is printed face down
    s.add(*[box(k*DIVIDER_X, k*(DIVIDER_X+2), WALL-E, PART_Y+E, BAY_Z0-E, BAY_Z1+E) for k in (-1, 1)])
    for k in (-1, 1):                                           # rails up to the shelf: the board slides down through HALL_SLOT
        s.add(box(HALL_X+k*(bw/2-1.0), HALL_X+k*(bw/2+2.5), WALL-E, yb+bt+2.0, BAY_Z0-E, BAY_Z1+E))
    s.cut(box(HALL_X-bw/2-0.4, HALL_X+bw/2+0.4, yb-0.1, yb+bt+0.3, BAY_Z0+0.5, SHELF_Z+E),       # board grooves
          box(HALL_X-bw/2+1.0, HALL_X+bw/2-1.0, WALL+0.01, yb, BAY_Z0+0.5, SHELF_Z+E),              # room for the chip
          box(HALL_X-bw/2-0.4, HALL_X+bw/2+0.4, *HALL_SLOT, BAY_Z1-0.01, SHELF_Z+E),            # slot in the shelf
          cyl("y", (HALL_X, HALL_Z), MAGNET_D, -E, MAGNET_POCKET),                              # magnet pocket
          *[box(k*PART_OPEN[0], k*XI, PART_Y-E, PART_Y+WALL+E, BAY_Z0, BAY_Z1) for k in (-1, 1)])
    # open all the way to side wall, floor and shelf: a rim round the opening had a corner hanging in free air when
    # printed face down (v45 test piece, 2026-12-28). What is left (|x| 52-63) is a straight bridge, held at both ends
    for k in (-1, 1):                                           # lips that hold the tray's front edge down
        s.add(box(k*44, k*62, PART_Y+WALL-1, PART_Y+WALL+3.2, BAY_Z0+TRAY_T+0.2, BAY_Z0+TRAY_T+3.2))
    s.cut(*upright_chamfers(z0, SHELF_Z))
    for k in (-1, 1):
        s.cut(box(k*(XI-0.2), k*(W/2+1), D-WALL, D+1, BAY_Z0+0.2, BAY_Z1-0.3),      # the cover closes the corner
              prism("y", [(k*(W/2-CH_TOP-1), SHELF_Z+1), (k*(W/2+1), SHELF_Z+1), (k*(W/2+1), SHELF_Z-CH_TOP-1)], -1, D+1))
    s.done("top", ("X", 90), BODY)

    # Tray: both boards are screwed on outside the box, then it slides in from behind
    total = ACQ[0] + BOARD_GAP + CTRL_X[1]-CTRL_X[0]
    ty0, ty1 = PART_Y+WALL+0.3, TRAY_Y1
    t = Solid("tray", box(-87.5, 87.5, ty0, ty1, BAY_Z0+0.2, BAY_Z0+TRAY_T))
    t.add(box(TRAY_TAB[0], TRAY_TAB[1], ty1-1, TRAY_TAB[2], BAY_Z0+0.2, BAY_Z0+TRAY_T))     # under the rear posts
    top = BAY_Z0+TRAY_T+STANDOFF
    cx, cy = -total/2+ACQ[0]/2, 84.0
    holes = [(cx+a*ACQ[2]/2, cy+b*ACQ[3]/2) for a in (-1, 1) for b in (-1, 1)] + CTRL_HOLES
    for h in holes + CTRL_REST:
        t.add(cyl("z", h, 8, BAY_Z0+1, top))
    for h in holes:
        t.cut(cyl("z", h, M3_INSERT, BAY_Z0+1.2, top+E))
    t.cut(box(cx-34, cx+34, cy-30, cy+30, BAY_Z0-E, BAY_Z0+TRAY_T+E),
          box(32.5, 70.5, 54, 102, BAY_Z0-E, BAY_Z0+TRAY_T+E))
    t.done("top", None, (0.8, 0.75, 0.3, 1))

    # Rear cover of the bay
    cw = W/2 - CH_REAR + WALL - 0.2                             # flush with the rear chamfers
    c = Solid("bay_cover", prism("z", [(-cw, D-WALL), (cw, D-WALL), (cw-WALL, D), (-cw+WALL, D)], BAY_Z0+0.4, BAY_Z1-0.4))
    for k in (-1, 1):
        c.add(box(k*30, k*34, ty1+0.2, D-WALL+1, BAY_Z0+0.4, BAY_Z0+8),     # behind the tray ...
              box(k*30, k*34, ty1-4, D-WALL+1, BAY_Z0+TRAY_T+0.2, BAY_Z0+8))  # ... and over its rear edge
        for z in (BAY_Z0+4.5, BAY_Z1-4.5):
            c.cut(cyl("y", (k*COVER_X, z), M3_HOLE, D-WALL-E, D+E))
    for k in (-1, 1):                                           # tongues that close the cable slots in the floor
        c.add(box(k*(CABLE_X[k][0]+0.3), k*(CABLE_X[k][1]-0.3), D-WALL+0.2, D, BAY_Z0-TOP_FLOOR+0.3, BAY_Z0+1))
    zu = BAY_Z0+TRAY_T+STANDOFF+PCB_T+USB_H
    zm, af, pitch = (BAY_Z0+BAY_Z1)/2, 7.0, 8.8                 # honeycomb vents round the logo
    grooves, free = logo(BAY_LOGO, zm)
    for r in range(-1, 3):
        for n in range(-10, 11):
            x, z = (n+0.5*(r % 2))*pitch, zm-1+r*pitch*math.sqrt(3)/2
            if abs(x) < 84 and not free(-x, z-zm) and not (x > USB_X-13.5 and z < zu+9) \
                    and math.hypot(x+USB_X, z-zm) > 11.5 and not (x < -USB_X-4 and abs(z-zm) < 9):
                c.cut(prism("y", [(x+(q-x)*math.cos(math.pi/6)-(w-z)*math.sin(math.pi/6),
                                   z+(q-x)*math.sin(math.pi/6)+(w-z)*math.cos(math.pi/6))
                                  for q, w in hexagon((x, z), af)], D-WALL-E, D+E))
    uw, uh = USB_HOLE                                           # USB-C plug goes through here
    c.cut(prism("y", hull(circle((USB_X-(uw-uh)/2, zu), uh), circle((USB_X+(uw-uh)/2, zu), uh)), D-WALL-E, D+E))
    # Knock-out for a spark-unit connector, mirrored from the USB opening: 0.6 mm skin left on the outside
    # M8 socket (Same Sky CDM803): flats at the top and bottom, across the line between pins 1 and 3
    d, f = SPARK_CUT
    a = math.asin(f/d)                                          # half the opening angle of each round side
    pts = [(-USB_X+k*d/2*math.cos(a*i/16), zm+k*d/2*math.sin(a*i/16)) for k in (1, -1) for i in range(-16, 17)]
    c.cut(prism("y", pts, D-WALL-E, D-SPARK_SKIN))
    for g in grooves:
        me = g.ob.data.copy(); old = g.ob.data
        bpy.data.objects.remove(g.ob); bpy.data.meshes.remove(old)
        c.cut(me)
    c.done("top", ("X", -90), ACCENT)

    # Brake arm: felt on top, two thin torsion springs on the pivot rod lift it to the roll
    B, w = (BRAKE_Y, BRAKE_Z), BRAKE_X
    b = Solid("brake_arm", prism("x", hull(circle(B, 5), circle((BRAKE_Y-BRAKE_L, BRAKE_Z), 5)), -w, w))
    b.add(cyl("x", B, 10, -w, w))
    for k in (-1, 1):                                           # lugs for the spring pegs
        b.add(prism("x", hull(circle(B, 10), *[circle(around(B, d, PEG_R), 7.4) for d in BRAKE_PEGS]),
                    k*(w-9), k*w))
        b.add(cyl("x", B, COLLAR_D, k*(w-1), k*(w+COLLAR_L)))
    b.cut(cyl("x", B, PIVOT_D+PIVOT_RUN, -40, 40),
          box(-40, 40, BRAKE_Y-BRAKE_L-5, BRAKE_Y-36, BRAKE_Z+1.5, BRAKE_Z+4))      # seat for the felt
    for k in (-1, 1):
        for d in BRAKE_PEGS:
            b.cut(cyl("x", around(B, d, PEG_R), M3_INSERT, k*(w-7), k*(w+E)))
    b.done("top", ("Y", 90), ACCENT)

    # One on each side of the brake arm, keeps the spring on its collar
    q = Solid("brake_spacer", cyl("x", B, 11.4, w+COLLAR_L+0.2, FIN_X-2.5-0.3))
    q.cut(cyl("x", B, PIVOT_D+PIVOT_RUN, 0, 60))
    q.done("top", ("Y", 90), (0.85, 0.85, 0.85, 1), qty=2)

    # Roll arm: I-beam A-frame with a beam forward to the sheet. Same part on both sides, prints flat
    C, zb, h = (ROLL_Y, ROLL_Z), SHELF_Z, ARM_BASE[2]
    feet = [(y, zb+h/2) for y in ARM_FEET]
    a = Solid("roll_arm", box(ARM_X0, ARM_X1, ARM_BASE[0], ARM_BASE[1], zb, zb+h))
    front = (1.0, ROLL_Z)                                       # 1.5-2 mm foam on this end
    for q in feet + [front]:
        a.add(prism("x", bar(C, q, ARM_H), ARM_X0, ARM_X1))
    G = (ROLL_Y-SEAT_SHIFT, ROLL_Z+SEAT_RISE)                   # where the spindle comes down
    a.add(prism("x", hull(circle(C, ARM_HUB), circle((G[0], G[1]+2), 17)), ARM_X0, ARM_X1))
    d, ph = (ARM_X1-ARM_X0-ARM_WEB)/2, ARM_H-2*ARM_FL
    pockets = [bar(C, q, ph, ARM_HUB/2+6, 14, True) for q in feet] + [bar(C, front, ph, ARM_HUB/2+6, 8, True)]
    pockets.append(bar(feet[0], feet[1], h-2*ARM_FL, 12, 12, True))
    for o in pockets:
        a.cut(prism("x", o, ARM_X0-E, ARM_X0+d), prism("x", o, ARM_X1-d, ARM_X1+E))
    g = ROD_D + 0.6                                             # the hook behind keeps the spindle down
    a.cut(prism("x", hull(circle(C, g), circle(G, g)), ARM_X0-E, ARM_X1+E),
          prism("x", hull(circle(G, g), [(G[0]-g/2, G[1]+30), (G[0]+g/2, G[1]+30)]), ARM_X0-E, ARM_X1+E))
    for y in ARM_BOLTS:
        p = ((ARM_X0+ARM_X1)/2, y)
        a.cut(cyl("z", p, M3_HOLE, zb-E, zb+h+E), cyl("z", p, 6.4, zb+6, zb+h+E))
    a.done("top", ("Y", 90), ACCENT, qty=2)

    # Knob: one pressed on each end of the spindle, keeps it in place
    n = Solid("spindle_knob", cyl("x", C, KNOB_D, ARM_X1+0.7, ARM_X1+0.7+KNOB_L))
    n.cut(cyl("x", C, ROD_D+ROD_PRESS, ARM_X1, ARM_X1+KNOB_L-1.5))
    for t in range(12):
        n.cut(cyl("x", around(C, 30*t, KNOB_D/2+0.6), 3.2, ARM_X1, ARM_X1+KNOB_L+5))
    n.done("top", ("Y", 90), ACCENT, qty=2)

    # Spacer: two on the spindle keep the roll centred
    L = ARM_X0 - PAPER_W/2 - 1.5
    p = Solid("roll_spacer", cyl("x", (ROLL_Y, ROLL_Z), 14, ARM_X0-0.5-L, ARM_X0-0.5))
    p.cut(cyl("x", (ROLL_Y, ROLL_Z), ROD_D+0.6, 0, W))
    p.done("top", ("Y", 90), (0.85, 0.85, 0.85, 1), qty=2)
