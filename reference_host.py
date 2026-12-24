import bpy,math,random
from mathutils import Vector
from math import sin,cos,pi
def build(p):
    # Isolate each reconstruction in a new scene.
    s=bpy.data.scenes.new('Archviz | Reference')
    bpy.context.window.scene=s
    s.world=bpy.data.worlds.new('Ambient')
    s.world.color=(.12,.11,.10)
    mats={}
    for name,(rgb,rough,scale,power) in p['materials'].items():
        m=bpy.data.materials.new(name);mats[name]=m;m.use_nodes=True
        m.diffuse_color=(*rgb,1)
        n=m.node_tree.nodes;l=m.node_tree.links;b=n.get('Principled BSDF')
        b.inputs['Base Color'].default_value=(*rgb,1);b.inputs['Roughness'].default_value=rough
        if name=='TV':b.inputs['Specular IOR Level'].default_value=.035
        if power:
            b.inputs['Emission Color'].default_value=(*rgb,1);b.inputs['Emission Strength'].default_value=power
        if scale:
            t=n.new('ShaderNodeTexNoise');t.inputs['Scale'].default_value=scale;t.inputs['Detail'].default_value=5
            l.new(n.new('ShaderNodeTexCoord').outputs['Object'],t.inputs[0])
            r=n.new('ShaderNodeValToRGB')
            for e,f,pos in zip(r.color_ramp.elements,(.55,1.15),(.28,.72)):
                e.position=pos;e.color=(*(v*f for v in rgb),1)
            l.new(t.outputs[0],r.inputs[0]);l.new(r.outputs[0],b.inputs['Base Color'])
            u=n.new('ShaderNodeBump');u.inputs['Strength'].default_value=.32;u.inputs['Distance'].default_value=.0015
            l.new(t.outputs[0],u.inputs['Height']);l.new(u.outputs[0],b.inputs['Normal'])
    def link(name,data,loc):
        o=bpy.data.objects.new(name,data);s.collection.objects.link(o);o.location=loc;return o
    cache={}
    for name,k,loc,d,mat,r,rot in p['objects']:
        key=(k,str(d),mat,r)
        if k=='line':
            c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.bevel_depth=r;c.bevel_resolution=2
            a=c.splines.new('POLY');a.points.add(len(d)-1)
            for v,q in zip(a.points,d):v.co=(*q,1)
            c.materials.append(mats[mat]);o=link(name,c,loc)
        elif key in cache:
            o=cache[key].copy();s.collection.objects.link(o);o.name=name;o.location=loc
        else:
            x,y,z=[v/2 for v in d]
            if k=='ball':
                import bmesh
                data=bpy.data.meshes.new(name);bm=bmesh.new();bmesh.ops.create_uvsphere(bm,u_segments=20,v_segments=12,radius=1)
                for v in bm.verts:v.co=(v.co.x*x,v.co.y*y,v.co.z*z)
                bm.to_mesh(data);bm.free()
                for f in data.polygons:f.use_smooth=True
            else:
                if k=='round':
                    ring=[(i*(x-r)+r*cos(t),j*(z-r)+r*sin(t)) for h,(i,j) in enumerate([(1,1),(-1,1),(-1,-1),(1,-1)]) for t in [(h+v/16)*pi/2 for v in range(17)]]
                    verts=[(a,b,c) for b in (y,-y) for a,c in ring]
                else:
                    ring=[(x*cos(i*pi/48),y*sin(i*pi/48)) for i in range(96)] if k=='cyl' else [(-x,-y),(x,-y),(x,y),(-x,y)]
                    verts=[(a,b,c) for c in (-z,z) for a,b in ring]
                h=len(ring);faces=[list(reversed(range(h))),list(range(h,2*h))]+[(i,(i+1)%h,(i+1)%h+h,i+h) for i in range(h)]
                data=bpy.data.meshes.new(name);data.from_pydata(verts,[],faces);data.update()
            data.materials.append(mats[mat]);o=link(name,data,loc)
            if r and k in ('box','cyl'):
                mod=o.modifiers.new('Soft edge','BEVEL');mod.width=r;mod.segments=5;mod.harden_normals=False
            cache[key]=o
        o.rotation_euler=rot
    def aim(o,target):o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
    for name,loc,target,size,w,color in p['lights']:
        a=bpy.data.lights.new(name,'AREA');a.energy=w;a.color=color;a.shape='RECTANGLE';a.size,a.size_y=size
        aim(link(name,a,loc),target)
    eye,target,lens,shift=p['camera'];c=bpy.data.cameras.new('Perspective');c.lens=lens;c.sensor_fit='HORIZONTAL';c.shift_y=shift
    s.camera=link('Reference Camera',c,eye);aim(s.camera,target)
    s.render.engine='CYCLES';s.cycles.samples=p['samples'];s.cycles.use_denoising=True;s.cycles.max_bounces=5
    s.render.resolution_x,s.render.resolution_y=p['resolution'];s.render.resolution_percentage=100
    s.render.use_file_extension=True; s.render.image_settings.file_format='PNG';s.render.filepath=p['png']
    s.view_settings.view_transform='AgX';s.view_settings.exposure=p.get('exposure',0)
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA';area.spaces.active.overlay.show_overlays=False
            area.spaces.active.shading.color_type='MATERIAL'
    bpy.ops.wm.save_as_mainfile(filepath=p['blend'],copy=True)
    bpy.ops.render.render(write_still=True,scene=s.name)
    return {'objects':len(s.objects),'scene':s.name}



