import bpy,runpy,time,os
from pathlib import Path
base=Path(os.environ['ARCHVIZ_BRIDGE'])
g=runpy.run_path(str(Path(__file__).with_name("blender_host.py")))
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.samples=4
s.render.resolution_x=400
s.render.resolution_y=300
s.render.resolution_percentage=100
s.world.color=(.16,.16,.16)
bpy.data.objects["Cube"].data.materials.clear()
m=bpy.data.materials.new('Clay')
m.use_nodes=True
m.node_tree.nodes.get("Principled BSDF").inputs[0].default_value=(.52,.22,.08,1)
bpy.data.objects["Cube"].data.materials.append(m)
if 'import_model' in g['kit'].TOOLS:
    bpy.ops.object.select_all(action='DESELECT')
    bpy.data.objects["Cube"].select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(base/"assets/local/vase/sample.glb"),use_selection=True)
while not (base/'done').exists():
    g['tick']()
    time.sleep(.01)
s=bpy.context.scene
if os.getenv("STUDIO_RENDER")=="1":
    if 'Lounge' in s.objects:
        from mathutils import Vector
        for o in s.objects:
            o.hide_render=not (o.name.startswith("Lounge.") and o.parent is not None and o.parent.name=="Lounge" or o.name=="Floor" or o.name.startswith("Figure.") or o.name=="curtain" or o.type in ("LIGHT","CAMERA"))
        s.camera.animation_data_clear()
        s.camera.location=(1.35,-4.6,1.75)
        s.camera.rotation_euler=(Vector((-.4,.8,.9))-s.camera.location).to_track_quat('-Z','Y').to_euler()
        s.objects['Light'].location=(1,-1,4)
    s.render.filepath=str(base/'test.png')
    bpy.ops.render.render(write_still=True)





