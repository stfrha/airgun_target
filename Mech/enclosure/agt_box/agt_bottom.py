"""Bottom module: drive roller, pinch, motor, paper exit, tripod plate.
Print floor down."""
from agt_common import *

def build():
    clear("bottom")
    z0, zf, zt = BOT_Z, BOT_Z + BOT_FLOOR, -CORE_H
    ax = (ROLLER_Y, ROLLER_Z)
    s = Solid("bottom", box(-W/2, W/2, 0, D, z0, zf))
    s.add(box(-W/2, W/2, 0, WALL, z0, zt),
          box(-W/2, W/2, D-10, D, z0, LOW_BEAM_Z),              # rear beam, open above for access
          box(MOTOR_X0, MOTOR_X1, 1, 50, z0+1, zt-3))           # motor plate
    for k in (-1, 1):
        s.add(box(k*XI, k*W/2, 0, D, z0, zt),
              box(k*CHEEK_X0, k*CHEEK_X1, 12, 68, z0+1, ROLLER_Z+17))
        for y in JOIN_Y:                                        # screw blocks, 45 deg below
            s.add(prism("y", [(k*88, zt), (k*(XI+1), zt), (k*(XI+1), zt-22), (k*88, zt-12)],
                        y-5, y+5))
    for x, z in STUDS_BOTTOM:
        s.add(box(x-6.5, x+6.5, 0, STUD_L, z0+1, z+7))
    cx, cy, ct = CP
    s.add(box(-cx/2-4, cx/2+4, CP_Y-cy/2-4, CP_Y+cy/2+4, z0+1, zf+2.5))     # rim round the plate
    s.cut(box(-cx/2-0.4, cx/2+0.4, CP_Y-cy/2-0.4, CP_Y+cy/2+0.4, zf, zf+3+E))
    for k in (-1, 1):                                           # rests for the pinch spring leg
        s.add(box(k*PINCH_ARM_X, k*(CHEEK_X0+1), 66, 70, z0+1, zf+4),
              box(k*PINCH_ARM_X, k*(CHEEK_X0-0.5), 69.9, 80, z0+1, zf+5))
    for y in TRIPOD_Y:
        s.cut(cyl("z", (0, y), TNUT_FLOOR, z0-E, zf+E))
    # Paper exit chute: ramp behind the paper, guide in front of it, both at 45 degrees
    h, gy = EX_TOP-z0, EX_GAP*math.sqrt(2)
    cw = CHEEK_X0 + 1
    s.add(prism("x", [(EX_Y+gy+3, z0+1), (EX_Y+gy+3, z0+3), (EX_Y+gy+h, EX_TOP), (45.5, EX_TOP), (45.5, z0+1)], -cw, cw),
          prism("x", [(1, z0+1), (1, z0+14), (20, z0+16), (EX_Y+h, EX_TOP), (EX_Y+2, z0+2), (EX_Y+2, z0+1)], -cw, cw))
    s.cut(prism("x", [(EX_Y-1, z0-1), (EX_Y+gy-1, z0-1), (EX_Y+gy+h+1, EX_TOP+1), (EX_Y+h+1, EX_TOP+1)], -EX_W, EX_W))
    for x, y in FEET:
        s.cut(cyl("z", (x, y), FOOT_D, z0-E, z0+1))
    for k in (-1, 1):
        s.cut(cyl("x", ax, BRG_D+BRG_FIT, k*(CHEEK_X1-BRG_W), k*(CHEEK_X1+E)),
              cyl("x", ax, BRG_D-4, k*(CHEEK_X0-E), k*(CHEEK_X1+E)),
              cyl("x", (PIVOT_Y, PIVOT_Z), PIVOT_D+PIVOT_CLR, k*(CHEEK_X0-E), k*(CHEEK_X1+E)))
        for y in JOIN_Y:
            s.cut(cyl("z", (k*JOIN_X, y), M4_INSERT, zt-9, zt+E))
        for b in (-1, 1):
            h = (k*CP_BOLT[0], CP_Y+b*CP_BOLT[1])
            s.cut(cyl("z", h, M3_HOLE, z0-E, zf+E), cyl("z", h, CSK_D, z0-E, z0+CSK_IN),
                  cone(h, CSK_D, M3_HOLE-0.2, z0+CSK_IN-0.001, z0+CSK_IN+(CSK_D-M3_HOLE+0.2)/2))
    s.cut(cyl("x", (PIVOT_Y, PIVOT_Z), PIVOT_D+1, -W/2-E, -XI+E))   # pinch rod goes in here
    s.cut(cyl("x", ax, HUB_PASS, MOTOR_X0-E, MOTOR_X1+E),       # the hub passes through
          # the motor goes in through the right side wall, wire box pointing backwards
          prism("x", hull(circle(ax, MOTOR_D+1.6),
                          circle((ax[0], ax[1]+MOTOR_EAR-5.2), 12),
                          circle((ax[0], ax[1]-MOTOR_EAR+5.2), 12)), XI-E, W/2+E),
          box(XI-E, W/2+E, ax[0], ax[0]+MOTOR_D/2+MOTOR_BOX_H+1,
              ax[1]-MOTOR_BOX_W/2-1, ax[1]+MOTOR_BOX_W/2+1))
    for k in (-1, 1):
        s.cut(cyl("x", (ax[0], ax[1]+k*MOTOR_PITCH/2), M3_INSERT, MOTOR_X0-E, MOTOR_X1+E))
    s.cut(box(-95, 95, -E, RECESS, FOAM_BOT_Z-FOAM_W/2, FOAM_BOT_Z+FOAM_W/2))   # foam
    for x, z in STUDS_BOTTOM:
        s.cut(*stud(x, z))
    # Rear columns like the ones in the core, and the same look on the beam below
    for k in (-1, 1):
        s.add(prism("z", [(k*(XI+1), BM_Y-XI+BM_X-1), (k*(XI+1), D), (k*BM_X, D), (k*BM_X, BM_Y)], z0+1, zt))
        s.cut(box(k*(BM_X+BM_FL), k*(XI-3.6), BM_FLOOR, D+E, LOW_BEAM_Z-12.5, zt+E))
    s.cut(prism("x", [(D-4, z0+7.5), (D+E, z0+7.5), (D+E, LOW_BEAM_Z-2.6+E), (D, LOW_BEAM_Z-2.6), (D-4, LOW_BEAM_Z-6.6)],
                -(BM_X+BM_FL), BM_X+BM_FL))
    # Motor cover: blocks for the heat-set inserts
    for y, z in MC_SCREWS:
        if z < ROLLER_Z:
            s.add(box(XI-7, XI+1, max(y-5, 1), y+5, z0+1, z+5))
        elif y < 30:
            s.add(prism("y", [(XI+1, z+5), (XI-7, z+5), (XI-7, z-4), (XI+1, z-12)], 1, y+5))
    p0 = MOTOR_X1 + 0.05                                        # keep the motor's way in free
    s.cut(prism("x", hull(circle(ax, MOTOR_D+1.6), circle((ax[0], ax[1]+MOTOR_EAR-5.2), 12),
                          circle((ax[0], ax[1]-MOTOR_EAR+5.2), 12)), p0, W/2+E),
          box(p0, W/2+E, ax[0], ax[0]+MOTOR_D/2+MOTOR_BOX_H+1, ax[1]-MOTOR_BOX_W/2-1, ax[1]+MOTOR_BOX_W/2+1))
    for h in MC_SCREWS:
        s.cut(cyl("x", h, M3_INSERT, W/2-7.5, W/2+E))
    s.cut(*upright_chamfers(z0, zt))
    c = CH_LOW
    for k in (-1, 1):
        s.cut(prism("y", [(k*(W/2-c-1), z0-1), (k*(W/2+1), z0-1), (k*(W/2+1), z0+c+1)], -1, D+1))
    s.cut(prism("x", [(D-c-1, z0-1), (D+1, z0-1), (D+1, z0+c+1)], -W, W))
    s.done("bottom", None, BODY)

    # Drive roller core, O-rings in the grooves
    r = Solid("drive_roller", cyl("x", ax, ROLLER_D, -ROLLER_L/2, ROLLER_L/2))
    gd = ROLLER_D - 2*(ORING_CORD-ORING_PROUD)
    for x in ORING_X:
        g = Solid("g", cyl("x", ax, ROLLER_D+2, x-1.7, x+1.7))
        g.cut(cyl("x", ax, gd, x-3, x+3))
        me = g.ob.data.copy(); old = g.ob.data
        bpy.data.objects.remove(g.ob); bpy.data.meshes.remove(old)
        r.cut(me)
    r.cut(cyl("x", ax, SHAFT_D+SHAFT_FIT, -60, 60))
    for x in (-25.5, 25.5):
        r.cut(cyl("z", (x, ax[0]), 2.8, ax[1], ax[1]+20))       # M3 grub screws
    r.done("bottom", ("Y", 90), (0.2, 0.2, 0.2, 1))

    # Adapter: bolted to the motor's hub, clamps the 5 mm roller shaft with M3 grub screws
    c = Solid("hub_adapter", cyl("x", ax, HUB_D, ADAPT_X0, HUB_X))
    c.cut(cyl("x", ax, SHAFT_D+SHAFT_FIT, ADAPT_X0-E, HUB_X+E))
    for i in range(HUB_HOLES):
        t = math.radians(90 + 36 + 72*i)
        h = (ax[0]+SCREW_R*math.cos(t), ax[1]+SCREW_R*math.sin(t))
        c.cut(cyl("x", h, M2_HOLE, ADAPT_X0-E, HUB_X+E),
              cyl("x", h, M2_HEAD, ADAPT_X0-E, HUB_X-ADAPT_FLOOR))
    x = ADAPT_X0 + 3.6
    for deg in (0, 72):                                         # heat-set inserts, between the screws
        me = cyl("z", (0, 0), M3_INSERT, 4.0, HUB_D)
        hole = cyl("z", (0, 0), 3.2, 0, HUB_D)
        for m in (me, hole):
            m.transform(Matrix.Translation((x, *ax)) @ Matrix.Rotation(math.radians(deg), 4, "X"))
            c.cut(m)
    c.done("bottom", ("Y", 90), (0.9, 0.6, 0.2, 1))

    # Pinch arm: 608 bearings on an 8 mm rod, one thick torsion spring on the pivot rod
    P, Q = (PIVOT_Y, PIVOT_Z), (PINCH_Y, ROLLER_Z)
    a = Solid("pinch_arm", prism("x", hull(circle(P, 5), circle(Q, 5)), -25, 25))
    for k in (-1, 1):
        a.add(prism("x", hull(circle(P, 11), circle(Q, 14)), k*24, k*PINCH_ARM_X),
              prism("x", hull(circle(P, 11), *[circle(around(P, d, PEG_R), 7.4) for d in PINCH_PEGS]),
                    k*24, k*PINCH_ARM_X))
    a.add(cyl("x", P, 11, -25, 25))
    a.cut(cyl("x", P, PIVOT_D+PIVOT_RUN, -40, 40), cyl("x", Q, ROD_D+ROD_PRESS, -40, 40))
    for k in (-1, 1):
        for d in PINCH_PEGS:
            a.cut(cyl("x", around(P, d, PEG_R), M3_INSERT, k*(PINCH_ARM_X-7), k*(PINCH_ARM_X+E)))
    a.done("bottom", ("Y", 90), ACCENT)

    # Keeps each 608 bearing next to the arm and the arm centred between the cheeks
    q = Solid("pinch_spacer", cyl("x", Q, 11, PINCH_ARM_X+PINCH_W+0.5, CHEEK_X0-0.3))
    q.cut(cyl("x", Q, ROD_D+ROD_SLIDE, 0, 60))
    q.done("bottom", ("Y", 90), (0.85, 0.85, 0.85, 1), qty=2)

    # Motor cover: honeycomb inside a ring, prints outside face down
    (y0, y1), (za, zb), x0, x1, c = MC_Y, MC_Z, W/2+0.1, W/2+MC_T, 8.0
    def plate(g):                                               # outline with cut corners, g = inset
        return [(y0+c, za+g), (y1-c, za+g), (y1-g, za+c), (y1-g, zb-c), (y1-c, zb-g), (y0+c, zb-g), (y0+g, zb-c), (y0+g, za+c)]
    m = Solid("motor_cover", prism("x", plate(0), x0, x1))
    m.cut(cyl("x", ax, 24, x0-E, x0+1.2))                       # room for the motor's rear bearing
    af, pitch, R = 5.6, 7.2, 18.5
    for i in range(-3, 4):
        for n in range(-4, 5):
            q = (ax[0]+i*pitch*math.sqrt(3)/2, ax[1]+(n+0.5*(i % 2))*pitch)
            if math.dist(q, ax) < R-af/2:
                m.cut(prism("x", hexagon(q, af), x0-E, x1+E))
    for d in (45.0, 52.0):                                      # rings, 1 mm deep
        g = Solid("g", cyl("x", ax, d, x1-1, x1+E)); g.cut(cyl("x", ax, d-2.4, x1-2, x1+1))
        me = g.ob.data.copy(); old = g.ob.data
        bpy.data.objects.remove(g.ob); bpy.data.meshes.remove(old)
        m.cut(me)
    for h in MC_SCREWS:
        m.cut(cyl("x", h, M3_HOLE, x0-E, x1+E))
    m.done("bottom", ("Y", 90), ACCENT)
