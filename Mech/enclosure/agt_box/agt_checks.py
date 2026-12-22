"""Checks that run after every build: closed meshes, printer size, free sound paths."""
from agt_common import *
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
