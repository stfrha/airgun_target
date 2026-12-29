"""AGT target box - ALL dimensions and the shared helpers.

Change values here, save, then run build_all.py again.

Axes (1 Blender unit = 1 mm), origin = window centre on the mask plane:
  X = right as the shooter sees it,  Z = up,  Y = depth, away from the shooter.
  Numpad 1 (front view) is what the shooter sees.
Docs write the window position as (x, y); here that is (X, Z).

[M] = not measured yet, check before printing the part that uses it.
"""
import bpy, bmesh, math, os, struct
from mathutils import Matrix, Vector

# ---------------------------------------------------------------- outer box
W = 200.0            # width
D = 146.0            # depth
WALL = 3.0
CH_FRONT, CH_REAR = 3.0, 5.0            # chamfers on the upright edges
CH_TOP, CH_LOW = 2.6, 5.0               # long side edges at the top, side and rear edges at the bottom
BAY_LOGO = "slice"                       # logo on the bay cover: "slice" (chosen), "lines", "sight" or "waves"
SIDE_LOGO = (70.0, 137.0)                # logo on the right side of the top module: Y, Z of the target centre
SPARK_SKIN = 0.6                         # knock-out for the spark connector in the bay cover: skin left
SPARK_CUT = (8.3, 7.3)                   # M8 socket CDM803: diameter, between the TWO flats (datasheet 8.1 and 7.1 +0.1;
                                         # 0.1-0.2 added, since 8.2 was a hard press on an 8 mm rod in the test gauge)
COVER_X = 91.5                          # bay cover screws
SHEET_OVER, SHEET_R = 8.0, 12.0         # aluminium sheet: past the box on each side, corner radius
CORE_H = 110.0       # core reaches from Z = -CORE_H to +CORE_H
PLATE = 4.0          # core top and bottom plate
XI = W / 2 - WALL    # inner face of the side walls

# ---------------------------------------------------------------- window
ALU_WINDOW = 140.0
WINDOW = 146.0
LIP = 1.5            # plate thickness round the window
FRAME = 5.0          # plate thickness at the outer edge
PAPER_CLR = 1.0      # lip -> black paper
PAPER_Y = LIP + PAPER_CLR          # black-paper plane (gap to the mask)
RECESS = 1.0         # groove for foam strip under the aluminium sheet
FOAM_W = 10.0        # foam strip width on the top and bottom modules
# Cover sensor (decided 2026-12-26): AH180 Hall switch on a small break-off board of the control-board panel,
# standing in rails behind the top module's front wall, right of the paper channel; the magnet sits on the
# back of the aluminium sheet. The partition is open there, so the cable loop can follow the tray out.
HALL_X, HALL_Z = 70.0, 121.0            # sensor (chip centre) X, Z
HALL_BOARD = (12.0, 16.0, 1.6)          # tab board: width (X), height (Z), thickness
HALL_GAP = 1.4                          # chip side of the board -> back of the front wall (SC-59 is 1.1 high)
MAGNET_D, MAGNET_POCKET = 10.0, 1.5     # pocket in the wall's front face for an 8 x 2 mm magnet on the sheet
HALL_SLOT = (3.2, 11.0)                 # slot in the shelf above the rails (Y): the tab, with its cable, goes in here
PART_OPEN = (63.0, 88.0)                # X range opened in the partition (right side) for the cable loop
DIVIDER_X = 50.0                        # wall between the paper channel and the sensor compartment
FOAM_TOP_Z = 145.0   # strip on the front wall; the roll arms carry the top of the sheet
FOAM_BOT_Z = -167.0

# ---------------------------------------------------------------- mics
MIC_POS = 80.0       # mic centres at (+-80, +-80)
MIC_DEPTH = 10.0     # capsule face behind the black paper
MIC_FACE_Y = PAPER_Y + MIC_DEPTH
CAPSULE_D, CAPSULE_L = 6.0, 5.2
SLEEVE = 1.1         # rubber sleeve round the capsule: bore 8.2 (test_sleeve 2026-12-26: 8.0 needed pliers, 8.2 good, larger too loose)
POCKET_D = 14.0      # fixed pocket in the body (calibration reference)
POCKET_OD = 18.0
POCKET_L = 18.0
POCKET_CLR = 0.3     # insert diameter = POCKET_D - POCKET_CLR
POCKET_Y = MIC_FACE_Y + 0.5        # capsule stands 0.5 mm proud
MIC_INSERT = "C"     # shown and checked: "C" faces the window centre, "B" faces forward
C_DEPTH = 6.0        # insert C: capsule axis behind the black paper
C_FACE = 5.2         # insert C: capsule face, from the pocket axis towards the centre
C_CABLE = -3.0       # insert C: cable bore, from the pocket axis
EAR = 10.0           # insert screw at mic centre + EAR in X and Z

def mic_point(a=1, b=1):
    """Centre of the capsule face (X, Y, Z) in corner a, b = +-1."""
    if MIC_INSERT == "C":
        r = MIC_POS - C_FACE/math.sqrt(2)
        return (a*r, PAPER_Y + C_DEPTH, b*r)
    return (a*MIC_POS, MIC_FACE_Y, b*MIC_POS)

# ---------------------------------------------------------------- mask pins
PIN_D = 6.0          # steel dowel 6 x 14 mm, pressed in from the front (ISO 838 punch, 6 mm holes)
PIN_DEPTH = 10.0
PIN_VENT = 2.0       # hole through the back: lets air and glue out, and the pin be pushed out
PIN_FIT = 0.2        # test gauge 2026-12-21: 6.2 = pressed in by hand, needs a tool to pull out
PIN_X = -86.0
PIN_Z = 40.0         # +-40 = 80 mm spacing: ISO 838 two-hole punch

# ---------------------------------------------------------------- paper
PAPER_W = 90.0
PAPER_SIDE = 1.0     # play at each paper edge
GUIDE_X = PAPER_W / 2 + PAPER_SIDE
ROD_D = 8.0          # guide rods and roll spindle
ROD_CLR = 0.3        # lying 8 mm holes (guide rods): gauge 2026-12-25, 8.3 slides in, turns by hand
ROD_PRESS = 0.2      # standing 8 mm press fits (knob on spindle, pinch rod in arm): 8.2 = pressed hard
ROD_SLIDE = 0.3      # standing 8 mm sliding fits (pinch spacer): 8.3 = slides, turns by one hand
GUIDE_Z = 90.0       # guide rods, keep >= 85 so they do not shadow the mics
ROLL_D, ROLL_CORE_D = 90.0, 28.0
ROLL_Y, ROLL_Z = 54.0, 220.0

# ---------------------------------------------------------------- fasteners
M3_HOLE, M3_INSERT = 3.4, 4.2      # tested 2026-12-23: 4.2 and 4.4 both fine, standing and lying; 4.2 kept
M4_HOLE, M4_INSERT = 4.5, 5.6      # tested 2026-12-23: 5.6 and 5.8 both set easily and hold; 5.6 kept (more plastic to grip)
M5_HOLE, M5_HEX = 5.4, 8.3         # M5 hex bolt as stud, head held from behind
JOIN_X, JOIN_Y = 92.5, (52.0, 112.0)   # M4 screws between the modules
# Four wing nuts hold the sheet. If it moves or the mask bulges, add studs back:
#   core sides (-93, 0), (93, 0)   bottom (-65, -150), (65, -150)
STUDS_CORE = [(-65, 101), (65, 101), (-65, -101), (65, -101)]
STUDS_TOP = []
STUDS_BOTTOM = []
STUD_L = 12.0        # boss depth

# ---------------------------------------------------------------- cables
CABLE_X = {-1: (40.0, 85.0), 1: (18.0, 49.0)}     # left: mics, right: motor
CABLE_Y = (135.5, D - WALL)
# Cable beams in the core: a frame round the rear opening, and one beam from each mic to the frame
BM_X, BM_Z = 82.0, 92.0             # inner faces of the frame
BM_Y = 133.0                        # front of the frame (a 45 deg ramp leads up to it)
BM_FL = 2.6                         # flange thickness
BM_FLOOR = 137.0                    # bottom of the cable channel, open to the rear
BM_TAB = 5.0                        # tabs that keep the cables in, gap about 4 mm
RB_Z, RB_X = (64.0, 77.0), 90.0     # mic beams: +- Z range, inner face
# Temperature probe (DS18B20, stainless tube 6 mm, Fredrik 2026-12-24): lies along X under the top
# plate, behind the mic plane and above the window, held by two fins; cable end to the left
TEMP_YZ = (118.0, 85.0)                 # probe axis (Y, Z)
TEMP_FINS = (-74.0, -52.0)              # fin centres in X
TEMP_FIN_T, TEMP_HOLE = 5.0, 6.3
SLOT_LOW = (55.0, 85.0)             # motor cable up from the bottom module (right side)

# ---------------------------------------------------------------- top module
TOP_FLOOR = 3.0
BAY_H = 47.0
PART_Y = 28.0        # wall between the paper channel and the electronics
TOP_WALL_Z = 234.0   # top of the spindle seats
# Roll arms: separate A-frames of I-beams close to the roll, screwed to the shelf from above
ARM_X0, ARM_X1 = 52.0, 62.0             # inner and outer face
ARM_FEET = (20.0, 84.0)                 # Y where the two legs meet the bottom beam
ARM_BASE = (1.5, 102.0, 12.0)           # bottom beam: Y from, Y to, height (ends before the power bank)
ARM_BOLTS = (6.5, 96.5)                 # M3 x 16, Y positions
ARM_H, ARM_FL, ARM_WEB = 13.0, 2.6, 3.0 # beam height, flange and web thickness
ARM_HUB = 24.0
SEAT_SHIFT, SEAT_RISE = 7.0, 4.0        # hooked seat: the spindle goes down, then back and down
KNOB_D, KNOB_L = 20.0, 10.0
# Truss in the core's side walls
TR_Y, TR_Z = (44.0, 118.0), 62.0        # opening: Y from/to, +- Z
TR_H, TR_FL, TR_IN = 11.0, 2.4, 92.0    # beam height, flange, inner face
BODY, ACCENT = (0.10, 0.11, 0.13, 1), (0.95, 0.36, 0.03, 1)     # only for looking at
BAY_Z0 = CORE_H + TOP_FLOOR
BAY_Z1 = BAY_Z0 + BAY_H
SHELF_Z = BAY_Z1 + WALL
PIVOT_D = 5.0        # rod for brake arm and pinch arm
PIVOT_CLR = 0.2      # lying 5 mm holes (pivot rods in the walls): gauge 2026-12-25, 5.2 slides, turns easily
SHAFT_FIT = 0.3      # standing 5 mm holes on the roller shaft (roller, hub adapter), locked by grub screws:
                     # 5.2 = pressed hard, 5.4 = turns freely
PIVOT_RUN = 0.4      # standing 5 mm holes that turn on a rod (arms, spacers): 5.4 = turns easily
BRAKE_Y, BRAKE_Z = 94.0, 169.0
BRAKE_L, BRAKE_X = 60.0, 23.0       # arm length, half width
BRAKE_PEGS = (140.0, 168.0)         # spring peg positions (deg round the pivot): light, firm
FIN_X = 40.0
LED_D = 5.2          # 5 mm clear rod as light pipe, from the LED on the control board
TRAY_T = 3.0
STANDOFF = 6.0
ACQ = (100.0, 100.0, 92.0, 92.0)   # board X, Y, hole spacing X, Y
ACQ_X0, ACQ_Y0 = -86.5, 34.0        # corner of the acquisition board. Turned a quarter: the mic connectors sit along
                                    # the left side wall, the link header and the Pico toward the control board
# Control board (agt_ctrl rev1): rear edge at the bay cover, right edge at the side wall.
CTRL_X, CTRL_Y = (16.5, 86.5), (41.0, 141.0)        # outline
CTRL_CUT = [(0, 78), (15, 78), (15, 86), (33, 86), (33, 100)]   # rear left corner sawn off (board coordinates)
CTRL_HOLES = [(20.5, 45.0), (82.5, 45.0), (20.5, 113.0), (82.5, 113.0)]      # M3
CTRL_REST = [(58.5, 135.0), (79.5, 135.0)]          # posts without screws, take the USB force: board (42, 94), (63, 94)
TRAY_Y1, TRAY_TAB = 135.0, (54.0, 84.0, 139.2)      # rear edge of the tray; tab under the posts: X from, X to, Y to
PCB_T = 1.6
USB_X, USB_H = 69.0, 1.6            # USB-C centre: X, height above the board top (TYPE-C-31-M-17, 3.16 mm high)
USB_FACE = 142.0                    # [M] front of the connector, 1 mm past the board edge
USB_HOLE = (13.4, 7.6)              # opening for the plug's plastic body (standard max 12.35 x 6.5)
LED_Y, LED_H = 124.0, 4.5           # [M] LED axis: Y, height above the board top
LED_TIP = 87.3                      # LED front, 0.8 mm past the board edge (the corner post starts at 88)
BOARD_GAP = 3.0
SPARK_BOARD = (13.0, 20.0)          # spark socket board: width, height; hangs on the M8 socket, plug (H7) upwards
SPARK_AT = (5.9, 4.7)               # socket centre from its left (seen from inside) and lower edge
SPARK_BACK = 8.0                    # inside of the bay cover -> board: 8 mm body - 3 mm cover + 3 mm pin shoulder

def acq(x, y):
    """Point on the acquisition board as EasyEDA shows it (mm, y negative down) -> box X, Y."""
    return (ACQ_X0 - y, ACQ_Y0 + x)

def ctl(x, y):
    """Point on the control board (mm from its front left corner) -> box X, Y."""
    return (CTRL_X[0] + x, CTRL_Y[0] + y)

# ---------------------------------------------------------------- bottom module
BOT_Z = -180.0
BOT_FLOOR = 5.0
ROLLER_D = 20.0
ORING_CORD, ORING_PROUD = 3.0, 0.75     # O-ring 15 x 3
ORING_X = (-38.0, -13.0, 13.0, 38.0)
ROLLER_Y, ROLLER_Z = 26.0, -145.0
ROLLER_L = 93.0
SHAFT_D = 5.0
BRG_D, BRG_W = 16.0, 5.0                # 625
BRG_FIT = 0.0                           # seat = BRG_D + BRG_FIT; test gauge 2026-12-24: 16.0 presses in by hand, no cracking
CHEEK_X0, CHEEK_X1 = 47.5, 54.0
NIP_Y = ROLLER_Y + ROLLER_D / 2 + ORING_PROUD
PINCH_D, PINCH_W, PINCH_X = 22.0, 7.0, 37.2     # 608
PINCH_Y = NIP_Y + PINCH_D / 2
PIVOT_Y, PIVOT_Z = 60.0, -166.0
PINCH_PEGS = (104.0, 76.0)          # spring peg positions (deg round the pivot): light, firm
PINCH_ARM_X = 33.5
# Motor: MOONS' 42PM048S8-08001 datasheet (same outside dimensions as the 42PM100)
MOTOR_D = 42.0
MOTOR_L = 15.3       # flange face to the back of the can, + up to 2 mm
MOTOR_PITCH = 49.5
MOTOR_EAR = 28.25    # flange half length
MOTOR_BOSS, MOTOR_BOSS_H = 10.0, 1.5
MOTOR_BOX_W, MOTOR_BOX_H = 12.5, 5.0    # wire box, sticks out from the can; points backwards
MOTOR_X0, MOTOR_X1 = 77.5, 82.5         # motor plate, flange sits on X1
# Aluminium hub on the motor shaft, measured by Fredrik 2026-12-15
HUB_D, HUB_T = 22.2, 1.6                # five-hole plate
HUB_H = 18.0                            # motor face to the top of the plate
HUB_BODY = 12.7
HUB_HOLES, HUB_R, HUB_HOLE = 5, 8.2, 2.5
SCREW_R = 8.4        # M2 screws sit 0.2 mm outside the hole centres, so the nuts clear HUB_BODY
HUB_PASS = 23.6                         # hole in the motor plate
HUB_X = MOTOR_X1 - HUB_H                # top of the hub plate
# Adapter between hub and roller shaft
ADAPT_X0 = CHEEK_X1 + 0.8
ADAPT_FLOOR = 4.0                       # plastic under the M2 screw heads
M2_HOLE, M2_HEAD = 2.3, 4.2             # M2 x 8 cap screws, nuts behind the hub plate
SHAFT_END = HUB_X - 2.0                 # roller shaft ends here
# Tripod: a 1/4"-20 UNC T-nut dropped in from above through a 3 mm metal plate and the floor
# Paper exit: a 45 deg chute leads the paper forward, out just behind the aluminium sheet
EX_Y, EX_GAP = 11.0, 5.0                # front edge of the slot at the underside, chute gap
EX_TOP = -158.0                         # top of the chute, just below the nip
EX_W = 46.5                             # half width
FEET = [(-84, 14), (84, 14), (-84, 130), (84, 130)]     # stick-on rubber feet, at least 4 mm high
FOOT_D = 13.0
# Motor cover on the right side, outside the wall
MC_Y, MC_Z, MC_T = (3.2, 59.0), (-174.9, -113.5), 3.5
MC_SCREWS = [(9.0, -122.5), (53.0, -122.5), (9.0, -167.5), (53.0, -167.5)]      # M3 x 8
LOW_BEAM_Z = -160.0                     # top of the beam along the rear edge of the bottom module
CP = (64.0, 60.0, 3.0)                  # plate X, Y, thickness (the aluminium window cut-out will do)
CP_Y = 95.0
CP_BOLT = (24.0, 22.0)                  # M3 countersunk screws from below, +- from the plate centre
CSK_D, CSK_IN = 6.8, 0.3                # countersink diameter, extra depth below flush
TRIPOD_Y = (75.0, 90.0, 105.0)          # choice of holes; the box balances at about 45-58
TNUT_D, TNUT_L = 7.0, 8.0               # QUARKZMAN 1/4"-20 round-base T-nut (Amazon B0D7HVQWQT, ordered 2026-12-24): 9 mm total
TNUT_FLANGE, TNUT_FT = 25.0, 1.0        # listing dimensions; check on arrival
TNUT_HOLE, TNUT_FLOOR = 7.2, 9.0        # hole in the plate (drill 7.0-7.2), hole in the plastic

# Torsion springs from Clas Ohlson set 31-2132:
#   outside dia, wire, coil width, angle between legs at rest, leg on the box, leg on the arm, kind
#   kind +1: legs leave the coil on the outside of their angle (closing winds the coil)
#   kind -1: legs cross at the coil (closing unwinds it)
# Thick: wire 1.2 (first reading 1.3) and width 9.6 measured by Fredrik 2026-12-16, the rest read from his photo
TS_THICK = (9.6, 1.2, 9.6, 135.0, 19.0, 14.0, 1)
# Thin: wire 0.7 measured, the rest read from the photo
TS_THIN = (10.7, 0.7, 2.3, 127.0, 22.7, 15.6, -1)
COLLAR_D, COLLAR_L = 8.6, 3.4           # keeps the thin spring centred on the brake arm
PEG_R, PEG_D = 12.0, 3.0                # M3 x 16 screw in a heat-set insert carries the leg

SEG = 64             # circle segments
E = 0.5              # cutter overshoot
ROOT = "AGT box"


# ================================================================= helpers
def circle(c, d, n=SEG):
    return [(c[0] + d / 2 * math.cos(2 * math.pi * i / n),
             c[1] + d / 2 * math.sin(2 * math.pi * i / n)) for i in range(n)]

def hexagon(c, af):
    r = af / math.sqrt(3)
    return [(c[0] + r * math.cos(math.radians(60 * i)),
             c[1] + r * math.sin(math.radians(60 * i))) for i in range(6)]

def hull(*pointlists):
    p = sorted({(round(a, 6), round(b, 6)) for l in pointlists for a, b in l})
    def half(p):
        h = []
        for q in p:
            while len(h) > 1 and ((h[-1][0] - h[-2][0]) * (q[1] - h[-2][1])
                                  - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(q)
        return h
    return half(p)[:-1] + half(p[::-1])[:-1]

def bar(p, q, h, cut0=0.0, cut1=0.0, round_ends=False):
    """Outline of a straight beam of height h from p to q, shortened at each end."""
    L = math.dist(p, q); u = ((q[0]-p[0])/L, (q[1]-p[1])/L); n = (-u[1]*h/2, u[0]*h/2)
    a = (p[0]+u[0]*cut0, p[1]+u[1]*cut0); b = (q[0]-u[0]*cut1, q[1]-u[1]*cut1)
    if round_ends:
        return hull(circle(a, h), circle(b, h))
    return hull([(a[0]+n[0], a[1]+n[1]), (a[0]-n[0], a[1]-n[1])],
                [(b[0]+n[0], b[1]+n[1]), (b[0]-n[0], b[1]-n[1])])

def prism(axis, pts, a0, a1):
    """Extrude a 2D outline along an axis. x: (y,z)  y: (x,z)  z: (x,y)"""
    f = {"x": lambda p, a: (a, p[0], p[1]),
         "y": lambda p, a: (p[0], a, p[1]),
         "z": lambda p, a: (p[0], p[1], a)}[axis]
    a0, a1 = min(a0, a1), max(a0, a1)
    bm = bmesh.new()
    lo = [bm.verts.new(f(p, a0)) for p in pts]
    hi = [bm.verts.new(f(p, a1)) for p in pts]
    bm.faces.new(lo); bm.faces.new(hi)
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("tmp")
    bm.to_mesh(me); bm.free()
    return me

def box(x0, x1, y0, y1, z0, z1):
    x0, x1 = min(x0, x1), max(x0, x1)
    z0, z1 = min(z0, z1), max(z0, z1)
    return prism("z", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)

def cyl(axis, c, d, a0, a1):
    return prism(axis, circle(c, d), a0, a1)

def cone(c, d0, d1, z0, z1):
    """Vertical cone: diameter d0 at z0, d1 at z1."""
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in circle(c, d0)]
    hi = [bm.verts.new((x, y, z1)) for x, y in circle(c, d1)]
    bm.faces.new(lo); bm.faces.new(hi)
    for i in range(SEG):
        j = (i+1) % SEG
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("tmp"); bm.to_mesh(me); bm.free()
    return me

def upright_chamfers(z0, z1):
    """Cutters for the four upright edges of a module."""
    w, f, r = W/2, CH_FRONT, CH_REAR
    out = []
    for k in (-1, 1):
        out += [prism("z", [(k*(w-f-1), -1), (k*(w+1), -1), (k*(w+1), f+1)], z0-1, z1+1),
                prism("z", [(k*(w-r-1), D+1), (k*(w+1), D+1), (k*(w+1), D-r-1)], z0-1, z1+1)]
    return out

_solver = None
def _set_solver(mod):
    """Manifold solver (Blender 4.5+) when present, else Exact."""
    global _solver
    if _solver is None:
        names = mod.bl_rna.properties["solver"].enum_items.keys()
        _solver = "MANIFOLD" if "MANIFOLD" in names else "EXACT"
    mod.solver = _solver

class Solid:
    """A part built by add() and cut(), in the order they are called."""
    def __init__(self, name, first):
        self.name = name
        self.ob = bpy.data.objects.new(name, first)
        first.name = name
        bpy.context.scene.collection.objects.link(self.ob)

    def _bool(self, op, meshes):
        for me in meshes:
            t = bpy.data.objects.new("tool", me)
            bpy.context.scene.collection.objects.link(t)
            m = self.ob.modifiers.new("b", "BOOLEAN")
            m.operation = op; m.object = t
            _set_solver(m)
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            new = bpy.data.meshes.new_from_object(self.ob.evaluated_get(dg))
            self.ob.modifiers.clear()
            old = self.ob.data
            self.ob.data = new
            bpy.data.meshes.remove(old)
            bpy.data.objects.remove(t)
            bpy.data.meshes.remove(me)
            new.name = self.name
        return self

    def add(self, *m): return self._bool("UNION", m)
    def cut(self, *m): return self._bool("DIFFERENCE", m)

    def done(self, group, print_rot=None, color=(0.6, 0.6, 0.6, 1), qty=1):
        """print_rot = (axis, degrees) that lays the part down for printing."""
        col = collection(group)
        bpy.context.scene.collection.objects.unlink(self.ob)
        col.objects.link(self.ob)
        self.ob.color = color
        self.ob["print_axis"], self.ob["print_deg"] = print_rot or ("X", 0)
        self.ob["qty"] = qty
        return self.ob

def stud(x, z, y0=0.0, length=STUD_L):
    """Cutters for one captive M5 stud: hole + pocket for the bolt head."""
    return [cyl("y", (x, z), M5_HOLE, y0 - E, y0 + length + E),
            prism("y", hexagon((x, z), M5_HEX), y0 + length - 4, y0 + length + E)]


def around(c, deg, r):
    """Point at an angle round a pivot, in the (Y, Z) plane seen from the right side."""
    return (c[0]+r*math.cos(math.radians(deg)), c[1]+r*math.sin(math.radians(deg)))

# ================================================================= scene
def collection(name):
    root = bpy.data.collections.get(ROOT)
    if root is None:
        root = bpy.data.collections.new(ROOT)
        bpy.context.scene.collection.children.link(root)
    full = "AGT " + name
    c = bpy.data.collections.get(full)
    if c is None:
        c = bpy.data.collections.new(full)
        root.children.link(c)
    return c

def clear(name):
    """Remove only what an earlier run of these scripts made."""
    c = bpy.data.collections.get("AGT " + name)
    if c:
        for o in list(c.objects):
            me = o.data
            bpy.data.objects.remove(o)
            if me and me.users == 0:
                bpy.data.meshes.remove(me)

def setup_units():
    u = bpy.context.scene.unit_settings
    u.system, u.scale_length, u.length_unit = "METRIC", 0.001, "MILLIMETERS"

def export_stl(ob, folder):
    """Binary STL in mm, turned to the print orientation, resting on Z = 0."""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges)       # zero-area slivers from the booleans
    bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="EAR_CLIP")
    bm.normal_update()
    bm.transform(Matrix.Rotation(math.radians(ob["print_deg"]), 4, ob["print_axis"]))
    lo = [min(v.co[i] for v in bm.verts) for i in range(3)]
    hi = [max(v.co[i] for v in bm.verts) for i in range(3)]
    bm.transform(Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))
    path = os.path.join(folder, ob.name + ".stl")
    with open(path, "wb") as f:
        f.write(b"AGT box".ljust(80, b" ") + struct.pack("<I", len(bm.faces)))
        for t in bm.faces:
            f.write(struct.pack("<12fH", *t.normal, *(c for v in t.verts for c in v.co), 0))
    bm.free()
    return path, [hi[i] - lo[i] for i in range(3)]
