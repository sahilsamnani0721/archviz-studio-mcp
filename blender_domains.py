"""Specialized Blender operations for every generated domain tool."""
from __future__ import annotations

import json
import math
from pathlib import Path


def _require(args: dict, key: str):
    value = args.get(key)
    if value is None:
        raise ValueError(f"Missing required argument: {key}")
    return value


def _workflow_path(name: str) -> Path:
    path = Path(name).expanduser()
    if path.suffix.lower() == ".blend":
        return path.resolve()
    return (Path.home() / ".archviz-studio-mcp" / "blender" / "checkpoints" / (name + ".blend")).resolve()


def _object(bpy, args: dict):
    name = args.get("name")
    obj = bpy.data.objects.get(name) if name else bpy.context.object
    if obj is None:
        raise ValueError("Object not found")
    return obj


def _selected(bpy, args: dict):
    obj = _object(bpy, args)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    return obj


def _save_copy(bpy, args: dict) -> str:
    path = Path(args.get("path") or (Path.home() / ".archviz-studio-mcp" / "blender"))
    path.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        path = path / f"{args.get('name', 'checkpoint')}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
    if not path.is_file():
        raise RuntimeError("Backup failed")
    return str(path)


def _create_primitive(bpy, args: dict):
    shape = args.get("shape", "cube")
    operators = {
        "cube": "primitive_cube_add",
        "cylinder": "primitive_cylinder_add",
        "sphere": "primitive_uv_sphere_add",
        "torus": "primitive_torus_add",
        "cone": "primitive_cone_add",
        "plane": "primitive_plane_add",
    }
    if shape not in operators:
        raise ValueError(f"Unsupported primitive: {shape}")
    kwargs = {"location": args.get("location", [0, 0, 0])}
    if shape == "cylinder":
        kwargs["vertices"] = max(3, min(128, int(args.get("vertices") or 32)))
    if shape == "sphere":
        kwargs["segments"] = max(8, min(128, int(args.get("segments") or 32)))
        kwargs["ring_count"] = max(4, min(64, int(args.get("rings") or 16)))
    getattr(bpy.ops.mesh, operators[shape])(**kwargs)
    obj = bpy.context.object
    obj.name = str(args.get("name", shape))
    dimensions = args.get("dimensions")
    if dimensions:
        obj.dimensions = dimensions
    else:
        obj.scale = args.get("scale", [1, 1, 1])
    obj.rotation_euler = args.get("rotation", [0, 0, 0])
    return obj


def _create_custom_mesh(bpy, args: dict):
    vertices = args.get("vertices")
    faces = args.get("faces")
    if not isinstance(vertices, list) or not isinstance(faces, list):
        raise ValueError("vertices and faces are required")
    if not vertices or not faces:
        raise ValueError("vertices and faces cannot be empty")
    mesh = bpy.data.meshes.new(str(args.get("name", "Mesh")))
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(str(args.get("name", "Mesh")), mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = args.get("location", [0, 0, 0])
    obj.rotation_euler = args.get("rotation", [0, 0, 0])
    return obj


def _create_architect(bpy, args: dict):
    template = args.get("template", "room")
    name = str(args.get("name", template))
    dims = args.get("dimensions", [4, 5, 3])
    if len(dims) != 3 or any(v <= 0 for v in dims):
        raise ValueError("dimensions must be three positive values")
    location = args.get("location", [0, 0, 0])
    created = []

    def box(label, dimensions, pos, bevel=0.02):
        obj = _create_primitive(bpy, {"shape": "cube", "name": label, "location": pos, "dimensions": dimensions})
        if bevel:
            mod = obj.modifiers.new("Architect bevel", "BEVEL")
            mod.width = bevel
            mod.segments = 2
        created.append(obj.name)

    width, depth, height = dims
    if template == "room":
        box(name + "_floor", [width, depth, .12], [location[0], location[1], location[2] -.06])
        box(name + "_ceiling", [width, depth, .12], [location[0], location[1], location[2] + height])
        box(name + "_wall_x0", [.12, depth, height], [location[0] - width / 2, location[1], location[2] + height / 2])
        box(name + "_wall_x1", [.12, depth, height], [location[0] + width / 2, location[1], location[2] + height / 2])
        box(name + "_wall_y0", [width, .12, height], [location[0], location[1] - depth / 2, location[2] + height / 2])
        box(name + "_wall_y1", [width, .12, height], [location[0], location[1] + depth / 2, location[2] + height / 2])
    elif template == "wall":
        box(name, dims, location)
    elif template == "door":
        box(name + "_frame_left", [.12, .12, height], [location[0] - width / 2, location[1], location[2] + height / 2])
        box(name + "_frame_right", [.12, .12, height], [location[0] + width / 2, location[1], location[2] + height / 2])
        box(name + "_frame_top", [width, .12, .12], [location[0], location[1], location[2] + height])
        box(name + "_panel", [width - .16, .06, height - .16], [location[0], location[1], location[2] + height / 2])
    elif template == "window":
        box(name + "_frame", [width, .12, height], location)
        box(name + "_glass", [width - .16, .03, height - .16], location)
    elif template == "stairs":
        steps = max(2, min(40, int(args.get("steps", 10))))
        for i in range(steps):
            box(f"{name}_{i}", [width, depth / steps, height * (i + 1) / steps], [location[0], location[1] + depth * i / steps, location[2] + height * (i + 1) / steps / 2])
    elif template == "railing":
        box(name + "_rail", [width, .06, .06], [location[0], location[1], location[2] + height])
        for i in range(max(2, min(30, int(args.get("posts", 6))))):
            box(f"{name}_post_{i}", [.06, .06, height], [location[0] - width / 2 + i * width / (int(args.get("posts", 6)) - 1), location[1], location[2] + height / 2])
    elif template == "column":
        box(name, [width, depth, height], location)
    elif template == "beam":
        box(name, dims, location)
    elif template == "curtain":
        box(name, [width, .05, height], location)
    elif template in {"sofa", "bed", "table", "chair", "wardrobe", "kitchen"}:
        box(name + "_base", dims, location)
        if template == "sofa":
            box(name + "_back", [width, .18, height * .7], [location[0], location[1] + depth / 2, location[2] + height * .35])
        elif template == "bed":
            box(name + "_mattress", [width, depth, height * .25], [location[0], location[1], location[2] + height * .2])
        elif template == "table":
            for x in (-width / 2 + .12, width / 2 - .12):
                for y in (-depth / 2 + .12, depth / 2 - .12):
                    box(name + "_leg", [.12, .12, height], [location[0] + x, location[1] + y, location[2] + height / 2])
        elif template == "chair":
            box(name + "_back", [width, .12, height * .7], [location[0], location[1] + depth / 2, location[2] + height * .35])
        elif template == "wardrobe":
            box(name + "_door", [width / 2 - .02, .03, height - .2], [location[0] - width / 4, location[1] - depth / 2, location[2] + height / 2])
        elif template == "kitchen":
            box(name + "_counter", [width, depth, .08], [location[0], location[1], location[2] + height])
    else:
        raise ValueError(f"Unsupported architectural template: {template}")
    return {"created": created, "template": template}


def _create_material(bpy, args: dict):
    name = str(args.get("name", "PBR"))
    preset = args.get("preset", "paint")
    presets = {
        "wood": ((.18, .08, .03, 1), .48, 0, 0),
        "metal": ((.25, .25, .27, 1), .22, 1, 0),
        "fabric": ((.35, .22, .16, 1), .82, 0, 0),
        "leather": ((.12, .045, .015, 1), .58, 0, 0),
        "stone": ((.32, .32, .31, 1), .72, 0, 0),
        "marble": ((.72, .72, .70, 1), .32, 0, 0),
        "glass": ((.8, .9, 1, 1), .08, 0, 1),
        "tile": ((.6, .6, .58, 1), .25, 0, 0),
        "concrete": ((.28, .28, .27, 1), .78, 0, 0),
        "paint": ((.45, .45, .45, 1), .4, 0, 0),
        "plastic": ((.4, .4, .4, 1), .35, 0, 0),
    }
    if preset not in presets:
        raise ValueError(f"Unsupported material preset: {preset}")
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    base, rough, metallic, transmission = presets[preset]
    bsdf.inputs["Base Color"].default_value = base
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    elif "Transmission" in bsdf.inputs:
        bsdf.inputs["Transmission"].default_value = transmission
    if args.get("noise", False):
        noise = mat.node_tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = float(args.get("noise_scale", 12))
        ramp = mat.node_tree.nodes.new("ShaderNodeValToRGB")
        mat.node_tree.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        mat.node_tree.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return {"created": mat.name, "preset": preset}


def _create_lighting(bpy, args: dict):
    kind = args.get("type", "AREA").upper()
    if kind not in {"POINT", "SUN", "SPOT", "AREA"}:
        raise ValueError(f"Unsupported light type: {kind}")
    bpy.ops.object.light_add(type=kind, location=args.get("location", [0, 0, 3]))
    obj = bpy.context.object
    obj.name = str(args.get("name", kind.lower()))
    obj.data.energy = float(args.get("energy", 500))
    obj.data.color = args.get("color", [1, 1, 1])
    if hasattr(obj.data, "shape"):
        obj.data.shape = args.get("shape", "RECTANGLE")
    if hasattr(obj.data, "size"):
        obj.data.size = float(args.get("size", 5))
    if kind == "SPOT":
        obj.data.spot_size = math.radians(float(args.get("spot_angle", 45)))
        obj.data.spot_blend = float(args.get("spot_blend", .15))
    if args.get("target"):
        target = bpy.data.objects.get(args["target"])
        if target:
            direction = target.location - obj.location
            obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return {"created": obj.name, "type": kind}


def _create_camera(bpy, args: dict):
    bpy.ops.object.camera_add(location=args.get("location", [0, -5, 1.7]))
    obj = bpy.context.object
    obj.name = str(args.get("name", "Camera"))
    obj.data.lens = float(args.get("lens", 35))
    obj.data.sensor_width = float(args.get("sensor_width", 36))
    obj.data.shift_y = float(args.get("shift_y", 0))
    obj.data.dof.use_dof = bool(args.get("dof", False))
    if args.get("target"):
        target = bpy.data.objects.get(args["target"])
        if target:
            direction = target.location - obj.location
            obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return {"created": obj.name, "lens": obj.data.lens}


def _create_rig(bpy, args: dict):
    bpy.ops.object.armature_add(location=args.get("location", [0, 0, 0]))
    armature = bpy.context.object
    armature.name = str(args.get("name", "Rig"))
    if args.get("human", False):
        armature.data.bones[0].name = "root"
    return {"created": armature.name, "bones": len(armature.data.bones)}


def _create_curve(bpy, args: dict):
    kind = args.get("kind", "bezier")
    if kind == "bezier":
        bpy.ops.curve.primitive_bezier_curve_add(location=args.get("location", [0, 0, 0]))
    elif kind == "circle":
        bpy.ops.curve.primitive_bezier_circle_add(location=args.get("location", [0, 0, 0]))
    elif kind == "text":
        bpy.ops.object.text_add(location=args.get("location", [0, 0, 0]))
        bpy.context.object.data.body = str(args.get("text", "Text"))
    else:
        raise ValueError(f"Unsupported curve kind: {kind}")
    obj = bpy.context.object
    obj.name = str(args.get("name", kind))
    return {"created": obj.name, "kind": kind}


def _create_physics(bpy, args: dict):
    obj = _selected(bpy, args)
    kind = args.get("kind", "rigid")
    if kind == "rigid":
        bpy.ops.rigidbody.object_add()
        obj.rigid_body.type = args.get("rigid_type", "ACTIVE")
    elif kind == "cloth":
        bpy.ops.object.modifier_add(type="CLOTH")
    elif kind == "soft":
        bpy.ops.object.modifier_add(type="SOFT_BODY")
    elif kind == "collision":
        bpy.ops.object.modifier_add(type="COLLISION")
    else:
        raise ValueError(f"Unsupported physics kind: {kind}")
    return {"configured": obj.name, "kind": kind}


def _create_render(bpy, args: dict):
    scene = bpy.context.scene
    engine = args.get("engine", "CYCLES")
    if engine == "BLENDER_EEVEE" and bpy.app.version < (5, 0, 0):
        engine = "BLENDER_EEVEE_NEXT"
    if engine == "BLENDER_EEVEE_NEXT" and bpy.app.version >= (5, 0, 0):
        engine = "BLENDER_EEVEE"
    supported = {"CYCLES", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"}
    if engine not in supported:
        raise ValueError(f"Unsupported Blender engine: {engine}")
    scene.render.engine = engine
    scene.render.resolution_x = int(args.get("width", 640))
    scene.render.resolution_y = int(args.get("height", 360))
    scene.render.resolution_percentage = int(args.get("percentage", 100))
    if engine == "CYCLES":
        scene.cycles.samples = max(1, min(4096, int(args.get("samples", 128))))
    scene.render.image_settings.file_format = args.get("format", "PNG")
    return {"configured": scene.name, "engine": engine}


def _create_compositor(bpy, args: dict):
    scene = bpy.context.scene
    scene.use_nodes = True
    node_tree = _compositor_tree(bpy)
    node_type = args.get("node_type", "CompositorNodeRLayers")
    if not hasattr(__import__("bpy").types, node_type):
        raise ValueError(f"Unsupported compositor node: {node_type}")
    node = node_tree.nodes.new(node_type)
    node.name = str(args.get("name", node_type))
    return {"created": node.name, "node_type": node_type}


def _compositor_tree(bpy):
    scene = bpy.context.scene
    if hasattr(scene, "compositing_node_group"):
        if scene.compositing_node_group is None:
            scene.compositing_node_group = bpy.data.node_groups.new("Compositor Nodes", "CompositorNodeTree")
        return scene.compositing_node_group
    if hasattr(scene, "node_tree"):
        return scene.node_tree
    raise ValueError("This Blender version has no compositor node tree")


def _create_sequencer(bpy, args: dict):
    scene = bpy.context.scene
    if not scene.sequence_editor:
        scene.sequence_editor_create()
    kind = args.get("kind", "color")
    if kind == "color":
        if bpy.app.version >= (5, 0, 0):
            strip = scene.sequence_editor.strips.new_effect(
                str(args.get("name", "Color")), "COLOR", channel=1,
                frame_start=int(args.get("start", 1)),
                length=int(args.get("end", 10)) - int(args.get("start", 1)),
            )
        else:
            strip = scene.sequence_editor.strips.new_effect(
                str(args.get("name", "Color")), "COLOR", channel=1,
                frame_start=int(args.get("start", 1)), frame_end=int(args.get("end", 10)),
            )
    elif kind == "text":
        if bpy.app.version >= (5, 0, 0):
            strip = scene.sequence_editor.strips.new_effect(
                str(args.get("name", "Text")), "TEXT", channel=1,
                frame_start=int(args.get("start", 1)),
                length=int(args.get("end", 10)) - int(args.get("start", 1)),
            )
        else:
            strip = scene.sequence_editor.strips.new_effect(
                str(args.get("name", "Text")), "TEXT", channel=1,
                frame_start=int(args.get("start", 1)), frame_end=int(args.get("end", 10)),
            )
    elif kind == "movie":
        strip = scene.sequence_editor.strips.new_movie(
            str(args.get("name", "Movie")), str(_require(args, "path")), 1, int(args.get("start", 1))
        )
    elif kind == "sound":
        strip = scene.sequence_editor.strips.new_sound(
            str(args.get("name", "Sound")), str(_require(args, "path")), 1, int(args.get("start", 1))
        )
    else:
        raise ValueError(f"Unsupported sequencer kind: {kind}")
    return {"created": strip.name, "kind": kind}


def _create_geometry(bpy, args: dict):
    obj = _selected(bpy, args)
    modifier = obj.modifiers.new(str(args.get("name", "Geometry Nodes")), "NODES")
    node_group = bpy.data.node_groups.new(str(args.get("group", "Geometry Group")), "GeometryNodeTree")
    node_group.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    node_group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    modifier.node_group = node_group
    input_node = node_group.nodes.new("NodeGroupInput")
    output_node = node_group.nodes.new("NodeGroupOutput")
    join = node_group.nodes.new("GeometryNodeJoinGeometry")
    node_group.links.new(input_node.outputs["Geometry"], join.inputs["Geometry"])
    node_group.links.new(join.outputs["Geometry"], output_node.inputs["Geometry"])
    return {"created": modifier.name, "group": node_group.name}


def _create_workflow(bpy, args: dict):
    kind = args.get("kind", "checkpoint")
    if kind == "checkpoint":
        return {"path": _save_copy(bpy, args)}
    if kind == "plan":
        steps = args.get("steps")
        if not isinstance(steps, list) or not steps:
            raise ValueError("steps must be a non-empty list")
        return {"created": "plan", "steps": steps}
    raise ValueError(f"Unsupported workflow kind: {kind}")


def _create_domain(bpy, domain: str, args: dict):
    if domain in {"object", "mesh"}:
        obj = _create_custom_mesh(bpy, args) if args.get("vertices") and args.get("faces") else _create_primitive(bpy, args)
        return {"created": obj.name, "domain": domain}
    if domain == "architect":
        return _create_architect(bpy, args)
    if domain == "material":
        return _create_material(bpy, args)
    if domain == "lighting":
        return _create_lighting(bpy, args)
    if domain == "camera":
        return _create_camera(bpy, args)
    if domain == "rigging":
        return _create_rig(bpy, args)
    if domain == "curve":
        return _create_curve(bpy, args)
    if domain == "physics":
        return _create_physics(bpy, args)
    if domain == "render":
        return _create_render(bpy, args)
    if domain == "compositor":
        return _create_compositor(bpy, args)
    if domain == "sequencer":
        return _create_sequencer(bpy, args)
    if domain == "geometry":
        return _create_geometry(bpy, args)
    if domain == "workflow":
        return _create_workflow(bpy, args)
    if domain == "scene":
        kind = args.get("kind", "collection")
        if kind == "collection":
            collection = bpy.data.collections.new(str(args.get("name", "Collection")))
            bpy.context.scene.collection.children.link(collection)
            return {"created": collection.name, "kind": kind}
        if kind == "scene":
            scene = bpy.data.scenes.new(str(args.get("name", "Scene")))
            return {"created": scene.name, "kind": kind}
        raise ValueError(f"Unsupported scene kind: {kind}")
    if domain == "boolean":
        obj = _selected(bpy, args)
        target = bpy.data.objects.get(_require(args, "target"))
        if target is None:
            raise ValueError("Boolean target object not found")
        mod = obj.modifiers.new(str(args.get("name", "Boolean")), "BOOLEAN")
        mod.operation = args.get("operation", "DIFFERENCE")
        mod.object = target
        if args.get("apply", False):
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
        return {"created": mod.name, "operation": mod.operation}
    if domain == "modifier":
        obj = _selected(bpy, args)
        kind = args.get("type", "BEVEL").upper()
        mod = obj.modifiers.new(str(args.get("name", kind)), kind)
        for key, value in args.get("settings", {}).items():
            if hasattr(mod, key):
                setattr(mod, key, value)
        return {"created": mod.name, "type": kind}
    if domain == "uv":
        obj = _selected(bpy, args)
        if obj.type != "MESH":
            raise ValueError("UV operations require a mesh")
        uv = obj.data.uv_layers.new(name=str(args.get("name", "UVMap")))
        return {"created": uv.name, "object": obj.name}
    if domain == "animation":
        obj = _selected(bpy, args)
        frame = int(args.get("frame", bpy.context.scene.frame_current))
        obj.location = args.get("location", list(obj.location))
        obj.rotation_euler = args.get("rotation", list(obj.rotation_euler))
        obj.scale = args.get("scale", list(obj.scale))
        obj.keyframe_insert(data_path="location", frame=frame)
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        obj.keyframe_insert(data_path="scale", frame=frame)
        return {"created": obj.name, "frame": frame}
    if domain == "sculpt":
        obj = _selected(bpy, args)
        bpy.ops.object.mode_set(mode="SCULPT")
        return {"created": obj.name, "mode": "SCULPT"}
    if domain == "asset":
        root = Path(args.get("root") or (Path.home() / "ArchvizAssets")).resolve()
        root.mkdir(parents=True, exist_ok=True)
        index = root / "asset_index.json"
        entries = json.loads(index.read_text()) if index.exists() else []
        entries.append({"name": args.get("name"), "tags": args.get("tags", []), "path": args.get("path")})
        index.write_text(json.dumps(entries, indent=2))
        return {"created": str(index), "entries": len(entries)}
    if domain == "file":
        path = Path(_require(args, "path")).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(path))
        return {"created": str(path)}
    raise ValueError(f"Create is not implemented for {domain}")


def _edit_domain(bpy, domain: str, args: dict):
    if domain == "scene":
        scene = bpy.context.scene
        collection = bpy.data.collections.get(args.get("name")) if args.get("name") else None
        if collection:
            collection.name = str(args.get("rename", collection.name))
        for key in ("frame_start", "frame_end"):
            if key in args:
                setattr(scene, key, int(args[key]))
        if "render.fps" in args:
            scene.render.fps = int(args["render.fps"])
        if "unit_settings.system" in args:
            scene.unit_settings.system = args["unit_settings.system"]
        return {"edited": collection.name if collection else scene.name}
    if domain == "material":
        mat = bpy.data.materials.get(args.get("name"))
        if mat is None:
            raise ValueError("Material not found")
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        for key, value in args.get("inputs", {}).items():
            if key not in bsdf.inputs:
                raise ValueError(f"Unknown material input: {key}")
            bsdf.inputs[key].default_value = value
        return {"edited": mat.name}
    if domain == "lighting":
        obj = _object(bpy, args)
        obj.data.energy = float(args.get("energy", obj.data.energy))
        obj.data.color = args.get("color", list(obj.data.color))
        if "size" in args and hasattr(obj.data, "size"):
            obj.data.size = float(args["size"])
        return {"edited": obj.name}
    if domain == "camera":
        obj = _object(bpy, args)
        obj.data.lens = float(args.get("lens", obj.data.lens))
        obj.data.sensor_width = float(args.get("sensor_width", obj.data.sensor_width))
        obj.data.shift_y = float(args.get("shift_y", obj.data.shift_y))
        obj.data.dof.use_dof = bool(args.get("dof", obj.data.dof.use_dof))
        return {"edited": obj.name}
    if domain == "animation":
        obj = _object(bpy, args)
        if obj.animation_data and obj.animation_data.action:
            for fcurve in obj.animation_data.action.fcurves:
                for point in fcurve.keyframe_points:
                    point.interpolation = args.get("interpolation", point.interpolation)
        return {"edited": obj.name}
    if domain == "sculpt":
        obj = _object(bpy, args)
        mode = args.get("mode", "SCULPT").upper()
        if mode not in {"SCULPT", "OBJECT", "EDIT"}:
            raise ValueError("Sculpt mode must be SCULPT, OBJECT or EDIT")
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode=mode)
        return {"edited": obj.name, "mode": mode}
    if domain == "physics":
        obj = _object(bpy, args)
        target = obj.rigid_body if obj.rigid_body else (obj.modifiers[-1] if obj.modifiers else None)
        if target is None:
            raise ValueError("Physics data not found")
        for key, value in args.get("settings", {}).items():
            if not hasattr(target, key):
                raise ValueError(f"Unknown physics setting: {key}")
            setattr(target, key, value)
        return {"edited": obj.name}
    if domain == "render":
        return _create_render(bpy, args)
    if domain == "compositor":
        node = _compositor_tree(bpy).nodes.get(args.get("node"))
        if node is None:
            raise ValueError("Compositor node not found")
        for key, value in args.get("inputs", {}).items():
            if key not in node.inputs:
                raise ValueError(f"Unknown compositor input: {key}")
            node.inputs[key].default_value = value
        return {"edited": node.name}
    if domain == "sequencer":
        strip = bpy.context.scene.sequence_editor.strips.get(args.get("name")) if bpy.context.scene.sequence_editor else None
        if strip is None:
            raise ValueError("Sequencer strip not found")
        for key, value in args.get("settings", {}).items():
            if not hasattr(strip, key):
                raise ValueError(f"Unknown sequencer setting: {key}")
            setattr(strip, key, value)
        return {"edited": strip.name}
    if domain == "file":
        path = Path(_require(args, "path")).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(path))
        return {"edited": str(path)}
    if domain == "asset":
        path = str(args.get("path", ""))
        root = Path(path).resolve().parent if path else Path(args.get("root") or (Path.home() / "ArchvizAssets")).resolve()
        index = root / "asset_index.json"
        entries = json.loads(index.read_text()) if index.exists() else []
        path = str(args.get("path", ""))
        match = next((entry for entry in entries if entry.get("path") == path), None)
        if match is None:
            match = next((entry for entry in entries if Path(str(entry.get("path", ""))).name == Path(path).name), None)
        if match is None:
            match = {"name": Path(path).stem, "tags": [], "path": path}
            entries.append(match)
        match["tags"] = args.get("tags", match.get("tags", []))
        match["name"] = args.get("name", match.get("name"))
        index.write_text(json.dumps(entries, indent=2))
        return {"edited": path}
    if domain == "workflow":
        steps = args.get("steps")
        if not isinstance(steps, list) or not steps:
            raise ValueError("Workflow steps must be a non-empty list")
        return {"edited": "workflow", "steps": steps}
    obj = _object(bpy, args)
    if domain == "mesh" and args.get("operation"):
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        operation = args["operation"]
        if operation == "extrude":
            bpy.ops.mesh.extrude_region_move(MESH_OT_extrude_region={}, TRANSFORM_OT_translate={"value": args.get("offset", [0, 0, .1])})
        elif operation == "inset":
            bpy.ops.mesh.inset(thickness=float(args.get("thickness", .1)), depth=float(args.get("depth", 0)))
        elif operation == "bevel":
            bpy.ops.mesh.bevel(offset=float(args.get("offset", .1)), segments=int(args.get("segments", 2)))
        elif operation == "loopcut":
            bpy.ops.mesh.loopcut_slide(MESH_OT_loopcut={"number_cuts": int(args.get("cuts", 1))})
        elif operation == "knife":
            bpy.ops.mesh.knife_tool(use_occlude_geometry=True, wait_for_input=False)
        elif operation == "bridge":
            bpy.ops.mesh.bridge_edge_loops()
        elif operation == "fill":
            bpy.ops.mesh.edge_face_add()
        elif operation == "gridfill":
            bpy.ops.mesh.fill_grid()
        elif operation == "dissolve":
            bpy.ops.mesh.dissolve_limited(angle_limit=float(args.get("angle", math.radians(5))))
        elif operation == "merge":
            bpy.ops.mesh.remove_doubles(threshold=float(args.get("threshold", .0001)))
        elif operation == "symmetrize":
            bpy.ops.mesh.symmetrize(direction=args.get("direction", "NEGATIVE_X"))
        elif operation == "bisect":
            bpy.ops.mesh.bisect(plane_co=args.get("plane_co", [0, 0, 0]), plane_no=args.get("plane_no", [0, 0, 1]))
        elif operation == "smooth":
            bpy.ops.mesh.faces_shade_smooth()
        elif operation == "normals":
            bpy.ops.mesh.normals_make_consistent(inside=bool(args.get("inside", False)))
        elif operation == "seam":
            bpy.ops.mesh.mark_seam(clear=bool(args.get("clear", False)))
        elif operation == "sharp":
            bpy.ops.mesh.mark_sharp(clear=bool(args.get("clear", False)))
        elif operation == "crease":
            bpy.ops.mesh.edge_crease(value=float(args.get("crease", .5)))
        elif operation == "poke":
            bpy.ops.mesh.poke()
        elif operation == "spin":
            bpy.ops.mesh.spin(steps=int(args.get("steps", 12)), angle=float(args.get("angle", math.tau)))
        elif operation == "topology":
            return {"topology": _validate_mesh(obj)}
        else:
            raise ValueError(f"Unsupported mesh operation: {operation}")
        bpy.ops.object.mode_set(mode="OBJECT")
        return {"edited": obj.name, "operation": operation}
    if domain == "uv" and args.get("operation"):
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        operation = args["operation"]
        if operation == "smart":
            bpy.ops.uv.smart_project(angle_limit=float(args.get("angle", math.radians(66))), island_margin=float(args.get("margin", .02)))
        elif operation == "unwrap":
            bpy.ops.uv.unwrap(method=args.get("method", "ANGLE_BASED"), margin=float(args.get("margin", .001)))
        elif operation == "pack":
            bpy.ops.uv.pack_islands(rotate=bool(args.get("rotate", True)), margin=float(args.get("margin", .001)))
        elif operation == "scale":
            bpy.ops.transform.resize(value=args.get("scale", [1, 1, 1]), orient_type="GLOBAL")
        elif operation == "rotate":
            bpy.ops.transform.rotate(value=float(args.get("angle", 0)), orient_axis="Z")
        else:
            raise ValueError(f"Unsupported UV operation: {operation}")
        bpy.ops.object.mode_set(mode="OBJECT")
        return {"edited": obj.name, "operation": operation}
    if "location" in args:
        obj.location = args["location"]
    if "rotation" in args:
        obj.rotation_euler = args["rotation"]
    if "scale" in args:
        obj.scale = args["scale"]
    if "name" in args:
        obj.name = str(args["name"])
    return {"edited": obj.name, "domain": domain}


def _validate_mesh(obj) -> dict:
    import bmesh

    if obj.type != "MESH":
        return {"valid": True, "type": obj.type}
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    non_manifold = sum(1 for edge in bm.edges if len(edge.link_faces) != 2)
    loose_vertices = sum(1 for vertex in bm.verts if not vertex.link_edges)
    zero_area_faces = sum(1 for face in bm.faces if face.calc_area() <= 1e-8)
    bm.free()
    return {
        "valid": len(mesh.polygons) > 0,
        "vertices": len(mesh.vertices),
        "edges": len(mesh.edges),
        "faces": len(mesh.polygons),
        "non_manifold": non_manifold,
        "loose_vertices": loose_vertices,
        "zero_area_faces": zero_area_faces,
    }


def _domain_info(bpy, domain: str, args: dict):
    scene = bpy.context.scene
    if domain == "scene":
        return {"scene": scene.name, "objects": len(scene.objects), "collections": len(bpy.data.collections), "materials": len(bpy.data.materials), "images": len(bpy.data.images), "engine": scene.render.engine, "units": scene.unit_settings.system}
    if domain == "object":
        obj = _object(bpy, args)
        return {"name": obj.name, "type": obj.type, "location": list(obj.location), "rotation": list(obj.rotation_euler), "scale": list(obj.scale)}
    if domain == "mesh":
        return _validate_mesh(_object(bpy, args))
    if domain == "material":
        mat = bpy.data.materials.get(args.get("name")) if args.get("name") else bpy.context.object.active_material
        if mat is None:
            raise ValueError("Material not found")
        return {"name": mat.name, "use_nodes": mat.use_nodes, "users": mat.users}
    if domain == "render":
        return {"engine": scene.render.engine, "resolution": [scene.render.resolution_x, scene.render.resolution_y], "percentage": scene.render.resolution_percentage}
    if domain == "compositor":
        node = _compositor_tree(bpy).nodes.get(args.get("name"))
        if node is None:
            raise ValueError("Compositor node not found")
        return {"name": node.name, "type": node.bl_idname, "inputs": [socket.name for socket in node.inputs]}
    if domain == "sequencer":
        strip = bpy.context.scene.sequence_editor.strips.get(args.get("name")) if bpy.context.scene.sequence_editor else None
        if strip is None:
            raise ValueError("Sequencer strip not found")
        return {"name": strip.name, "type": strip.type, "frame_start": strip.frame_start, "frame_final_end": strip.frame_final_end}
    if domain == "file":
        path = Path(args.get("name") or _require(args, "path")).resolve()
        return {"path": str(path), "exists": path.is_file(), "size": path.stat().st_size if path.is_file() else 0}
    if domain == "asset":
        path = Path(args.get("name") or _require(args, "path")).resolve()
        return {"path": str(path), "exists": path.is_file(), "suffix": path.suffix.lower()}
    if domain == "workflow":
        path = _workflow_path(args.get("name") or _require(args, "path"))
        return {"path": str(path), "exists": path.is_file()}
    return {"domain": domain, "scene": scene.name, "objects": len(scene.objects)}


def _domain_list(bpy, domain: str, args: dict):
    scene = bpy.context.scene
    if domain == "scene":
        objects = scene.objects
    elif domain == "object":
        objects = scene.objects
    elif domain == "mesh":
        objects = [obj for obj in scene.objects if obj.type == "MESH"]
    elif domain == "material":
        return {"materials": sorted(mat.name for mat in bpy.data.materials)}
    elif domain == "lighting":
        objects = [obj for obj in scene.objects if obj.type == "LIGHT"]
    elif domain == "camera":
        objects = [obj for obj in scene.objects if obj.type == "CAMERA"]
    elif domain == "rigging":
        objects = [obj for obj in scene.objects if obj.type == "ARMATURE"]
    elif domain == "curve":
        objects = [obj for obj in scene.objects if obj.type in {"CURVE", "FONT"}]
    elif domain == "asset":
        root = Path(args.get("root") or (Path.home() / "ArchvizAssets")).resolve()
        return {"assets": sorted(p.name for p in root.iterdir() if p.is_file())} if root.exists() else {"assets": []}
    elif domain == "compositor":
        return {"nodes": sorted(node.name for node in _compositor_tree(bpy).nodes)}
    elif domain == "sequencer":
        if not scene.sequence_editor:
            return {"strips": []}
        return {"strips": sorted(strip.name for strip in scene.sequence_editor.strips)}
    elif domain == "file":
        root = Path(args.get("root") or (Path.home() / ".archviz-studio-mcp" / "blender")).resolve()
        return {"files": sorted(p.name for p in root.iterdir() if p.is_file())} if root.exists() else {"files": []}
    elif domain == "workflow":
        root = Path(args.get("root") or (Path.home() / ".archviz-studio-mcp" / "blender" / "checkpoints")).resolve()
        return {"checkpoints": sorted(p.stem for p in root.glob("*.blend"))} if root.exists() else {"checkpoints": []}
    elif domain == "render":
        return {"render": {"engine": scene.render.engine, "resolution": [scene.render.resolution_x, scene.render.resolution_y], "percentage": scene.render.resolution_percentage}}
    elif domain == "boolean":
        objects = [obj for obj in scene.objects if any(mod.type == "BOOLEAN" for mod in obj.modifiers)]
    elif domain == "modifier":
        objects = [obj for obj in scene.objects if obj.modifiers]
    elif domain == "uv":
        objects = [obj for obj in scene.objects if obj.type == "MESH" and obj.data.uv_layers]
    elif domain == "geometry":
        objects = [obj for obj in scene.objects if any(mod.type == "NODES" for mod in obj.modifiers)]
    elif domain == "animation":
        objects = [obj for obj in scene.objects if obj.animation_data and obj.animation_data.action]
    elif domain == "physics":
        objects = [obj for obj in scene.objects if obj.rigid_body or any(mod.type in {"CLOTH", "SOFT_BODY", "COLLISION"} for mod in obj.modifiers)]
    elif domain == "sculpt":
        objects = [obj for obj in scene.objects if obj.type == "MESH"]
    else:
        objects = scene.objects
    kind = args.get("type")
    name = args.get("name")
    result = [obj.name for obj in objects if (not kind or obj.type == kind) and (not name or name.lower() in obj.name.lower())]
    return {"objects": sorted(result)}


def _domain_query(bpy, domain: str, args: dict):
    if domain == "scene":
        scene = bpy.context.scene
        collection = bpy.data.collections.get(args.get("name"))
        if collection:
            return {"name": collection.name, "objects": len(collection.objects), "children": len(collection.children)}
        return {"name": scene.name, "frame": scene.frame_current, "frame_start": scene.frame_start, "frame_end": scene.frame_end}
    if domain == "render":
        scene = bpy.context.scene
        return {"engine": scene.render.engine, "resolution": [scene.render.resolution_x, scene.render.resolution_y], "percentage": scene.render.resolution_percentage, "samples": scene.cycles.samples if scene.render.engine == "CYCLES" else None}
    if domain == "compositor":
        node = _compositor_tree(bpy).nodes.get(args.get("name"))
        if node is None:
            raise ValueError("Compositor node not found")
        inputs = {}
        for socket in node.inputs:
            if hasattr(socket, "default_value"):
                value = socket.default_value
                inputs[socket.name] = list(value) if hasattr(value, "__iter__") and not isinstance(value, (str, bytes)) else value
        return {"name": node.name, "type": node.bl_idname, "inputs": inputs}
    if domain == "sequencer":
        strip = bpy.context.scene.sequence_editor.strips.get(args.get("name")) if bpy.context.scene.sequence_editor else None
        if strip is None:
            raise ValueError("Sequencer strip not found")
        return {"name": strip.name, "type": strip.type, "frame_start": strip.frame_start, "frame_final_end": strip.frame_final_end}
    if domain == "file":
        path = Path(args.get("name") or _require(args, "path")).resolve()
        return {"path": str(path), "exists": path.is_file(), "size": path.stat().st_size if path.is_file() else 0}
    if domain == "asset":
        path = Path(args.get("name") or _require(args, "path")).resolve()
        return {"path": str(path), "exists": path.is_file(), "suffix": path.suffix.lower()}
    if domain == "workflow":
        path = _workflow_path(args.get("name") or _require(args, "path"))
        return {"path": str(path), "exists": path.is_file()}
    obj = _object(bpy, args)
    if domain == "mesh":
        return {"name": obj.name, **_validate_mesh(obj)}
    if domain == "material":
        mat = obj.active_material
        return {"name": obj.name, "material": mat.name if mat else None}
    if domain == "lighting":
        return {"name": obj.name, "type": obj.type, "energy": obj.data.energy, "color": list(obj.data.color)}
    if domain == "camera":
        return {"name": obj.name, "lens": obj.data.lens, "sensor": obj.data.sensor_width, "dof": obj.data.dof.use_dof}
    return {"name": obj.name, "type": obj.type, "location": list(obj.location), "rotation": list(obj.rotation_euler), "scale": list(obj.scale)}


def _domain_validate(bpy, domain: str, args: dict):
    if domain == "mesh":
        return _validate_mesh(_object(bpy, args))
    if domain == "scene":
        missing = [img.name for img in bpy.data.images if img.filepath and not Path(bpy.path.abspath(img.filepath)).is_file()]
        return {"valid": not missing, "missing_images": missing}
    if domain == "asset":
        path = Path(args.get("name") or _require(args, "path")).resolve()
        return {"valid": path.is_file(), "path": str(path), "suffix": path.suffix.lower()}
    if domain == "render":
        scene = bpy.context.scene
        valid = scene.render.resolution_x > 0 and scene.render.resolution_y > 0
        return {"valid": valid, "engine": scene.render.engine, "resolution": [scene.render.resolution_x, scene.render.resolution_y]}
    if domain == "compositor":
        node = _compositor_tree(bpy).nodes.get(args.get("name"))
        return {"valid": node is not None, "name": args.get("name")}
    if domain == "sequencer":
        strip = bpy.context.scene.sequence_editor.strips.get(args.get("name")) if bpy.context.scene.sequence_editor else None
        return {"valid": strip is not None, "name": args.get("name")}
    if domain == "file":
        path = Path(args.get("name") or _require(args, "path")).resolve()
        return {"valid": path.is_file(), "path": str(path), "suffix": path.suffix.lower()}
    if domain == "workflow":
        path = _workflow_path(args.get("name") or _require(args, "path"))
        return {"valid": path.is_file(), "path": str(path)}
    if domain == "curve":
        obj = _object(bpy, args)
        if obj.type == "CURVE":
            return {
                "valid": len(obj.data.splines) > 0,
                "name": obj.name,
                "splines": len(obj.data.splines),
                "points": sum(len(spline.points) for spline in obj.data.splines),
                "dimensions": obj.data.dimensions,
            }
        if obj.type == "FONT":
            return {"valid": bool(obj.data.body), "name": obj.name, "text": obj.data.body}
        raise ValueError("Curve validation requires a curve or text object")
    obj = _object(bpy, args)
    return {"valid": obj.name in bpy.context.scene.objects, "name": obj.name, "type": obj.type}


def _domain_apply(bpy, domain: str, args: dict):
    if domain == "scene":
        bpy.context.scene.frame_set(int(args.get("frame", bpy.context.scene.frame_current)))
        return {"applied": bpy.context.scene.name, "domain": domain}
    if domain == "asset":
        path = Path(_require(args, "path")).resolve()
        if not path.is_file():
            raise ValueError("Asset file not found")
        return {"applied": str(path), "domain": domain}
    if domain == "workflow":
        return {"applied": _save_copy(bpy, args), "domain": domain}
    if domain == "file":
        path = Path(_require(args, "path")).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(path))
        return {"applied": str(path), "domain": domain}
    if domain == "render":
        scene = bpy.context.scene
        if args.get("write_still", True):
            bpy.ops.render.render(write_still=True)
        return {"applied": scene.name, "domain": domain}
    if domain == "sequencer":
        scene = bpy.context.scene
        if not scene.sequence_editor:
            raise ValueError("Sequencer editor not found")
        strip = scene.sequence_editor.strips.get(args.get("name"))
        if strip is None:
            raise ValueError("Sequencer strip not found")
        scene.sequence_editor.strips.update()
        return {"applied": strip.name, "domain": domain}
    obj = _object(bpy, args)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    if domain == "object":
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    elif domain == "architect":
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
    elif domain == "material":
        mat = bpy.data.materials.get(args.get("material"))
        if mat is None:
            raise ValueError("Material not found")
        obj.active_material = mat
    elif domain == "uv":
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.uv.unwrap(method=args.get("method", "ANGLE_BASED"), margin=float(args.get("margin", .001)))
        bpy.ops.object.mode_set(mode="OBJECT")
    elif domain == "geometry":
        mod = obj.modifiers.get(args.get("modifier"))
        if mod is None:
            raise ValueError("Geometry Nodes modifier not found")
        bpy.ops.object.modifier_apply(modifier=mod.name)
    elif domain == "lighting":
        bpy.context.view_layer.update()
    elif domain == "camera":
        bpy.context.scene.camera = obj
    elif domain == "animation":
        bpy.context.scene.frame_set(int(args.get("frame", bpy.context.scene.frame_current)))
    elif domain == "rigging":
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    elif domain == "compositor":
        _compositor_tree(bpy).update_tag()
    elif domain == "sequencer":
        bpy.context.scene.sequence_editor.strips.update()
    elif domain == "mesh" and obj.type == "MESH":
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode="OBJECT")
    elif domain == "boolean" and obj.modifiers:
        bpy.ops.object.modifier_apply(modifier=obj.modifiers[-1].name)
    elif domain == "modifier" and obj.modifiers:
        bpy.ops.object.modifier_apply(modifier=obj.modifiers[-1].name)
    elif domain == "physics":
        if obj.rigid_body:
            bpy.ops.rigidbody.object_add()
        elif obj.modifiers:
            bpy.ops.ptcache.bake(bake=True)
        else:
            raise ValueError("No physics data to apply")
    elif domain == "render":
        bpy.ops.render.render(write_still=bool(args.get("write_still", True)))
    elif domain == "curve" and obj.type in {"CURVE", "FONT"}:
        bpy.ops.object.convert(target="MESH")
    elif domain == "sculpt":
        bpy.ops.object.voxel_remesh()
    return {"applied": obj.name, "domain": domain}


def _domain_configure(bpy, domain: str, args: dict):
    if domain == "scene":
        scene = bpy.context.scene
        for key in ("frame_start", "frame_end", "render.fps", "unit_settings.system"):
            if key in args:
                target = scene
                for part in key.split("."):
                    target = getattr(target, part)
                if key == "render.fps":
                    scene.render.fps = int(args[key])
                elif key == "unit_settings.system":
                    scene.unit_settings.system = args[key]
                else:
                    setattr(scene, key, args[key])
        return {"configured": scene.name}
    if domain == "file":
        path = Path(args.get("path") or _require(args, "name")).resolve()
        if not path.is_file():
            raise ValueError("File not found")
        if path.suffix.lower() == ".blend":
            bpy.ops.wm.open_mainfile(filepath=str(path))
        return {"configured": str(path)}
    if domain == "asset":
        path = Path(_require(args, "path")).resolve()
        if not path.is_file():
            raise ValueError("Asset not found")
        root = path.parent
        index = root / "asset_index.json"
        entries = json.loads(index.read_text()) if index.exists() else []
        match = next((entry for entry in entries if entry.get("path") == str(path)), None)
        if match is None:
            match = next((entry for entry in entries if Path(str(entry.get("path", ""))).name == path.name), None)
        if match is None:
            raise ValueError("Asset index entry not found")
        match["tags"] = args.get("tags", match.get("tags", []))
        index.write_text(json.dumps(entries, indent=2))
        return {"configured": str(path)}
    if domain == "render":
        return _create_render(bpy, args)
    if domain == "sequencer":
        scene = bpy.context.scene
        if not scene.sequence_editor:
            raise ValueError("Sequencer editor not found")
        strip = scene.sequence_editor.strips.get(args.get("name"))
        if strip is None:
            raise ValueError("Sequencer strip not found")
        for key, value in args.get("settings", {}).items():
            if not hasattr(strip, key):
                raise ValueError(f"Unknown sequencer setting: {key}")
            setattr(strip, key, value)
        return {"configured": strip.name, "domain": domain}
    obj = _object(bpy, args)
    if domain == "material":
        mat = obj.active_material
        if mat is None:
            raise ValueError("Object has no material")
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        for key, value in args.get("inputs", {}).items():
            if key not in bsdf.inputs:
                raise ValueError(f"Unknown material input: {key}")
            bsdf.inputs[key].default_value = value
        return {"configured": mat.name}
    if domain == "lighting":
        obj.data.energy = float(args.get("energy", obj.data.energy))
        obj.data.color = args.get("color", list(obj.data.color))
        if hasattr(obj.data, "size"):
            obj.data.size = float(args.get("size", obj.data.size))
    elif domain == "camera":
        obj.data.lens = float(args.get("lens", obj.data.lens))
        obj.data.shift_y = float(args.get("shift_y", obj.data.shift_y))
        obj.data.dof.use_dof = bool(args.get("dof", obj.data.dof.use_dof))
    elif domain == "animation":
        if obj.animation_data and obj.animation_data.action:
            for fcurve in obj.animation_data.action.fcurves:
                for point in fcurve.keyframe_points:
                    point.interpolation = args.get("interpolation", point.interpolation)
    elif domain == "physics":
        for key, value in args.get("settings", {}).items():
            target = obj.rigid_body if obj.rigid_body else (obj.modifiers[-1] if obj.modifiers else None)
            if target is None:
                raise ValueError("Physics data not found")
            if not hasattr(target, key):
                raise ValueError(f"Unknown physics setting: {key}")
            setattr(target, key, value)
    elif domain == "compositor":
        node = _compositor_tree(bpy).nodes.get(args.get("node"))
        if node is None:
            raise ValueError("Compositor node not found")
        for key, value in args.get("inputs", {}).items():
            if key not in node.inputs:
                raise ValueError(f"Unknown compositor input: {key}")
            node.inputs[key].default_value = value
    elif domain == "workflow":
        return {"configured": "workflow", "steps": args.get("steps", [])}
    else:
        for key, value in args.get("settings", {}).items():
            if not hasattr(obj, key):
                raise ValueError(f"Unknown object setting: {key}")
            setattr(obj, key, value)
    return {"configured": obj.name, "domain": domain}


def _delete_domain(bpy, domain: str, args: dict):
    if domain == "scene":
        scene = bpy.data.scenes.get(args.get("name"))
        if scene is None:
            raise ValueError("Scene not found")
        bpy.data.scenes.remove(scene)
        return {"deleted": scene.name}
    if domain == "compositor":
        node = _compositor_tree(bpy).nodes.get(args.get("node"))
        if node is None:
            raise ValueError("Compositor node not found")
        name = node.name
        _compositor_tree(bpy).nodes.remove(node)
        return {"deleted": name}
    if domain == "sequencer":
        scene = bpy.context.scene
        if not scene.sequence_editor:
            raise ValueError("Sequencer editor not found")
        strip = scene.sequence_editor.strips.get(args.get("name"))
        if strip is None:
            raise ValueError("Sequencer strip not found")
        name = strip.name
        scene.sequence_editor.strips.remove(strip)
        return {"deleted": name}
    if domain == "workflow":
        path = _workflow_path(_require(args, "name"))
        if not path.is_file():
            raise ValueError("Workflow checkpoint not found")
        path.unlink()
        return {"deleted": str(path)}
    obj = _object(bpy, args)
    name = obj.name
    if domain == "material":
        mat = obj.active_material
        if mat is None:
            raise ValueError("Material not found")
        bpy.data.materials.remove(mat)
        return {"deleted": mat.name}
    if domain == "modifier":
        mod = obj.modifiers.get(args.get("modifier"))
        if mod is None:
            raise ValueError("Modifier not found")
        obj.modifiers.remove(mod)
        return {"deleted": mod.name}
    if domain == "boolean":
        mod = obj.modifiers.get(args.get("modifier", "Boolean"))
        if mod is None:
            mod = next((item for item in obj.modifiers if item.type == "BOOLEAN"), None)
        if mod is None:
            raise ValueError("Boolean modifier not found")
        obj.modifiers.remove(mod)
        return {"deleted": mod.name}
    if domain == "uv":
        uv = obj.data.uv_layers.get(args.get("uv_name"))
        if uv is None:
            uv = obj.data.uv_layers.active
        if uv is None:
            raise ValueError("UV map not found")
        obj.data.uv_layers.remove(uv)
        return {"deleted": uv.name}
    if domain == "geometry":
        mod = obj.modifiers.get(args.get("modifier"))
        if mod is None:
            mod = next((item for item in obj.modifiers if item.type == "NODES"), None)
        if mod is None:
            raise ValueError("Geometry Nodes modifier not found")
        obj.modifiers.remove(mod)
        return {"deleted": mod.name}
    if domain == "animation":
        if obj.animation_data is None:
            raise ValueError("Animation data not found")
        bpy.data.actions.remove(obj.animation_data.action)
        return {"deleted": obj.name}
    if domain == "physics":
        if obj.rigid_body:
            bpy.ops.rigidbody.object_remove()
        for mod in list(obj.modifiers):
            if mod.type in {"CLOTH", "SOFT_BODY", "COLLISION"}:
                obj.modifiers.remove(mod)
        return {"deleted": obj.name}
    if domain == "render":
        path = Path(_require(args, "path")).resolve()
        if not path.is_file():
            raise ValueError("Render output not found")
        path.unlink()
        return {"deleted": str(path)}
    if domain == "sequencer":
        strip = bpy.context.scene.sequence_editor.strips.get(args.get("name")) if bpy.context.scene.sequence_editor else None
        if strip is None:
            raise ValueError("Sequencer strip not found")
        bpy.context.scene.sequence_editor.strips.remove(strip)
        return {"deleted": strip.name}
    if domain == "file":
        path = Path(_require(args, "path")).resolve()
        if not path.is_file():
            raise ValueError("File not found")
        path.unlink()
        return {"deleted": str(path)}
    if domain == "asset":
        path = Path(_require(args, "path")).resolve()
        if not path.is_file():
            raise ValueError("Asset not found")
        path.unlink()
        root = path.parent
        index = root / "asset_index.json"
        if index.exists():
            entries = json.loads(index.read_text())
            entries = [entry for entry in entries if entry.get("path") != str(path)]
            index.write_text(json.dumps(entries, indent=2))
        return {"deleted": str(path)}
    if domain == "workflow":
        path = _workflow_path(_require(args, "name"))
        if not path.is_file():
            raise ValueError("Workflow checkpoint not found")
        path.unlink()
        return {"deleted": str(path)}
    bpy.data.objects.remove(obj, do_unlink=True)
    return {"deleted": name, "domain": domain}


def blender_domain(p: dict) -> dict:
    import bpy

    op = p.get("op", "")
    args = p.get("args", {})
    if not isinstance(args, dict) or "_" not in op:
        raise ValueError("Invalid domain operation")
    domain, action = op.split("_", 1)
    if action == "get_info":
        return _domain_info(bpy, domain, args)
    if action == "list":
        return _domain_list(bpy, domain, args)
    if action == "query":
        return _domain_query(bpy, domain, args)
    if action == "validate":
        return _domain_validate(bpy, domain, args)
    if action == "backup":
        return {"path": _save_copy(bpy, args)}
    if action == "import":
        path = Path(_require(args, "path")).resolve()
        if not path.is_file():
            raise ValueError("Import file not found")
        ext = path.suffix.lower()
        if ext == ".fbx":
            bpy.ops.import_scene.fbx(filepath=str(path))
        elif ext == ".obj":
            bpy.ops.wm.obj_import(filepath=str(path))
        elif ext in {".gltf", ".glb"}:
            bpy.ops.import_scene.gltf(filepath=str(path))
        elif ext == ".stl":
            bpy.ops.import_mesh.stl(filepath=str(path))
        elif ext in {".usd", ".usda", ".usdc"}:
            bpy.ops.wm.usd_import(filepath=str(path))
        elif ext == ".dxf":
            if not hasattr(bpy.ops.import_scene, "dxf"):
                raise ValueError("DXF importer is not installed")
            bpy.ops.import_scene.dxf(filepath=str(path))
        else:
            raise ValueError(f"Unsupported Blender import format: {ext}")
        return {"imported": str(path)}
    if action == "export":
        path = Path(_require(args, "path")).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        ext = path.suffix.lower()
        if ext == ".fbx":
            bpy.ops.export_scene.fbx(filepath=str(path))
        elif ext == ".obj":
            bpy.ops.wm.obj_export(filepath=str(path))
        elif ext in {".gltf", ".glb"}:
            bpy.ops.export_scene.gltf(filepath=str(path))
        elif ext == ".stl":
            bpy.ops.export_mesh.stl(filepath=str(path))
        elif ext in {".usd", ".usda", ".usdc"}:
            bpy.ops.wm.usd_export(filepath=str(path))
        else:
            raise ValueError(f"Unsupported Blender export format: {ext}")
        return {"exported": str(path)}
    if action == "create":
        return _create_domain(bpy, domain, args)
    if action == "edit":
        return _edit_domain(bpy, domain, args)
    if action == "delete":
        return _delete_domain(bpy, domain, args)
    if action == "apply":
        return _domain_apply(bpy, domain, args)
    if action == "configure":
        return _domain_configure(bpy, domain, args)
    raise ValueError(f"Unsupported Blender domain action: {action}")
