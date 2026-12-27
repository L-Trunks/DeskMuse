"""Load the painted arc of each skinned model. No camera zoom, perspective or window movement."""
import ctypes as c
from math import sin, exp
from pathlib import Path
import struct
from PyQt5.QtGui import QImage
from PIL import Image,ImageDraw,ImageFilter

ROOT=Path(__file__).resolve().parent
try:
    _lib=c.CDLL(str(ROOT/'spatial.dll'))
    _layered=hasattr(_lib,'draw_layers')
    _draw=_lib.draw_layers if _layered else getattr(_lib,'draw_rig',_lib.draw_model)
    _draw.argtypes=[c.c_char_p,c.c_size_t,c.c_char_p,c.c_size_t,c.c_void_p,c.c_size_t,c.c_size_t,c.c_size_t,c.POINTER(c.c_float)]
    if _layered:_draw.argtypes+= [c.c_char_p,c.c_size_t]
    _draw.restype=c.c_int
except (OSError,AttributeError):
    _draw=None


# Control splines in eye-span units: hairline, side locks and costume trim.
# Lines are local to each drawing, so the ponytail and the two short bobs do not inherit gown physics.
BINDINGS={
    '13':(-.03,2.78,[(0,2.13,.26),(.02,3.72,.52)]),
    '02':(-.48,1.82,[(.45,3.54,.50)]),
    '09':(-.08,3.18,[(-1.45,.27,.26),(1.45,.27,.26),(1.08,2.75,.46)]),
    '10':(-.28,1.22,[(0,1.84,.26),(0,3.53,.21)]),
    '08':(-.45,1.68,[(-1.55,3.16,.65),(1.55,3.16,.65)]),
    '16':(.15,1.16,[(-.80,1.71,.37),(.80,1.71,.37)]),
    '15':(-.09,3.67,[(-1.36,.42,.24),(1.36,.42,.24)]),
    '18':(-.05,3.08,[(0,2.0,.32),(1.01,3.53,.48)]),
    '05':(-.55,1.06,[(-1.03,.74,.24),(1.06,.74,.24),(1.12,3.53,.57)]),
    '06':(-.30,2.91,[(-1.12,.81,.27),(1.12,.81,.27),(0,2.32,.36)])}


def binding(data,key,slot):
    _,w,h,n,_,cx,cy,span=struct.unpack_from('<4s4I3f',data)
    split,length,trim=BINDINGS[key]
    # Rasterize masks only at bind time, then send one compact weight per vertex.
    size=(w,h);channels=[Image.new('L',size) for _ in range(4)]
    def stroke(index,points,width,gain=255):
        ImageDraw.Draw(channels[index]).line([(round(cx+x*span),round(cy+y*span)) for x,y in points],gain,max(1,round(width*span)),joint='curve')
    for side in (-1,1):
        tip=split+side*.25
        stroke(0,[(split+side*.6,-1.54),(split+side*.42,-.91),(tip,-.38)],.48,175)
        stroke(0,[(side*1.24,-1.46),(side*1.06,-.55),(side*.94,.12)],.32)
        end=min(length,1.65) if slot==9 else length
        if key in ('02','08') and side!=(1 if key=='02' else -1):end=.84
        if slot==0:end=min(end,1.27)
        stroke(1,[(side*1.29,-.45),(side*1.26,.43),(side*1.56,end)],.59)
        if end>2:stroke(1,[(side*1.35,.65),(side*1.95,1.76),(side*2.42,end)],.66,190)
        if slot!=10:
            stroke(2,[(side*2.08,2.50),(side*.95,3.20),(0,3.47)],.81)
            stroke(2,[(side*1.79,2.35),(side*1.77,3.45)],.46,186)
    for x,y,r in trim:
        if slot==10 and y>1:continue
        ImageDraw.Draw(channels[3]).ellipse((cx+(x-r)*span,cy+(y-r)*span,cx+(x+r)*span,cy+(y+r)*span),255)
    field=Image.merge('RGBA',[im.filter(ImageFilter.GaussianBlur(span*radius)) for im,radius in zip(channels,(.14,.22,.24,.14))]).load()
    weights=bytearray()
    for x,y,*_ in struct.iter_unpack('<6f',memoryview(data)[32:32+24*n]):
        weights.extend(field[min(w-1,max(0,int(x))),min(h-1,max(0,int(y)))])
    return bytes(weights)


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
        self.weights=binding(self.data,key,slot)

    @classmethod
    def portrait(cls,info):
        # Ellipsoidal cranium, small nose relief, receding hair and a separate torso.
        # A finer grid over the face keeps interpolation stable at the eyelids.
        (x1,y1,*_),(x2,y2,*_)=info['eyes'];cx=(x1+x2)/2;cy=(y1+y2)/2;sep=x2-x1
        xs=sorted(set(range(0,865,24))|set(range(222,654,8)))
        ys=sorted(set(range(0,1537,24))|set(range(int(cy)-216,int(cy)+240,8)))
        cols=len(xs);n=cols*len(ys);faces=2*(cols-1)*(len(ys)-1)
        mesh=bytearray(struct.pack('<4s4I3f',b'DM3A',864,1536,n,faces,cx,cy,sep))
        for y in ys:
            for x in xs:
                u=(x-cx)/sep;v=(y-cy)/sep
                rad=(u/1.34)**2+((v+.29)/1.62)**2
                fade=min(1.,max(0.,(1.68-rad)*1.14));neck=min(1.,max(0.,(1.72-v)/.78))
                weight=fade*neck
                z=sep*(.92*exp(-rad*1.24)+.17*exp(-u*u*18-(v-.25)**2*22)+.30*exp(-u*u*.33-(v-2.85)**2*.8))
                hair=max(0.,1-weight)*min(1.,max(0.,(2.7-v)/1.9))*min(1.,abs(u))
                mesh.extend(struct.pack('<6f',x,y,z,weight,hair,0))
        for row in range(len(ys)-1):
            for i in range(row*cols,(row+1)*cols-1):
                mesh.extend(struct.pack('<6I',i,i+1,i+cols,i+1,i+cols+1,i+cols))
        model=cls.__new__(cls);model.slot=20;model.size=(864,1536);model.span=sep;model.nfaces=faces
        model.data=bytes(mesh);model.native=_draw is not None
        model.weights=binding(model.data,info['id'],20)
        return model

    def draw(self,texture,output,rig,frame,gaze=0.,vertical=0.):
        if isinstance(texture,QImage):
            if (texture.width(),texture.height())!=self.size or texture.format()!=QImage.Format_RGBA8888_Premultiplied:raise ValueError('Incorrect portrait texture')
            pixels=c.cast(int(texture.constBits()),c.c_char_p);size=texture.byteCount()
        else:
            if texture.size!=self.size or texture.mode!='RGBa':raise ValueError('Incorrect model texture')
            pixels=texture.tobytes();size=len(pixels)
        width,height=output
        img=QImage(width,height,QImage.Format_RGBA8888_Premultiplied)
        if img.isNull():raise ValueError('Invalid render dimensions')
        yaw=max(-1.,min(1.,rig.yaw));pitch=max(-1.,min(1.,rig.pitch))
        contact=frame.touch if frame.zone in ('crown','cheek') else 0.
        shrug=frame.touch if frame.zone=='shoulder' else 0.
        smile={'开心':.85,'浅笑':.48,'笑弯眼':1.,'得意':.56,'害羞':.54,'担心':-.4}.get(frame.mood,0.)
        brow={'惊讶':.85,'好奇':.65,'担心':1.,'专注':-.64,'得意':-.29}.get(frame.mood,0.)
        wear=rig.fatigue if not frame.zone else rig.fatigue*.35
        brow=max(-1.,brow-.95*rig.grump)
        slump=wear*(.49+.16*sin(rig.clock*1.3))
        args=(c.c_float*27)(yaw,min(1.,pitch+.12*slump),.009*rig.tilt+.013*yaw-.055*slump,
                           .155*(rig.hair-yaw)+.015*sin(rig.clock*1.5),.025*sin(rig.breath),
                           contact*.13,shrug*.18,frame.side,gaze*.058,vertical*.037,
                           rig.lean,rig.turn,rig.left_load,rig.right_load,rig.accent+slump,
                           rig.jaw if self.slot!=20 else 0.,rig.expression-.4*wear,
                           rig.fringe-yaw,rig.swing-rig.hair,rig.drape-rig.turn,rig.clavicle,rig.recoil,
                           rig.emphasis,min(1.,smile+.38*rig.spread),brow,rig.clock,rig.speech)
        masks=(self.weights,len(self.weights)) if _layered else ()
        code=_draw(self.data,len(self.data),pixels,size,int(img.bits()),img.byteCount(),width,height,args,*masks)
        if code:raise ValueError(f'Model projection failed: {code}')
        return img
