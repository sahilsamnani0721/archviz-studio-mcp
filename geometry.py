"""Host-neutral geometry in centimetres, Z up, centred on the object origin."""
import math

def vector(values, positive=False):
    if not isinstance(values, (list, tuple)) or len(values) != 3:
        raise ValueError("Expected three numbers")
    for n in values:
        if type(n) not in (float, int) or not math.isfinite(n) or abs(n) > 1e6 or (positive and n <= 0):
            raise ValueError("Invalid coordinate or dimension")
    return tuple(values)

def mesh(shape, size):
    x, y, z = (n / 2 for n in vector(size, positive=True))
    if shape == "box":
        ring = [(-x,-y), (x,-y), (x,y), (-x,y)]
    elif shape == "cylinder":
        ring = [(x*math.cos(i*math.tau/48), y*math.sin(i*math.tau/48)) for i in range(48)]
    else:
        raise ValueError("Choose box or cylinder")
    n = len(ring)
    verts = [(a,b,h) for h in (-z,z) for a,b in ring]
    faces = []
    for i in range(1,n-1):
        faces.extend([(0,i+1,i), (n,n+i,n+i+1)])
    for i in range(n):
        j = (i+1)%n
        faces.extend([(i,j,j+n), (i,j+n,i+n)])
    return verts, faces

def validate(p):
    name = p["name"]
    if not isinstance(name,str) or not name.strip() or len(name.encode()) > 55:
        raise ValueError("Use a nonempty object name of at most 55 UTF-8 bytes")
    vector(p["position"])
    vector(p["size"], True)
    color = vector(p["color"])
    if any(c < 0 or c > 1 for c in color):
        raise ValueError("RGB components must be between 0 and 1")
