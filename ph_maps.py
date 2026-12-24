import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().with_name('studio_sources.zip')))
import os,re,hashlib
from pathlib import Path
from urllib.parse import urlparse
from blender_assets_mcp import polyhaven as ph
from blender_assets_mcp.common import get_json,download
def collect(asset_id,kind):
    root=Path(__file__).resolve().parent/'References'
    root.mkdir(exist_ok=True)
    os.environ.setdefault('BLENDER_ASSETS_CACHE',str(root.parent/'catalog_cache'))
    if not re.fullmatch('[A-Za-z0-9_-]{1,100}',asset_id) or asset_id not in ph.catalog(kind):raise ValueError('Use a Poly Haven catalog ID')
    data=get_json('https://api.polyhaven.com/files/'+asset_id)
    out={}
    for channel in (['hdri'] if kind=='hdri' else ['Diffuse','Rough','nor_gl']):
        fmt='hdr' if kind=='hdri' else 'jpg'
        entry=data.get(channel,{}).get('1k',{}).get(fmt)
        if not entry:
            if channel in ('Rough','nor_gl'):continue
            raise ValueError('Missing 1K image')
        url=entry['url'];u=urlparse(url)
        if u.scheme!='https' or u.hostname!='dl.polyhaven.org' or not u.path.endswith('.'+fmt) or entry['size']>25000000:raise ValueError('Unexpected asset source or size')
        file=root/f'PH_{asset_id}_{channel}.{fmt}'
        if file.resolve().parent!=root.resolve():raise ValueError('Invalid destination')
        if not file.exists() or file.stat().st_size!=entry['size']:download(url,file)
        if file.stat().st_size!=entry['size'] or (entry.get('md5') and hashlib.md5(file.read_bytes()).hexdigest()!=entry['md5']):raise ValueError('Asset integrity check failed')
        out[channel]=file.name
    return out

def ambient_maps(asset_id,kind):
    from blender_assets_mcp.ambientcg import query,TYPES
    import zipfile,io,urllib.request
    if not re.fullmatch('[A-Za-z0-9_-]{1,80}',asset_id):raise ValueError('Invalid asset ID')
    root=Path(__file__).resolve().parent/'References';root.mkdir(exist_ok=True)
    found=next((a for a in query({'id':asset_id}) if a['assetId']==asset_id and a['dataType']==TYPES[kind]),None)
    if not found:raise ValueError('Unknown ambientCG asset or kind')
    choices=found['downloadFolders']['default']['downloadFiletypeCategories']['zip']['downloads']
    key='1K-JPG' if kind=='material' else '1K'
    entry=next((v for v in choices if v['attribute']==key),None)
    if not entry or entry['size']>48000000:raise ValueError('No suitable 1K download')
    url=entry['downloadLink']
    if not url.startswith('https://ambientcg.com/get?file='):raise ValueError('Unexpected source')
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ArchvizStudioMCP/0.2 (+https://github.com/sahilsamnani0721/archviz-studio-mcp)'}),timeout=45) as resp:
        raw=resp.read(48000001)
    if len(raw)>48000000:raise ValueError('Archive exceeds size limit')
    maps={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for member in z.infolist():
            ext=Path(member.filename).suffix.lower()
            if member.file_size>24000000 or member.is_dir():continue
            tag=None
            if kind=='hdri' and ext in ('.exr','.hdr'):tag='hdri'
            if kind=='material' and ext in ('.jpg','.png'):
                tag=next((label for marker,label in [('_Color.','Diffuse'),('_Roughness.','Rough'),('_NormalGL.','nor_gl'),('_Metalness.','Metal')] if marker in member.filename),None)
            if tag and tag not in maps:
                dest=root/f'AC_{asset_id}_{tag}{ext}'
                if dest.resolve().parent!=root.resolve():raise ValueError('Bad path')
                dest.write_bytes(z.read(member));maps[tag]=dest.name
    if ('Diffuse' if kind=='material' else 'hdri') not in maps:raise ValueError('Required map missing')
    return maps

