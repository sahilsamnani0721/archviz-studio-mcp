import os, sys, json, math, inspect, uuid
from pathlib import Path
from typing import Literal
from checkpoints import checkpoint_path, list_checkpoints
ROOT=Path(__file__).resolve().parent
os.environ.setdefault("ARCHVIZ_BRIDGE",str(ROOT/"runtime"))
if "bpy" in sys.modules:
    import bpy, bmesh
    from mathutils import Vector
TOOLS={}
def tool(group="core",write=True):
    def register(fn):
        fn.group,fn.write=group,write
        fn.__doc__+=f" Distances cm unless labelled, angles degrees. Example {fn.__name__}(). Result example "+'{"ok":true,"data":{"tool":"'+fn.__name__+'"},"warnings":[],"error":null} (additional fields omitted).'
        TOOLS[fn.__name__]=fn
        return fn
    return register

def scene(): return bpy.context.scene
def obj(name):
    o=scene().objects.get(name)
    if o is None: raise ValueError(f"Object {name!r} missing. Call list_objects.")
    return o
def check(condition,message="Expected a positive dimension in cm"):
    if not condition: raise ValueError(message)
def xyz(v,positive=False):
    check(len(v)==3 and all(math.isfinite(i) and abs(i)<=100000 and (not positive or i>0) for i in v),"Expected three finite cm values within 1 km, sizes positive")
    return Vector(v)*.01
def active(o):
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active=o
def bounds(o):
    e=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pts=[e.matrix_world@Vector(v)*100 for v in e.bound_box] if o.type=='MESH' else [e.matrix_world.translation*100]
    for v in pts: xyz(v)
    return {k:[round(fn(p[i] for p in pts),3) for i in range(3)] for k,fn in [('min_cm',min),('max_cm',max)]}
def save(name):
    path=checkpoint_path("blender",name)
    check('FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(path),copy=True),"Backup failed")
    return str(path)
def execute(action,p):
    analysis=p.pop("_analysis",None)
    f=TOOLS[action]
    args=inspect.signature(f).bind(**p)
    args.apply_defaults()
    for k,v in args.arguments.items():
        if isinstance(v,str) and k!="image_base64":check(v.strip() and len(v)<512,f"Invalid {k}")
        if isinstance(v,float):check(math.isfinite(v),f"Invalid {k}")
    if p.get('dry_run'):return dict(tool=action,would_change=p)
    if f.write:
        check(bpy.context.mode=='OBJECT' and scene().unit_settings.scale_length==1,"Use Object mode and unit scale 1")
        save("last_undo")
    before={o.name:tuple(map(tuple,o.matrix_world)) for o in scene().objects}
    result=reference_scene(analysis,**p) if analysis else f(**p) or {}
    bpy.context.view_layer.update()
    changed={o.name:bounds(o) for o in scene().objects if before.get(o.name)!=tuple(map(tuple,o.matrix_world))}
    return dict(tool=action,changed=changed,**result)

@tool(write=False)
def inspect_scene():
    """Read active scene, units and frame."""
    s=scene()
    return dict(scene=s.name,scale=s.unit_settings.scale_length,frame=s.frame_current)
@tool(write=False)
def list_objects(prefix:str="*"):
    """List objects by prefix or * for all."""
    return dict(objects={o.name:o.type for o in scene().objects if prefix=="*" or o.name.startswith(prefix)})
@tool(write=False)
def measure_object(name:str="Cube"):
    """Get evaluated world bounds."""
    return bounds(obj(name))
@tool()
def create_primitive(name:str="Block",shape:Literal["cube","cylinder","sphere"]="cube",size_cm:list[float]=[80,80,80],center_cm:list[float]=[0,0,40]):
    """Create a sized mesh at its centre."""
    size=xyz(size_cm,True)
    getattr(bpy.ops.mesh,"primitive_"+("uv_sphere" if shape=="sphere" else shape)+"_add")(location=xyz(center_cm))
    o=bpy.context.object
    o.name=name
    o.dimensions=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return dict(name=o.name)
@tool()
def transform_object(name:str="Block",center_cm:list[float]=[0,0,50],yaw_deg:float=0,dry_run:bool=False):
    """Set world origin and local Z rotation."""
    o=obj(name)
    o.matrix_world.translation=xyz(center_cm)
    o.rotation_euler.z=math.radians(yaw_deg)
@tool()
def rename_object(name:str="Block",new_name:str="Seat",dry_run:bool=False):
    """Rename a scene object."""
    obj(name).name=new_name
@tool()
def duplicate_object(name:str="Seat",copy_name:str="Twin",offset_cm:list[float]=[120,0,0]):
    """Duplicate with independent data and local offset."""
    o=obj(name).copy()
    if o.data:o.data=o.data.copy()
    scene().collection.objects.link(o)
    o.name=copy_name
    o.location+=xyz(offset_cm)
@tool()
def parent_object(name:str="Twin",parent:str="Seat",dry_run:bool=False):
    """Parent while preserving world transform."""
    o,q=obj(name),obj(parent)
    check(o!=q and q not in o.children_recursive,"Cyclic parent")
    m=o.matrix_world.copy()
    o.parent=q
    o.matrix_world=m
@tool()
def create_collection(name:str="Interior"):
    """Create a collection in the current scene."""
    c=bpy.data.collections.new(name)
    scene().collection.children.link(c)
    return dict(name=c.name)
@tool()
def link_object(name:str="Seat",collection:str="Interior"):
    """Link an object into an existing collection."""
    scene().collection.children[collection].objects.link(obj(name))
@tool()
def delete_object(name:str="Twin",dry_run:bool=True):
    """Preview deletion by default. Set dry_run false to remove."""
    o=obj(name)
    check(o.users_scene==(scene(),) and not o.children,"Shared object or parent")
    bpy.data.objects.remove(o,do_unlink=True)
@tool(write=False)
def save_checkpoint(name:str="milestone"):
    """Save a new named backup without overwriting."""
    check(name!="last_undo" and name not in list_checkpoints("blender"),"Name reserved or used")
    return dict(path=save(name))
@tool(write=False)
def list_checkpoints_saved():
    """List local backups."""
    return dict(names=list_checkpoints("blender"))
def load(name):
    path=checkpoint_path("blender",name)
    check(path.exists(),"Missing checkpoint")
    bpy.ops.wm.open_mainfile(filepath=str(path),use_scripts=False)
@tool()
def restore_checkpoint(name:str="milestone",dry_run:bool=True):
    """Replace scene with named backup. Use undo_change for last_undo."""
    check(name!="last_undo","Use undo_change")
    load(name)
@tool(write=False)
def undo_change(dry_run:bool=True):
    """Reopen the most recent pre-edit backup."""
    load("last_undo")
@tool(write=False)
def load_category(category:str="all"):
    """Expose extra tools for this connection. Refresh discovery afterwards."""
    return dict(categories=sorted(set(f.group for f in TOOLS.values())))


# Architecture uses a local origin on the floor.
def tint(o,color):
    key='Studio '+str(color)
    m=bpy.data.materials.get(key)
    if not m:
        m=bpy.data.materials.new(key)
        m.use_nodes=True
        m.diffuse_color=(*color,1)
        bs=m.node_tree.nodes.get("Principled BSDF")
        bs.inputs[0].default_value=m.diffuse_color
        if color==GLASS:
            bs.inputs['Transmission Weight'].default_value=1
            bs.inputs['Roughness'].default_value=.04
    o.data.materials.append(m)
    return o
WOOD=(.29,.125,.05)
LINEN=(.74,.62,.43)
DARK=(.045,.045,.04)
GLASS=(.78,.9,.98)
STONE=(.52,.48,.43)
def part(name,d,p,c=WOOD,r=.6,shape='cube'):
    o=obj(create_primitive(name,shape,d,p)['name'])
    if r and shape!='sphere':
        m=o.modifiers.new("Edge radius","BEVEL")
        m.width=min(r,min(d)*.46)*.01
        m.segments=5
        m.harden_normals=True
    return tint(o,c)
def cut(a,b):
    m=a.modifiers.new('Opening','BOOLEAN')
    m.object=b
    m.operation='DIFFERENCE'
    active(a)
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(b,do_unlink=True)
def slab(name,points,z,h):
    mesh=bpy.data.meshes.new(name)
    count=len(points)
    mesh.from_pydata([(x*.01,y*.01,t*.01) for t in (z,z+h) for x,y in points],[],
        [list(reversed(range(count))),list(range(count,2*count))]+[(i,(i+1)%count,count+(i+1)%count,count+i) for i in range(count)])
    o=bpy.data.objects.new(name,mesh)
    scene().collection.objects.link(o)
    return tint(o,STONE)
@tool("architecture")
def build_room(plan_cm:list[list[float]]=[[-300,-300],[300,-300],[300,250],[-300,250]],height_cm:float=300,wall_cm:float=15,openings_cm:list[list[float]]=[[2,300,150,140,85],[3,210,95,215,0]],ceiling:bool=True):
    """Extrude simple counterclockwise XY polygon. Opening rows = zero-based wall, centre from start, width, height, sill."""
    pts=plan_cm
    check(3<=len(pts)<=100 and all(len(v)==2 for v in pts) and height_cm>0 and wall_cm>0,"Invalid floor plan or height")
    edges=list(zip(pts,pts[1:]+pts[:1]))
    check(sum(x*b-y*a for (x,y),(a,b) in edges)>0,"Use counterclockwise vertices")
    check(all(len(r)==5 and r[0] in range(len(pts)) for r in openings_cm),"Invalid opening rows")
    slab("Floor",pts,-10,10)
    if ceiling:slab("Ceiling",pts,height_cm,10)
    for i,((x,y),(a,b)) in enumerate(edges):
        length=math.hypot(a-x,b-y)
        check(length>wall_cm,"Wall shorter than thickness")
        angle=math.atan2(b-y,a-x)
        o=part("Wall"+str(i),[length+wall_cm,wall_cm,height_cm],[(x+a)/2,(y+b)/2,height_cm/2],STONE,0)
        o.rotation_euler.z=angle
        for j,t,w,h,z in openings_cm:
            if j!=i:continue
            check(0<w<=2*min(t,length-t) and h>0 and z>=0 and z+h<=height_cm,"Opening exceeds wall")
            q=part("Void",[w,wall_cm*2,h+.02],[x+t*math.cos(angle),y+t*math.sin(angle),z+h/2-.01],STONE,0)
            q.rotation_euler.z=angle
            cut(o,q)
    return dict(walls=len(edges))
@tool("architecture")
def build_opening(kind:Literal["door","window"]="window",width_cm:float=150,height_cm:float=140,base_cm:list[float]=[0,250,85],yaw_deg:float=0):
    """Fit framed glazing or a panel door. Origin at sill centre."""
    x,y,z=xyz(base_cm)*100
    w,h=width_cm,height_cm
    check(min(w,h)>20)
    a=math.radians(yaw_deg)
    def piece(d,u,v,t,c):
        part(kind,d,[x+u*math.cos(a)-v*math.sin(a),y+u*math.sin(a)+v*math.cos(a),z+t],c).rotation_euler.z=a
    for s in (-1,1):
        piece([6,16,h],s*(w-6)/2,0,h/2,WOOD)
        piece([8,2,h+8],s*w/2,-9,h/2,LINEN)
        piece([w-12,16,6],0,0,h/2+s*(h-6)/2,WOOD)
    piece([w-12,4,h-12],0,0,h/2,GLASS if kind=="window" else WOOD)
    if kind=="window":piece([4,9,h-12],0,0,h/2,WOOD)
    else:piece([13,6,3],w/2-17,-5,h*.47,DARK)

@tool("architecture")
def build_furniture(kind:Literal["sofa","bed","chair","table","wardrobe","cabinet"]="sofa",name:str="Lounge",width_cm:float=220,depth_cm:float=92,height_cm:float=86,base_cm:list[float]=[0,80,0],sections:int=3):
    """Build named joined-by-parent furniture parts around bottom centre. Sections controls cushions or doors."""
    w,d,h=width_cm,depth_cm,height_cm
    check(1<=sections<=12 and min(w,d,h)>=40 and w/sections>=12,"Furniture too small for sections")
    root=bpy.data.objects.new(name,None)
    scene().collection.objects.link(root)
    root.location=xyz(base_cm)
    def add(label,size,p,c=WOOD,r=1,tilt=0):
        o=part(root.name+'.'+label,size,p,c,r)
        o.parent=root
        o.rotation_euler.x=math.radians(tilt)
        return o
    foot=h*.10
    for s in (-1,1):
        for t in (-1,1):
            leg=h-5 if kind=="table" else h*.43 if kind=="chair" else foot
            add('Foot',[5,5,leg],[s*(w/2-6),t*(d/2-6),leg/2],DARK)
    if kind=="table":
        add("Top",[w,d,5],[0,0,h-2.5],WOOD,2)
        for s in (-1,1):add("Apron",[w-16,3,8],[0,s*(d/2-6),h-9])
    elif kind in ("sofa","chair"):
        n=sections if kind=="sofa" else 1
        arm=w*.082 if kind=="sofa" else 0
        if arm:
            add("Base",[w,d,h*.19],[0,0,h*.195],LINEN,4)
            for s in (-1,1):add("Arm",[arm,d,h*.42],[s*(w-arm)/2,0,h*.5],LINEN,5)
        add("Frame",[w,d*.12,h*.54],[0,d*.44,h*.61],WOOD if not arm else LINEN,3)
        span=(w-2*arm)/n
        for i in range(n):
            x=span*(i-(n-1)/2)
            add("Seat",[span-.65,d*.86,h*(.23 if arm else .1)],[x,-d*.07,h*(.405 if arm else .48)],LINEN,6)
            add("Back",[span-.6,d*.19,h*.5],[x,d*.268,h*.738],LINEN,7,-9)
    elif kind=="bed":
        add("Base",[w,d,h*.18],[0,0,h*.19])
        add("Headboard",[w,8,h],[0,d/2-4,h/2],LINEN,4)
        add("Mattress",[w-4,d-10,h*.21],[0,-5,h*.385],LINEN,6)
        add("Quilt",[w,d*.64,h*.08],[0,-d*.18,h*.53],STONE,5)
        for s in (-1,1):add("Pillow",[w*.42,d*.21,h*.14],[s*w*.235,d*.31,h*.56],LINEN,9)
    else:
        add("Carcass",[w,d-3,h-foot],[0,1.5,(h+foot)/2])
        for i in range(sections):
            x=(i-(sections-1)/2)*w/sections
            add("Panel",[w/sections-.5,3,h-foot-1],[x,-d/2+1.5,(h+foot)/2],LINEN)
            add("Pull",[2,3,14],[x+w/sections*.28,-d/2-1.5,h*.61],DARK)
        if kind=="cabinet":add("Counter",[w+2,d+4,4],[0,-1,h+2],STONE)
    return dict(name=root.name,parts=len(root.children))

@tool("architecture")
def build_structure(kind:Literal["stairs","rail","column","beam","skirting","cove"]="stairs",base_cm:list[float]=[450,0,0],length_cm:float=300,height_cm:float=180,width_cm:float=100,count:int=10):
    """Build X run, vertical column or linear trim. Rail height is incline rise with 90 cm posts."""
    x,y,z=xyz(base_cm)*100
    l,h,w=length_cm,height_cm,width_cm
    check(2<=count<=100 and min(l,h,w)>0)
    if kind=="stairs":
        for i in range(count):
            rise=h*(i+1)/count
            part("Step",[l/count,w,rise],[x+(i+.5)*l/count,y,z+rise/2])
    elif kind=="rail":
        for i in range(count):
            t=i/(count-1)
            part("Post",[3,3,90],[x+t*l,y,z+t*h+45],DARK)
        part("Rail",[math.hypot(l,h),6,5],[x+l/2,y,z+h/2+90]).rotation_euler.y=-math.atan2(h,l)
    elif kind=="column":part(kind,[w,w,h],[x,y,z+h/2],STONE,1,"cylinder")
    else:
        part(kind,[l,w,h],[x+l/2,y,z+h/2],STONE)
        if kind=="cove":part("Lip",[l,3,8],[x+l/2,y-w/2,z+h+4])

@tool("architecture")
def build_exterior(base_cm:list[float]=[1500,0,0],width_cm:float=700,depth_cm:float=500,floors:int=2,bays:int=4,roof:Literal["gable","flat"]="gable"):
    """Build a block with 300 cm storeys, facade, land, planted border and drive."""
    x,y,z=xyz(base_cm)*100
    w,d,h=width_cm,depth_cm,300*floors
    check(1<=floors<=20 and 1<=bays<=20 and w/bays>=80 and d>100,"Invalid facade dimensions")
    part("House",[w,d,h],[x,y,z+h/2],STONE)
    for i in range(bays):
        for j in range(floors):
            build_opening("window",w/bays*.66,145,[x+w*((i+.5)/bays-.5),y-d/2-9,z+300*j+90])
    for s in ([-1,1] if roof=="gable" else [0]):
        angle=.42*s
        part("Roof",[(w/2+24)/math.cos(angle) if s else w+48,d+48,15],[x+s*(w/4+12),y,z+h+8+(w/4+12)*math.tan(abs(angle))],DARK).rotation_euler.y=angle
    part("Terrain",[w*2,d*3,15],[x,y,z-8],(.19,.24,.1))
    part("Drive",[280,d,6],[x,y-d,z])
    border=part("Garden",[70,d,4],[x+w*.57,y,z],WOOD,0)
    shrub=part("Shrub",[48,48,66],[x+w*.57,y,z+30],(.08,.24,.09),0,"sphere")
    mod=border.modifiers.new("Scatter","NODES")
    g=mod.node_group=bpy.data.node_groups.new("Planting","GeometryNodeTree")
    for direction in ("INPUT","OUTPUT"):g.interface.new_socket(name="Geometry",in_out=direction,socket_type="NodeSocketGeometry")
    a,b,c,e,f=[g.nodes.new(t) for t in ("NodeGroupInput","GeometryNodeDistributePointsOnFaces","GeometryNodeObjectInfo","GeometryNodeInstanceOnPoints","NodeGroupOutput")]
    c.inputs["Object"].default_value=shrub
    b.inputs["Density"].default_value=2
    for u,v in [(a.outputs[0],b.inputs["Mesh"]),(b.outputs[0],e.inputs[0]),(c.outputs["Geometry"],e.inputs["Instance"]),(e.outputs[0],f.inputs[0])]:g.links.new(u,v)


def mesh_object(name):
    o=obj(name)
    check(o.type=='MESH',"Select a mesh")
    return o
def mod(name,kind):
    return mesh_object(name).modifiers.new("Studio "+kind,kind)
@tool("mesh")
def bevel_edges(name:str="Seat",radius_cm:float=2,segments:int=3):
    """Round edges with a live bevel modifier."""
    check(radius_cm>0 and 1<=segments<=16,"Invalid radius or segments")
    m=mod(name,'BEVEL')
    m.width=radius_cm*.01
    m.segments=segments
@tool("mesh")
def subdivide_mesh(name:str="Seat",levels:int=1):
    """Add Catmull-Clark smoothing."""
    check(1<=levels<=3,"Use levels 1 to 3")
    m=mod(name,"SUBSURF")
    m.levels=m.render_levels=levels
@tool("mesh")
def mirror_mesh(name:str="Seat",axis:Literal["X","Y","Z"]="X"):
    """Reflect around a local axis. Start with a half mesh."""
    mod(name,"MIRROR").use_axis=[axis==x for x in "XYZ"]
@tool("mesh")
def array_mesh(name:str="Seat",count:int=2,offset_cm:list[float]=[100,0,0]):
    """Repeat with constant local offset."""
    check(2<=count<=100,"Count must be 2 to 100")
    v=xyz(offset_cm)
    m=mod(name,"ARRAY")
    m.count=count
    m.use_relative_offset=False
    m.use_constant_offset=True
    m.constant_offset_displace=v
@tool("mesh")
def solidify_mesh(name:str="Seat",thickness_cm:float=1):
    """Give an open surface thickness."""
    check(thickness_cm>0)
    mod(name,"SOLIDIFY").thickness=thickness_cm*.01
@tool("mesh")
def boolean_mesh(name:str="Cube",operand:str="Twin",operation:Literal["DIFFERENCE","UNION","INTERSECT"]="DIFFERENCE"):
    """Combine two meshes using a live exact boolean."""
    check(name!=operand,"Use distinct meshes")
    other=mesh_object(operand)
    m=mod(name,"BOOLEAN")
    m.object=other
    m.operation=operation
@tool("mesh")
def remesh_object(name:str="Twin",voxel_cm:float=6):
    """Rebuild mesh using a voxel modifier."""
    check(voxel_cm>=.1 and max(mesh_object(name).dimensions)*100/voxel_cm<256,"Choose coarser voxels")
    m=mod(name,"REMESH")
    m.mode="VOXEL"
    m.voxel_size=voxel_cm*.01
@tool("mesh")
def decimate_mesh(name:str="Twin",ratio:float=.6):
    """Reduce faces with a live collapse modifier."""
    check(0<ratio<=1,"Use ratio in (0,1]")
    mod(name,"DECIMATE").ratio=ratio
def report(b):
    pending=set(b.verts)
    count=0
    while pending:
        stack=[pending.pop()]
        count+=1
        while stack:
            v=stack.pop()
            for e in v.link_edges:
                u=e.other_vert(v)
                if u in pending:
                    pending.remove(u)
                    stack.append(u)
    return dict(triangles=sum(len(f.verts)==3 for f in b.faces),ngons=sum(len(f.verts)>4 for f in b.faces),
        non_manifold=sum(not e.is_manifold for e in b.edges),parts=count,loose_vertices=sum(not v.link_faces for v in b.verts))
@tool("mesh",False)
def inspect_topology(name:str="Cube"):
    """Count disconnected parts, triangles, n-gons and boundary defects before modifiers."""
    b=bmesh.new()
    b.from_mesh(mesh_object(name).data)
    result=report(b)
    b.free()
    return result
@tool("mesh")
def repair_mesh(name:str="Cube",merge_cm:float=.005,join_quads:bool=True,fill_edges:int=0,dry_run:bool=True):
    """Weld vertices, remove loose geometry, optionally close short loops and join triangles, then recalculate normals."""
    check(0<=merge_cm<=2 and 0<=fill_edges<=64,"Unsafe merge or fill range")
    o=mesh_object(name)
    b=bmesh.new()
    b.from_mesh(o.data)
    before=report(b)
    bmesh.ops.remove_doubles(b,verts=list(b.verts),dist=merge_cm*.01)
    bmesh.ops.delete(b,geom=[v for v in b.verts if not v.link_faces],context="VERTS")
    if fill_edges:bmesh.ops.holes_fill(b,edges=[e for e in b.edges if e.is_boundary],sides=fill_edges)
    if join_quads:
        bmesh.ops.triangulate(b,faces=[f for f in b.faces if len(f.verts)>4])
        bmesh.ops.join_triangles(b,faces=list(b.faces),angle_face_threshold=.15,angle_shape_threshold=.5,cmp_uvs=True,cmp_materials=True)
    bmesh.ops.recalc_face_normals(b,faces=list(b.faces))
    after=report(b)
    check(len(b.faces)>0,"Repair would empty mesh")
    if o.data.users>1:o.data=o.data.copy()
    b.to_mesh(o.data)
    b.free()
    return dict(before=before,after=after,warnings=["Review open edges"] if after["non_manifold"] else [])


import library as lib
def preview_path():
    d=lib.HOME/"previews"
    d.mkdir(exist_ok=True,parents=True)
    return d/(uuid.uuid4().hex+".png")
def snap(s,w,h,samples,engine="CYCLES"):
    path=preview_path()
    r=s.render
    original=(r.engine,r.resolution_x,r.resolution_y,r.resolution_percentage,r.filepath,r.image_settings.file_format,s.cycles.samples,s.cycles.use_denoising,r.use_compositing,r.use_sequencer)
    try:
        r.engine=engine
        r.resolution_x,r.resolution_y,r.resolution_percentage=w,h,100
        r.image_settings.file_format="PNG"
        r.filepath=str(path)
        r.use_compositing=r.use_sequencer=False
        s.cycles.samples=samples
        s.cycles.use_denoising=True
        bpy.ops.render.render(scene=s.name,write_still=True)
        check(path.exists(),"Render produced no file")
        return path.name
    finally:
        r.engine,r.resolution_x,r.resolution_y,r.resolution_percentage,r.filepath,r.image_settings.file_format,s.cycles.samples,s.cycles.use_denoising,r.use_compositing,r.use_sequencer=original
def aim(o,point):
    o.rotation_euler=(Vector(point)-o.location).to_track_quat('-Z','Y').to_euler()
def swatch(o):
    s=bpy.data.scenes.new("Material sample")
    a=bpy.data.cameras.new("Sample")
    l=bpy.data.lights.new("Sample","AREA")
    temp=[]
    try:
        for data,loc in [(a,(2,-3,2)),(l,(1,-1,3)),(o.data,(0,0,0))]:
            q=bpy.data.objects.new("Sample",data)
            temp.append(q)
            s.collection.objects.link(q)
            q.location=loc
            if data==a:s.camera=q
            if data!=o.data:aim(q,(0,0,0))
        extent=max(o.dimensions)
        check(extent>0,"Zero sized mesh")
        q.scale=o.scale*(1.65/extent)
        q.location=-sum((Vector(v) for v in o.bound_box),Vector())/8
        q.location=Vector([x*y for x,y in zip(q.location,q.scale)])
        l.energy=320
        l.size=3
        return snap(s,256,256,4)
    finally:
        for q in temp:bpy.data.objects.remove(q,do_unlink=True)
        bpy.data.scenes.remove(s)
        bpy.data.cameras.remove(a)
        bpy.data.lights.remove(l)

@tool("materials")
def unwrap_surface(name:str="Floor",method:Literal["smart","cube","box"]="box",tile_cm:float=120,dry_run:bool=False):
    """Project mesh UVs. Box uses world metres per texture repeat. Smart packs islands."""
    check(tile_cm>0)
    o=mesh_object(name)
    active(o)
    if o.data.users>1:o.data=o.data.copy()
    if method=="box":
        uv=o.data.uv_layers.active or o.data.uv_layers.new()
        for f in o.data.polygons:
            skip=max(range(3),key=lambda i:abs(f.normal[i]))
            for i in f.loop_indices:
                p=o.data.vertices[o.data.loops[i].vertex_index].co
                uv.data[i].uv=[p[j]*o.matrix_world.to_scale()[j]*100/tile_cm for j in range(3) if j!=skip]
    else:
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            bpy.ops.mesh.select_all(action="SELECT")
            if method=="smart":bpy.ops.uv.smart_project(island_margin=.015)
            else:bpy.ops.uv.cube_project(cube_size=tile_cm*.01)
        finally:bpy.ops.object.mode_set(mode="OBJECT")
    return dict(loops=len(o.data.loops))

PRESETS=dict(wood=(WOOD,.43),marble=((.85,.82,.75),.22),concrete=(STONE,.81),brick=((.5,.12,.05),.76),tile=(LINEN,.2),fabric=(LINEN,.87),leather=((.17,.06,.03),.32),metal=(STONE,.26),glass=(GLASS,.05),paint=((.82,.79,.72),.57))
def shader(o,preset,color=None):
    rgb,rough=PRESETS[preset]
    m=bpy.data.materials.new(preset)
    m.use_nodes=True
    tree=m.node_tree
    bs=tree.nodes.get('Principled BSDF')
    bs.inputs['Roughness'].default_value=rough
    bs.inputs['Metallic'].default_value=float(preset=='metal')
    bs.inputs['Transmission Weight'].default_value=float(preset=='glass')
    if preset=='fabric':bs.inputs['Sheen Weight'].default_value=.32
    noise=tree.nodes.new("ShaderNodeTexNoise")
    noise.location=(-700,120)
    noise.inputs['Scale'].default_value=dict(wood=7,fabric=145,marble=3).get(preset,26)
    ramp=tree.nodes.new("ShaderNodeValToRGB")
    ramp.location=(-450,220)
    for el,factor in zip(ramp.color_ramp.elements,(.62,1.14)):
        el.color=(*(min(1,v*factor) for v in (color or rgb)),1)
    tree.links.new(noise.outputs[0],ramp.inputs[0])
    tree.links.new(ramp.outputs[0],bs.inputs[0])
    bump=tree.nodes.new("ShaderNodeBump")
    bump.location=(-360,-170)
    bump.inputs["Strength"].default_value=.22
    bump.inputs["Distance"].default_value=.001 if preset!='glass' else 0
    tree.links.new(noise.outputs[0],bump.inputs['Height'])
    tree.links.new(bump.outputs[0],bs.inputs['Normal'])
    if o.data.users>1:o.data=o.data.copy()
    o.data.materials.clear()
    o.data.materials.append(m)
    return m
@tool("materials")
def apply_material(name:str="Lounge.Seat",preset:Literal["wood","marble","concrete","brick","tile","fabric","leather","metal","glass","paint"]="fabric",rgb:list[float]=[],dry_run:bool=False):
    """Replace material slots with procedural Principled finish. Optional linear RGB in 0 to 1."""
    check(not rgb or len(rgb)==3 and all(0<=v<=1 for v in rgb),"Use three linear RGB values")
    m=shader(mesh_object(name),preset,rgb)
    return dict(material=m.name,nodes=len(m.node_tree.nodes))

Source=Literal["local","polyhaven","ambientcg","sketchfab","blenderkit","polypizza","cgbookcase","texturecan","sharetextures"]
@tool("assets",False)
def search_assets(query:str="wood",source:Source="local",kind:Literal["material","model","hdri"]="material",limit:int=5,commercial:bool=True):
    """Find candidates or manual catalogue links. Review per-item licences before use."""
    check(1<=limit<=20,"Limit 1 to 20")
    rows=lib.search(source,query,kind,limit)
    if commercial:rows=[a for a in rows if not isinstance(a,dict) or 'noncommercial' not in str(a.get('license','')).lower()]
    return dict(source=source,results=rows,providers=lib.SITES)
def reviewed(source,asset,kind):
    folder,info=lib.record(source,asset,kind)
    check(not lib.flags(info)['review'],"Review required. Only owned, CC0 or CC-BY supported for automatic use")
    return folder,info
@tool("assets",False)
def cache_asset(asset_id:str="wood",source:Literal["local","polyhaven","ambientcg"]="local",kind:Literal["material","model","hdri"]="material"):
    """Cache one 1K asset with source metadata or inspect a reviewed local directory."""
    folder,info=reviewed(source,asset_id,kind)
    return dict(asset=info,files=sorted(p.name for p in folder.iterdir()))
@tool("materials")
def apply_textures(name:str="Floor",asset_id:str="wood",source:Literal["local","ambientcg","polyhaven"]="local",tile_cm:float=160,dry_run:bool=False):
    """Apply PBR maps in real dimensions. Normal maps use OpenGL convention."""
    folder,info=reviewed(source,asset_id,"material")
    files=lib.maps(folder)
    check("color" in files,"No albedo or Color map")
    unwrap_surface(name,"box",tile_cm)
    o=mesh_object(name)
    m=shader(o,"paint")
    m["asset"]=json.dumps(info)
    tree=m.node_tree
    bs=tree.nodes.get("Principled BSDF")
    for i,(channel,p) in enumerate(files.items()):
        tex=tree.nodes.new("ShaderNodeTexImage")
        tex.location=(-1100,600-i*310)
        tex.image=bpy.data.images.load(str(p),check_existing=True)
        if channel!='color':tex.image.colorspace_settings.name="Non-Color"
        src=tex.outputs[0]
        if channel=='normal':
            normal=tree.nodes.new("ShaderNodeNormalMap")
            normal.location=(-570,-450)
            tree.links.new(src,normal.inputs["Color"])
            tree.links.new(normal.outputs[0],bs.inputs["Normal"])
        elif channel=='height':
            disp=tree.nodes.new("ShaderNodeDisplacement")
            disp.location=(20,-680)
            disp.inputs['Scale'].default_value=.006
            tree.links.new(src,disp.inputs['Height'])
            tree.links.new(disp.outputs[0],tree.nodes.get('Material Output').inputs['Displacement'])
        else:tree.links.new(src,bs.inputs[dict(color="Base Color",rough="Roughness",metal="Metallic")[channel]])
    return dict(asset=info,maps=list(files))
@tool("materials")
def auto_material(name:str="Floor",surface:str="wood",source:Literal["auto","local","polyhaven","ambientcg"]="auto",tile_cm:float=150,preview:bool=False,dry_run:bool=False):
    """Find a local or 1K online surface, assign and optionally return a swatch PNG."""
    failures=[]
    for site in (["local","polyhaven","ambientcg"] if source=="auto" else [source]):
        try:
            hits=lib.search(site,surface,"material",3)
            for hit in hits:
                try:
                    data=apply_textures(name,hit,site,tile_cm)
                    if preview:data["preview"]=swatch(mesh_object(name))
                    return dict(**data,warnings=failures)
                except Exception as e:failures.append(str(e))
        except Exception as e:failures.append(str(e))
    raise ValueError("No compatible surface. "+str(failures))
@tool("assets")
def import_model(asset_id:str="vase",source:Literal["local","polyhaven"]="local",base_cm:list[float]=[0,0,0],height_cm:float=35):
    """Place a licensed GLB or glTF model at its bottom centre. Local files must be self-contained GLB."""
    pos=xyz(base_cm)
    check(height_cm>0)
    folder,info=reviewed(source,asset_id,"model")
    file=next((p for p in folder.iterdir() if p.suffix.lower() in (['.glb'] if source=='local' else ['.glb','.gltf'])),None)
    check(file is not None,"Missing model")
    before=set(scene().objects)
    bpy.ops.import_scene.gltf(filepath=str(file))
    group=set(scene().objects)-before
    bpy.context.view_layer.update()
    pts=[o.matrix_world@Vector(v) for o in group if o.type=="MESH" for v in o.bound_box]
    check(pts and max(v.z for v in pts)>min(v.z for v in pts),"No usable mesh")
    lo,hi=[Vector([fun(v[i] for v in pts) for i in range(3)]) for fun in (min,max)]
    root=bpy.data.objects.new(asset_id,None)
    scene().collection.objects.link(root)
    for o in group:
        o["asset"]=json.dumps(info)
        if not o.parent:o.parent=root
    scale=height_cm*.01/(hi.z-lo.z)
    root.scale=(scale,)*3
    center=(lo+hi)/2
    center.z=lo.z
    root.location=pos-center*scale
    return dict(name=root.name,asset=info,objects=len(group))
@tool("assets",False)
def report_licences():
    """List asset records, attribution and unknown external files for the active scene."""
    records={}
    for o in scene().objects:
        for item in [o]+[s.material for s in o.material_slots if s.material]:
            if "asset" in item:
                a=json.loads(item["asset"])
                records[item.bl_rna.identifier+" "+item.name]=dict(**a,flags=lib.flags(a))
            elif "asset" not in o and getattr(item,"node_tree",None) and any(n.type=="TEX_IMAGE" for n in item.node_tree.nodes):
                records[item.name]=dict(review=True)
    if scene().world and 'asset' in scene().world:records['world']=json.loads(scene().world['asset'])
    return dict(records=records)


@tool("render")
def add_lighting(preset:Literal["studio","daylight","area","spot","lamp"]="studio",position_cm:list[float]=[-160,-80,245],target_cm:list[float]=[0,80,60],watts:float=420,size_cm:float=175):
    """Place warm key or studio rig. Daylight uses sun irradiance W/m² at watts/150 plus sky."""
    check(0<watts<=50000 and size_cm>0,"Invalid power or size")
    target=xyz(target_cm)
    pos=xyz(position_cm)
    check((target-pos).length>.001,"Light and aim must differ")
    kind=dict(daylight="SUN",spot="SPOT",lamp="POINT").get(preset,"AREA")
    result=[]
    for i in range(3 if preset=="studio" else 1):
        data=bpy.data.lights.new(preset,kind)
        o=bpy.data.objects.new(preset,data)
        scene().collection.objects.link(o)
        delta=pos-target
        if i==1:delta.x*=-1
        if i==2:delta.y*=-1
        o.location=target+delta
        aim(o,target)
        data.energy=watts*[1,.38,.65][i]/(150 if kind=="SUN" else 1)
        data.color=[(1,.84,.67),(.68,.84,1),(1,.91,.74)][i]
        if kind=="AREA":data.size=size_cm*.01
        if kind=="SPOT":data.spot_size=math.radians(54)
        if kind=="POINT":data.shadow_soft_size=size_cm*.005
        if kind=="SUN":
            sky=scene().world=bpy.data.worlds.new('Day sky')
            sky.use_nodes=True
            node=sky.node_tree.nodes.new("ShaderNodeTexSky")
            sky.node_tree.links.new(node.outputs[0],sky.node_tree.nodes.get("Background").inputs[0])
        result.append(o.name)
    return dict(lights=result)
@tool("render")
def set_environment(asset_id:str="studio_small_08",source:Literal["polyhaven","local"]="polyhaven",strength:float=.45,dry_run:bool=True):
    """Replace world lighting with a cached HDRI. Set dry_run false to install."""
    check(0<=strength<=20,"Strength 0 to 20")
    folder,a=reviewed(source,asset_id,"hdri")
    path=next((p for p in folder.iterdir() if p.suffix.lower() in (".hdr",".exr")),None)
    check(path,"Missing HDR or EXR file")
    w=scene().world=bpy.data.worlds.new(asset_id)
    w["asset"]=json.dumps(a)
    w.use_nodes=True
    tree=w.node_tree
    image=tree.nodes.new("ShaderNodeTexEnvironment")
    image.image=bpy.data.images.load(str(path),check_existing=True)
    image.location=(-500,0)
    bg=tree.nodes.get("Background")
    tree.links.new(image.outputs[0],bg.inputs[0])
    bg.inputs[1].default_value=strength
    return dict(asset=a)
@tool("render")
def place_camera(eye_cm:list[float]=[165,-255,145],target_cm:list[float]=[0,80,53],lens_mm:float=38,fstop:float=0,name:str="Interior"):
    """Activate an eye-level perspective camera. Use fstop zero for deep focus."""
    a,b=xyz(eye_cm),xyz(target_cm)
    check((a-b).length>.02 and 8<=lens_mm<=300 and 0<=fstop<=64,"Invalid framing, lens or f-stop")
    d=bpy.data.cameras.new(name)
    c=bpy.data.objects.new(name,d)
    scene().collection.objects.link(c)
    c.location=a
    aim(c,b)
    d.lens=lens_mm
    d.clip_start=.02
    if fstop:
        d.dof.use_dof=True
        d.dof.focus_distance=(b-a).length
        d.dof.aperture_fstop=fstop
    scene().camera=c
    return dict(camera=c.name)
@tool("render",False)
def render_scene(width:int=480,height:int=320,samples:int=8,engine:Literal["cycles","eevee"]="cycles",final:bool=False):
    """Send a PNG preview. Final also writes full-resolution PNG at given pixels and Cycles samples."""
    s=scene()
    check(s.camera and 64<=min(width,height) and max(width,height)<=4096 and 1<=samples<=1024,"Set camera, 64 to 4096 px, 1 to 1024 samples")
    ratio=min(1,720/max(width,height))
    mode="CYCLES"
    if engine=="eevee":
        mode=next((x.identifier for x in s.render.bl_rna.properties["engine"].enum_items if "EEVEE" in x.identifier),"CYCLES")
        if mode=="CYCLES":mode="BLENDER_EEVEE" if bpy.app.version>=(5,0,0) else "BLENDER_EEVEE_NEXT"
    data=dict(preview=snap(s,round(width*ratio),round(height*ratio),min(samples,12),mode))
    if final:data["path"]=str(lib.HOME/"previews"/snap(s,width,height,samples,mode))
    return data


@tool("motion")
def build_character(name:str="Figure",height_cm:float=175,base_cm:list[float]=[-180,40,0],shirt_rgb:list[float]=[.06,.19,.28],trouser_rgb:list[float]=[.045,.06,.09],shoulder_ratio:float=.24):
    """Build a clothed segmented posing mannequin with rigid vertex weights, facing minus Y. Width ratio relative to height."""
    check(30<=height_cm<=400 and .16<=shoulder_ratio<=.38,"Check height and shoulder ratio")
    for c in (shirt_rgb,trouser_rgb):check(len(c)==3 and all(0<=v<=1 for v in c),"Use linear RGB values")
    loc=xyz(base_cm)
    rig=bpy.data.armatures.new(name)
    arm=bpy.data.objects.new(name,rig)
    scene().collection.objects.link(arm)
    arm.show_in_front=True
    skin=(.48,.245,.135)
    bones=[("Spine",None,(0,0,.47),(0,0,.81),.215,.14,tuple(shirt_rgb)),("Neck","Spine",(0,0,.81),(0,0,.86),.063,.06,skin),("Head","Neck",(0,0,.86),(0,0,1),.107,.118,skin)]
    for sign,side in [(-1,".R"),(1,".L")]:
        x=shoulder_ratio*.5*sign
        y=.056*sign
        bones.extend([("Arm"+side,"Spine",(x,0,.782),(x*1.23,0,.61),.072,.079,tuple(shirt_rgb)),
          ("Forearm"+side,"Arm"+side,(x*1.23,0,.61),(x*1.34,-.018,.463),.055,.058,skin),
          ("Hand"+side,"Forearm"+side,(x*1.34,-.018,.463),(x*1.34,-.02,.37),.038,.051,skin),
          ("Thigh"+side,"Spine",(y,0,.50),(y,-.01,.276),.107,.13,tuple(trouser_rgb)),
          ("Shin"+side,"Thigh"+side,(y,-.01,.276),(y,0,.058),.082,.091,tuple(trouser_rgb)),
          ("Foot"+side,"Shin"+side,(y,.036,.04),(y,-.116,.04),.081,.08,DARK)])
    active(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for label,parent,a,b,w,d,c in bones:
            bone=rig.edit_bones.new(label)
            bone.head=Vector(a)*height_cm*.01
            bone.tail=Vector(b)*height_cm*.01
            if parent:bone.parent=rig.edit_bones[parent]
    finally:bpy.ops.object.mode_set(mode="OBJECT")
    def skin_part(o,label):
        active(o)
        bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
        bpy.ops.object.shade_smooth()
        o.parent=arm
        o.vertex_groups.new(name=label).add(list(range(len(o.data.vertices))),1,"REPLACE")
        o.modifiers.new("Pose","ARMATURE").object=arm
    for label,parent,a,b,w,d,c in bones:
        delta=Vector(b)-Vector(a)
        size=[w*height_cm,d*height_cm,delta.length*height_cm*(1 if label=="Head" else 1.15)]
        o=part(arm.name+"."+label,size,(Vector(a)+Vector(b))*height_cm*.5,c,0,'sphere')
        o.rotation_euler=delta.to_track_quat("Z","Y").to_euler()
        skin_part(o,label)
    for label,pt,size,c,bone in [("Hair",(0,.005,.977),(.111,.115,.052),DARK,"Head"),("Waist",(0,0,.49),(.211,.141,.129),tuple(trouser_rgb),"Spine"),("Eye.L",(.021,-.054,.933),(.012,.01,.012),DARK,"Head"),("Eye.R",(-.021,-.054,.933),(.012,.01,.012),DARK,"Head")]:
        skin_part(part(arm.name+"."+label,Vector(size)*height_cm,Vector(pt)*height_cm,c,0,"sphere"),bone)
    arm.location=loc
    return dict(rig=arm.name,bones=len(bones),meshes=len(arm.children))
@tool("motion")
def pose_bone(rig:str="Figure",bone:str="Forearm.L",angles_deg:list[float]=[25,0,0],frame:int=1,dry_run:bool=False):
    """Rotate a local pose bone XYZ and key it at frame."""
    o=obj(rig)
    check(o.type=="ARMATURE" and bone in o.pose.bones and 1<=frame<=100000,"Check rig, bone and frame")
    xyz(angles_deg)
    b=o.pose.bones[bone]
    b.rotation_mode='XYZ'
    b.rotation_euler=[math.radians(a) for a in angles_deg]
    b.keyframe_insert(data_path="rotation_euler",frame=frame)
@tool("motion")
def key_object(name:str="Figure",frame:int=30,dry_run:bool=False):
    """Store current local location and Euler rotation at a positive frame."""
    check(1<=frame<=100000,"Invalid frame")
    for path in ["location","rotation_euler"]:obj(name).keyframe_insert(data_path=path,frame=frame)
@tool("motion")
def set_timeline(start:int=1,end:int=120,fps:int=24,dry_run:bool=False):
    """Set animation frame limits and frames per second."""
    check(1<=start<end<=100000 and 1<=fps<=120,"Invalid frame interval or fps")
    s=scene()
    s.frame_start,s.frame_end,s.render.fps=start,end,fps
    s.frame_set(start)
@tool("motion")
def animate_camera(path_cm:list[list[float]]=[[165,-255,145],[0,-220,135],[-110,-180,130]],look_cm:list[float]=[0,80,55],duration_frames:int=120,dry_run:bool=False):
    """Key the active camera through equally timed XYZ waypoints starting at frame one."""
    c=scene().camera
    target=xyz(look_cm)
    check(c and 2<=len(path_cm)<=min(duration_frames,100),"Need camera, 2 to 100 points and sufficient frames")
    for i,p in enumerate(path_cm):
        c.location=xyz(p)
        aim(c,target)
        key_object(c.name,1+round(i*(duration_frames-1)/(len(path_cm)-1)))
    scene().frame_set(scene().frame_current)
    return dict(points=len(path_cm))
@tool("motion")
def create_cloth(preset:Literal["curtain","sheet","flag"]="curtain",width_cm:float=145,height_cm:float=235,center_cm:list[float]=[-170,200,146],quality:int=6,divisions:int=32):
    """Add an unbaked cloth grid. Pin top of curtain or flag hoist. Sheet needs collision objects."""
    check(2<=quality<=20 and 8<=divisions<=100 and min(width_cm,height_cm)>0,"Check cloth dimensions, divisions or quality")
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=divisions,y_subdivisions=divisions,size=2,location=xyz(center_cm))
    o=bpy.context.object
    o.name=preset
    pins=[]
    for v in o.data.vertices:
        x,y,z=v.co
        a,b=x*width_cm*.005,y*height_cm*.005
        v.co=(a,b,0) if preset=="sheet" else (a,.042*math.cos(7*math.pi*x) if preset=="curtain" else .012*math.sin(6*x),b)
        if (preset=="curtain" and y>.99) or (preset=="flag" and x<-.99):pins.append(v.index)
    o.data.update()
    shader(o,"fabric")
    bpy.ops.object.shade_smooth()
    m=o.modifiers.new("Simulation","CLOTH")
    m.settings.quality=quality
    m.settings.mass=.25 if preset=="sheet" else .16
    if pins:
        o.vertex_groups.new(name="Pinned").add(pins,1,"REPLACE")
        m.settings.vertex_group_mass="Pinned"
    o.modifiers.new("Smooth","SUBSURF").levels=1
    o.modifiers.new("Hem","SOLIDIFY").thickness=.0015
    return dict(name=o.name,pins=len(pins),vertices=len(o.data.vertices))




@tool("core",False)
def inspect_reference(filename:str="demo",image_base64:str="",online:bool=False,query:str="sofa",show_images:bool=False):
    """Analyze a References photo or base64 attachment. A web filename uses Poly Haven. Optional online lookup sends category text only. Show images enables photo and central crop."""
    raise RuntimeError("Use the MCP reference adapter")
@tool("core")
def build_reference(filename:str="demo",image_base64:str="",kind:Literal["bedroom","living","character","sofa","chair","table","bed","wardrobe","cabinet","model"]="bedroom",online:bool=False,query:str="sofa",width_cm:float=210,depth_cm:float=95,height_cm:float=90,sections:int=3,dry_run:bool=False):
    """Build in a new scene from a client-selected template and sampled colours. For online model use filename web or online true. Character default height 175 cm. Room inputs describe furniture. No render."""
    raise RuntimeError("Use the MCP reference adapter")
def reference_scene(report,kind,width_cm,depth_cm,height_cm,sections,**unused):
    check(min(width_cm,depth_cm,height_cm)>0 and 1<=sections<=12,"Check dimensions and section count")
    src=report['source']
    check(kind!="model" or src,"Choose online or supply web as filename")
    old=scene()
    s=bpy.data.scenes.new("Reference study")
    bpy.context.window.scene=s
    s.world=bpy.data.worlds.new("Ambient")
    s.world.color=(.12,.12,.12)
    s.render.resolution_x=1280
    s.render.resolution_y=round(1280/max(.5,min(2.5,report["aspect"])))
    s.render.resolution_percentage=100
    def palette(key):return [max(.018,(v/255)**2.2) for v in report["palette"][key]]
    try:
        room=kind in ('bedroom','living')
        if room:
            build_room(openings_cm=[[1,260,185,160,75]],ceiling=True)
            build_opening("window",185,160,[300,-40,75],90)
            for o in list(s.objects):
                if o.name.startswith("Wall"):shader(o,"paint",palette("Plaster"))
                if o.name.startswith("Floor"):shader(o,"wood",palette("Oak"))
            part("Rug",[310,245,2],[0,0,1],tuple(palette("Rug")),1)
            create_cloth("curtain",92,265,[225,202,140])
        if kind=="character":
            h=height_cm if height_cm!=90 else 175
            focus=build_character(height_cm=h,base_cm=[0,0,0],shirt_rgb=palette("Plaster"),trouser_rgb=palette("Rug"))["rig"]
        elif src:
            h=height_cm
            focus=import_model(src['id'],"polyhaven",[0,65 if room else 0,2 if room else 0],h)["name"]
        else:
            furniture={"living":"sofa","bedroom":"bed"}.get(kind,kind)
            h=height_cm
            depth=210 if furniture=="bed" and depth_cm==95 else depth_cm
            focus=build_furniture(furniture,"Subject",width_cm,depth,h,[0,220-depth/2 if room else 0,2 if room else 0],sections)["name"]
            for o in obj(focus).children:
                if any(label in o.name for label in ("Seat","Back","Arm","Pillow","Quilt","Headboard")):shader(o,"fabric",palette("Linen"))
                elif "Foot" not in o.name:shader(o,"wood",palette("Oak"))
        if room:
            for sign in (-1,1):
                x=sign*(width_cm/2+38)
                build_furniture("table","Side",48,45,54,[x,157,2],1)
                part("Lamp base",[13,13,28],[x,157,70],DARK,1,"cylinder")
                part("Lampshade",[29,29,26],[x,157,95],LINEN,1,"cylinder")
                add_lighting("lamp",[x,134,94],[0,0,70],28,18)
            if kind=="living":build_furniture("table","Coffee",115,55,43,[0,-38,2],1)
        else:part("Ground",[950,950,4],[0,0,-2],STONE)
        distance=max(width_cm,depth_cm,h)*1.96
        place_camera([55,-256,144] if room else [distance*.2,-distance,h*.77],[0,90 if room else 0,h*.58],28 if room else 45)
        add_lighting("studio",[-160,-90,249],[0,50,h*.55],235,180)
        bpy.context.view_layer.update()
        meshes=[o for o in s.objects if o.type=="MESH"]
        for o in meshes:bounds(o)
        return dict(scene=s.name,previous=old.name,subject=focus,meshes=len(meshes),source=src,
            palette=report["palette"],warnings=["Template or catalogue approximation. Verify scale, hidden surfaces and material assignment."])
    except Exception:
        bpy.context.window.scene=old
        bpy.data.scenes.remove(s)
        raise
@tool("core",False)
def audit_scene(limit:int=80):
    """Inspect mesh bounds, topology, UVs, missing texture files and licence metadata without rendering."""
    check(1<=limit<=500,"Limit 1 to 500")
    meshes=[o for o in scene().objects if o.type=='MESH']
    rows={}
    for o in meshes[:limit]:
        missing=[]
        for m in o.data.materials:
            if not m or not m.node_tree:continue
            for n in m.node_tree.nodes:
                if n.type=='TEX_IMAGE' and (not n.image or not n.image.packed_file and not Path(bpy.path.abspath(n.image.filepath)).is_file()):missing.append(n.name)
        rows[o.name]=dict(**bounds(o),**inspect_topology(o.name),uv=bool(o.data.uv_layers),missing=missing,materials=len(o.data.materials))
    return dict(meshes=rows,remaining=len(meshes)-len(rows),**report_licences())

