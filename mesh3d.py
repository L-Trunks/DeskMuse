"""Load the painted arc of each skinned model. No camera zoom, perspective or window movement."""
import ctypes as c
from math import sin
from pathlib import Path
import struct
from PyQt5.QtGui import QImage

ROOT=Path(__file__).resolve().parent
try:
    _lib=c.CDLL(str(ROOT/'spatial.dll'))
    _draw=_lib.draw_model
    _draw.argtypes=[c.c_char_p,c.c_size_t,c.c_char_p,c.c_size_t,c.c_void_p,c.c_size_t,c.c_size_t,c.c_size_t,c.POINTER(c.c_float)]
    _draw.restype=c.c_int
except (OSError,AttributeError):
    _draw=None


class Surface:
    def __init__(self,key,slot,size):
        self.slot=slot
        self.size=size
        self.native=_draw is not None
        self.data=(ROOT/'art'/'spatial'/f'{key}-{slot}.dmesh').read_bytes()
        tag,w,h,n,self.nfaces,x,y,self.span=struct.unpack_from('<4s4I3f',self.data)
        if tag!=b'DM3A' or size!=(w,h) or len(self.data)!=32+24*n+12*self.nfaces:
            raise ValueError(f'Invalid model {key}/{slot}')
        verts=struct.iter_unpack('<6f',memoryview(self.data)[32:32+24*n])
        self.depth=max(v[2]-v[5] for v in verts)

    def draw(self,texture,output,rig,frame,gaze=0.,vertical=0.):
        if texture.size!=self.size or texture.mode!='RGBa':raise ValueError('Incorrect model texture')
        width,height=output
        img=QImage(width,height,QImage.Format_RGBA8888_Premultiplied)
        if img.isNull():raise ValueError('Invalid render dimensions')
        yaw=max(-1.,min(1.,rig.yaw));pitch=max(-1.,min(1.,rig.pitch))
        contact=frame.touch if frame.zone in ('crown','cheek') else 0.
        shrug=frame.touch if frame.zone=='shoulder' else 0.
        args=(c.c_float*10)(yaw,pitch,.009*rig.tilt+.013*yaw,
                           .155*(rig.hair-yaw)+.015*sin(rig.clock*1.5),.025*sin(rig.breath),
                           contact*.13,shrug*.18,frame.side,gaze*.058,vertical*.037)
        pixels=texture.tobytes()
        code=_draw(self.data,len(self.data),pixels,len(pixels),int(img.bits()),img.byteCount(),width,height,args)
        if code:raise ValueError(f'Model projection failed: {code}')
        return img
