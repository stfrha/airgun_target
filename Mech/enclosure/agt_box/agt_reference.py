"""Bought parts, paper and aluminium sheet, for looking at and for the checks.
Never exported."""
from agt_common import *

def tangent(p, c, r, side):
    """Where a straight strip from p touches a circle. side = +1 or -1."""
    v = Vector((c[0]-p[0], c[1]-p[1])); L = v.length
    a = math.atan2(v.y, v.x) + side*math.asin(r/L); t = math.sqrt(L*L-r*r)
    return (p[0]+t*math.cos(a), p[1]+t*math.sin(a))

def strip(pts, x=PAPER_W/2, t=0.15):
    return prism("x", pts + [(y+t, z) for y, z in pts[::-1]], -x, x)

def paper_points(roll_d):
    top = tangent((PAPER_Y, GUIDE_Z), (ROLL_Y, ROLL_Z), roll_d/2, 1)
    r = ROLLER_D/2 + ORING_PROUD
    low = tangent((PAPER_Y, -GUIDE_Z), (ROLLER_Y, ROLLER_Z), r, 1)
    a0 = math.atan2(low[1]-ROLLER_Z, low[0]-ROLLER_Y)
    arc = [(ROLLER_Y+r*math.cos(a0*(1-i/8)), ROLLER_Z+r*math.sin(a0*(1-i/8))) for i in range(9)]
    return [top, (PAPER_Y, GUIDE_Z), (PAPER_Y, -GUIDE_Z)] + arc + [(NIP_Y, EX_TOP+5), (EX_Y+3.5-BOT_Z+EX_TOP, EX_TOP), (EX_Y+3.5-5, BOT_Z-5), (2, BOT_Z-14), (0, BOT_Z-45)]

def control_outline():
    x, y = CTRL_X[1]-CTRL_X[0], CTRL_Y[1]-CTRL_Y[0]
    return [ctl(*p) for p in [(0, 0), (x, 0), (x, y)] + CTRL_CUT[::-1]]

def control_dxf(path):
    """Board outline, holes and connector positions, seen from above, in mm. The shooter is at
    the bottom of the drawing and the bay cover at the top. Origin = front left corner."""
    ox, oy = CTRL_X[0], CTRL_Y[0]
    e = []
    def line(a, b, layer):
        e.append("0\nLINE\n8\n%s\n10\n%.3f\n20\n%.3f\n11\n%.3f\n21\n%.3f" % (layer, a[0]-ox, a[1]-oy, b[0]-ox, b[1]-oy))
    def circ(c, d, layer):
        e.append("0\nCIRCLE\n8\n%s\n10\n%.3f\n20\n%.3f\n40\n%.3f" % (layer, c[0]-ox, c[1]-oy, d/2))
    o = control_outline()
    for a, b in zip(o, o[1:]+o[:1]):
        line(a, b, "OUTLINE")
    for h in CTRL_HOLES:
        circ(h, 3.2, "HOLES"); circ(h, 7.0, "KEEPOUT")
    for h in CTRL_REST:
        circ(h, 8.0, "KEEPOUT_BOTTOM")
    line((USB_X, CTRL_Y[1]-10), (USB_X, USB_FACE), "USB_CENTRE")
    line((USB_X-5, USB_FACE), (USB_X+5, USB_FACE), "USB_CENTRE")
    line((CTRL_X[1]-8, LED_Y), (LED_TIP, LED_Y), "LED_AXIS")
    with open(path, "w") as f:
        f.write("0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n" + "\n".join(e) + "\n0\nENDSEC\n0\nEOF\n")

CABLES = {}

def cable(name, pts, d):
    """Round cable along straight runs, as one closed mesh. Keeps the length in CABLES."""
    cu = bpy.data.curves.new("c", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "3D", d/2, 2, True
    sp = cu.splines.new("POLY"); sp.points.add(len(pts)-1)
    for q, p in zip(sp.points, pts):
        q.co = (*p, 1)
    o = bpy.data.objects.new("c", cu)
    me = bpy.data.meshes.new_from_object(o)
    bpy.data.objects.remove(o); bpy.data.curves.remove(cu)
    CABLES[name] = sum((Vector(q)-Vector(p)).length for p, q in zip(pts, pts[1:]))
    return me

def cable_runs():
    """Mic cables to the left slot and along the left wall to J1-J4 on the acquisition board; motor and
    temperature cable to the right slot and the control board; Hall and spark cable inside the bay.
    Which mic goes to which connector follows from the order in the slot; the software maps the channels."""
    t = MIC_POS + (-C_CABLE/math.sqrt(2) if MIC_INSERT == "C" else 0)
    y0 = POCKET_Y + POCKET_L + 14.5
    cx, cz, rz, rx = (BM_X+BM_FL+XI-3.6)/2, (BM_Z+BM_FL+CORE_H-PLATE-1.6)/2, sum(RB_Z)/2, RB_X+2.6
    zt = BOARD_TOP
    def start(a, b, x, y):                                      # mic, beam to the rear, into the frame
        return [(a*t, y0, b*t), (a*t, y0+7, b*t), (a*rx, y0+24, b*rz), (a*rx, 126, b*rz), (a*x, y, b*rz)]
    def up(n, x, y, z, h, lane=None):
        """Up through the slot at (x, y) from height z to h above the boards, then to connector Jn."""
        jx, jy = acq(*MIC_J[n]); top = [(jx, jy, zt+13.4), (jx, jy, zt+PH_TOP)]
        p = [(x, y, z), (x, y, zt+h)]
        if lane is None:
            return p + [(x, jy+3, zt+h)] + top
        lx, lh = lane
        return p + [(x, 131, zt+h), (lx, 118, zt+lh), (lx, jy, zt+lh), (lx+3, jy, zt+13.4)] + top
    hx, hy = ctl(*MOTOR_J); tx, ty = ctl(*TEMP_J); lx, ly = ctl(*HALL_J)
    px, py = acq(*SPARK_J); sx = -USB_X-SPARK_AT[0]+6.3; sz = SPARK_Z0+16.4
    fy, fz = TEMP_YZ
    return (
        ("mic UL (J2)", start(-1, 1, cx+2.6, 141.5) + [(-cx-2.6, 141.5, cz+1.5)]
                        + up(2, -83.5, 141.5, cz+1.5, 12.4, (-93.6, 9.9)), 2.6),
        ("mic UR (J3)", start(1, 1, cx-2, 138.5) + [(cx-2, 138.5, cz+2.8)]
                        + up(3, -80.3, 138.5, cz+2.8, 8.9, (-90.0, 8.9)), 2.6),
        ("mic LL (J1)", start(-1, -1, cx-0.3, 138.5) + [(-cx+0.3, 138.5, cz)]
                        + up(1, -83.5, 138.5, cz, 5.4, (-93.6, 5.4)), 2.6),
        ("mic LR (J4)", start(1, -1, cx-2.9, 138.5) + [(cx-2.9, 138.5, -cz-2), (-cx+3, 138.5, -cz-2), (-cx+3, 138.5, cz-3.4)]
                        + up(4, -80.3, 141.5, cz-3.4, 12.4), 2.6),
        ("motor", [(90, ROLLER_Y+MOTOR_D/2+MOTOR_BOX_H+1, ROLLER_Z), (90, 62, ROLLER_Z), (76, 128, -137), (72, 139.8, -118),
                   (72, 139.8, -cz-1), (cx+2.2, 141.8, -cz+3), (cx+2.2, 141.8, cz-2), (45, 141.2, cz-1.6),
                   (45, 141.2, zt+11), (hx, 124, zt+11), (hx, hy, zt+11), (hx, hy, zt+PH_TOP)], 3.5),
        ("temperature", [(TEMP_END, fy, fz), (-42, fy, fz), (-39, 148.5, fz), (-37, 148.5, 97.4), (-28.5, 139.1, 97.9),
                         (30, 139.1, 97.9), (36, 140.9, 99.5), (36, 140.9, zt+16), (36, 119, zt+16), (tx, 113, zt+16),
                         (tx, ty, zt+14), (tx, ty, zt+PH_TOP)], 4.0),
        ("hall", [(HALL_X, WALL+HALL_GAP+HALL_BOARD[2]+1.6, HALL_Z), (82, 16, HALL_Z), (82, 34, zt+11), (lx, ly, zt+11),
                  (lx, ly, zt+PH_TOP)], 2.5),
        ("spark", [(px, py, zt+PH_TOP), (px, py, zt+17), (-52, py, zt+17), (sx, 116, sz), (sx, SPARK_Y-PH_TOP, sz)], 2.6),
    )

# ---------------------------------------------------------------- electronics, from the board files
# Acquisition board rev2 and control board rev1, positions read from the EasyEDA layouts (2026-12-27).
# Heights are typical values for the parts, not measured.
BOARD_TOP = BAY_Z0 + TRAY_T + STANDOFF + PCB_T
PH_TOP = 8.0                                    # JST PH header with its plug, straight up
MIC_J = {1: (11.2, -5.0), 2: (34.7, -5.0), 3: (58.2, -5.0), 4: (79.9, -5.1)}
SPARK_J, MOTOR_J, TEMP_J, HALL_J = (33.5, -83.7), (25.9, 30.5), (66.3, 53.3), (66.3, 19.2)
SPARK_Y = D - WALL - SPARK_BACK - PCB_T         # inner face of the spark board
SPARK_Z0 = (BAY_Z0+BAY_Z1)/2 - SPARK_AT[1]
TEMP_END = TEMP_FINS[1] + 6                     # cable end of the probe, to the right
RIBBON = [(12.0, 11.5), (14, 13), (14, 22.4), (-42, 22.4), (-44, 24.4), (-44, 27.4), (-42, 29.4), (16.2, 29.4), (16.2, 13), (18.0, 11.5)]

def electronics(ref):
    green, black, white, steel = (.1, .45, .2, 1), (.05, .05, .05, 1), (.9, .88, .8, 1), (.75, .75, .8, 1)
    zt = BOARD_TOP
    def block(name, c, dx, dy, z0, z1, color=black):
        ref("el_"+name, box(c[0]-dx/2, c[0]+dx/2, c[1]-dy/2, c[1]+dy/2, zt+z0, zt+z1), color)
    for n, p in MIC_J.items():
        block("J%d" % n, acq(*p), 4.8, 6.0, .02, PH_TOP, white)
    for n, x in enumerate((19.6, 42.9, 66.9, 88.0)):
        block("testpins%d" % n, acq(x, -5), 2.5, 5.0, .02, 8.5)
    block("spark_plug_acq", acq(*SPARK_J), 4.8, 10.0, .02, PH_TOP, white)
    block("terminal", acq(7.6, -85.6), 7.8, 10.7, .02, 12, (.1, .5, .2, 1))
    block("tvs_acq", acq(14.5, -91.0), 7, 3.0, .02, 5)
    # Pico 2 on sockets, USB toward the rear
    for y in (-70.2, -88.0):
        block("pico_socket", acq(66.55, y), 2.5, 51, .02, 8.5)
    block("pico", acq(66.55, -79.1), 21, 51, 11.0, 12.0, green)
    block("pico_usb", acq(90.7, -79.1), 8, 5.6, 12.02, 15.0, steel)
    # Link: shrouded header with the ribbon's plug, 15 mm in all (estimate), and the 150 mm ribbon folded over the Pico
    for n, c in (("acq", acq(50, -95)), ("ctrl", ctl(5, 50))):
        block("link_"+n, c, 8.8, 33.2, .02, 9)
        block("link_plug_"+n, c, 6.0, 30.5, 9.02, 15)
    pts = [(x, zt+h) for x, h in RIBBON]
    y = (acq(50, -95)[1]+ctl(5, 50)[1])/2
    for n, (p, q) in enumerate(zip(pts, pts[1:])):
        ref("ribbon", prism("y", bar(p, q, 0.9), y-16.2, y+16.2), (.55, .55, .6, 1))
    print("\nRibbon as drawn: %.0f mm" % sum(math.dist(p, q) for p, q in zip(pts, pts[1:])))
    # Pi Zero 2 W on a 2 x 20 socket
    block("pi_socket", ctl(58.3, 32.75), 5.0, 51, .02, 8.5)
    block("pi", ctl(46.9, 32.7), 30, 65, 11.0, 12.4, green)
    block("pi_parts", ctl(45.0, 32.7), 24, 62, 12.42, 15.8, steel)
    for x, y in ((35.4, 3.7), (35.4, 61.7)):
        ref("el_pi_standoff", cyl("z", ctl(x, y), 5, zt+.02, zt+10.98), white)
    block("motor_plug", ctl(*MOTOR_J), 10, 4.8, .02, PH_TOP, white)
    for n, p in (("temp", TEMP_J), ("hall", HALL_J)):
        block(n+"_plug", ctl(*p), 4.8, 8.0, .02, PH_TOP, white)
    for n, (x, y, dx, dy, h) in enumerate(((35.6, 94.4, 2.5, 5, 8.5), (40.1, 87.2, 5, 2.5, 8.5), (9.0, 72.0, 2.5, 5, 8.5),
            (5.0, 28.6, 5, 2.5, 8.5), (10.5, 3.2, 5, 2.5, 8.5), (28.8, 3.2, 5, 2.5, 8.5), (20.3, 3.3, 10, 5, 10),
            (22.3, 76.3, 10.5, 10.5, 5), (5.2, 17.7, 6.5, 6.5, 12), (54.0, 82.0, 4, 8, 5))):
        block("ctrl_part%d" % n, ctl(x, y), dx, dy, .02, h)
    zu, zl = zt+USB_H, zt+LED_H
    ref("el_usb_socket", box(USB_X-4.47, USB_X+4.47, USB_FACE-6.8, USB_FACE, zu-1.55, zu+1.6), steel)
    L = Solid("REF_el_led", box(LED_TIP-7, LED_TIP-2, LED_Y-2.5, LED_Y+2.5, zt+.02, zl+2.5))
    L.add(cyl("x", (LED_Y, zl), 3, LED_TIP-3, LED_TIP)); L.done("reference", None, (.2, .9, .3, 1))
    # Hall sensor board in its rails, spark socket board on the bay cover, temperature probe in its fins
    bw, bh, bt = HALL_BOARD; yb = WALL+HALL_GAP
    ref("el_hall_board", box(HALL_X-bw/2, HALL_X+bw/2, yb, yb+bt, BAY_Z0+.55, BAY_Z0+.55+bh), green)
    x, (w, h) = -USB_X-SPARK_AT[0], SPARK_BOARD
    ref("fix_spark_board", box(x, x+w, SPARK_Y, SPARK_Y+PCB_T, SPARK_Z0, SPARK_Z0+h), green)
    ref("fix_spark_plug", box(x+6.3-5, x+6.3+5, SPARK_Y-PH_TOP, SPARK_Y-.02, SPARK_Z0+16.4-2.4, SPARK_Z0+16.4+2.4), white)
    m8 = (-USB_X, SPARK_Z0+SPARK_AT[1])
    ref("fix_spark_nut", prism("y", hexagon(m8, 10), D-WALL-2.0, D-WALL-.02), steel)
    ref("fix_spark_body", cyl("y", m8, 7.0, D-8, D-WALL-2.02), steel)
    ref("fix_spark_pins", cyl("y", m8, 5.0, SPARK_Y+PCB_T+.02, D-8.02), steel)
    ref("fix_temp_probe", cyl("x", TEMP_YZ, 6, TEMP_END-40, TEMP_END), steel)

def stiffness(S):
    """N mm per radian, from the wire size. Estimate."""
    od, wire, width = S[:3]
    return 206000*wire**4/(64*(od-wire)*(width/wire))

def spring(ref, name, S, c, side, face, rest, peg, turn):
    """Torsion spring beside an arm. rest = direction of the leg on the box, peg = peg angle,
    turn = +1 if it pushes the arm to larger angles. Returns how far it is closed (deg)."""
    od, wire, width, free, long, short, kind = S
    x0 = face + side*0.3
    t = Solid("REF_"+name+"_coil", cyl("x", c, od, x0, x0+side*width))
    t.cut(cyl("x", c, od-2*wire, -200, 200)); t.done("reference", None, (.9, .9, .3, 1))
    off = (od-wire)/2
    far = kind*off + wire/2 + PEG_D/2 + 0.05
    leg = peg - turn*math.degrees(math.asin(far/PEG_R))
    for n, deg, s, L, x in (("rest", rest, -turn*kind, long, x0+side*(width-wire/2)),
                            ("arm", leg, turn*kind, short, x0+side*wire/2)):
        a = around(c, deg+90*s, off); b = around((0, 0), deg, L)
        ref("%s_leg_%s" % (name, n), cable("", [(x, *a), (x, a[0]+b[0], a[1]+b[1])], wire), (.9, .9, .3, 1))
    CABLES.pop("", None)
    ref(name+"_peg", cyl("x", around(c, peg, PEG_R), PEG_D, face+side*.1, face+side*10))
    ref(name+"_peg_head", cyl("x", around(c, peg, PEG_R), 5.5, face+side*10, face+side*13))
    return free - turn*(leg-rest)

def spring_table(w):
    arm = math.hypot(PINCH_Y-PIVOT_Y, ROLLER_Z-PIVOT_Z)
    a, b = stiffness(TS_THICK), stiffness(TS_THIN)
    print("\nSprings (stiffness calculated from the wire: thick %.0f, thin %.0f N mm/rad):" % (a, b))
    print("  pinch, one thick spring, firm peg:  closed %.0f deg, %.1f N on the paper" % (w[0], a*math.radians(w[0])/arm))
    print("  brake, two thin springs, firm peg:  closed %.0f deg, %.1f N on a full roll" % (w[1], 2*b*math.radians(w[1])/43))

WOUND = [0, 0]

SHEET_W, SHEET_TOP = W/2 + SHEET_OVER, ROLL_Z + ROLL_D/2 + 3

def build():
    clear("reference")
    grey, steel, black = (.6, .6, .65, 1), (.75, .75, .8, 1), (.03, .03, .03, 1)
    ax = (ROLLER_Y, ROLLER_Z)
    def ref(name, me, color=steel):
        return Solid("REF_" + name, me).done("reference", None, color)
    rod = PAPER_Y + ROD_D/2
    for k, n in ((1, "upper"), (-1, "lower")):
        ref("guide_rod_" + n, cyl("x", (rod, k*GUIDE_Z), ROD_D, -XI+.5, W/2-.5))
    L = ARM_X1 + KNOB_L - 2
    ref("spindle", cyl("x", (ROLL_Y, ROLL_Z), ROD_D, -L, L))
    for n in ("roll_arm", "spindle_knob"):                      # the left-hand ones
        o = bpy.data.objects.get(n)
        if o:
            me = o.data.copy()
            me.transform(Matrix.Scale(-1, 4, Vector((1, 0, 0)))); me.flip_normals()
            ref(n, me, o.color)
    r = Solid("REF_roll", cyl("x", (ROLL_Y, ROLL_Z), ROLL_D, -45, 45))
    r.cut(cyl("x", (ROLL_Y, ROLL_Z), 9, -50, 50)); r.done("reference", None, black)
    ref("paper", strip(paper_points(ROLL_D)), black)
    ref("pinch_rod", cyl("x", (PINCH_Y, ROLLER_Z), ROD_D, -46, 46))
    for k in (-1, 1):
        b = Solid("REF_608", cyl("x", (PINCH_Y, ROLLER_Z), PINCH_D, k*PINCH_X-3.5, k*PINCH_X+3.5))
        b.cut(cyl("x", (PINCH_Y, ROLLER_Z), 8, -50, 50)); b.done("reference", None, steel)
        b = Solid("REF_625", cyl("x", ax, BRG_D, k*(CHEEK_X1-BRG_W), k*CHEEK_X1))
        b.cut(cyl("x", ax, 5, -60, 60)); b.done("reference", None, steel)
    ref("roller_shaft", cyl("x", ax, SHAFT_D, -CHEEK_X1-1, SHAFT_END))
    m = Solid("REF_motor", cyl("x", ax, MOTOR_D, MOTOR_X1, MOTOR_X1+MOTOR_L))
    m.add(prism("x", hull(circle((ax[0], ax[1]+MOTOR_EAR-4), 8),
                          circle((ax[0], ax[1]-MOTOR_EAR+4), 8), circle(ax, MOTOR_D+0.4)), MOTOR_X1, MOTOR_X1+0.8),
          box(MOTOR_X1+MOTOR_L-12, MOTOR_X1+MOTOR_L, ax[0], ax[0]+MOTOR_D/2+MOTOR_BOX_H,
              ax[1]-MOTOR_BOX_W/2, ax[1]+MOTOR_BOX_W/2),
          cyl("x", ax, MOTOR_BOSS, MOTOR_X1-MOTOR_BOSS_H, MOTOR_X1+1),
          cyl("x", ax, 10, MOTOR_X1+MOTOR_L-1, MOTOR_X1+MOTOR_L+2))
    for k in (-1, 1):
        m.cut(cyl("x", (ax[0], ax[1]+k*MOTOR_PITCH/2), 3.5, MOTOR_X1-1, MOTOR_X1+2))
    m.done("reference", None, grey)
    h = Solid("REF_hub", cyl("x", ax, HUB_D, HUB_X, HUB_X+HUB_T))
    h.add(cyl("x", ax, HUB_BODY, HUB_X+0.5, MOTOR_X1-MOTOR_BOSS_H))
    for i in range(HUB_HOLES):
        t = math.radians(126 + 72*i)
        p = (ax[0]+HUB_R*math.cos(t), ax[1]+HUB_R*math.sin(t))
        h.cut(cyl("x", p, HUB_HOLE, HUB_X-1, HUB_X+HUB_T+0.01))
        p = (ax[0]+SCREW_R*math.cos(t), ax[1]+SCREW_R*math.sin(t))
        ref("m2_nut", prism("x", [(p[0]+v*math.cos(t)-u*math.sin(t), p[1]+v*math.sin(t)+u*math.cos(t))
                                  for u, v in hexagon((0, 0), 4.0)], HUB_X+HUB_T, HUB_X+HUB_T+1.6))
        ref("m2_screw", cyl("x", p, 2.0, HUB_X-ADAPT_FLOOR, HUB_X+HUB_T-0.01))
    h.done("reference", None, steel)
    ref("pivot_rod_pinch", cyl("x", (PIVOT_Y, PIVOT_Z), PIVOT_D, -CHEEK_X1, CHEEK_X1))
    ref("pivot_rod_brake", cyl("x", (BRAKE_Y, BRAKE_Z), PIVOT_D, -43, 43))
    zb = BAY_Z0+TRAY_T+STANDOFF
    green = (.1, .45, .2, 1)
    A = Solid("REF_el_board_acquisition", box(ACQ_X0, ACQ_X0+ACQ[0], ACQ_Y0, ACQ_Y0+ACQ[1], zb, zb+PCB_T))
    for u in (4, 96):
        for v in (-4, -96):
            A.cut(cyl("z", acq(u, v), 3.2, zb-1, zb+3))
    A.done("reference", None, green)
    b = Solid("REF_el_board_control", prism("z", control_outline(), zb, zb+PCB_T))
    for h in CTRL_HOLES:
        b.cut(cyl("z", h, 3.2, zb-1, zb+3))
    b.done("reference", None, green)
    electronics(ref)
    zu, zl = zb+PCB_T+USB_H, zb+PCB_T+LED_H
    ref("usb_plug", prism("y", hull(circle((USB_X-2.9, zu), 6.5), circle((USB_X+2.9, zu), 6.5)), USB_FACE+.2, USB_FACE+22), grey)
    ref("light_pipe", cyl("x", (LED_Y, zl), 5, LED_TIP+.5, W/2), (.6, 1, .7, 1))
    ref("power_bank", box(-75, 75, 106, 134, SHELF_Z, SHELF_Z+72), grey)
    CABLES.clear()
    WOUND[0] = spring(ref, "pinch_spring", TS_THICK, (PIVOT_Y, PIVOT_Z), 1, PINCH_ARM_X, 5.0, PINCH_PEGS[1], 1)
    for k in (-1, 1):
        WOUND[1] = spring(ref, "brake_spring", TS_THIN, (BRAKE_Y, BRAKE_Z), k, k*BRAKE_X, 206.5, BRAKE_PEGS[1], -1)
    for x, y in FEET:
        ref("foot", cyl("z", (x, y), 12.5, BOT_Z-4, BOT_Z+.95), black)
    for n, pts, d in cable_runs():
        ref("cable_"+n.replace(" ", "_"), cable(n, pts, d), (.85, .1, .1, 1) if n == "motor" else (.95, .85, .1, 1))
    cx, cy, ct = CP; zf = BOT_Z+BOT_FLOOR
    p = Solid("REF_counterplate", box(-cx/2, cx/2, CP_Y-cy/2, CP_Y+cy/2, zf, zf+ct))
    for y in TRIPOD_Y:
        p.cut(cyl("z", (0, y), TNUT_HOLE, zf-1, zf+ct+1))
    for a in (-1, 1):
        for b in (-1, 1):
            h = (a*CP_BOLT[0], CP_Y+b*CP_BOLT[1])
            p.cut(cyl("z", h, M3_HOLE, zf-1, zf+ct+1))
            ref("m3_nut", prism("z", hexagon(h, 5.5), zf+ct+0.01, zf+ct+2.4))
            t = Solid("REF_m3_csk", cone(h, 6.0, 3.0, BOT_Z+CSK_IN, BOT_Z+CSK_IN+1.5))
            t.add(cyl("z", h, 3.0, BOT_Z+CSK_IN+1, BOT_Z+CSK_IN+12)); t.done("reference", None, steel)
    p.done("reference", None, steel)
    t = Solid("REF_tnut", cyl("z", (0, TRIPOD_Y[0]), TNUT_FLANGE, zf+ct+0.01, zf+ct+TNUT_FT))
    t.add(cyl("z", (0, TRIPOD_Y[0]), TNUT_D, zf+ct-TNUT_L, zf+ct+0.5))
    t.cut(cyl("z", (0, TRIPOD_Y[0]), 5.5, BOT_Z-5, zf+9)); t.done("reference", None, (.9, .7, .2, 1))
    for a in (-1, 1):
        for b in (-1, 1):
            me = cyl("z", (0, 0), CAPSULE_D, 0, CAPSULE_L)          # from the face backwards
            p = Vector(mic_point(a, b))
            back = Vector((a, 0, b)) if MIC_INSERT == "C" else Vector((0, 1, 0))
            me.transform(Matrix.Translation(p) @ back.to_track_quat("Z", "Y").to_matrix().to_4x4())
            ref("capsule", me)
            part = bpy.data.objects.get("mic_insert_" + MIC_INSERT)
            if part and (a, b) != (1, 1):                           # the other three corners
                me = part.data.copy()
                deg = {(1, -1): 90, (-1, -1): 180, (-1, 1): 270}[a, b]
                me.transform(Matrix.Rotation(math.radians(deg), 4, "Y"))
                ref("insert", me, part.color)
    s = Solid("REF_alu_sheet", prism("y", hull(*[circle((a*(SHEET_W-SHEET_R), z), 2*SHEET_R) for a in (-1, 1)
                                                for z in (BOT_Z+SHEET_R, SHEET_TOP-SHEET_R)]), -3.1, -.1))
    h = ALU_WINDOW/2
    s.cut(box(-h, h, -5, 1, -h, h))
    for x, z in STUDS_CORE+STUDS_TOP+STUDS_BOTTOM:
        s.cut(cyl("y", (x, z), 6, -5, 1))
    for k in (-1, 1):
        s.cut(cyl("y", (PIN_X, k*PIN_Z), PIN_D+1, -5, 1))
    s.done("reference", None, steel)

def mic_table():
    print("\nMic positions for the solver (insert %s, capsule face), mm from the window centre:" % MIC_INSERT)
    for n, a, b in (("UL", -1, 1), ("UR", 1, 1), ("LL", -1, -1), ("LR", 1, -1)):
        x, y, z = mic_point(a, b)
        print("  %s  x %+.2f  y %+.2f  depth %.2f behind the mask, %.2f behind the black paper"
              % (n, x, z, y, y-PAPER_Y))

def cable_table():
    print("\nCable lengths along the drawn routes, connector to connector, WITHOUT slack. Mic, motor and temperature:\nadd about 100 mm so the tray can slide out before they are unplugged:")
    for n, L in CABLES.items():
        print("  %-12s %4.0f mm" % (n, L))

def plate_table():
    cx, cy, ct = CP
    print("\nTripod plate %.0f x %.0f x %.0f mm, mm from the middle of its front edge (x right, y back):" % CP)
    for y in TRIPOD_Y:
        print("  T-nut hole dia %.1f (%6.1f, %6.1f)" % (TNUT_HOLE, 0, y-CP_Y+cy/2))
    for a in (-1, 1):
        for b in (-1, 1):
            print("  M3 hole    dia %.1f (%6.1f, %6.1f)" % (M3_HOLE, a*CP_BOLT[0], cy/2+b*CP_BOLT[1]))

def cut_dxf(path, x0, x1, y0, y1, r=0, window=0, holes=()):
    """Drawing for laser cutting, mm, only cutting lines: rounded rectangle, square window round
    the origin, holes as (x, y, diameter). Corner arcs and lines share their end points."""
    e = []
    def line(ax, ay, bx, by):
        e.append("0\nLINE\n8\nCUT\n10\n%.4f\n20\n%.4f\n11\n%.4f\n21\n%.4f" % (ax, ay, bx, by))
    def rect(x0, x1, y0, y1, r):
        line(x0+r, y0, x1-r, y0); line(x1, y0+r, x1, y1-r)
        line(x1-r, y1, x0+r, y1); line(x0, y1-r, x0, y0+r)
        if r:
            for cx, cy, a in ((x1-r, y0+r, 270), (x1-r, y1-r, 0), (x0+r, y1-r, 90), (x0+r, y0+r, 180)):
                e.append("0\nARC\n8\nCUT\n10\n%.4f\n20\n%.4f\n40\n%.4f\n50\n%d\n51\n%d"
                         % (cx, cy, r, a, (a+90) % 360))
    rect(x0, x1, y0, y1, r)
    if window:
        rect(-window/2, window/2, -window/2, window/2, 0)
    for x, y, d in holes:
        e.append("0\nCIRCLE\n8\nCUT\n10\n%.4f\n20\n%.4f\n40\n%.4f" % (x, y, d/2))
    with open(path, "w") as f:
        f.write("0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n"
                "0\nSECTION\n2\nENTITIES\n" + "\n".join(e) + "\n0\nENDSEC\n0\nEOF\n")

def sheet_dxf(path):
    """Aluminium sheet seen from the shooter. Origin = window centre."""
    cut_dxf(path, -SHEET_W, SHEET_W, BOT_Z, SHEET_TOP, SHEET_R, ALU_WINDOW,
            [(x, z, 6.0) for x, z in STUDS_CORE+STUDS_TOP+STUDS_BOTTOM] + [(PIN_X, k*PIN_Z, PIN_D+1) for k in (-1, 1)])

def plate_dxf(path):
    """Tripod plate seen from above. Origin = middle of the front edge."""
    cx, cy, ct = CP
    cut_dxf(path, -cx/2, cx/2, 0, cy, holes=[(0, y-CP_Y+cy/2, TNUT_HOLE) for y in TRIPOD_Y]
            + [(a*CP_BOLT[0], cy/2+b*CP_BOLT[1], M3_HOLE) for a in (-1, 1) for b in (-1, 1)])

def sheet_table():
    print("\nAluminium sheet %.0f x %.0f mm, mm from the window centre (x right, y up):"
          % (2*SHEET_W, SHEET_TOP-BOT_Z))
    print("  outline   x %.0f..%.0f, y %.0f..%.0f, corner radius %.0f" % (-SHEET_W, SHEET_W, BOT_Z, SHEET_TOP, SHEET_R))
    print("  window    %.0f x %.0f" % (ALU_WINDOW, ALU_WINDOW))
    for x, z in STUDS_CORE+STUDS_TOP+STUDS_BOTTOM:
        print("  stud hole dia 6    (%6.1f, %6.1f)" % (x, z))
    for k in (-1, 1):
        print("  pin hole  dia %.1f  (%6.1f, %6.1f)" % (PIN_D+1, PIN_X, k*PIN_Z))
