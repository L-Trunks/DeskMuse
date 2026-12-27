"""Desk coordinates are source-art pixels. Use the same projected switch for light and contact."""
from math import exp, sin, pi, sqrt, dist
from pet import Frame

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QLinearGradient, QRadialGradient
from keylight import CAPS, Lights, SURFACES, mouse_light


def clamp(x, limit):
    return min(limit,max(-limit,x))


def desktop_position(area, point):
    def axis(value, origin, extent):
        if extent <= 1:
            return 0.
        return clamp(2*(value-origin)/(extent-1)-1,1.)
    return axis(point.x(),area.left(),area.width()), axis(point.y(),area.top(),area.height())


def elbow(shoulder, wrist, side):
    # Intersection of equal-radius reach spheres. Project the pole onto the elbow circle.
    length = max(1e-6,dist(wrist,shoulder))
    axis = [(b-a)/length for a,b in zip(shoulder,wrist)]
    pole = (side*.82,.77,-.63)
    dot = sum(a*b for a,b in zip(axis,pole))
    normal = [v-dot*u for v,u in zip(pole,axis)]
    radius = sqrt(max(18**2, 108**2-(length/2)**2))
    k = radius / max(.001,sqrt(sum(v*v for v in normal)))
    return tuple((a+b)*.5+k*n for a,b,n in zip(shoulder,wrist,normal))


def arc(start, end, t, lift):
    if t>=1:return end
    blend=t*t*(3-2*t)
    x,y=(a+(b-a)*blend for a,b in zip(start,end))
    return x,y-lift*sin(pi*t)


class Stroke:
    def __init__(self, home):
        self.began=-10.
        self.takeoff=self.target=self.point=home

    def press(self, target, now):
        self.began=now
        self.takeoff,self.target=self.point,target

    def sample(self, now, home):
        age=max(0,now-self.began)
        if age < .084:
            self.point=arc(self.takeoff,self.target,age/.084,12)
        elif age < .135:
            self.point=self.target
        else:
            self.point=arc(self.target,home,(age-.135)/.18,4)
        return self.point


class Hands:
    MODES={'auto':'自动切换','game':'游戏 · 一手握鼠','type':'打字 · 双手键盘'}
    # Screen left is the character's right hand. These are fingertip anchors, not palm centres.
    keyboard=((201,254),(256,254))

    def __init__(self, key, mode='auto'):
        self.key = key
        l,r,t,_,self.mx,self.my = SURFACES[key]
        self.home = ((self.mx,self.my),(l+.83*(r-l),t+17))
        self.mode=mode
        self.reset()

    def reset(self):
        self.dual=self.mode=='type'
        self.transfer=0.
        self.tips=list(self.keyboard if self.dual else self.home)
        self.strokes=[Stroke(self.keyboard[0]),Stroke(self.tips[1])]
        self.mouse_until = self.click_until = self.mouse_mix = 0.
        self.offset = self.aim = (0.,0.)
        self.last_event=self.last_beat=self.last_motion=-10.
        self.beat=self.run=self.fast_edges=0
        self.active = False
        self.last_click = ''

    @property
    def target(self):
        return self.strokes[1].target

    @property
    def released(self):
        return self.dual or self.transfer>0

    def _switch(self, dual, now):
        if self.dual==dual:return
        self.dual=dual
        self.departure=tuple(self.tips)
        self.changed=now
        self.transfer=.14 if dual else .115
        self.strokes[0]=Stroke(self.keyboard[0])
        self.active=True

    def set_mode(self, mode, now):
        if mode not in self.MODES:raise ValueError('Unknown hand mode')
        self.mode=mode
        self.run=0
        self._switch(mode=='type',now)

    @staticmethod
    def project(u,v):
        return 20*clamp(u,1),12*clamp(v,1)

    def place(self,u,v):
        if self.released:return
        self.offset = self.aim = self.project(u,v)
        self.tips[0] = (self.mx+self.offset[0],self.my+self.offset[1])

    def track(self,u,v,now,kind='move'):
        goal=self.project(u,v)
        # Compare against the parked mouse, so a slow deliberate movement still accumulates.
        if self.dual and kind=='move' and dist(goal,self.aim)<.28:return
        self.mouse_use(now)
        if self.mode=='type':return
        self.mouse_until = now+.22
        if kind in ('click','wheel'):
            self.click_until=now+.18
            self.last_click=kind
        self.aim = goal
        self.active = True

    def mouse_use(self,now):
        self.last_motion=now
        self.run=0
        if self.mode=='auto':self._switch(False,now)

    def pointer(self,dx,dy,now,kind='move'):
        self.track(dx/150,dy/100,now,kind)

    def strike(self, now, position=None):
        if position is not None and position not in CAPS:return
        gap=now-self.last_event
        self.last_event=now
        self.fast_edges=min(4,self.fast_edges+1) if gap<.045 else 0
        elapsed=now-self.last_beat
        # Anonymous input includes releases and OS key repeat. Count spaced beats, not raw edges.
        if position is None and elapsed<.09:return
        if elapsed>=.09:
            self.run=self.run+1 if elapsed<=.39 else 1
            if position is None and self.fast_edges>=4:self.run=0
            self.last_beat=now
            if self.mode=='auto' and self.run>=5 and now-self.last_motion>=.65:
                self._switch(True,now)
        self.beat+=1
        side=1
        if position is None:
            if self.dual:
                side=self.beat%2
                x=(200,209,215,203)[self.beat//2%4] if not side else (245,254,261,250)[self.beat//2%4]
                target=x,253+self.beat%3*4
            else:
                target=((259,251),(255,256),(248,252),(254,251),(244,256))[self.beat%5]
        else:
            c=Lights.rect(self.key,position).center()
            target=c.x(),c.y()
            if self.dual:side=int(c.x()>=233)
        # A reach can outlast a tap. Keep that key depressed until the hand actually arrives.
        if side==0 and self.transfer:
            now=max(now,self.changed+self.transfer-.084)
        self.strokes[side].press(target,now)
        self.active=True

    def advance(self, now, dt):
        if not self.active:return
        dt = min(.08,max(.001,dt))
        self.mouse_mix += (float(now<self.mouse_until)-self.mouse_mix)*(1-exp(-dt*24))
        self.offset=tuple(b+(a-b)*exp(-dt*68) for a,b in zip(self.offset,self.aim))
        pad=(self.mx+self.offset[0],self.my+self.offset[1])
        self.tips[0]=self.strokes[0].sample(now,self.keyboard[0]) if self.dual else pad
        self.tips[1]=self.strokes[1].sample(now,(self.keyboard if self.dual else self.home)[1])
        if self.transfer:
            t=max(0,(now-self.changed)/self.transfer)
            self.tips[0]=arc(self.departure[0],self.tips[0],t,16)
            if self.strokes[1].began<self.changed:
                self.tips[1]=arc(self.departure[1],self.tips[1],t,4)
            if t>=1:self.transfer=0.
        self.active=bool(self.transfer or any(now-s.began<.315 for s in self.strokes)
                         or now<self.mouse_until or self.mouse_mix>.004)
        if not self.active:
            self.mouse_mix=0.
            self.place(self.aim[0]/20,self.aim[1]/12)


class Table:
    def __init__(self, key):
        self.key=key
        self.keyboard=self.keybed()
        self.surface=self.make_surface()

    def make_surface(self):
        img=QImage(620,600,QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p=QPainter(img);p.scale(2,2);p.setRenderHint(QPainter.Antialiasing)
        dark=self.key in ('10','16','06','18','15')
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#181321' if dark else '#593237'))
        p.drawRoundedRect(QRectF(4,274,302,19),5,5)
        shape=QPainterPath();shape.moveTo(24,219);shape.lineTo(286,219)
        shape.quadTo(290,219,291,223);shape.lineTo(306,279)
        shape.quadTo(307,285,301,285);shape.lineTo(9,285)
        shape.quadTo(3,285,4,279);shape.lineTo(19,223);shape.quadTo(20,219,24,219)
        material=QLinearGradient(0,219,0,285)
        for v,c in zip((0,.3,.95,1),('#353342','#514d61','#302d3d','#837387') if dark else ('#996556','#c28a71','#905947','#e2b390')):
            material.setColorAt(v,QColor(c))
        p.fillPath(shape,material)
        p.setPen(QPen(QColor(255,255,255,45),.7));p.drawLine(14,282,296,282)
        p.setBrush(QColor('#252236' if dark else '#69464d'))
        p.drawRoundedRect(QRectF(28,233,94,50),7,7)
        p.setPen(Qt.NoPen);p.setBrush(QColor(25,15,30,118))
        l,r,t,b,_,_=SURFACES[self.key]
        p.drawRoundedRect(QRectF(l-4,t,r-l+10,b-t+7),5,5)
        p.drawImage(QRectF(l-5,t-5,r-l+10,b-t+10),self.keyboard)
        p.end()
        return img

    def keybed(self):
        l,r,t,b,_,_=SURFACES[self.key]
        board=QImage((r-l+10)*4,(b-t+10)*4,QImage.Format_ARGB32_Premultiplied)
        board.fill(Qt.transparent)
        p=QPainter(board);p.scale(4,4);p.translate(5-l,5-t)
        p.setRenderHint(QPainter.Antialiasing)
        pale=self.key in ('13','09','05')
        base=QColor('#8b6862' if pale else '#171421')
        p.setBrush(base);p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(l-3,t-1,r-l+6,b-t+5),2,2)
        p.setBrush(QColor('#f7e8d9' if pale else '#a580cf' if self.key=='10' else '#426777' if self.key=='16' else '#6d586a'))
        for key in CAPS:
            cap=Lights.rect(self.key,key).adjusted(.33,.2,-.33,-.2)
            if key==57:
                p.setPen(QPen(QColor('#834d57' if pale else '#dac1e6'),.45))
                p.drawRoundedRect(cap,.8,.8)
                p.setPen(Qt.NoPen)
            else:
                p.drawRoundedRect(cap,.52,.52)
            p.fillRect(QRectF(cap.x()+.3,cap.y(),cap.width()-.6,.55),QColor(255,255,255,106))
            p.fillRect(QRectF(cap.x()+.3,cap.bottom()-.75,cap.width()-.6,.75),QColor(13,7,24,90))
        p.end()
        return board

    def closest_key(self,x,y):
        # Clicking a drawn key is a local gesture only, never an input to the OS.
        return min(CAPS,key=lambda k:(Lights.rect(self.key,k).center()-QPointF(x,y)).manhattanLength())

    def parked_mouse(self,p,hands):
        p.save();p.setRenderHint(QPainter.Antialiasing)
        p.translate(hands.mx+hands.offset[0],hands.my+hands.offset[1])
        p.setPen(Qt.NoPen);p.setBrush(QColor(16,11,18,130))
        p.drawEllipse(QRectF(-17,-7,35,27))
        shell=QRadialGradient(-5,-9,30)
        shell.setColorAt(0,QColor('#77717a'));shell.setColorAt(.68,QColor('#3b3942'));shell.setColorAt(1,QColor('#19171d'))
        p.setPen(QPen(QColor('#15121c'),1.2));p.setBrush(shell)
        p.drawRoundedRect(QRectF(-14,-17,28,34),12,11)
        p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor('#b5acbd'),.65))
        p.drawArc(QRectF(-12,-15,24,29),60*16,88*16)
        p.setPen(QPen(QColor('#15121c'),.95));p.drawLine(0,-1,0,17)
        p.drawArc(QRectF(-14,-7,28,10),185*16,170*16)
        p.setBrush(QColor('#292630'));p.drawRoundedRect(QRectF(-2,3,4,8),1.6,1.6)
        p.setPen(QPen(QColor('#b1a4b7'),.85));p.drawLine(-1,5,-1,8)
        p.restore()

    def desk(self,p,hands):
        p.drawImage(QRectF(0,0,310,300),self.surface)
        if hands.released:self.parked_mouse(p,hands)
        p.save();p.setPen(Qt.NoPen)
        for i,(x,y) in enumerate(hands.tips):
            center=QPointF(x+1,y+1 if i or hands.released else y+6)
            shade=QRadialGradient(center,28)
            shade.setColorAt(0,QColor(18,9,19,140 if not i else 115))
            shade.setColorAt(1,QColor(18,9,19,0))
            p.setBrush(shade);p.drawEllipse(center,29,12)
        p.restore()

    def accents(self,p,hands,lights,now):
        if now<hands.click_until:
            p.save();p.translate(*hands.offset)
            mouse_light(p,self.key,Frame(icon=hands.last_click,opacity=min(1,(hands.click_until-now)*11)))
            p.restore()
        if lights and lights.enabled:
            lights.draw(p,self.key,now)
