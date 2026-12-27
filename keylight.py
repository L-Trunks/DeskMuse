"""Local visual state only: physical positions, not translated characters or an event log."""
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPen, QRadialGradient

# All desks use one 310 x 300 stage: keyboard left/right/top/bottom, then mouse-pad centre.
SURFACES = dict.fromkeys(('13','18','02','08','09','15','10','16','05','06'),
                         (133, 278, 237, 270, 75, 263))


def layout():
    # Set 1 scan positions. E0 distinguishes arrows and the number pad from the main block.
    caps = {}
    def row(y, x, cells):
        for item in cells:
            key, width = item if isinstance(item,tuple) else (item,1)
            caps[key] = (x,y,width,1)
            x += width
    row(0,0,[1]); row(0,2,range(59,63));row(0,6.5,range(63,67));row(0,11,[67,68,87,88])
    row(0,15.5,[0x137,70,0x245])
    row(1.25,0,[41,*range(2,14),(14,2)])
    row(2.25,0,[(15,1.5),*range(16,28),(43,1.5)])
    row(3.25,0,[(58,1.75),*range(30,41),(28,2.25)])
    row(4.25,0,[(42,2.25),*range(44,54),(54,2.75)])
    row(5.25,0,[(k,6.25 if k==57 else 1.25) for k in (29,0x15b,56,57,0x138,0x15c,0x15d,0x11d)])
    for y, keys in [(1.25,[82,71,73]),(2.25,[83,79,81]),(5.25,[75,80,77])]:
        row(y,15.5,[0x100+k for k in keys])
    row(4.25,16.5,[0x148]);row(1.25,19,[69,0x135,55,74])
    row(2.25,19,[71,72,73]);row(3.25,19,[75,76,77]);row(4.25,19,[79,80,81]);row(5.25,19,[(82,2),83])
    caps[78]=(22,2.25,1,2);caps[0x11c]=(22,4.25,1,2)
    return caps


CAPS = layout()


class Lights:
    FADE = .28

    def __init__(self):
        self.enabled = False
        self.active = {}
        self.hands = [0.,0.]

    def clear(self):
        self.enabled = False
        self.active.clear()
        self.hands[:] = [0.,0.]

    def held(self,key,now):
        return self.active.get(key,0)>now+self.FADE

    def press(self, key, down, now):
        if not self.enabled or key not in CAPS:
            return
        if down:
            repeat = self.held(key,now)
            self.active[key] = now+12  # safety timeout if the device disconnects before release
            if repeat:
                return
            x,_,w,_ = CAPS[key]
            side = int(x+w/2>6.25)
            self.hands[side] = now+.14
        elif key in self.active:
            self.active[key] = now+self.FADE

    def verify_holds(self,now,still_down):
        # Releases have at most FADE seconds left. Don't poll them or typical short taps.
        for key,end in self.active.items():
            if self.FADE < end-now < 11.25:
                pressed = still_down(key)
                if pressed is not None:
                    self.active[key] = now+(12 if pressed else self.FADE)

    def level(self,key,now):
        # A very short tap still needs a bright frame at finger contact (84–140 ms).
        remaining = min(1.,max(0.,(self.active.get(key,-1)-now)/self.FADE))
        return 1.-(1.-remaining)**3

    def advance(self,now):
        self.active = {key:end for key,end in self.active.items() if end>now}

    def hand_taps(self,now):
        return tuple(4.4*max(0.,min(1.,(end-now)/.14))**2 for end in self.hands)

    @staticmethod
    def rect(actor,key):
        l,r,t,b,_,_ = SURFACES[actor]
        x,y,w,h = CAPS[key]
        # Face the typist across the desk before applying the perspective taper.
        x,y = 23-x-w,6.25-y-h
        v = (y+h/2)/6.25
        step = (r-l)*(.89+.11*v)/23
        return QRectF((r+l)/2+(x-11.5)*step,t+y*(b-t)/6.25,w*step,h*(b-t)/6.25)

    def draw(self,p,actor,now):
        p.save()
        p.setPen(Qt.NoPen)
        for key in self.active:
            level = self.level(key,now)
            rect = self.rect(actor,key)
            c = rect.center()
            radius = max(10.,min(15.,rect.width()*.94))
            gradient=QRadialGradient(c,radius)
            gradient.setColorAt(0,QColor(18,254,255,255))
            gradient.setColorAt(.5,QColor(0,224,255,208))
            gradient.setColorAt(1,QColor(14,156,255,0))
            p.setOpacity(level)
            p.setBrush(gradient);p.drawEllipse(c,radius,radius*.74)
            p.setBrush(QColor('#004466'))
            p.drawRoundedRect(rect.adjusted(-1.15,-1.15,1.15,1.15),1,1)
            p.setBrush(QColor('#24faff'))
            p.drawRoundedRect(rect.adjusted(-.15,-.15,.15,.15),.65,.65)
            p.setBrush(QColor('#eeffff'))
            p.drawRoundedRect(rect.adjusted(1.6,1.55,-1.6,-1.55),.5,.5)
        p.restore()


def mouse_light(p,actor,frame):
    if frame.icon not in ('click','wheel'):
        return
    x,y = SURFACES[actor][-2:]
    p.save()
    p.setOpacity(frame.opacity)
    p.setPen(QPen(QColor('#fff6c9'),1.5))
    p.setBrush(QColor(253,152,69,205))
    if frame.icon == 'wheel':
        p.drawRoundedRect(QRectF(x-2,y-7,4,9),2,2)
    else:
        p.drawEllipse(QPointF(x-5,y-4),4,3)
    p.restore()
