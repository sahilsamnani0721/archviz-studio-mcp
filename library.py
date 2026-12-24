"""Local asset folders and public catalogue adapters. No arbitrary URL tool."""
import json,os,re,zipfile,urllib.request,urllib.parse,shutil
from pathlib import Path
from functools import lru_cache
HOME=Path(os.environ["ARCHVIZ_BRIDGE"])
CACHE=HOME/'assets'
SITES={'polyhaven':'https://polyhaven.com/a/','ambientcg':'https://ambientcg.com/view?id=',
'polypizza':'https://poly.pizza/m/','sketchfab':'https://sketchfab.com/models/','blenderkit':'https://www.blenderkit.com/',
'cgbookcase':'https://www.cgbookcase.com/','sharetextures':'https://www.sharetextures.com/','texturecan':'https://www.texturecan.com/','local':'local'}
def key(s):
    if not re.fullmatch('[a-zA-Z0-9_-]{1,96}',s):raise ValueError("Use a simple asset id")
    return s
def fetch(url):
    host=urllib.parse.urlsplit(url)
    if host.scheme!='https' or not any(host.hostname==d or host.hostname.endswith('.'+d) for d in ('polyhaven.com','polyhaven.org','ambientcg.com','ambientcg.us')):
        raise ValueError("Unknown asset endpoint")
    req=urllib.request.Request(url,headers={'User-Agent':'ArchvizStudio/2.0 (https://github.com/sahilsamnani0721/archviz-studio-mcp; Blender material browser)'})
    with urllib.request.urlopen(req,timeout=18) as f:
        data=f.read(100000001)
        if len(data)>100000000:raise ValueError("Asset exceeds 100 MB")
        return data
@lru_cache(maxsize=16)
def metadata(url):return json.loads(fetch(url))
def search(source,q,kind,limit):
    if source=='local':
        return [p.parent.name for p in (CACHE/source).glob('*/asset.json') if q.lower() in p.parent.name.lower()][:limit]
    if source=='polyhaven':
        data=metadata('https://api.polyhaven.com/assets?t='+dict(material='textures',hdri='hdris',model='models')[kind])
        terms=q.lower().split()
        ranked=sorted(((sum(4 if t in k else t in (k+' '+str(v.get('tags',[]))).lower() for t in terms),k) for k,v in data.items()),reverse=True)
        return [k for score,k in ranked if score][:limit]
    if source=='ambientcg':
        query=urllib.parse.urlencode(dict(q=q,type=dict(material='Material',hdri='HDRI',model='3DModel')[kind],limit=limit))
        return [a['assetId'] for a in metadata('https://ambientcg.com/api/v2/full_json?'+query)['foundAssets']]
    if source=='blenderkit':
        import asset_integrations as ai
        query=urllib.parse.urlencode(dict(query=q+' asset_type:'+kind+' is_free:true',page_size=limit))
        data=ai._json('https://www.blenderkit.com/api/v1/search/?'+query)
        return [dict(id=a['id'],name=a['name'],licence=a['license'],author=a['author'].get('fullName'),preview=a.get('thumbnailSmallUrl'),url='https://www.blenderkit.com/asset-gallery-detail/'+a['assetBaseId']+'/') for a in data['results'] if a.get('isFree')][:limit]
    if source in ('sketchfab','polypizza'):
        import asset_integrations as ai
        return getattr(ai,'search_'+source)(q,limit)['results']
    return [dict(manual=SITES[source],query=q)]
def store(path,url,info):
    if not path.is_file():
        data=fetch(url)
        tmp=path.with_suffix('.part')
        tmp.write_bytes(data)
        tmp.replace(path)
    path.with_suffix(path.suffix+'.json').write_text(json.dumps(dict(info,url=url)))
def record(source,asset,kind):
    folder=CACHE/key(source)/key(asset)
    path=folder/'asset.json'
    if path.exists():
        info=json.loads(path.read_text(encoding="utf8"))
        for k in ('source','id','url','licence','author'): 
            if not info.get(k):raise ValueError('Missing metadata '+k)
        return folder,info
    if source not in ('polyhaven','ambientcg'):raise ValueError("Import reviewed assets into local library with asset.json first")
    folder.mkdir(parents=True,exist_ok=True)
    info=dict(source=source,id=asset,url=SITES[source]+asset,licence="CC0",author=source,kind=kind)
    if source=='polyhaven':
        info['author']=', '.join(metadata('https://api.polyhaven.com/info/'+asset).get('authors',{})) or 'Poly Haven'
        files=metadata('https://api.polyhaven.com/files/'+asset)
        for channel in dict(material=['Diffuse','nor_gl','Rough','Metallic','Metal','Displacement'],hdri=['hdri'],model=['glb','gltf'])[kind]:
            variants=files.get(channel,{}).get('1k',{})
            for fmt in ('jpg','png','hdr','exr','glb','gltf'):
                if fmt not in variants:continue
                file=variants[fmt]
                store(folder/(channel+'.'+fmt),file['url'],info)
                for rel,item in file.get('include',{}).items():
                    dst=(folder/rel).resolve()
                    if not dst.is_relative_to(folder.resolve()) or dst.suffix.lower() not in ('.bin','.jpg','.png'):raise ValueError('Unsupported dependency')
                    dst.parent.mkdir(exist_ok=True,parents=True)
                    store(dst,item['url'],info)
                break
    else:
        if kind!='material':raise ValueError("Import this kind manually or try Poly Haven")
        archive=folder/'maps.zip'
        store(archive,'https://ambientcg.com/get?file='+asset+'_1K-JPG.zip',info)
        with zipfile.ZipFile(archive) as z:
            if sum(v.file_size for v in z.infolist())>200000000:raise ValueError('Archive too large')
            for f in z.namelist():
                if f.lower().endswith(('.jpg','.png')):(folder/Path(f).name).write_bytes(z.read(f))
    if not any(p.suffix.lower() in ('.jpg','.png','.hdr','.exr','.glb','.gltf') for p in folder.iterdir()):raise ValueError("No compatible 1K files")
    path.write_text(json.dumps(info))
    return folder,info
def flags(data):
    lic=data.get('licence','unknown').lower().replace(' ','-')
    return dict(credit=lic.startswith('cc-by'),review=lic not in ('cc0','cc-by','cc-by-4.0','owned'),noncommercial='-nc' in lic or 'noncommercial' in lic)
def maps(folder):
    result={}
    for p in folder.iterdir():
        if p.suffix.lower() not in ('.png','.jpg','.jpeg','.exr','.tif'):continue
        for name,keys in dict(color=['diffuse','color','albedo','diff_'],rough=['rough'],normal=['normalgl','nor_gl','normal_gl','normal.'],metal=['metal'],height=['displace','height']).items():
            if any(k in p.name.lower() for k in keys):result[name]=p
    return result

