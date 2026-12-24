import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().with_name('studio_sources.zip')))
import os
import sys
import bpy
from mathutils import Vector, Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bridge import poll, start_watchdog
from checkpoints import checkpoint_path, list_checkpoints
from security import rotate_token
from studio import stage,finish,render
from geometry import mesh, validate

rotate_token()
start_watchdog("blender")

def dispatch(action, p):
    scene = bpy.context.scene
    if action == "domain":
        from domain_dispatch import blender_domain
        domain_action = p.get("op", "").split("_", 1)[-1]
        if domain_action in {"create", "edit", "delete", "apply", "configure", "import"}:
            undo_path = checkpoint_path("blender", "last_undo")
            bpy.ops.wm.save_as_mainfile(filepath=str(undo_path), copy=True)
        return blender_domain(p)
    if action == "checkpoint":
        path = checkpoint_path("blender", p["name"])
        bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
        if not path.is_file():
            raise RuntimeError("Checkpoint backup failed")
        return {"name": p["name"], "path": str(path)}
    if action == "restore_checkpoint":
        path = checkpoint_path("blender", p["name"])
        if not path.is_file():
            raise ValueError("Checkpoint not found")
        bpy.ops.wm.open_mainfile(filepath=str(path))
        return {"name": p["name"], "path": str(path), "restored": True}
    if action == "undo":
        undo_path = checkpoint_path("blender", "last_undo")
        if undo_path.is_file():
            bpy.ops.wm.open_mainfile(filepath=str(undo_path))
        else:
            bpy.ops.ed.undo()
        return {"undone": True}
    if action == "checkpoints":
        return list_checkpoints("blender")
    if action == 'pro':
        from pro_adapter import run
        return run(p)
    if action == 'reference_scene':
        from reference_host import build
        return build(p)
    if action == "inspect":
        return sorted(o.name for o in scene.objects)
    if action in ("batch","render"):
        save=lambda path:bpy.ops.wm.save_as_mainfile(filepath=path,copy=True)
        if action=="batch": return stage("blender",p,dispatch,save)
        stage("blender",{"parts":[]},dispatch,save)
        return render(scene,p,.01/scene.unit_settings.scale_length)
    obj = scene.objects.get(p["name"])
    factor = 0.01 / scene.unit_settings.scale_length
    if action == "model":
        validate(p)
        if bpy.data.objects.get(p["name"]) and (not obj or not obj.get("archviz_owned") or obj.type != "MESH"):
            raise ValueError("Name already used by another object")
        vertices, faces = mesh(p["shape"],p["size"])
        data = bpy.data.meshes.new(p["name"])
        data.from_pydata([tuple(c*factor for c in v) for v in vertices], [], faces)
        data.update()
        if obj:
            old = obj.data
            obj.data = data
            if not old.users:
                bpy.data.meshes.remove(old)
        else:
            obj = bpy.data.objects.new(p["name"],data)
            scene.collection.objects.link(obj)
        obj["archviz_owned"] = True
        obj.matrix_world = Matrix.Translation(Vector(p["position"])*factor)
        key = "AZ-"+obj.name
        mat = bpy.data.materials.get(key)
        if not mat or not mat.get("archviz_owned"):
            mat = bpy.data.materials.new(key)
            mat["archviz_owned"] = True
        mat.diffuse_color = (*p["color"],1)
        finish(obj,mat,p,factor)
        data.materials.append(mat)
        bpy.context.view_layer.update()
    elif action != "check":
        raise ValueError("Unknown action")
    if obj is None:
        raise ValueError("Object not found")
    points = [obj.matrix_world @ Vector(v) / factor for v in obj.bound_box]
    return {"name":obj.name,"min_cm":[min(v[i] for v in points) for i in range(3)],
            "max_cm":[max(v[i] for v in points) for i in range(3)]}

def tick():
    poll("blender",dispatch)
    return .15

old_tick = getattr(bpy, "_archviz_tick", None)
if old_tick and bpy.app.timers.is_registered(old_tick):
    bpy.app.timers.unregister(old_tick)
bpy._archviz_tick = tick
bpy.app.timers.register(tick, persistent=True)


