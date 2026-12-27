"""Local face animation in texture space, before projecting the head."""
from math import sin, cos
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ART = Path(__file__).resolve().parent/'art'/'faces'


def pulse(age, start, hold, end, attack=.075):
    u = max(0., min(1., (age-start)/attack, (end-age)/(end-hold)))
    return u*u*(3-2*u)


def gesture(mood, age):
    if mood == '眨眼':
        return pulse(age, 0, .115, .255)
    if mood == '笑弯眼':
        return pulse(age, .06, .67, .94, .14)
    if mood == '开心':
        return pulse(age, .13, .37, .58, .105)
    if mood == '害羞':
        return pulse(age, .08, .52, .83, .14)
    return 0.


def oval(size, box, blur):
    mask=Image.new('L',size)
    ImageDraw.Draw(mask).ellipse(box,255)
    return mask.filter(ImageFilter.GaussianBlur(blur))


class Face:
    def __init__(self,key,slot,marks):
        x1,y1,x2,y2,mx,my=marks
        span=self.span=x2-x1
        cx,cy=(x1+x2)//2,(y1+y2)//2
        self.origin=(cx-span,cy-round(span*.82))
        ox,oy=self.origin
        self.eyes=[(x1-ox,y1-oy),(x2-ox,y2-oy)]
        self.mouth=(mx-ox,my-oy)
        self.size=(2*span,2*span)
        self.box=(ox,oy,ox+2*span,oy+2*span)
        self.layers=[]
        for variant in ('rest','joy','wonder'):
            with Image.open(ART/f'{key}-{9 if slot==9 else 10}-{variant}.png') as raw:
                layer=raw.convert('RGBA').convert('RGBa').resize(self.size,Image.Resampling.LANCZOS)
                if slot==0:
                    # The full figure has less distance between nose and chin than the portrait.
                    y0=round(span*1.12)
                    bottom=layer.crop((0,y0,2*span,2*span))
                    height=round((2*span-y0)*max(.56,(my-oy-y0)/(.39*span)))
                    layer.paste(bottom.resize((2*span,height),Image.Resampling.LANCZOS),(0,y0))
                self.layers.append(layer)
        mask=Image.new('L',self.size);d=ImageDraw.Draw(mask)
        for x,y in self.eyes:
            d.rounded_rectangle((x-.46*span,y-.335*span,x+.46*span,y+.31*span),.23*span,255)
        self.lids=mask.filter(ImageFilter.GaussianBlur(.045*span))
        x,y=self.mouth
        self.lips=oval(self.size,(x-.37*span,y-.20*span,x+.37*span,y+.23*span),.035*span)
        # Restore skin beneath the corners before narrowing a painted mouth. This
        # keeps the resting outline from showing through a round vowel.
        self.underlip=self.layers[0].copy()
        radius=max(4,round(.31*span));height=max(2,round(.105*span))
        top=self.layers[0].crop((x-radius,y-height-1,x+radius,y-height))
        bottom=self.layers[0].crop((x-radius,y+height,x+radius,y+height+1))
        for i in range(height*2):
            self.underlip.paste(Image.blend(top,bottom,(i+.5)/(height*2)),(x-radius,y-height+i))
        self.blush=Image.new('L',self.size);d=ImageDraw.Draw(self.blush)
        for x,y in self.eyes:
            d.ellipse((x-.24*span,y+.20*span,x+.24*span,y+.39*span),135)
        self.blush=self.blush.filter(ImageFilter.GaussianBlur(span*.092))
        circles=Image.new('L',self.size);d=ImageDraw.Draw(circles)
        for x,y in self.eyes:
            d.ellipse((x-.34*span,y+.04*span,x+.34*span,y+.325*span),162)
            d.ellipse((x-.40*span,y-.20*span,x+.40*span,y+.15*span),0)
        self.circles=circles.filter(ImageFilter.GaussianBlur(span*.067))

    def paint(self,source,rig,f,opening):
        t,m=f.age,f.mood
        smile=m in ('开心','害羞','笑弯眼','浅笑','得意')
        lid=gesture(m,t)
        if f.zone=='cheek':lid=pulse(t,.04,.30,.60)
        if f.zone=='arm':lid=pulse(t,.31,.70,.98,.115)
        if f.zone=='shoulder':lid=pulse(t,.34,.60,.89,.12)
        if f.zone=='hand':lid=pulse(t,.09,.55,.82,.1)
        if f.zone=='chest':lid=pulse(t,.28,.68,.99,.15)
        if f.zone=='waist':lid=pulse(t,.06,.74,1.02,.1)
        if f.icon=='reply' and m in ('开心','得意'):
            lid=max(lid,.84*pulse(t,.11,.3,.52,.09))
        if f.zone=='crown':lid=pulse(t,.1,.66,.97,.16)
        if f.icon=='hold':lid=.94+.06*sin(t*4)
        if m=='困倦':lid=1
        if m=='犯困':lid=.47+.21*cos(rig.clock*2.1)
        speech=rig.speech
        shut=max(rig.blink,lid,speech*(.065+.06*(1+sin(4.7*rig.clock))))
        tired=rig.fatigue*(.40 if f.zone or smile else 1.)
        shut=max(shut,.43*tired+.14*rig.grump)
        if not (tired or shut or smile or opening>.035 or m in ('好奇','惊讶','专注','担心','眨眼')):return source
        span=self.span
        patch=source.crop(self.box)
        alpha=patch.getchannel('a')
        rest,joy,wonder=self.layers
        if shut>.01:
            closed=joy if smile and lid>=rig.blink else rest
            if shut<.97:
                # Lower the lash line into the blink, instead of fading a full open iris through it.
                squeezed=patch.copy()
                for x,y in self.eyes:
                    w,h=round(.36*span),round(.22*span)
                    eye=patch.crop((x-w,y-h,x+w,y+h))
                    height=max(1,round(2*h*(1-shut)))
                    top=y-h+round(h*1.54*shut)
                    # Stretch the skin above and below the aperture; the closed lash is a separate pose.
                    for a,b,c,e in ((y-h*2,y-h,y-h*2,top),(y+h,y+2*h,top+height,y+2*h)):
                        skin=patch.crop((x-w,a,x+w,b)).resize((2*w,e-c),Image.Resampling.BILINEAR)
                        squeezed.paste(skin,(x-w,c))
                    squeezed.paste(eye.resize((2*w,height),Image.Resampling.BILINEAR),(x-w,top))
                closed=Image.blend(squeezed,closed,max(0.,(shut-.6)/.4))
                closed=Image.blend(patch,closed,min(1.,shut*3))
            patch.paste(closed,(0,0),self.lids)
        if (m=='惊讶' or m=='好奇' and f.zone and t<.32) and shut<.1:
            patch.paste(wonder,(0,0),self.lids)
        if m in ('好奇','得意') and shut<.1:
            d=ImageDraw.Draw(patch)
            for x,y in self.eyes:
                r=max(.65,span*(.034+.014*sin(11*t)))
                x-=.055*span;y-=.025*span
                d.ellipse((x-r,y-r,x+r,y+r),fill=(255,250,235,255))
        if smile or m=='好奇' or speech>.08:
            heat={'害羞':1.,'笑弯眼':.71,'开心':.56,'浅笑':.36}.get(m,.23)
            if f.zone:heat*=min(1.,f.touch*1.7)
            if f.icon=='reply':heat*=f.opacity
            heat=heat if smile or m=='好奇' else 0.
            heat=min(1.,heat+.20*speech)
            tint=Image.new('RGBa',self.size,(254,92,115,255))
            patch.paste(tint,(0,0),self.blush.point(lambda v:v*heat))
        if rig.fatigue>.01:
            shadow=Image.new('RGBa',self.size,(63,40,84,255))
            patch.paste(shadow,(0,0),self.circles.point(lambda a:a*rig.fatigue))
        x,y=self.mouth
        if rig.grump>.13 and not f.zone and not smile and opening<.035 and speech<=.04:
            m='担心'
        if m in ('惊讶','好奇','担心') and opening<.1 and speech<=.04:
            if m=='担心':
                worried=rest.copy()
                w=max(3,round(.33*span));h=max(3,round(.15*span))
                mouth=rest.crop((x-w,y-h,x+w,y+h)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                worried.paste(mouth,(x-w,y-h));patch.paste(worried,(0,0),self.lips)
            elif m=='惊讶':
                patch.paste(wonder,(0,0),self.lips)
            else:
                h=round(.26*span);new_h=round(h*(.63+.08*sin(8*t)))
                lips=wonder.copy()
                lips.paste(wonder.crop((0,y-h,2*span,y+h)).resize((2*span,2*new_h),Image.Resampling.LANCZOS),(0,y-new_h))
                patch.paste(lips,(0,0),self.lips)
        else:
            amount={'开心':.85,'笑弯眼':1.,'浅笑':.27,'害羞':.2,'得意':.38}.get(m,0.)
            if f.zone=='eyes':amount=pulse(t,.18,.44,.93,.13)*.47
            if f.zone=='crown':amount=.83*f.touch
            if f.zone=='cheek':amount=.26*f.touch
            if opening>.035 or speech>.04:amount=min(1.,opening)
            elif amount:amount*=min(1.,t*7)*(.92+.08*sin(9*t))*f.opacity
            if amount>.01 or speech>.04 or m in ('专注','困倦','犯困'):
                # Jaw motion uses the painted teeth and lip shading, independent of eye closure.
                lips=rest.copy()
                if amount>.06:
                    top=round(y-.17*span);h=round(.42*span)
                    rounded=max(0.,min(1.,rig.rounded)) if opening>.035 else 0.
                    # Use a single projected mouth, not a cross-fade of two sets of lips.
                    # Keep the jaw contour out of the sampled region even for a narrow vowel.
                    radius=max(4,round(.33*span))
                    cut=joy.crop((x-radius,top,x+radius,top+h))
                    half=max(3,round(radius*(1-.33*rounded+.08*rig.spread)))
                    if rounded>.10:lips=self.underlip.copy()
                    height=max(2,round(h*(.18+.72*amount+.09*rounded*amount)))
                    strip=cut.resize((half*2,height),Image.Resampling.LANCZOS)
                    z=top+round((h-height)*.44)
                    edge=max(1,round(span*.027))
                    mask=Image.new('L',strip.size)
                    ImageDraw.Draw(mask).rounded_rectangle((edge,0,2*half-edge,height-1),min(half*.6,height*.37),255)
                    lips.paste(strip,(x-half,z),mask.filter(ImageFilter.GaussianBlur(edge*.72)))
                patch.paste(lips,(0,0),self.lips)
        # Never mix opaque facial paint into premultiplied edges or transparent hair.
        result=source.copy()
        result.paste(patch,self.origin,alpha.point([0]*255+[255]))
        return result
