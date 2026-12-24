"""Deterministic reference analysis and iterative Blender correction."""
from __future__ import annotations

import json
import math
import uuid
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

from bridge import folder, request


ROOT = Path(__file__).resolve().parent


def _image(path: Path) -> Image.Image:
    with Image.open(path) as source:
        if source.width * source.height > 40_000_000:
            raise ValueError("Reference too large")
        image = source.convert("RGB")
        image.thumbnail((1400, 1400))
        return image.copy()


def _zones(image: Image.Image) -> dict[str, list[float]]:
    width, height = image.size
    zones = {
        "Plaster": (.35, .15, .70, .30),
        "Oak": (.25, .08, .70, .16),
        "Linen": (.02, .72, .20, .82),
        "Stone": (.35, .82, .42, .90),
        "Rug": (.15, .86, .28, .96),
    }
    result = {}
    for name, box in zones.items():
        crop = image.crop(tuple(round(v * n) for v, n in zip(box, image.size * 2)))
        result[name] = [round(v, 3) for v in ImageStat.Stat(crop).mean]
    return result


def analyze(image: Image.Image) -> dict:
    width, height = image.size
    gray = image.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edge_data = list(edges.tobytes())
    edge_density = sum(v > 35 for v in edge_data) / len(edge_data)
    horizon = max(range(height - 1), key=lambda y: sum(abs(gray.getpixel((x, y)) - gray.getpixel((x, y + 1))) for x in range(width)))
    mean = ImageStat.Stat(image).mean
    return {
        "width": width,
        "height": height,
        "aspect": round(width / height, 4),
        "mean_rgb": [round(v, 3) for v in mean],
        "mean_luminance": round(sum(mean) / 3, 3),
        "edge_density": round(edge_density, 5),
        "horizon": round(horizon / height, 4),
        "palette": _zones(image),
    }


def _compare(reference: Image.Image, render: Image.Image) -> dict:
    size = (96, 96)
    a = reference.convert("RGB").resize(size)
    b = render.convert("RGB").resize(size)
    diff = ImageChops.difference(a, b)
    rms = ImageStat.Stat(diff).rms
    mean_abs = ImageStat.Stat(diff).mean
    edge_a = a.convert("L").filter(ImageFilter.FIND_EDGES)
    edge_b = b.convert("L").filter(ImageFilter.FIND_EDGES)
    edge_diff = ImageStat.Stat(ImageChops.difference(edge_a, edge_b)).rms[0]
    rmse = math.sqrt(sum(v * v for v in rms) / 3)
    return {
        "rmse": round(rmse, 3),
        "mean_absolute": round(sum(mean_abs) / 3, 3),
        "edge_rmse": round(edge_diff, 3),
    }

import base64,io
import library as lib
from PIL import ImageOps
def read_photo(filename,encoded):
    if encoded:
        if len(encoded)>12000000:raise ValueError("Use a smaller attachment")
        src=io.BytesIO(base64.b64decode(encoded,validate=True))
    elif filename=="demo":return Image.new("RGB",(96,64),(160,138,115))
    else:
        root=(ROOT/"References").resolve()
        src=(root/filename).resolve()
        if not src.is_relative_to(root) or src.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):
            raise ValueError("Choose a photo inside References")
    with Image.open(src) as im:
        if min(im.size)<48 or im.width*im.height>24000000:raise ValueError("Use 48px to 24MP")
        im=ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1280,1280))
        return im
def picture(im):
    d=lib.HOME/'previews'
    d.mkdir(parents=True,exist_ok=True)
    path=d/(uuid.uuid4().hex+'.png')
    im.save(path)
    return path.name
def detail(im):
    w,h=im.size
    return im.crop((w//4,h//4,3*w//4,3*h//4))
def online(query,photo=None):
    hits=lib.search('polyhaven',query,'model',5)
    choices=[]
    for asset in hits:
        try:
            meta=lib.metadata("https://api.polyhaven.com/info/"+lib.key(asset))
            folder=lib.CACHE/'thumbs'
            folder.mkdir(exist_ok=True,parents=True)
            path=folder/(asset+'.png')
            info=dict(source='polyhaven',id=asset,licence='CC0',author=', '.join(meta['authors']))
            lib.store(path,'https://cdn.polyhaven.com/asset_img/thumbs/'+asset+'.png?width=512&height=512',info)
            with Image.open(path) as im:
                rgba=im.convert("RGBA")
                img=Image.new('RGB',rgba.size,(225,225,225))
                img.paste(rgba,mask=rgba.getchannel('A'))
            score=0
            if photo:
                diff=_compare(photo,img)
                score=diff["rmse"]+.25*diff["edge_rmse"]
            if '1k' in lib.metadata('https://api.polyhaven.com/files/'+asset).get('gltf',{}):
                choices.append((score,asset,img,info))
                if photo is None:break
        except Exception:continue
    if not choices:raise ValueError("No compatible model. Try a simple English category or use the local template.")
    _,asset,im,info=min(choices,key=lambda a:a[0])
    lib.record("polyhaven",asset,"model")
    return im,dict(**info,url=lib.SITES['polyhaven']+asset,candidates=[c[1] for c in choices])
def prepare(p):
    photo=None if p['filename']=="web" else read_photo(p['filename'],p['image_base64'])
    selected={}
    if p.get('online') or photo is None:
        thumb,selected=online(p.get('query','sofa'),photo)
        if photo is None:photo=thumb
    report=analyze(photo)
    report.update(source=selected)
    if p.get("show_images"):report.update(preview=picture(photo),detail=picture(detail(photo)))
    return report


