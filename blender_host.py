import sys, os, bpy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import kit
from security import rotate_token
from bridge import poll,start_watchdog
rotate_token()
start_watchdog("blender")
def tick():
    poll("blender",kit.execute)
    return .15
old=getattr(bpy,"_archviz_tick",None)
if old and bpy.app.timers.is_registered(old):bpy.app.timers.unregister(old)
bpy._archviz_tick=tick
bpy.app.timers.register(tick,persistent=True)

