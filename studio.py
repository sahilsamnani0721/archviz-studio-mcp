from bridge import folder
from uuid import uuid4
def stage(host,p,dispatch,save):
    path=folder(host)/(uuid4().hex+(".blend" if host=="blender" else ".max"))
    save(str(path))
    if not path.is_file(): raise RuntimeError("Backup failed")
    out=[{"backup":str(path)}]
    for part in p["parts"]:
        bounds=dispatch("model",part)
        for i in range(3):
            for key,s in [("min_cm",-1),("max_cm",1)]:
                if abs(bounds[key][i]-part["position"][i]-s*part["size"][i]/2)>.01:
                    raise ValueError("Check dimensions: "+part["name"])
        out.append(bounds)
    return out

def finish(obj,mat,p,factor):
    import bpy
    mat.use_nodes=True
    tree=mat.node_tree
    tree.nodes.clear()
    bs=tree.nodes.new("ShaderNodeBsdfPrincipled")
    tree.links.new(bs.outputs[0],tree.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    for socket,value in [("Base Color",(*p["color"],1)),("Roughness",p.get("roughness",.45)),("Metallic",p.get("metallic",0))]:
        bs.inputs[socket].default_value=value
    for key,socket in [("texture","Base Color"),("rough_map","Roughness"),("normal","Normal")]:
        if not p.get(key): continue
        tex=tree.nodes.new("ShaderNodeTexImage")
        tex.image=bpy.data.images.load(p[key],check_existing=key=="texture")
        tex.projection="BOX"
        tree.links.new(tree.nodes.new("ShaderNodeTexCoord").outputs["Generated"],tex.inputs[0])
        output=tex.outputs[0]
        if key!="texture": tex.image.colorspace_settings.name="Non-Color"
        if key=="normal":
            normal=tree.nodes.new("ShaderNodeNormalMap")
            normal.space="OBJECT"
            tree.links.new(output,normal.inputs["Color"])
            output=normal.outputs[0]
        tree.links.new(output,bs.inputs[socket])
    mod=obj.modifiers.get("AZ-Round")
    if mod: obj.modifiers.remove(mod)
    if p.get("bevel_cm"):
        mod=obj.modifiers.new("AZ-Round","BEVEL")
        mod.width=p["bevel_cm"]*factor
        mod.segments=4

def render(scene,p,f):
    import bpy
    from mathutils import Vector
    def place(name,kind,xyz):
        o=bpy.data.objects.get(name)
        if o and (o.type!=kind or not o.get("studio_rig") or name not in scene.objects): raise ValueError("Rig name conflict")
        if not o:
            data=bpy.data.cameras.new(name) if kind=="CAMERA" else bpy.data.lights.new(name,"AREA")
            o=bpy.data.objects.new(name,data)
            scene.collection.objects.link(o)
            o["studio_rig"]=True
        o.location=Vector(xyz)*f
        o.rotation_euler=((Vector(p["target_cm"])*f-o.location).to_track_quat("-Z","Y")).to_euler()
        return o
    scene.camera=place("AZ-Lens","CAMERA",p["eye_cm"])
    scene.camera.data.lens=p["lens_mm"]
    light=place("AZ-Key","LIGHT",p["key_cm"])
    light.data.energy=p["watts"]
    light.data.size=180*f
    r=scene.render
    r.resolution_x,r.resolution_y,r.resolution_percentage=p["width"],p["height"],100
    r.engine="CYCLES" if p["engine"]=="cycles" else ("BLENDER_EEVEE" if bpy.app.version >= (5,0,0) else "BLENDER_EEVEE_NEXT")
    scene.cycles.samples=p["samples"]
    scene.cycles.use_denoising=True
    scene.view_settings.exposure=p["exposure"]
    r.image_settings.file_format="PNG"
    r.filepath=p["path"]
    bpy.ops.render.render(write_still=True)
    return r.filepath

def max_action(rt,action,p,dispatch):
    import math
    save=lambda path:rt.saveMaxFile(path,useNewFile=False,quiet=True)
    if action=="batch": return stage("max",p,dispatch,save)
    renderer=str(rt.classOf(rt.renderers.current)).lower().replace("_","").replace("-","")
    if p["engine"]!="current" and p["engine"] not in renderer:
        raise ValueError("Select requested installed renderer first")
    stage("max",{"parts":[]},dispatch,save)
    scale=float(rt.units.decodeValue("1cm"))
    def point(k): return rt.Point3(*(x*scale for x in p[k]))
    cam=rt.targetCamera(pos=point("eye_cm"),target=rt.Targetobject(pos=point("target_cm")))
    cam.fov=math.degrees(2*math.atan(18/p["lens_mm"]))
    try:
        bitmap=rt.render(camera=cam,outputwidth=p["width"],outputheight=p["height"],outputfile=p["path"],vfb=False)
        rt.close(bitmap)
    finally:
        target=cam.target
        rt.delete(cam)
        if rt.isValidNode(target): rt.delete(target)
    return p["path"]
