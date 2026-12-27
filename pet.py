"""Short-lived animation cues. Times are monotonic seconds, positions are Qt logical pixels."""
from dataclasses import dataclass
import math

from PyQt5.QtCore import QPoint, QRectF, Qt
from PyQt5.QtGui import QColor, QPainterPath, QPen


def bounded(area, size, point):
    return QPoint(max(area.left(), min(point.x(), area.right()+1-size.width())),
                  max(area.top(), min(point.y(), area.bottom()+1-size.height())))


def follow_target(area, size, point):
    gap = 48
    x = point.x() + gap
    if x + size.width() > area.right():
        x = point.x() - size.width() - gap
    return bounded(area, size, QPoint(x, point.y() - size.height()//2))


@dataclass
class Frame:
    mood: str = '平静'
    icon: str = ''
    beat: int = 0
    lift: float = 0
    tilt: float = 0
    squash: float = 0
    opacity: float = 1
    down: float = 0
    zone: str = ''
    touch: float = 0
    side: int = 1
    age: float = .35


class Reactions:
    durations = {'hold': math.inf, 'pat': 1.55, 'poke': 1.1, 'drag': math.inf, 'land': .62,
                 'click': .52, 'typing': .95, 'wake': .9, 'hover': .85, 'wheel': .6}
    direct = {'hold', 'pat', 'poke', 'drag', 'land'}

    def __init__(self, now):
        self.last = self.start = self.typing_since = self.beat_time = now
        self.action = ''
        self.beat = 0
        self.zone = ''
        self.side = 1
        self.end_speech()

    def end_speech(self):
        self.reply_zone='';self.reply_start=self.reply_end=-1.

    def speak(self,zone,now,length):
        self.reply_zone=zone;self.reply_start=now;self.reply_end=now+length+.65

    def follow_face(self,now):
        t=now-self.reply_start
        zone=self.reply_zone
        if not zone or t<0 or now>=self.reply_end:return None
        # The initial whole-body gesture gives way to an animated face, not another pose swap.
        middle,settle={
            'arm':('笑弯眼','浅笑'),'hand':('开心','得意'),'chest':('害羞','浅笑'),
            'waist':('笑弯眼','开心'),'cheek':('害羞','得意'),'crown':('开心','浅笑'),
            'eyes':('好奇','浅笑'),'shoulder':('开心','得意'),'leg':('好奇','开心'),
            'feet':('惊讶','得意'),'drag':('惊讶','好奇'),'land':('笑弯眼','得意'),
            'keyboard':('得意','浅笑'),'mouse':('好奇','开心')}.get(zone,('开心','浅笑'))
        t0=min(1.65,(self.reply_end-self.reply_start)*.62)
        mood=middle if t<t0 else settle
        strength=min(1.,(self.reply_end-now)/.55)
        nod=self.side*strength*(3.1*math.sin(4.1*t)+1.7*math.sin(7.5*t))
        return Frame(mood,'reply',tilt=nod,side=self.side,opacity=strength,age=t if t<t0 else t-t0)

    def touch(self, zone, side, now):
        kind = 'pat' if zone in ('crown','eyes','cheek') else 'poke'
        self.react(kind,now)
        self.zone, self.side = zone,side
        self.speak(zone,now,1.30)

    def react(self, kind, now):
        asleep = now - self.last >= 60
        self.last = now
        if kind == 'move':
            if not asleep:
                return
            kind = 'wake'
        current = self.action if now-self.start < self.durations.get(self.action, 0) else ''
        if current == 'drag' and kind != 'land':
            return
        if current in self.direct and kind not in self.direct:
            return
        if kind == 'hover' and current:
            return
        if kind == 'typing' and current != kind:
            self.typing_since = now
        if kind == 'typing' and (current != kind or now-self.beat_time >= .085):
            self.beat ^= 1
            self.beat_time = now
        if current == kind and kind in ('click', 'wheel') and now-self.start < .16:
            return
        if kind in self.direct:self.end_speech()
        self.zone = ''
        self.action, self.start = kind, now

    def frame(self, now, mood='平静', speaking=False):
        if speaking or mood != '平静':
            return Frame(mood)
        t = max(0., now-self.start)
        k = self.action
        duration = self.durations.get(k, 0)
        if t>=duration or k not in self.direct:
            follow=self.follow_face(now)
            if follow:return follow
        if t >= duration:
            idle = now-self.last
            if idle >= 60:
                return Frame('困倦', 'sleep', tilt=5+math.sin(now*1.6), squash=.025)
            if idle >= 38:
                return Frame('犯困', tilt=2+2*math.sin(now*1.8))
            if idle > 8 and idle % 13 < .85:
                return Frame('浅笑', tilt=3*math.sin(idle%13*3.7), age=idle%13)
            return Frame()
        pulse = math.sin(math.pi*t/duration)
        f = Frame(icon=k, beat=self.beat, age=t, opacity=min(1., (duration-t)*5))
        if k == 'typing':
            f.mood = '专注'
            f.down = min(f.opacity, (now-self.typing_since)*6)
            f.lift = 2.8*math.exp(-12*(now-self.beat_time))
            f.tilt = (1 if self.beat else -1)*f.lift
        elif k == 'hold':
            f.icon, f.mood = 'pat', '害羞'
            f.tilt = -5*math.sin(t*3.8)
            f.squash = .024*(1-math.cos(t*6))
        elif k == 'pat':
            f.mood = '害羞' if t < .95 else '开心'
            f.tilt = -6*pulse
            f.squash = .04*math.sin(t*7)*pulse
        elif k == 'drag':
            f.mood, f.tilt, f.squash = '惊讶', math.sin(t*8)*5, -.025
        elif k == 'land':
            f.squash = .09*math.sin(t*16)*math.exp(-5*t)
            f.mood = '得意'
        elif k == 'wheel':
            f.tilt = -4*pulse
            f.mood = '专注'
        else:
            f.mood = {'poke': '惊讶' if t < .4 else '开心', 'hover': '好奇',
                      'wake': '开心', 'click': '得意'}[k]
            f.lift = (10 if k == 'poke' else 5)*pulse**2
            f.tilt = 4*pulse
        if self.zone:
            f.zone,f.side,f.touch = self.zone,self.side,pulse
            f.lift = 0
            if self.zone=='eyes':
                f.mood='眨眼';f.tilt=self.side*4*pulse
            elif self.zone=='cheek':
                f.mood='害羞';f.tilt=-self.side*7*pulse
            elif self.zone=='shoulder':
                f.tilt=self.side*7*pulse;f.mood='惊讶' if t<.3 else '开心'
            elif self.zone=='arm':
                f.mood='好奇' if t<.32 else '笑弯眼';f.tilt=-self.side*7*pulse;f.lift=2*pulse
            elif self.zone=='chest':
                f.mood='惊讶' if t<.24 else '害羞';f.tilt=self.side*4*pulse
            elif self.zone=='waist':
                f.mood='笑弯眼';f.tilt=-self.side*9*pulse;f.lift=3*pulse
            elif self.zone=='leg':
                f.mood='好奇';f.lift=4*pulse;f.tilt=self.side*3*pulse
            elif self.zone=='hand':
                f.mood='开心';f.tilt=3*pulse
            elif self.zone=='feet':
                f.lift=7*pulse;f.mood='惊讶'
            elif self.zone in ('keyboard','mouse'):
                f.tilt=self.side*4*pulse;f.mood=('惊讶' if self.zone=='mouse' else '好奇') if t<.4 else '得意'
        return f


def draw_cue(p, frame, t, accent):
    """Icons use a 180 × 248 stage, independent of OS emoji support."""
    k = frame.icon
    if not k:
        return
    p.save()
    p.setOpacity(frame.opacity)
    p.setPen(Qt.NoPen)
    ink, cream = QColor('#30233f'), QColor('#fff7e7')
    if k == 'typing':
        p.translate(90, 222-frame.lift)
        p.rotate(frame.tilt)
        p.setBrush(ink)
        p.drawRoundedRect(QRectF(-37, -15, 74, 32), 8, 8)
        p.setBrush(cream)
        p.drawRoundedRect(QRectF(-35, -14, 70, 27), 7, 7)
        for row in range(2):
            for i in range(7):
                active = (row, i) == ((1, 4) if frame.beat else (0, 2))
                p.setBrush(accent if active else ink)
                p.drawRoundedRect(QRectF(-31+i*9, -10+row*8+int(active)*2, 7, 6), 1.5, 1.5)
        p.setBrush(accent)
        p.drawRoundedRect(QRectF(-15, 6, 30, 4), 2, 2)
        for side in (-1, 1):
            p.setPen(QPen(ink, 1.6))
            p.setBrush(cream)
            y = -13 if (side > 0) == bool(frame.beat) else -21
            p.drawEllipse(QRectF(side*18-8, y-6, 16, 12))
            p.setPen(QPen(accent, 1.4, Qt.SolidLine, Qt.RoundCap))
            for toe in (-2, 2):
                p.drawLine(side*18+toe, y+2, side*18+toe, y+4)
    else:
        p.translate(149, 34+math.sin(t*4)*2-frame.lift)
        if k in ('pat', 'hover'):
            heart = QPainterPath()
            heart.moveTo(0, 12)
            heart.cubicTo(-29, -6, -9, -20, 0, -8)
            heart.cubicTo(9, -20, 29, -6, 0, 12)
            p.setPen(QPen(cream, 2))
            p.setBrush(QColor('#fa547c'))
            p.drawPath(heart)
        elif k in ('sleep', 'drag', 'poke', 'wheel'):
            p.setBrush(ink)
            p.setPen(QPen(cream, 1.5))
            p.drawEllipse(QRectF(-16, -16, 32, 32))
            p.setPen(QPen(cream, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if k == 'sleep':
                for x, y, size in [(-10, -5, 10), (4, -8, 6)]:
                    p.drawLine(x, y, x+size, y)
                    p.drawLine(x+size, y, x, y+size)
                    p.drawLine(x, y+size, x+size, y+size)
            elif k == 'wheel':
                p.drawLine(0, -8, 0, 8)
                for side in (-1, 1):
                    p.drawLine(0, side*8, -5, side*3)
                    p.drawLine(0, side*8, 5, side*3)
            else:
                for x in ((-4, 4) if k == 'drag' else (0,)):
                    p.drawLine(x, -8, x, 2)
                    p.drawLine(x, 7, x, 8)
        else:
            for x, y, r in [(0, 0, 13), (-16, 14, 6)]:
                star = QPainterPath()
                star.moveTo(x, y-r)
                for dx, dy in [(1, 0), (0, 1), (-1, 0), (0, -1)]:
                    star.quadTo(x, y, x+dx*r, y+dy*r)
                p.setBrush(QColor('#ffd264'))
                p.setPen(QPen(ink, 1.4))
                p.drawPath(star)
    p.restore()
