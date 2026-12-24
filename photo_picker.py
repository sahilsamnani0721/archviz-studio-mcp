import sys,os,subprocess,hashlib,shutil
from pathlib import Path
from automatch import run,ROOT
import ctypes
from ctypes import wintypes as W
class OPENFILENAME(ctypes.Structure):
    _fields_=[("lStructSize",W.DWORD),("hwndOwner",W.HWND),("hInstance",W.HINSTANCE),("lpstrFilter",W.LPCWSTR),("lpstrCustomFilter",W.LPWSTR),("nMaxCustFilter",W.DWORD),("nFilterIndex",W.DWORD),("lpstrFile",W.LPWSTR),("nMaxFile",W.DWORD),("lpstrFileTitle",W.LPWSTR),("nMaxFileTitle",W.DWORD),("lpstrInitialDir",W.LPCWSTR),("lpstrTitle",W.LPCWSTR),("Flags",W.DWORD),("nFileOffset",W.WORD),("nFileExtension",W.WORD),("lpstrDefExt",W.LPCWSTR),("lCustData",ctypes.c_void_p),("lpfnHook",ctypes.c_void_p),("lpTemplateName",W.LPCWSTR),("pvReserved",ctypes.c_void_p),("dwReserved",W.DWORD),("FlagsEx",W.DWORD)]
def pick():
    buf=ctypes.create_unicode_buffer(32768);o=OPENFILENAME()
    o.lStructSize=ctypes.sizeof(o);o.lpstrFile=ctypes.cast(buf,W.LPWSTR);o.nMaxFile=len(buf)
    o.lpstrTitle='Choose a front-facing TV wall photo';o.lpstrFilter='Images\0*.png;*.jpg;*.jpeg;*.webp\0\0'
    o.lpstrInitialDir=str(ROOT/'References');o.Flags=0x1808
    if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(o)):return Path(buf.value)
if __name__=='__main__':
    src=pick()
    if not src:sys.exit(0)
    key=hashlib.sha256(src.read_bytes()).hexdigest()[:16]
    dest=ROOT/'Runs'/key
    if not (dest/'report.json').exists() or not (dest/'Matched.blend').exists():
        run(src,dest,resume=True)
    os.startfile(dest/'Comparison.png')
    os.environ['ARCHVIZ_BRIDGE']=str(ROOT/'live')
    subprocess.Popen([os.getenv('ARCHVIZ_BLENDER') or shutil.which('blender') or 'blender',str(dest/'Matched.blend'),'--python',str(ROOT/'blender_host.py')])
