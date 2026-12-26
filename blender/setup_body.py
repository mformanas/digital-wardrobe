"""
Digital wardrobe: Manas's 3D body, set up for a realistic render in Blender 5.x.

How to use: open Blender, go to the Scripting tab, paste this whole file, press Run Script.
It downloads the body model from GitHub, clears the scene, adds skin shading,
three-point lighting, a floor, a camera, and sets Cycles to use the Mac GPU (Metal).
If RENDER_NOW is True it also renders and saves a PNG next to the downloaded model.
"""
import bpy, os, math, ssl, urllib.request, mathutils

GLB_URL   = "https://raw.githubusercontent.com/mformanas/digital-wardrobe/main/assets/models/body_v2.glb"
WORK_DIR  = os.path.join(os.path.expanduser("~"), "digital-wardrobe-blender")
LOCAL_GLB = os.path.join(WORK_DIR, "body_v2.glb")
RENDER_NOW = True          # set False to only build the scene
SAMPLES    = 128
VIEW_YAW   = 20            # degrees; 0 = straight front, 20 = slight three-quarter view
RES        = (1440, 1920)  # 3:4 portrait
SKIN_SRGB  = (125, 82, 70) # base skin tone (sRGB 0-255); edit to taste

# ---------- download ----------
os.makedirs(WORK_DIR, exist_ok=True)
if not os.path.exists(LOCAL_GLB) or os.path.getsize(LOCAL_GLB) < 10000:
    ctx = None
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl.create_default_context()
    with urllib.request.urlopen(GLB_URL, context=ctx, timeout=60) as r, open(LOCAL_GLB, "wb") as f:
        f.write(r.read())
print("body model:", LOCAL_GLB)

# ---------- clear the scene ----------
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras):
    for b in list(coll):
        if b.users == 0:
            coll.remove(b)
sc = bpy.context.scene

# ---------- import ----------
bpy.ops.import_scene.gltf(filepath=LOCAL_GLB)
body = [o for o in bpy.context.selected_objects if o.type == "MESH"][0]
body.name = "Manas_body"
if body.parent is not None:                      # drop any empty parent the importer added
    mw = body.matrix_world.copy()
    body.parent = None
    body.matrix_world = mw
body.rotation_mode = "XYZ"
body.rotation_euler[2] = math.radians(VIEW_YAW)
try:
    body.data.shade_smooth()
except Exception:
    for p in body.data.polygons:
        p.use_smooth = True
sub = body.modifiers.new("Subdivision", "SUBSURF")
sub.levels = 1
sub.render_levels = 2

# ---------- skin material ----------
def srgb_to_lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def set_in(node, name, val):
    if name in node.inputs:
        node.inputs[name].default_value = val

skin = bpy.data.materials.new("Skin")
try:
    skin.use_nodes = True
except Exception:
    pass
nt = skin.node_tree
nt.nodes.clear()
N, Lk = nt.nodes, nt.links
outn = N.new("ShaderNodeOutputMaterial"); outn.location = (900, 0)
bsdf = N.new("ShaderNodeBsdfPrincipled"); bsdf.location = (600, 0)
Lk.new(bsdf.outputs["BSDF"], outn.inputs["Surface"])

coord = N.new("ShaderNodeTexCoord"); coord.location = (-900, 0)
# colour variation: large soft blotches + slight redness
n_big = N.new("ShaderNodeTexNoise"); n_big.location = (-650, 250)
n_big.inputs["Scale"].default_value = 6.0
n_big.inputs["Detail"].default_value = 3.0
Lk.new(coord.outputs["Object"], n_big.inputs["Vector"])
base = tuple(srgb_to_lin(c) for c in SKIN_SRGB) + (1.0,)
warm = tuple(min(1.0, b * k) for b, k in zip(base[:3], (1.12, 0.92, 0.88))) + (1.0,)
ramp = N.new("ShaderNodeValToRGB"); ramp.location = (-400, 250)
ramp.color_ramp.elements[0].position = 0.35; ramp.color_ramp.elements[0].color = base
ramp.color_ramp.elements[1].position = 0.70; ramp.color_ramp.elements[1].color = warm
Lk.new(n_big.outputs["Fac"], ramp.inputs["Fac"])
Lk.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

# roughness variation
n_r = N.new("ShaderNodeTexNoise"); n_r.location = (-650, -50)
n_r.inputs["Scale"].default_value = 40.0
Lk.new(coord.outputs["Object"], n_r.inputs["Vector"])
mr = N.new("ShaderNodeMapRange"); mr.location = (-400, -50)
mr.inputs["To Min"].default_value = 0.45
mr.inputs["To Max"].default_value = 0.62
Lk.new(n_r.outputs["Fac"], mr.inputs["Value"])
Lk.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

# fine pore bump
n_p = N.new("ShaderNodeTexNoise"); n_p.location = (-650, -350)
n_p.inputs["Scale"].default_value = 900.0
n_p.inputs["Detail"].default_value = 2.0
Lk.new(coord.outputs["Object"], n_p.inputs["Vector"])
bump = N.new("ShaderNodeBump"); bump.location = (300, -300)
bump.inputs["Strength"].default_value = 0.08
bump.inputs["Distance"].default_value = 0.0005
Lk.new(n_p.outputs["Fac"], bump.inputs["Height"])
Lk.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

# subsurface scattering (light passing under the skin)
set_in(bsdf, "Subsurface Weight", 0.5)
set_in(bsdf, "Subsurface Radius", (1.0, 0.35, 0.2))
set_in(bsdf, "Subsurface Scale", 0.004)      # metres
set_in(bsdf, "IOR", 1.4)
set_in(bsdf, "Specular IOR Level", 0.35)
try:
    bsdf.subsurface_method = "RANDOM_WALK_SKIN"
except Exception:
    pass
body.data.materials.clear()
body.data.materials.append(skin)

# ---------- floor ----------
# seamless studio backdrop: flat floor that curves up into a back wall
prof = [(y, 0.0) for y in (-10.0, -4.0, 0.0, 3.0)]
R = 2.0
for k in range(1, 13):
    a = k / 12 * math.pi / 2
    prof.append((3.0 + R * math.sin(a), R - R * math.cos(a)))
prof.append((3.0 + R, 8.0))
verts, faces = [], []
for x in (-10.0, 10.0):
    for (y, z) in prof:
        verts.append((x, y, z))
n = len(prof)
for i in range(n - 1):
    faces.append((i, i + 1, n + i + 1, n + i))
me = bpy.data.meshes.new("Backdrop"); me.from_pydata(verts, [], faces); me.update()
for p in me.polygons:
    p.use_smooth = True
floor = bpy.data.objects.new("Backdrop", me); sc.collection.objects.link(floor)
fm = bpy.data.materials.new("Floor")
try:
    fm.use_nodes = True
except Exception:
    pass
fb = fm.node_tree.nodes.get("Principled BSDF")
set_in(fb, "Base Color", (0.25, 0.25, 0.26, 1))
set_in(fb, "Roughness", 0.7)
floor.data.materials.append(fm)

# ---------- world ----------
w = bpy.data.worlds.new("Soft studio"); sc.world = w
try:
    w.use_nodes = True
except Exception:
    pass
bg = w.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (0.10, 0.105, 0.115, 1)
bg.inputs["Strength"].default_value = 0.5

# ---------- three-point lighting ----------
target = mathutils.Vector((0, 0, 0.9))
def area(name, loc, power, size, color=(1, 1, 1)):
    l = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
    l.data.energy = power; l.data.size = size; l.data.color = color
    l.location = loc
    l.rotation_euler = (target - mathutils.Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(l)
    return l
area("Key",  (-2.4, -3.0, 2.6), 550, 2.0, (1.0, 0.96, 0.92))
area("Fill", ( 3.0, -2.2, 1.6), 160, 3.0, (0.92, 0.96, 1.0))
area("Rim",  ( 0.8,  2.6, 2.8), 450, 1.5)

# ---------- camera ----------
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
sc.collection.objects.link(cam); sc.camera = cam
cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 24; cam.data.lens = 70
cam.location = (0, -6.5, 1.0)
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()

# ---------- Cycles on the Mac GPU ----------
sc.render.engine = "CYCLES"
dev_ok = False
try:
    cp = bpy.context.preferences.addons["cycles"].preferences
    cp.compute_device_type = "METAL"
    try:
        cp.refresh_devices()
    except Exception:
        cp.get_devices()
    for d in cp.devices:
        d.use = True
        dev_ok = dev_ok or d.type == "METAL"
except Exception as e:
    print("Metal not available, using CPU:", e)
sc.cycles.device = "GPU" if dev_ok else "CPU"
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.sample_clamp_indirect = 5.0
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.resolution_percentage = 100
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Base Contrast"
except Exception:
    pass
print("Cycles device:", sc.cycles.device)

# ---------- render ----------
if RENDER_NOW:
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = os.path.join(WORK_DIR, "body_render.png")
    bpy.ops.render.render(write_still=True)
    print("saved", sc.render.filepath)
