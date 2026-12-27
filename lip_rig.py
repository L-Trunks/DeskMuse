"""Move the original upper and lower lip edges apart in portrait texture space."""
from math import exp, sqrt
from PIL import Image, ImageDraw
from PyQt5.QtGui import QImage

# Offsets sampled along each painting's actual lip seam, left corner through right corner.
SEAMS={
    '13':(3,4,3,3,2,0,-2,-3,-7), '02':(3,3,1,0,0,-2,-3,-3,-5),
    '09':(1,2,1,1,2,0,-1,-2,-4), '10':(1,1,0,0,1,-1,-1,-1,-2),
    '08':(2,3,3,2,3,0,0,0,-3), '16':(-1,0,0,0,2,0,0,0,-1),
    '15':(2,3,3,3,3,2,1,0,-2), '18':(5,7,7,6,7,4,1,-1,-6),
    '05':(-3,-1,-1,0,2,-1,-1,-2,-3), '06':(-1,0,-1,-1,0,-2,-3,-3,-6),
}


class LipRig:
    def __init__(self,info,raw):
        x,y,r=info['mouth'];self.radius=r;self.seam=SEAMS[info['id']]
        self.origin=(x-79,y-44)
        a=raw.copy(*self.origin,158,148).convertToFormat(QImage.Format_RGBA8888_Premultiplied)
        self.skin=Image.frombytes('RGBa',(158,148),a.constBits().asstring(a.byteCount()))
        self.cache={}

    def draw(self,p,opening,form,rounded):
        key=(round(22*opening),round(form*5),round(rounded*7))
        if key==(0,0,0):return
        if key not in self.cache:
            if len(self.cache)>=88:self.cache.pop(next(iter(self.cache)))
            self.cache[key]=self.deform(key[0]/22,key[1]/5,key[2]/7)
        p.drawImage(*self.origin,self.cache[key])

    def deform(self,amount,form,rounded):
        w,h=self.skin.size;r=self.radius;cx,cy=79,44
        gap=amount*(.48+.18*rounded)*r
        scale=1-.31*rounded*amount+.065*form
        def edge(x):
            u=(x-cx)/(r*scale);q=min(4.,max(-4.,4*u));i=min(7,int(q+4));v=q+4-i
            a=self.seam[max(0,i-1)];b=self.seam[i];c=self.seam[i+1];d=self.seam[min(i+2,8)]
            seam=cy+b+.5+.5*v*((c-a)+v*((2*a-5*b+4*c-d)+v*(3*(b-c)+d-a)))
            fade=max(0.,min(1.,(73-abs(x-cx))/(73-r*scale)))
            fade=fade*fade*(3-2*fade)
            src=x+(cx+u*r-x)*fade
            bow=max(0.,1-u*u);lift=form*r*.105*(.24-min(1.,u*u))*fade
            separation=gap*bow**(.91-.28*rounded)
            guide=cy+.5+self.seam[0]+(self.seam[-1]-self.seam[0])*(q+4)/8
            center=seam+lift+amount*.78*fade*(guide+2*bow-seam)
            return src,seam,center-.26*separation,center+.74*separation,fade
        # Pin the boundary to the raw portrait; lip pursing must not drag the nose, chin or neck.
        mesh=[];upper=[];lower=[]
        for x in range(4,w-4):
            a,y,t,b,fade=edge(x+.5)
            top=round(t);bottom=max(top,round(b));jaw=round(88+amount*4*fade)
            for y0,y1,v0,v1,s0,s1 in ((6,top,6,y,x+.5,a),(bottom,jaw,y,88,a,x+.5),(jaw,126,88,126,x+.5,x+.5)):
                mesh.append(((x,y0,x+1,y1),(s0-.5,v0,s1-.5,v1,s1+.5,v1,s0+.5,v0)))
            if abs(x+.5-cx)<=r*scale:
                upper.append((x,t));lower.append((x,b))
        patch=self.skin.copy()
        warped=self.skin.transform((w,h),Image.Transform.MESH,mesh,Image.Resampling.BILINEAR)
        patch.paste(warped.crop((4,6,w-4,126)),(4,6))
        if gap>.4:
            factor=3;size=(w*factor,h*factor);mask=Image.new('L',size);ink=ImageDraw.Draw(mask)
            def points(row,offset=0):return [(round((x+.5)*factor),round((y+offset)*factor)) for x,y in row]
            ink.polygon(points(upper,-.55)+points(lower[::-1],.55),255)
            # Mouth interior and teeth are separate from both original lip edges.
            mouth=Image.new('RGBa',size,(77,31,45,255));d=ImageDraw.Draw(mouth)
            def band(lo,hi,color):
                def line(k):return points([(x,y+(z-y)*k) for (x,y),(_,z) in zip(upper,lower)])
                d.polygon(line(lo)+line(hi)[::-1],color)
            band(.33,.98,(122,46,58,255))
            tongue=[(x,z-(z-y)*max(0.,.42-.49*((x-cx)/(r*scale)+.07)**2)) for (x,y),(_,z) in zip(upper,lower)]
            d.polygon(points(tongue)+points(lower[::-1]),(212,103,110,255))
            teeth=max(0.,min(1.,(gap-2)/6))*(1-.85*rounded)
            if teeth>.05:
                band(.07,.25,tuple(round(u+(v-u)*teeth) for u,v in zip((77,31,45,255),(248,224,210,255))))
            mouth=mouth.resize((w,h),Image.Resampling.LANCZOS)
            mask=mask.resize((w,h),Image.Resampling.LANCZOS)
            patch.paste(mouth,(0,0),mask)
        return QImage(patch.tobytes(),w,h,w*4,QImage.Format_RGBA8888_Premultiplied).copy()


class EyeRig:
    """Independent sclera, iris and two series of eyelid cels in original coordinates."""
    def __init__(self,info,folder):
        self.origin=[(x-56,y-34) for x,y,_,_ in info['eyes']]
        atlas=QImage(str(folder/(info['id']+'-eyes.png')))
        if (atlas.width(),atlas.height())!=(448,884):raise ValueError('眼部贴图不完整')
        self.layers=[[atlas.copy(112*i,68*k,112,68).convertToFormat(QImage.Format_ARGB32_Premultiplied)
                      for i in range(4)] for k in range(13)]

    def draw(self,p,index,shut,happy,gaze,vertical):
        x,y=self.origin[index];step=max(0,min(11,round(shut*11)))
        dx=round(6.5*max(-1,min(1,gaze)));dy=round(2.8*max(-1,min(1,vertical)))
        if not step and not dx and not dy:return
        p.drawImage(x,y,self.layers[0][index+2])
        if step<11:p.drawImage(x+dx,y+dy,self.layers[0][index])
        p.drawImage(x,y,self.layers[step+1][index+2*int(happy)])


class SpeechMotion:
    """A short-time energy envelope and two spectral bands, not a phoneme recognizer."""
    def __init__(self):
        self.opening=self.rounded=self.spread=self.emphasis=0.
        self.level=0.;self.peak=4200.

    def step(self,pcm,dt):
        dt=max(.001,min(.1,dt));energy=dark=bright=0.;low=mid=0.
        samples=memoryview(pcm).cast('h')
        # At 16 kHz these one-pole filters split voicing, vowels and sibilants.
        for value in samples:
            low+=.20*(value-low);mid+=.51*(value-mid)
            energy+=value*value;dark+=low*low;bright+=(value-mid)**2
        rms=sqrt(energy/max(1,len(samples)))
        self.peak=max(2150.,rms,self.peak*exp(-dt*.54))
        level=min(1.,max(0.,rms-115)/self.peak)**.70
        bass=dark/max(1.,energy);hiss=max(0.,min(1.,(bright/max(1.,energy)-.092)*3.55))
        roundness=max(0.,min(1.,(bass-.18)*2.35))
        def approach(a,b,rate):return a+(b-a)*(1-exp(-dt*rate))
        # The jaw follows the syllable, while lip shaping anticipates it slightly.
        gap=level*(.96-.70*hiss)
        self.opening=approach(self.opening,gap,44 if gap>self.opening else 33)
        if self.opening<.015:self.opening=0.
        self.rounded=approach(self.rounded,roundness*min(1.,level*3),23)
        self.spread=approach(self.spread,(1.-roundness)*level*(1.-.65*hiss),26)
        onset=min(1.,max(0.,level-self.level)*2.2)
        self.emphasis=approach(self.emphasis,onset,23 if onset>self.emphasis else 5)
        self.level=approach(self.level,level,6)
