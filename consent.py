import sys
def approve(message):
    # Windows tests also ask before writing or returning image data.
    if sys.platform=="win32":
        import ctypes
        if ctypes.windll.user32.MessageBoxW(None,message,"Archviz Studio | Allow this action?",0x104|0x20|0x40000)!=6:
            raise PermissionError("Declined locally")
