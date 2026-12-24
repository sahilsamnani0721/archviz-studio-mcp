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
    edge_data = list(edges.getdata())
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


def _infer_plan(reference: dict) -> dict:
    plan = json.loads((ROOT / "living.json").read_text())
    width, height = reference["width"], reference["height"]
    plan["resolution"] = [width, height]
    plan["camera"][2] = max(24, min(72, round(35 + abs(reference["aspect"] - 1.5) * 10, 2)))
    plan["camera"][3] = max(-.25, min(.25, (reference["horizon"] - .5) * .4))
    for name, rgb in reference["palette"].items():
        if name in plan["materials"]:
            plan["materials"][name][0] = [min(.95, (v / 255) ** 2.2) for v in rgb]
    plan["exposure"] = max(-2, min(2, math.log2(128 / max(1, reference["mean_luminance"]))))
    return plan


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
        "similarity_percent": round(max(0, 100 * (1 - rmse / 255)), 2),
    }


def _refine(plan: dict, reference: dict, current: dict, metrics: dict) -> dict:
    refined = json.loads(json.dumps(plan))
    current_mean = current["mean_luminance"]
    refined["exposure"] = max(-2, min(2, refined.get("exposure", 0) + math.log2(max(1, reference["mean_luminance"]) / max(1, current_mean))))
    lens = refined["camera"][2]
    refined["camera"][2] = max(24, min(72, lens * (1 + (current["edge_density"] - reference["edge_density"]) * .15)))
    refined["camera"][3] = max(-.25, min(.25, refined["camera"][3] + (reference["horizon"] - current["horizon"]) * .12))
    for name, rgb in reference["palette"].items():
        if name not in refined["materials"]:
            continue
        current_rgb = current["palette"].get(name, rgb)
        for i in range(3):
            factor = max(.75, min(1.25, (rgb[i] + 1) / (current_rgb[i] + 1)))
            refined["materials"][name][0][i] = max(0, min(.95, refined["materials"][name][0][i] * factor))
    refined["correction"] = {
        "previous_rmse": metrics["rmse"],
        "edge_density_delta": round(current["edge_density"] - reference["edge_density"], 5),
    }
    return refined


def run(source: Path, passes: int = 3, long_edge: int = 960) -> tuple[dict, Path]:
    if not 1 <= passes <= 5 or not 256 <= long_edge <= 1600:
        raise ValueError("passes must be 1-5 and long_edge 256-1600")
    reference = _image(source)
    reference_info = analyze(reference)
    plan = _infer_plan(reference_info)
    history = []
    best = None
    best_path = None
    best_metrics = None
    for step in range(passes):
        token = uuid.uuid4().hex
        path = folder("blender") / (token + ".png")
        scale = long_edge / max(reference.size)
        width, height = (round(v * scale) for v in reference.size)
        data = dict(plan)
        data.update(
            resolution=[width, height],
            samples=max(4, min(64, 8 + step * 4)),
            blend=str(path.with_suffix(".blend")),
            png=str(path),
        )
        request("blender", "reference_scene", data, 1800)
        render = _image(path)
        metrics = _compare(reference, render)
        current_info = analyze(render)
        history.append({
            "step": step,
            "metrics": metrics,
            "reference": reference_info,
            "render": current_info,
        })
        if best_metrics is None or metrics["rmse"] < best_metrics["rmse"]:
            best, best_path, best_metrics = plan, path, metrics
        plan = _refine(plan, reference_info, current_info, metrics)
    report = {
        "reference": reference_info,
        "history": history,
        "best": {
            "step": history.index(min(history, key=lambda item: item["metrics"]["rmse"])),
            "metrics": best_metrics,
            "render_id": best_path.stem,
            "blend": str(best_path.with_suffix(".blend")),
        },
        "limits": "The result is a close automated match. Hidden geometry, exact brand textures and exact topology cannot be inferred from one photo.",
    }
    return report, best_path
