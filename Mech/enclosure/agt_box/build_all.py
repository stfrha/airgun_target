"""Run this file. Builds the three modules, the small parts and the reference parts,
checks them and writes one STL per part to the folder "stl" beside the scripts.

In Blender: Scripting tab -> Open -> build_all.py -> Run Script.
From a terminal: blender --python build_all.py
Only objects in the collection "AGT box" are replaced; hand-made changes to them are lost,
so do manual work on a copy outside that collection.
"""
import bpy, sys, os, importlib

PARTS = ("core", "top", "bottom")     # e.g. ("core",) to build one module
TEST = True                           # test prints (agt_test.py), STLs go to stl/test
REFERENCE = True                      # bought parts, paper, sheet
EXPORT = True

def here():
    """The folder with the agt_*.py files, also when the .blend file is saved beside them."""
    tried = [os.path.dirname(os.path.abspath(globals().get("__file__", "") or "."))]
    for t in bpy.data.texts:          # opened in Blender's text editor
        if t.filepath:                # "//build_all.py" once the .blend is saved: make it absolute first
            tried.append(os.path.dirname(os.path.abspath(bpy.path.abspath(t.filepath))))
    if bpy.data.filepath:
        tried.append(os.path.dirname(os.path.abspath(bpy.data.filepath)))
    for d in tried:
        if os.path.isfile(os.path.join(d, "agt_common.py")):
            return d
    raise RuntimeError("Cannot find agt_common.py. Looked in: " + ", ".join(tried))

HERE = here()
if HERE not in sys.path:
    sys.path.insert(0, HERE)
for m in ("agt_common", "agt_core", "agt_top", "agt_bottom", "agt_test", "agt_reference", "agt_checks"):
    if m in sys.modules:
        importlib.reload(sys.modules[m])     # picks up edited dimensions
    else:
        importlib.import_module(m)
import agt_common as C, agt_reference as R, agt_checks as K

if bpy.context.object and bpy.context.object.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
C.setup_units()
for p in ("core", "top", "bottom", "reference", "test"):
    C.clear(p)
for p in PARTS:
    sys.modules["agt_" + p].build()
if TEST:
    sys.modules["agt_test"].build()
if REFERENCE:
    R.build()

out = os.path.join(HERE, "stl")
if EXPORT:
    os.makedirs(out, exist_ok=True)
print("\n%-14s %3s  %-22s %8s  %s" % ("part", "qty", "print size (mm)", "cm3", "check"))
for p in PARTS + (("test",) if TEST else ()):
    for ob in sorted(C.collection(p).objects, key=lambda o: o.name):
        bad, vol = K.mesh_ok(ob)
        size = [0, 0, 0]
        if EXPORT:
            folder = os.path.join(out, "test") if p == "test" else out
            os.makedirs(folder, exist_ok=True)
            _, size = C.export_stl(ob, folder)
        ok = "ok" if not bad else "%d OPEN EDGES" % bad
        if max(size) > K.PRINTER:
            ok += ", TOO BIG FOR THE PRINTER"
        print("%-14s %3d  %-22s %8.1f  %s" % (ob.name, ob["qty"],
              " x ".join("%.1f" % v for v in size), vol, ok))
if "core" in PARTS and REFERENCE:
    n, blocked = K.sound_paths()
    print("\nSound paths hit -> mic: %d checked, %d blocked" % (n, len(blocked)))
    for b in blocked[:10]:
        print("  hit x %d y %d (depth %.1f) to mic %+d %+d" % b)
if REFERENCE and {"core", "top"} <= set(PARTS):
    n, hits = K.collisions()
    print("\nCollisions in the bay: %d parts checked, %d found" % (n, len(hits)))
    for a, b, v in hits:
        print("  %-28s %-28s %6.1f mm3" % (a, b, v))
    print("Hall sensor board in from above: %.1f mm3 in the way" % K.hall_in())
    hits = K.tray_out()
    print("Tray sliding out with the boards: %d collisions" % len(hits))
    for a, v in hits:
        print("  %-28s %6.1f mm3" % (a, v))
if REFERENCE:
    if EXPORT:
        R.control_dxf(os.path.join(HERE, "control_board_outline.dxf"))
        R.sheet_dxf(os.path.join(HERE, "alu_sheet_3mm.dxf"))
        R.plate_dxf(os.path.join(HERE, "tripod_plate_3mm.dxf"))
    R.mic_table()
    R.spring_table(R.WOUND)
    R.cable_table()
    R.plate_table()
    R.sheet_table()
