"""Core module: window, clamping land, mask pins, paper guides, mic pockets.
This part sets the accuracy. Print front face down (smooth, flat land)."""
from agt_common import *

def build():
    clear("core")
    H, hw = CORE_H, WINDOW / 2
    s = Solid("core", box(-W/2, W/2, 0, LIP, -H, H))
    for k in (-1, 1):
        s.add(box(k*89, k*W/2, 0, FRAME, -H, H),                # thick outer frame
              box(k*XI, k*W/2, 0, D, -H, H),                    # side wall
              box(-W/2, W/2, 0, D, k*(H-PLATE), k*H))           # top/bottom plate
        for j in (-1, 1):
            s.add(box(j*51, j*W/2, 0, FRAME, k*95, k*H),
                  box(j*GUIDE_X, j*(GUIDE_X+4), 0, 16, k*86, k*(H-1)))  # paper edge guide
            # mic pocket: starts at the capsule face, nothing solid in front of it
            m = (j*MIC_POS, k*MIC_POS)
            s.add(cyl("y", m, POCKET_OD, POCKET_Y, POCKET_Y+POCKET_L),
                  box(j*MIC_POS, j*(XI+1), POCKET_Y, POCKET_Y+POCKET_L, k*MIC_POS, k*(H-1)),
                  # 45 deg wedge under the outer part of the block, down to the front plate: prints without
                  # support; it lies outside every line from the window to the mics
                  prism("z", [(j*(XI+1), LIP), (j*(XI+1), POCKET_Y), (j*(XI+1-(POCKET_Y-LIP)), POCKET_Y)],
                        k*MIC_POS, k*(H-1)))
    for x, z in STUDS_CORE:
        if abs(x) > 80:
            s.add(box(math.copysign(86, x), math.copysign(XI+1, x), 0, STUD_L, z-8, z+8))
        else:
            s.add(cyl("y", (x, z), 13, 0, STUD_L))
    for k in (-1, 1):
        s.add(box(-81, -(XI+1), 0, STUD_L, k*PIN_Z-8, k*PIN_Z+8))

    s.cut(box(-hw, hw, -E, LIP+E, -hw, hw))                     # window
    for k in (-1, 1):
        s.cut(box(k*90.5, k*95.5, -E, RECESS, -97.5, 97.5),       # foam grooves
              box(52, 95.5, -E, RECESS, k*97, k*(H-3)),
              box(-95.5, -52, -E, RECESS, k*97, k*(H-3)),
              box(-GUIDE_X, GUIDE_X, LIP, 30, k*(H-PLATE-E), k*(H+E)),   # paper slot
              # guide rod: in from the right side, stops at the left wall
              cyl("x", (PAPER_Y+ROD_D/2, k*GUIDE_Z), ROD_D+ROD_CLR, -XI, W/2+E),
              cyl("y", (PIN_X, k*PIN_Z), PIN_D+PIN_FIT, -E, PIN_DEPTH),
              cyl("y", (PIN_X, k*PIN_Z), PIN_VENT, PIN_DEPTH-E, STUD_L+E))
        for j in (-1, 1):
            m = (j*MIC_POS, k*MIC_POS)
            e = (j*(MIC_POS+EAR), k*(MIC_POS+EAR))
            s.cut(cyl("y", m, POCKET_D, POCKET_Y-E, POCKET_Y+POCKET_L+E),
                  cyl("y", e, M3_INSERT, POCKET_Y+POCKET_L-8, POCKET_Y+POCKET_L+E))
            for y in JOIN_Y:
                s.cut(cyl("z", (j*JOIN_X, y), M4_HOLE, k*(H-PLATE-E), k*(H+E)))
        s.cut(box(k*(TR_IN-1), k*(W/2+E), *TR_Y, -TR_Z, TR_Z))  # side openings, then the truss
    web = (W/2-TR_IN-3)/2
    for k in (-1, 1):
        ym = sum(TR_Y)/2
        for zc in (-TR_Z/2, TR_Z/2):                            # two crosses of I-beams per side
            c = (ym, zc)
            ends = [(y, zc+b*TR_Z/2) for y in TR_Y for b in (-1, 1)]
            for e in ends:
                s.add(prism("x", bar(c, e, TR_H, 0, -4), k*TR_IN, k*W/2))
            s.add(prism("x", circle(c, 24), k*TR_IN, k*W/2))
            for e in ends:
                o = bar(c, e, TR_H-2*TR_FL, 17, 9, True)
                s.cut(prism("x", o, k*(TR_IN-E), k*(TR_IN+web)), prism("x", o, k*(W/2-web), k*(W/2+E)))
            s.cut(cyl("x", c, 12, k*(TR_IN-E), k*(W/2+E)))
    for x, z in STUDS_CORE:
        s.cut(*stud(x, z))
    # Cable beams. Channel walls are BM_FL thick, the channels print facing up
    zi, zo = BM_Z+BM_FL, H-PLATE-1.6
    xi, xo = BM_X+BM_FL, XI-3.6
    z0, z1 = RB_Z
    for k in (-1, 1):
        s.add(prism("z", [(k*(XI+1), BM_Y-XI+BM_X-1), (k*(XI+1), D), (k*BM_X, D), (k*BM_X, BM_Y)], -H+1, H-1),
              prism("x", [(BM_Y-(H-PLATE-BM_Z)-1, k*(H-PLATE+1)), (D, k*(H-PLATE+1)), (D, k*BM_Z), (BM_Y, k*BM_Z)],
                    -XI, XI))
        for j in (-1, 1):                                       # from each mic to the frame
            s.add(prism("z", [(k*(XI+1), 43), (k*(XI+1), BM_Y+1), (k*RB_X, BM_Y+1), (k*RB_X, 51)], j*z0, j*z1))
    for k in (-1, 1):
        s.cut(box(k*xi, k*xo, BM_FLOOR, D+E, -zo, zo), box(-xo, xo, BM_FLOOR, D+E, k*zi, k*zo))
        for j in (-1, 1):
            s.cut(box(k*(RB_X-E), k*(XI-2), 40, BM_Y-XI+RB_X, j*(z0+2), j*(z1-2)),
                  box(k*(RB_X-2.6), k*xo, BM_Y-XI+RB_X-8, BM_FLOOR+E, j*(z0+2), j*(z1-2)))   # into the frame
    def tab(x, z, dx, dz, w=8.0):
        """Tab at the channel mouth: starts at (x, z) on a flange and points along (dx, dz)."""
        t = BM_TAB
        if dx:
            return prism("z", [(x-dx, D-1.6-t-1), (x-dx, D), (x+dx*t, D), (x+dx*t, D-1.6)], z-w/2, z+w/2)
        return prism("x", [(D-1.6-t-1, z-dz), (D, z-dz), (D, z+dz*t), (D-1.6, z+dz*t)], x-w/2, x+w/2)
    for k in (-1, 1):
        s.add(*[tab(k*xi, z, k, 0) for z in (-45, 0, 45)], *[tab(x, k*zi, 0, k) for x in (-62, -22, 22, 62)])
    # cable slots open to the rear: no ceiling to print (a 45 mm bridge before), and the cables drop in from behind
    s.cut(*[box(j*CABLE_X[j][0], j*CABLE_X[j][1], BM_FLOOR, D+E, zo-1, H+E) for j in (-1, 1)],
          box(*SLOT_LOW, BM_FLOOR, D+E, -H-E, -zo+1))
    # Fins for the temperature probe, hanging from the top plate; the lower face is 45 deg for printing
    ty, tz = TEMP_YZ
    for x in TEMP_FINS:
        s.add(prism("x", hull(circle((ty, tz), 12), [(ty-32, H-PLATE+1), (ty+8, H-PLATE+1)]),
                    x-TEMP_FIN_T/2, x+TEMP_FIN_T/2))
    s.cut(cyl("x", (ty, tz), TEMP_HOLE, TEMP_FINS[0]-10, TEMP_FINS[1]+10))
    s.cut(*upright_chamfers(-H, H))
    s.done("core", ("X", 90), BODY)

    # Mic insert B (bare capsule), faces forward: the alternative
    c, y1 = (MIC_POS, MIC_POS), POCKET_Y+POCKET_L
    i = Solid("mic_insert_B", cyl("y", c, POCKET_D-POCKET_CLR, POCKET_Y, y1+1))
    i.add(prism("y", hull(circle(c, POCKET_OD),
                          circle((c[0]+EAR, c[1]+EAR), 9)), y1, y1+3),
          cyl("y", c, 10, y1, y1+14))                           # tail for a cable tie
    i.cut(cyl("y", c, CAPSULE_D+2*SLEEVE, POCKET_Y-E, MIC_FACE_Y+CAPSULE_L),
          cyl("y", c, 4.5, POCKET_Y, y1+15),
          box(c[0]-6, c[0]+6, y1+3, y1+15, c[1], c[1]+6),
          cyl("y", (c[0]+EAR, c[1]+EAR), M3_HOLE, y1-1, y1+4))
    ob = i.done("core", ("X", 90), (0.9, 0.5, 0.15, 1), qty=4)
    ob.hide_viewport = ob.hide_render = MIC_INSERT != "B"

    # Mic insert C (bare capsule), faces the window centre: the default.
    # s = along the capsule axis towards the centre, v = across it, from the pocket axis.
    r = math.sqrt(0.5)
    P = lambda s, v=0: (MIC_POS - r*s + r*v, MIC_POS - r*s - r*v)
    yc = PAPER_Y + C_DEPTH
    bore = CAPSULE_D + 2*SLEEVE
    def along(d, s0, s1):                                       # cylinder on the capsule axis
        me = cyl("x", (0, 0), d, s0, s1)
        me.transform(Matrix.Translation((MIC_POS, yc, MIC_POS)) @ Matrix.Rotation(math.radians(135), 4, "Y"))
        return me
    front = yc - bore/2 - 1
    i = Solid("mic_insert_C", cyl("y", P(0), POCKET_D-POCKET_CLR, front, y1+1))
    lim = GUIDE_Z - ROD_D/2 - 0.6                               # head clears the guide rod
    i.cut(box(lim, 99, front-E, POCKET_Y-0.3, 60, 99), box(60, 99, front-E, POCKET_Y-0.3, lim, 99))
    s1 = C_FACE + 0.2                                           # rim flush with the capsule face
    i.cut(prism("y", [P(s1, -12), P(s1, 12), P(15, 12), P(15, -12)], front-E, POCKET_Y-0.3))
    i.add(prism("y", hull(circle(P(0), POCKET_OD), circle((c[0]+EAR, c[1]+EAR), 9)), y1, y1+3),
          cyl("y", P(C_CABLE), 10, y1, y1+14))
    back = C_FACE - CAPSULE_L
    i.cut(along(bore, back, 20),                                # capsule + sleeve, open to the window
          prism("y", hull(circle(P(C_CABLE), 4.5), circle(P(back+0.5), 4.5)), front-E, yc+2.25),  # pins
          cyl("y", P(C_CABLE), 4.5, yc, y1+15))
    t = P(C_CABLE)
    i.cut(box(t[0]-6, t[0]+6, y1+3, y1+15, t[1], t[1]+6),
          cyl("y", (c[0]+EAR, c[1]+EAR), M3_HOLE, y1-1, y1+4))
    ob = i.done("core", ("X", 90), (0.95, 0.3, 0.1, 1), qty=4)
    ob.hide_viewport = ob.hide_render = MIC_INSERT != "C"
