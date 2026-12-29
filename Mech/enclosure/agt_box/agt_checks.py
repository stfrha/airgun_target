"""Checks that run after every build: closed meshes, printer size, free sound paths."""
from agt_common import *
from agt_common import _set_solver
from mathutils.bvhtree import BVHTree

PRINTER = 300.0

def mesh_ok(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bad = sum(1 for e in bm.edges if not e.is_manifold)
    vol = bm.calc_volume()
    bm.free()
    return bad, vol/1000

def sound_paths(step=10):
    """Straight line from every hit position (mask plane and black paper) to the centre
    of each capsule face. Returns the blocked ones."""
    trees = [BVHTree.FromPolygons([o.matrix_world @ v.co for v in o.data.vertices],
                                  [p.vertices for p in o.data.polygons])
             for o in bpy.data.objects
             if o.name in ("core", "mic_insert_" + MIC_INSERT)
             or o.name.startswith(("REF_guide_rod", "REF_insert"))]
    blocked, n = [], 0
    h = int(ALU_WINDOW/2)
    for x in range(-h, h+1, step):
        for z in range(-h, h+1, step):
            for y in (0.0, PAPER_Y):
                if y and abs(x) > PAPER_W/2:
                    continue
                for a in (-1, 1):
                    for b in (-1, 1):
                        n += 1
                        p = Vector((x, y, z))
                        q = Vector(mic_point(a, b))
                        d = (q-p)*0.999
                        if any(t.ray_cast(p, d.normalized(), d.length)[0] for t in trees):
                            blocked.append((x, z, y, a, b))
    return n, blocked

def _bounds(ob):
    c = [ob.matrix_world @ v.co for v in ob.data.vertices]
    return [min(v[i] for v in c) for i in range(3)], [max(v[i] for v in c) for i in range(3)]

_CLOSED = {}
def _closed(ob):
    k = ob.data.name, len(ob.data.vertices)
    if k not in _CLOSED:
        _CLOSED[k] = mesh_ok(ob)[0] == 0
    return _CLOSED[k]

def overlap(a, b):
    """Shared volume of two closed parts, mm3."""
    (la, ha), (lb, hb) = _bounds(a), _bounds(b)
    if any(la[i] >= hb[i] or lb[i] >= ha[i] for i in range(3)):
        return 0.0
    t = a.copy(); t.data = a.data.copy()
    bpy.context.scene.collection.objects.link(t)
    m = t.modifiers.new("i", "BOOLEAN"); m.operation, m.object = "INTERSECT", b
    if _closed(a) and _closed(b):
        _set_solver(m)
    else:
        m.solver = "EXACT"                                      # the fast solver silently skips meshes that are not closed
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(t.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bm = bmesh.new(); bm.from_mesh(me); v = abs(bm.calc_volume()); bm.free()
    old = t.data
    bpy.data.objects.remove(t); bpy.data.meshes.remove(old); bpy.data.meshes.remove(me)
    return v

def hall_in(limit=1.0):
    """The Hall sensor board with a 10 mm wide, 4 mm deep bundle of solder joints and cable behind it, from its seat
    straight up through the shelf. Returns the volume it hits."""
    top, (bw, bh, bt), yb = bpy.data.objects["top"], HALL_BOARD, WALL+HALL_GAP
    out = 0.0
    for me in (box(HALL_X-bw/2, HALL_X+bw/2, yb, yb+bt, BAY_Z0+.55, SHELF_Z+40),
               box(HALL_X-4.9, HALL_X+4.9, yb+bt, yb+bt+4, BAY_Z0+.55, SHELF_Z+40),
               box(HALL_X-1.6, HALL_X+1.6, yb-1.1, yb, BAY_Z0+.55, SHELF_Z+40)):
        t = bpy.data.objects.new("sweep", me)
        bpy.context.scene.collection.objects.link(t); bpy.context.view_layer.update()
        out += overlap(t, top)
        bpy.data.objects.remove(t); bpy.data.meshes.remove(me)
    return out

PRINTED = ("core", "top", "tray", "bay_cover")

def collisions(limit=1.0, soft=10.0):
    """Electronics, plugs and cables against the printed parts and against each other.
    Two cables, or a cable and a printed part, may touch a little (soft): real cables give way."""
    fixed = [bpy.data.objects[n] for n in PRINTED if n in bpy.data.objects]
    el = [o for o in bpy.data.objects if o.name.startswith(("REF_el_", "REF_fix_", "REF_ribbon", "REF_cable_", "REF_usb_plug"))]
    out = []
    for i, a in enumerate(el):
        for b in fixed + el[i+1:]:
            if a.name.startswith("REF_ribbon") and b.name.startswith("REF_ribbon"):
                continue
            c = [o.name.startswith("REF_cable_") for o in (a, b)]
            v = overlap(a, b)
            if v > (soft if all(c) or any(c) and b in fixed else limit):
                out.append((a.name, b.name, v))
    return len(el), out

def tray_out(limit=1.0):
    """The tray with everything on it slides out backwards, bay cover off and cables unplugged.
    Each part's bounding box is swept out to the rear and compared with the top module once."""
    top = bpy.data.objects["top"]
    out = []
    for o in [bpy.data.objects["tray"]] + [o for o in bpy.data.objects if o.name.startswith(("REF_el_", "REF_ribbon"))
                                           and "hall_board" not in o.name]:
        lo, hi = _bounds(o)
        if o.name == "tray":                                    # the plate; its posts are behind the front lips
            hi[2] = BAY_Z0+TRAY_T
        t = bpy.data.objects.new("sweep", box(lo[0], hi[0], lo[1], D+20, lo[2], hi[2]))
        bpy.context.scene.collection.objects.link(t); bpy.context.view_layer.update()
        v = overlap(t, top)
        me = t.data; bpy.data.objects.remove(t); bpy.data.meshes.remove(me)
        if v > limit:
            out.append((o.name, v))
    return out
