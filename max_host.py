import os
import sys
from pymxs import runtime as rt
try:
    from PySide6.QtCore import QTimer
except ImportError:
    from PySide2.QtCore import QTimer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bridge import poll
from studio import max_action
from geometry import mesh, validate

def dispatch(action, p):
    if action == "inspect":
        return sorted(str(o.name) for o in rt.objects)
    if action in ("batch","render"): return max_action(rt,action,p,dispatch)
    name = p["name"]
    obj = rt.getNodeByName(name)
    factor = float(rt.units.decodeValue("1cm"))
    if action == "model":
        validate(p)
        if obj and rt.getUserProp(obj,"archviz_owned") != "yes":
            raise ValueError("Name already used by another object")
        vertices, faces = mesh(p["shape"],p["size"])
        points = [rt.Point3(*(k*factor for k in v)) for v in vertices]
        triangles = [rt.Point3(*(i+1 for i in f)) for f in faces]
        new = rt.mesh(vertices=points, faces=triangles)
        try:
            new.pos = rt.Point3(*(c*factor for c in p["position"]))
            material = rt.standardMaterial()
            material.diffuse = rt.color(*(round(255*c) for c in p["color"]))
            new.material = material
            rt.setUserProp(new,"archviz_owned","yes")
            if obj:
                if len(list(obj.children)):
                    raise ValueError("Owned mesh has children; detach them before rebuilding")
                rt.delete(obj)
            new.name = name
            obj = new
        except Exception:
            rt.delete(new)
            raise
        rt.redrawViews()
    elif action != "check":
        raise ValueError("Unknown action")
    if not obj:
        raise ValueError("Object not found")
    lo, hi = rt.nodeGetBoundingBox(obj,rt.matrix3(1))
    return {"name":str(obj.name),"min_cm":[v/factor for v in (lo.x,lo.y,lo.z)],
            "max_cm":[v/factor for v in (hi.x,hi.y,hi.z)]}

old_timer = getattr(sys,"_archviz_max_timer",None)
if old_timer:
    old_timer.stop()
timer = QTimer()
timer.timeout.connect(lambda: poll("max",dispatch))
sys._archviz_max_timer = timer
timer.start(150)
