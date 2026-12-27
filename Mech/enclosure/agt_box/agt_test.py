"""Test prints: a gauge with holes in steps, and two real pieces cut out of the modules.
They are not part of the box. They stand to the right of it in the scene."""
from agt_common import *

SEGS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
        "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abfgcd"}
DW, DH, DS = 2.8, 5.0, 0.8              # digit width, height, stroke

def label(text, cx, cy, used):
    """Rectangles (x0, x1, y0, y1) for a number, centred on cx, lower edge cy. used = underlined."""
    w = sum(DS if c == "." else DW for c in text) + 0.8*(len(text)-1)
    x, out = cx - w/2, []
    for c in text:
        if c == ".":
            out.append((x, x+DS, cy, cy+DS)); x += DS + 0.8
            continue
        m = cy + (DH-DS)/2
        q = 0.04                                                # no two cutters share a face
        r = {"a": (x+q, x+DW-q, cy+DH-DS, cy+DH), "g": (x+q, x+DW-q, m, m+DS), "d": (x+q, x+DW-q, cy, cy+DS),
             "f": (x, x+DS, m+q, cy+DH-q), "b": (x+DW-DS, x+DW, m+q, cy+DH-q),
             "e": (x, x+DS, cy+q, m+DS-q), "c": (x+DW-DS, x+DW, cy+q, m+DS-q)}
        out += [r[k] for k in SEGS[c]]
        x += DW + 0.8
    if used:
        out.append((cx-w/2-0.5, cx+w/2+0.5, cy-1.9, cy-1.0))
    return out

# Gauge: (diameters, the one used in the box now, x of the first hole, pitch, y, kind)
PL, PB, PT = 136.0, 62.0, 12.0          # plate
WT, WH = 10.0, 62.0                     # upright wall: thickness, height
FLAT = [((3.8, 4.0, 4.2, 4.4), M3_INSERT, 12, 15, 53, "blind"),         # M3 heat-set inserts
        ((5.2, 5.4, 5.6, 5.8), M4_INSERT, 76, 15, 53, "blind"),         # M4 heat-set inserts
        ((5.9, 6.0, 6.1, 6.2), PIN_D+PIN_FIT, 12, 15, 33, "pin"),       # mask pin 6 mm
        ((5.0, 5.1, 5.2, 5.4), SHAFT_D+0.2, 76, 15, 33, "through"),     # 5 mm rod, standing
        ((8.0, 8.1, 8.2, 8.3), ROD_D+ROD_PRESS, 12, 15, 13, "through")]       # 8 mm rod, standing
# Lying holes: these come out different from standing ones, and may get support inside
WALL_HOLES = [((16.0, 16.1, 16.2), BRG_D+BRG_FIT, 13, 20, 24, "bearing"),       # 625 bearing
              ((8.2, 8.3, 8.4), ROD_D+ROD_CLR, 71, 12, 24, "through"),      # 8 mm rod
              ((5.1, 5.2, 5.3), PIVOT_D+PIVOT_CLR, 107, 11, 24, "through"), # 5 mm rod
              ((3.8, 4.0, 4.2, 4.4), M3_INSERT, 12, 15, 47, "blind"),       # M3 inserts
              ((5.2, 5.4, 5.6, 5.8), M4_INSERT, 76, 15, 47, "blind")]       # M4 inserts

def gauge():
    s = Solid("test_gauge", box(0, PL, 0, PB, 0, PT))
    s.add(box(0, PL, PB-1, PB+WT, 0, WH))
    for sizes, used, x, p, y, kind in FLAT:
        for i, d in enumerate(sizes):
            c = (x+i*p, y)
            s.cut(cyl("z", c, d, {"blind": PT-8, "pin": PT-PIN_DEPTH, "through": -E}[kind], PT+E))
            if kind == "pin":
                s.cut(cyl("z", c, PIN_VENT, -E, PT))
            s.cut(*[box(a, b, e, f, PT-0.6, PT+E) for a, b, e, f in
                    label("%.1f" % d, c[0], y-11, abs(d-used) < 0.01)])
    for sizes, used, x, p, z, kind in WALL_HOLES:
        for i, d in enumerate(sizes):
            c = (x+i*p, z)
            if kind == "bearing":
                s.cut(cyl("y", c, d, PB-1-E, PB-1+BRG_W), cyl("y", c, BRG_D-4, PB, PB+WT+E))
            else:
                s.cut(cyl("y", c, d, PB-1-E, PB-1+8 if kind == "blind" else PB+WT+E))
            s.cut(*[box(a, b, PB-1-E, PB-1+0.6, e, f) for a, b, e, f in
                    label("%.1f" % d, c[0], z+(10.5 if z < 40 else 5.5), abs(d-used) < 0.01)])
    # one countersunk M3 hole, the screw comes in from above here
    c = (91, 13)
    s.cut(cyl("z", c, M3_HOLE, -E, PT+E), cyl("z", c, CSK_D, PT-CSK_IN, PT+E),
          cone(c, M3_HOLE+0.1, CSK_D, PT-CSK_IN-(CSK_D-M3_HOLE-0.1)/2, PT-CSK_IN+0.001))
    return s

SLEEVE_TEST = (8.2, 8.4, 8.6, 8.8)

def sleeve_gauge():
    """Capsule bores for the rubber sleeve, lying as in mic_insert_C. Smallest on the side with the cut corner."""
    n = len(SLEEVE_TEST)
    s = Solid("test_sleeve", box(0, 12*n+2, 0, 8, 0, 12))
    for k, d in enumerate(SLEEVE_TEST):
        s.cut(cyl("y", (7+12*k, 6.5), d, -E, 8+E))
    s.cut(prism("y", [(-E, 12+E), (4, 12+E), (-E, 8)], -E, 8+E))   # cut corner = the 8.2 end
    return s

def piece(name, src, limits):
    """Cut a test piece out of a module. Keep the limits 1 mm outside the module's own faces:
    a cutting box face lying exactly on an outer face can drop that face in some Blender versions."""
    s = Solid(name, box(*limits))
    return s._bool("INTERSECT", [bpy.data.objects[src].data.copy()])

def build():
    clear("test")
    col = (0.25, 0.65, 0.60, 1)
    g = gauge().done("test", None, col)
    sg = sleeve_gauge().done("test", None, col)
    sg.location = (230, 0, -260)
    g.location = (230, 0, -180)
    if bpy.data.objects.get("core"):    # upper left corner: mic pocket, mask pin, M5 bolt, guide rod, foam grooves
        o = piece("test_corner", "core", (-W/2-1, -44, -1, 34, 24, CORE_H+1)).done("test", ("X", 90), col)
        o.location = (390, 0, -60)
        # one cross of the right side wall, from depth 66 up: the 36 mm bridges at the top of the
        # triangles (depth 118), the 12 mm hole and the I-beam pocket ends. Prints standing, like the core
        b = piece("test_bridge", "core", (TR_IN-1, W/2+1, 66, 128, 6, TR_Z+1))   # z from 6: leaves out the stub of the other cross
        b.add(box(TR_IN-12, W/2+11, 63, 66.2, 6, TR_Z+1))         # base plate, so the thin wall stands firmly
        o = b.done("test", ("X", 90), col)
        o.location = (470, 0, -60)
    if bpy.data.objects.get("bottom"):  # right front corner: 625 bearing, hub hole, motor, motor cover, M4 insert
        o = piece("test_motor", "bottom", (CHEEK_X0, W/2+1, -1, 69, BOT_Z-1, -CORE_H+1)).done("test", None, col)
        o.location = (190, 0, 110)
