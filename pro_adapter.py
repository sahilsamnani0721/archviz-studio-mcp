import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().with_name('studio_sources.zip')))
"""Restricted adapter for selected MIT-licensed Blender MCP Pro handlers."""
import inspect,json
from pathlib import Path
from azpro.handlers import camera,lights,scene,materials,modifiers,uv_texture
from azpro.registry import HANDLERS
from bridge import folder
from uuid import uuid4
import bpy
names="""get_scene_info get_object_info create_primitive duplicate_object set_transform
list_modifiers add_modifier list_materials get_material_info create_material assign_material
set_principled_inputs add_image_texture list_uv_maps add_uv_map unwrap_uv
list_cameras get_camera_info create_camera set_camera set_active_camera point_camera_at frame_objects
set_world_lighting list_lights get_light_info create_light set_light point_light_at""".split()
def run(payload):
    allowed={n:HANDLERS[n] for n in names}
    if payload.get('catalog'):
        return {n:str(inspect.signature(h.fn)) for n,h in allowed.items()}
    steps=payload['steps']
    if not 1<=len(steps)<=40:raise ValueError('1-40 steps')
    jobs=[]
    for item in steps:
        op=item['op'];args=dict(item.get('args',{}))
        h=allowed[op]
        if op=='set_world_lighting' and args.get('hdri_path') is not None:
            root=(Path(__file__).parent/'References').resolve()
            f=(root/args['hdri_path']).resolve()
            if f.parent!=root or f.suffix.lower() not in ('.hdr','.exr') or not f.is_file():raise ValueError('Use a local HDRI')
            args['hdri_path']=str(f)
        if op=='add_image_texture':
            root=(Path(__file__).parent/'References').resolve()
            f=(root/args['image_path']).resolve()
            if f.parent!=root or f.suffix.lower() not in ('.jpg','.png','.jpeg','.webp') or not f.is_file():raise ValueError('Use References image filename')
            args['image_path']=str(f)
        if op=='add_modifier':
            keys={'BEVEL':{'width','segments'},'SUBSURF':{'levels','render_levels'},'SOLIDIFY':{'thickness','offset'},'ARRAY':{'count','relative_offset_displace'}}
            if not set(args.get('settings') or {})<=keys[args['type']]:raise ValueError('Unsupported modifier settings')
            for k,v in (args.get('settings') or {}).items():
                if k in ('levels','render_levels','segments','count') and not 1<=v<={'levels':3,'render_levels':3,'segments':16,'count':48}[k]:raise ValueError('Modifier limit')
        inspect.signature(h.fn).bind(**args)
        jobs.append((op,h,args))
    path=None
    if any(h.mutates for _,h,_ in jobs):
        path=folder('blender')/(uuid4().hex+'.blend')
        bpy.ops.wm.save_as_mainfile(filepath=str(path),copy=True)
        if not path.exists():raise RuntimeError('Backup failed')
    out=[]
    for op,h,args in jobs:
        try:
            data=h.fn(**args)
            bpy.context.view_layer.update()
            out.append(dict(op=op,result=data))
        except Exception as exc:
            raise RuntimeError(f'{op} failed after {len(out)} steps. Backup {path}: {exc}') from exc
    return dict(backup=str(path) if path else None,results=out)

