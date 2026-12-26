import bpy, math, sys, os, mathutils
GID = sys.argv[sys.argv.index('--') + 1]; SIDE = sys.argv[sys.argv.index('--') + 2]; OUTF = sys.argv[sys.argv.index('--') + 3]
W = '/home/user/work'
BL = os.environ.get('BLEND', f'{W}/hang/{GID}_hung.blend'); bpy.ops.wm.open_mainfile(filepath=BL); sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == 'MESH']
from mathutils import Vector
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))); mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ctr = (mn + mx) / 2; size = max(mx.x - mn.x, mx.z - mn.z)
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 85; d = size * 1.12 / (36 / 85)
s = -1 if SIDE == 'front' else 1
yaw = math.radians(float(os.environ.get('YAW', '0')))
cam.location = (ctr.x + d * math.sin(yaw) * (-s), s * d * math.cos(yaw), ctr.z); cam.rotation_euler = (math.radians(90), 0, (0 if SIDE == 'front' else math.radians(180)) + (yaw if SIDE == 'front' else yaw))
def area(name, loc, energy, size_, rot_to):
    L = bpy.data.lights.new(name, 'AREA'); L.energy = energy; L.size = size_; o = bpy.data.objects.new(name, L); sc.collection.objects.link(o)
    o.location = loc; dvec = (Vector(rot_to) - Vector(loc)); o.rotation_euler = dvec.to_track_quat('-Z', 'Y').to_euler(); return o
area('key', (ctr.x - 1.5, s * 2.5, ctr.z + 1.4), 380, 2.0, ctr)
area('fill', (ctr.x + 2.0, s * 2.2, ctr.z + 0.2), 160, 2.5, ctr)
area('rim', (ctr.x + 0.5, -s * 2.0, ctr.z + 1.5), 200, 1.5, ctr)
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = 0.35
sc.render.engine = 'CYCLES'; sc.cycles.samples = int(os.environ.get('SAMPLES', '96')); sc.cycles.use_denoising = True
sc.render.film_transparent = True; sc.render.resolution_x = 1400; sc.render.resolution_y = 1400
sc.view_settings.view_transform = 'Standard'; sc.view_settings.exposure = float(os.environ.get('EXPO', '-1.0'))
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
sc.render.filepath = OUTF; bpy.ops.render.render(write_still=True)
