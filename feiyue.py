"""Pose sprites with a local deformation mesh. Coordinates refer to the uncropped artwork."""
import json
from dataclasses import dataclass
from math import atan2, cos, degrees, exp, pi, sin, tau
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
from hands import Table, elbow as solve_elbow
from mesh3d import Surface
from faces import Face
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

VIEWS = {'full': ('全身', 150, 250), 'work': ('桌前工作', 220, 220), 'head': ('头像', 88, 88)}
POSES = {0: '站好', 1: '转身', 2: '散步', 4: '小跑', 5: '捧脸', 6: '伸懒腰', 7: '打盹', 8: '坐一会儿', 12: '读书', 13: '喝茶', 14: '挥手', 15: '思考', 16: '看电视', 17: '躺下睡觉', 18: '吃饭', 19: '玩掌机', 20: '熬夜托腮'}
ART = Path(__file__).resolve().parent / 'art' / 'poses'
WORK_POSES = json.loads((ART.parent/'desk/anchors.json').read_text('utf8'))


@dataclass
class Rig:
    yaw: float = 0
    pitch: float = 0
    hair: float = 0
    stride: float = 0
    walking: float = 0
    dropped: float = 0
    reach: float = 0
    nod: float = 0
    tilt: float = 0
    facing: int = 1
    running: bool = False
    manual: int = 0
    until: float = 0
    previous: int = -1
    outgoing: int = -1
    transition: float = 0
    changed: float = -10

    breath: float = 0
    clock: float = 0
    blink: float = 0
    next_blink: float = 2.21
    blink_start: float = -1
    yaw_speed: float = 0
    hair_speed: float = 0
    finger_taps: tuple = ()
    released: bool = False
    contacts: tuple = ((75,263),(210.5,248))
    next_glance: float = 3.1
    glance: float = 0
    gaze_target: float = 0

    fatigue: float = 0
    grump: float = 0
    lean: float = 0
    turn: float = 0
    left_load: float = 0
    right_load: float = 0
    accent: float = 0
    jaw: float = 0
    expression: float = 0
    speech: float = 0
    rounded: float = 0
    spread: float = 0
    emphasis: float = 0
    fringe: float = 0
    fringe_speed: float = 0
    drape: float = 0
    drape_speed: float = 0
    swing: float = 0
    swing_speed: float = 0
    clavicle: float = 0
    recoil: float = 0
    recoil_speed: float = 0
    cloth: float = 0
    velocity: float = 0
    walk_cycle: float = 124.  # Two planted steps in 150 x 250 artwork coordinates.
    path_offset: float | None = None
    pivot: float = 0.
    walk_period = 1.10

    def blend_pose(self, slot, t):
        if slot != self.previous:
            self.outgoing,self.previous,self.changed = self.previous,slot,t
            self.transition = .28 if {slot,self.outgoing} & {7,8,16,17,18,19,20} else .15
            if self.outgoing < 0 or slot in (2,4) or self.outgoing in (2,4):
                self.transition = 0
        if not self.transition or t-self.changed >= self.transition:
            self.transition = 0
            return [(slot,1)]
        u = max(0.,(t-self.changed)/self.transition)
        amount = u*u*(3-2*u)
        return [(self.outgoing,1-amount),(slot,amount)]

    def articulate(self,dt,now,hands,opening,rounding=0.):
        dt=max(0.,min(.12,dt))
        def damp(value,target,rate):return target+(value-target)*exp(-dt*rate)
        def impact(stroke):
            age=now-stroke.began
            if age<0 or age>.34:return 0.
            return exp(-((age-.12)/.065)**2)-.45*exp(-((age-.048)/.045)**2)
        left=right=reach=effort=stretch_l=stretch_r=0.
        if hands:
            left,right=map(impact,hands.strokes)
            effort=max(0.,min(1.,1.6-(now-hands.last_beat)*2.4))
            reach=max(0.,min(1.,(hands.tips[0][0]-100)/100)) if hands.released else 0.
            # The clavicle starts to rotate on reach, before the finger reaches its cap.
            def travel(index):
                stroke=hands.strokes[index];age=now-stroke.began
                if not 0<=age<.42:return 0.
                x,y=stroke.target
                dx=(x-hands.keyboard[index][0])*(1 if index==0 else -1)
                return max(-1.,min(1.,dx/35+(254-y)/39))*min(1.,(.42-age)/.25)
            stretch_l,stretch_r=travel(0),travel(1)
        self.left_load=damp(self.left_load,.70*left+.27*reach*effort+.38*stretch_l,21)
        self.right_load=damp(self.right_load,.70*right+.38*stretch_r,21)
        self.clavicle=damp(self.clavicle,(stretch_l-stretch_r)*.58+.27*(left-right),13)
        pressure=(left+right)*.28+.24*(stretch_l+stretch_r)
        self.lean=damp(self.lean,effort*(.48+.30*reach)+pressure,7.6 if effort else 4.8)
        self.turn=damp(self.turn,.24*effort*reach+.37*(self.left_load-self.right_load)+self.clavicle*.60,9.2)
        self.jaw=damp(self.jaw,opening,24)
        self.rounded=damp(self.rounded,rounding,19)
        self.speech=damp(self.speech,min(1.,opening*1.65),9 if opening>self.speech else 4)
        self.expression=damp(self.expression,min(1.,self.speech*.44+self.emphasis*.83+max(0.,opening-self.speech)*.55),12)
        self.accent=damp(self.accent,.32*self.lean+.32*(left+right)+self.speech*(.28*sin(4.1*self.clock)+.21*sin(2.4*self.clock))+.42*self.emphasis+.38*(self.jaw-self.speech),9)

    def pull(self, pixels):
        self.velocity = min(9,max(-9,self.velocity-pixels*.24))

    def advance(self, dt, gaze, vertical, f, distance):
        dt = max(0, min(.09,dt))
        self.clock += dt
        def smooth(value, target, speed):
            return value + (target-value)*(1-exp(-dt*speed))

        def spring(value, speed, target, frequency, damping):
            # Exact damped oscillator step so 12 Hz idle and 60 Hz input share the same feel.
            d = frequency*damping
            w = frequency*(1-damping*damping)**.5
            c, s = cos(w*dt), sin(w*dt)/w
            delta = value-target
            return (target+exp(-d*dt)*(delta*c+(speed+d*delta)*s),
                    exp(-d*dt)*(speed*c-(frequency**2*delta+d*speed)*s))

        if self.clock >= self.next_blink:
            self.blink_start = self.clock
            self.next_blink = self.clock+3.8+1.4*sin(self.clock*1.69)+.6*sin(self.clock*.79)
        age = self.clock-self.blink_start
        self.blink = max(0.,min(1.,age/.074,(.227-age)/.122))
        if self.clock >= self.next_glance:
            self.gaze_target = .32*sin(self.clock*2.17)
            self.next_glance = self.clock+1.8+1.05*sin(self.clock*1.54)
        self.glance = smooth(self.glance, self.gaze_target if not f.icon else 0, 16)
        self.breath += dt*(1.31 if f.icon=='sleep' else 1.73+.21*sin(self.clock*.82)+.26*self.walking)
        self.yaw,self.yaw_speed = spring(self.yaw,self.yaw_speed,gaze*(1-f.down),12,.83)
        self.fringe,self.fringe_speed=spring(self.fringe,self.fringe_speed,self.yaw,16,.76)
        self.hair,self.hair_speed = spring(self.hair,self.hair_speed,self.yaw,9,.58)
        self.swing,self.swing_speed=spring(self.swing,self.swing_speed,self.hair+.15*self.turn,6.8,.61)
        self.drape,self.drape_speed=spring(self.drape,self.drape_speed,self.turn+.26*self.lean,10,.64)
        self.recoil,self.recoil_speed=spring(self.recoil,self.recoil_speed,self.lean+.22*self.accent,12,.72)
        self.cloth,self.velocity = spring(self.cloth,self.velocity,0,10,.43)
        self.pitch = smooth(self.pitch, vertical*(1-f.down)+f.down, 6)
        self.walking = smooth(self.walking, float(distance > 0), 20)
        if distance:
            self.stride = (self.stride + distance*tau/(268 if self.running else self.walk_cycle)) % tau
        elif self.manual in (2,4) or f.zone in ('leg','feet'):
            self.stride = (self.stride + dt*tau/(.59 if self.manual==4 else self.walk_period)) % tau
        self.dropped = smooth(self.dropped, float(f.icon == 'drag'), 14)
        self.reach = smooth(self.reach, f.opacity if f.icon in ('wheel', 'click') else 0, 12)
        self.nod = smooth(self.nod, f.down, 10)
        self.tilt = smooth(self.tilt, f.tilt if f.icon not in ('drag', 'typing') else 0, 12)
        if self.fatigue and not f.zone:
            self.blink=max(self.blink,self.fatigue*.67*max(0.,cos(self.clock*.88))**16)
            self.tilt-=self.fatigue*dt*9

    def slot(self, view, now, idle, frame, moving, speaking):
        if view == 'head':
            return 11 if frame.icon in ('poke', 'drag') or frame.mood == '担心' else 10
        if view == 'work':
            return 9
        if frame.icon == 'reply':
            return 0  # The standing mesh has live eyelids and lip sync; pose sprites do not.
        if frame.icon == 'drag':
            return 6
        if frame.zone and not speaking:
            return {'crown':5,'eyes':0,'cheek':5,'shoulder':6,'arm':14,'hand':14,'chest':5,'waist':15,'leg':2,'feet':2,'body':15}.get(frame.zone,0)
        if frame.icon == 'pat' or frame.mood == '害羞':
            return 5
        if frame.icon in ('land', 'poke') or speaking:
            return 0
        if moving:
            return 4 if self.running else 2
        if now < self.until:
            return self.manual
        if not frame.icon and frame.mood in ('开心', '担心', '困倦', '得意', '惊讶'):
            return {'开心':5, '担心':1, '困倦':7, '得意':8, '惊讶':6}[frame.mood]
        if frame.icon == 'sleep':
            return 7
        if frame.icon == 'wake' or 28 <= idle < 30.2:
            return 6
        if idle >= 40:
            return 8
        return 0


def weight(x, center, radius):
    u = max(0., 1-abs(x-center)/radius)
    return u*u*(3-2*u)


class Puppet:
    def __init__(self, info):
        self.info = info
        folder = ART / info['id']
        self.points = json.loads((folder/'points.json').read_text('utf8'))
        self.images = []
        for slot in range(16):
            with Image.open(folder/f'{slot}.png') as image:
                # Premultiplied channels avoid dark seams around hair and lace during interpolation.
                self.images.append(image.convert('RGBa'))
        self.rest={slot:QImage(str(ART.parent/'rest'/f"{info['id']}-{pose}.png")) for slot,pose in [(16,'tv'),(17,'sleep')]}
        self.routine_images={}
        for slot,name in [(18,'meal'),(19,'game'),(20,'tired')]:
            with Image.open(ART.parent/'routine'/f"{info['id']}-{name}.png") as sprite:
                self.routine_images[slot]=sprite.convert('RGBa')
        self.routine_frame=None
        self.rest_scaled={}
        self.work = WORK_POSES[info['id']]
        self.table = Table(info['id'])
        def load(name):
            with Image.open(ART.parent/'desk'/f"{info['id']}-{name}.png") as texture:
                return texture.convert('RGBa')
        self.plate = load('body')
        # The painted chair stops behind the resting forearm. Continue its edge
        # behind the elbow when the hand crosses the desk, without moving the chair.
        self.chair=None
        if info['id'] in ('13','02','09','05','06','18'):
            left=self.plate.crop((0,234,440,235)).getbbox()[0]
            strip=self.plate.crop((left,232,left+10,249)).resize((10,71),Image.Resampling.BILINEAR)
            backing=Image.new('RGBa',(72,71))
            for row in range(71):
                start=round(14*(row/70)**2)
                backing.paste(strip.crop((0,row,10,row+1)),(start,row))
                backing.paste(strip.crop((7,row,9,row+1)).resize((62-start,1)),(start+10,row))
            self.chair=(left,QImage(backing.tobytes(),72,71,288,QImage.Format_RGBA8888_Premultiplied).copy())
        self.models = {slot:Surface(info['id'],slot,image.size) for slot,image in
                       ((0,self.images[0]),(9,self.plate),(10,self.images[10]))}
        self.arms = [load('grip'), load('typing')]
        # Feather only the overlap with the bodice. The outer sleeve remains opaque.
        seam = self.plate.crop((0,224,440,248)).getchannel('a')
        for y in range(seam.height):
            row=seam.crop((0,y,440,y+1)).point(lambda a:a*(1-y/24)**2)
            for arm in self.arms:
                arm.paste((0,0,0,0),(0,224+y,440,225+y),row)
        self.faces = {tuple(marks): Face(info['id'],slot,marks) for slot,marks in
                      ((0,self.points['0']), (9,self.work['eyes']), (10,self.points['10']))}
        self.grids = {}
        self.sheets = {}
        self.garden = None

    def gait(self, run, phase):
        if run not in self.sheets:
            clip = 'run' if run else 'walk'
            path = ART.parent/'movement'/f"{self.info['id']}-{clip}.png"
            sheet = QImage(str(path))
            if sheet.width()!=1536 or sheet.height()!=1920:
                raise ValueError(f'步态素材缺失: {path.name}')
            self.sheets[run] = sheet
        n = round(phase*48)%48
        return self.sheets[run].copy(n%8*192,n//8*320,192,320)

    def look_plate(self, horizontal, vertical):
        # Slide the painted irises beneath stationary eyelids before turning the head.
        # Per-costume offsets compensate for the different eyelash silhouettes and glasses.
        shapes={
            '13':(-1,-1,8,6),'02':(0,0,7,5),'09':(0,0,6,5),'10':(0,0,6,4),
            '08':(0,0,5,3),'16':(0,-1,6,4),'15':(0,-1,5,4),'18':(0,-1,6,4),
            '05':(-2,-1,5,4),'06':(1,-1,5,4),
        }
        ox,oy,rx,ry=shapes[self.info['id']]
        dx=round(max(-1,min(1,horizontal))*4)
        dy=round(max(-1,min(1,vertical))*min(2,ry*.32))
        if not dx and not dy:return self.plate
        if not hasattr(self,'irises'):
            self.irises=[]
            x1,y1,x2,y2,_,_=self.work['eyes']
            for i,(x,y) in enumerate(((x1,y1),(x2,y2))):
                x+=ox;y+=oy
                bounds=(x-13,y-9,x+14,y+10)
                socket=self.plate.crop(bounds)
                aperture=Image.new('L',socket.size)
                edge=ImageDraw.Draw(aperture)
                outline=[(2,8),(6,10-ry),(13,10-ry),(20,11-ry),(24,10),(20,8+ry),(13,9+ry),(7,8+ry)]
                edge.polygon([(26-u if i else u,v) for u,v in outline],255)
                aperture=aperture.filter(ImageFilter.GaussianBlur(.55))
                iris=Image.new('L',socket.size)
                ImageDraw.Draw(iris).ellipse((13-rx,8-rx,13+rx,9+rx),255)
                iris=iris.filter(ImageFilter.GaussianBlur(.48))
                white=Image.new('RGBa',socket.size)
                for row in range(19):
                    light=int(205+43*min(1,max(0,(row-4)/8)))
                    white.paste((light,light-11,light-8,255),(0,row,27,row+1))
                # Reflected shading at the pupil edge avoids dragging upper lashes/skin inside the sclera.
                colour=socket.copy()
                colour.paste(socket.crop((0,9+ry-1,27,9+ry)).resize((27,5)),(0,9+ry))
                self.irises.append((bounds,colour,aperture,iris,white))
        result=self.plate.copy()
        for bounds,socket,aperture,iris,white in self.irises:
            moved=white.copy()
            moved.paste(socket,(dx,dy),iris)
            result.paste(moved,bounds,aperture)
        return result

    def _typing_layers(self):
        # Keep the original shoulder and use the matching open fingers, not the grip with a mouse painted in.
        def piece(art,box,radius):
            crop=art.crop(box)
            mask=Image.new('L',crop.size)
            ImageDraw.Draw(mask).rounded_rectangle((0,0,crop.width-1,crop.height-1),radius,fill=255)
            part=Image.new('RGBa',crop.size)
            part.paste(crop,(0,0),mask.filter(ImageFilter.GaussianBlur(1.1)))
            return QImage(part.tobytes(),part.width,part.height,part.width*4,QImage.Format_RGBA8888_Premultiplied).copy()
        grip,keys=self.arms
        fingers=keys.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        tx,ty=self.work['tip']
        tx,ty=440-440*tx/750,420*ty/750
        # Inner fabric edges at two heights. The rectangular crops also contain chair backs and side locks.
        edges={
            '13':(274,120,156,317,78,155),'02':(260,114,153,316,84,139),
            '09':(263,120,145,321,79,148),'10':(261,106,142,300,85,130),
            '08':(247,108,134,301,77,120),'16':(253,115,144,299,91,134),
            '15':(267,117,150,316,79,150),'18':(267,128,155,318,78,155),
            '05':(255,119,153,328,80,135),'06':(239,110,147,326,66,124),
        }
        y1,l1,r1,y2,l2,r2=edges[self.info['id']]
        elbow=(l2+r2+l1+r1)//4
        # Fit the sleeve to the upper arm, not the flared cuff. The fabric narrows
        # toward the wrist; only the separate painted cuff retains its full width.
        width={'13':42,'02':37,'09':39,'10':40,'08':36,'16':39,'15':42,'18':43,'05':41,'06':42}[self.info['id']]
        # Fade the lower crop around the elbow so its original squared-off corner
        # and the chair behind the shoulder cannot travel with the forearm.
        patch=grip.crop((0,210,184,316))
        trim=Image.new('L',patch.size);edge=ImageDraw.Draw(trim)
        top_center=(l1+r1)*.5
        edge.polygon([(top_center-17,5),(top_center+23,5),(elbow+24,66),(elbow+20,96),(elbow+7,105),
                      (elbow-12,104),(elbow-23,95),(elbow-25,73)],255)
        upper_art=Image.new('RGBa',patch.size)
        upper_art.paste(patch,(0,0),trim.filter(ImageFilter.GaussianBlur(2)))
        upper=piece(upper_art,(0,0,184,106),16)
        fabric=grip.transform((width,114),Image.Transform.QUAD,
                              (l1,y1,l2,y2,r2,y2,r1,y1),Image.Resampling.BICUBIC)
        mask=Image.new('L',(width,114));brush=ImageDraw.Draw(mask)
        for row in range(114):
            u=row/113
            shape=(1-.22*u+.035*sin(u*pi*2))*min(1.,max(0.,1-((max(0,16-row))/17)**2)**.5)
            inset=(1-shape)*width*.5
            brush.line((inset,row,width-1-inset,row),fill=255)
        tapered=Image.new('RGBa',fabric.size)
        tapered.paste(fabric,(0,0),mask.filter(ImageFilter.GaussianBlur(.8)))
        sleeve=piece(tapered,(0,0,width,114),6)
        cuff=fingers.crop((round(tx)-54,round(ty)-55,round(tx)+40,round(ty)+14))
        cap=Image.new('L',cuff.size);edge=ImageDraw.Draw(cap)
        edge.polygon([(0,36),(12,14),(37,5),(56,10),(69,21),(77,35),(94,42),(94,69),(0,69)],255)
        cut=Image.new('RGBa',cuff.size);cut.paste(cuff,(0,0),cap.filter(ImageFilter.GaussianBlur(1.45)))
        wrist=piece(cut,(0,0,94,69),12)
        return upper,sleeve,wrist,elbow,width

    def _typing_arm(self,p,x,y,output,rig=None):
        if not hasattr(self,'typing_layers'):self.typing_layers=self._typing_layers()
        upper,sleeve,wrist,elbow,width=self.typing_layers
        p.save();p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.scale(output[0]/440,output[1]/420)
        x*=440/310;y*=420/300
        reach=max(0,min(1,(x-elbow)/125))
        shoulder_x=(rig.turn*3.2+rig.lean*1.9) if rig else 0
        shoulder_y=(rig.lean*1.6+rig.left_load*2.9) if rig else 0
        wx,wy=x-12-13*reach,y-31
        # The palm stays on the key. Project the 3-D elbow, then constrain its
        # screen travel to the overlap permitted by this costume's painted sleeve.
        pole=solve_elbow((elbow+14+shoulder_x,213+shoulder_y,0),(wx,wy,72),-1)
        travel=.57 if self.info['id']=='18' else .66
        shift=max(-25,min(52,(pole[0]-elbow)*travel))+shoulder_x*.35
        ey=294+max(-9,min(12,(pole[1]-301)*.56))
        p.save();p.translate(shoulder_x,226+shoulder_y)
        p.scale(1,(ey-226-shoulder_y)/68);p.shear((shift-shoulder_x)/68,0)
        p.drawImage(0,-16,upper);p.restore()
        elbow+=shift
        dx,dy=wx-elbow,wy-ey
        p.save();p.translate(elbow,ey);p.rotate(degrees(atan2(-dx,dy)))
        length=(dx*dx+dy*dy)**.5
        p.drawImage(QRectF(-width*.5,-15,width,length+24),sleeve)
        p.restore()
        p.translate(x,y);p.rotate(max(-13.,min(6.,-degrees(atan2(dx,max(1.,dy)))*.155)))
        p.drawImage(-54,-55,wrist)
        p.restore()

    def _expression(self, source, eyes, rig, frame, opening):
        return self.faces[tuple(eyes)].paint(source,rig,frame,opening)

    def _screen_mesh(self, rig, gaze, vertical, opening, output, frame):
        w,h=self.plate.size
        ow,oh=output
        yaw=max(-1,min(1,rig.yaw));pitch=max(-1,min(1,rig.pitch))
        # The eyes acquire the target first, then ease back as the neck catches up.
        source=self.look_plate(gaze-.41*yaw+.20*rig.glance,vertical-.38*pitch)
        source=self._expression(source,self.work['eyes'],rig,frame,opening)
        if self.models[9].native:
            image=self.models[9].draw(source,output,rig,frame)
        else:
            pixels=source.resize(output,Image.Resampling.BILINEAR).tobytes()
            image=QImage(pixels,ow,oh,ow*4,QImage.Format_RGBA8888_Premultiplied).copy()
        painter=QPainter(image)
        edge=round(oh*219/300)
        painter.setCompositionMode(QPainter.CompositionMode_Clear)
        painter.fillRect(0,edge,ow,oh-edge,Qt.transparent)
        if self.chair:
            left,backing=self.chair
            painter.setCompositionMode(QPainter.CompositionMode_DestinationOver)
            painter.drawImage(QRectF(left*ow/w,234*oh/h,72*ow/w,71*oh/h),backing)
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        for index,name in enumerate(('mouse','tip')):
            x,y=rig.contacts[index]
            if frame.zone in ('arm','hand') and index==int(frame.side>0):
                y-=frame.touch*(8 if frame.zone=='arm' else 13)
                x+=frame.side*frame.touch*3
            if index==0 and rig.released:
                self._typing_arm(painter,x,y,output,rig)
                continue
            point=self.work[name]
            dx=w*(x/310-point[0]/750)
            dy=h*(y/300-point[1]/750)
            # A single cuff-to-fingertip translation, blended out towards the fixed elbow.
            # The grip and mouse remain a single painted layer during normal pointer use.
            start=226
            end=max(start+33,y*h/300-29)
            left=max(0,round((0 if index==0 else 132)*ow/w))
            right=ow if index else round(236*ow/w)
            top=round(220*oh/h)
            rows=[]
            def band(row):
                v=(top+row)*h/oh
                u=min(1,max(0,(v-start)/(end-start)))
                mix=u*u*(3-2*u)
                side=-1 if index==0 else 1
                load=rig.left_load if index==0 else rig.right_load
                upper=max(0.,min(1.,(293-v)/67))
                dx2=(rig.turn*3.2-side*rig.lean*1.9)*upper
                dy2=(rig.lean*1.6+load*2.9)*upper
                return left*w/ow-dx*mix-dx2,right*w/ow-dx*mix-dx2,v-dy*mix-dy2
            previous=band(0)
            for row in range(0,oh-top,5):
                bottom=min(row+5,oh-top)
                lx,rx,ty=previous
                ll,rr,by=band(bottom)
                rows.append(((0,row,right-left,bottom),(lx,ty,ll,by,rr,by,rx,ty)))
                previous=ll,rr,by
            part=self.arms[index].transform((right-left,oh-top),Image.Transform.MESH,rows,Image.Resampling.BILINEAR)
            data=part.tobytes()
            painter.drawImage(left,top,QImage(data,right-left,oh-top,(right-left)*4,QImage.Format_RGBA8888_Premultiplied))
        painter.end()
        return image

    def _grid(self, slot, output):
        if slot in self.grids and self.grids[slot][0] == output:
            return self.grids[slot][1:]
        w,h = self.images[slot].size
        portrait = slot in (10,11)
        face = self.points.get(str(slot)) if slot in (0,10) else None
        desk = self.points['9'] if slot == 9 else None
        xs = set(round(w*i/8) for i in range(9))
        ys = set(round(h*i/15) for i in range(16))
        if desk:
            for x,y in (desk[:2], desk[2:4]):
                xs.update((x-25,x,x+25))
                ys.update((y-25,y,y+10,desk[4]))
        if face:
            sep = face[2]-face[0]
            for x,y in (face[:2],face[2:4]):
                xs.update((x-round(.36*sep), x, x+round(.36*sep)))
                ys.update((y-round(.24*sep), y, y+round(.24*sep)))
                if desk:
                    ys.update((y-2,y+2))
                    xs.update((x-round(.19*sep),x+round(.19*sep)))
            xs.add(face[4]);ys.update((face[5],face[5]+round(.2*sep)))
        xs,ys = sorted(xs),sorted(ys)
        nodes = []
        for y in ys:
            for x in xs:
                u,v = x/w, y/h
                head = weight(v, .36 if portrait else .17, .53 if portrait else .26)
                if desk:
                    head = weight(v,.24,.38)
                flank = min(1,abs(u-.5)*3.2)
                tips = flank*weight(v,.52,.32)
                eyes = mouth = left = right = lid = 0
                if face:
                    eyes = sum(weight(x,a,sep*.36)*weight(y,b,sep*.24) for a,b in (face[:2],face[2:4]))
                    mouth = weight(x,face[4],sep*.37)*weight(y,face[5]+sep*.15,sep*.2)
                if desk and y < max(desk[1],desk[3])+10:
                    left,right = (weight(x,a,38)*weight(y,b,35) for a,b in (desk[:2],desk[2:4]))
                nodes.append((x,y,head,tips,eyes,mouth,left,right,weight(v,.28,.47),weight(v,.9,.30),lid))
        # Map directly to display resolution with a little oversampling, keeping the original rig units.
        xs = [round(x*output[0]/w) for x in xs]
        ys = [round(y*output[1]/h) for y in ys]
        cells = []
        for row,y in enumerate(ys[:-1]):
            for col,x in enumerate(xs[:-1]):
                if x == xs[col+1] or y == ys[row+1]:
                    continue
                j = row*len(xs)+col
                cells.append(((x,y,xs[col+1],ys[row+1]), j, j+len(xs)))
        self.grids[slot] = output,nodes,cells
        return nodes,cells

    def render(self, slot, rig, t, f, gaze, vertical, opening, limit=None, layered=False):
        if slot in self.routine_images:return self.daily_frame(slot,t,limit)
        if slot in self.rest:return self.rest[slot]
        image = self.plate if layered and slot==9 else self.images[slot]
        w,h = image.size
        scale = min(1,limit/h) if limit else 1
        output = (round(w*scale),round(h*scale))
        if slot==9 and layered:
            return self._screen_mesh(rig,gaze,vertical,opening,output,f)
        if slot in (0,10) and self.models[slot].native:
            source=self._expression(image,self.points[str(slot)],rig,f,opening)
            return self.models[slot].draw(source,output,rig,f,gaze-.35*rig.yaw+rig.glance,vertical-.35*rig.pitch)
        nodes,cells = self._grid(slot, output)
        eyes = self.points.get(str(slot)) if slot in (0,10) else None
        if eyes:
            image=self._expression(image,eyes,rig,f,opening)
        span = eyes
        sep = span[2]-span[0] if span else 0
        gaze = (gaze+rig.glance)*(1-rig.nod)
        look = rig.yaw*w*(.064 if slot==0 else .055) if slot in (0,9,10,11) else 0
        sway = (rig.hair-rig.yaw)*w*.048 + sin(t*1.65)*w*.004
        if slot not in (9,10,11):
            sway += rig.cloth*w*.085
        breath = (sin(rig.breath)+.22*sin(rig.breath*1.93))*h*.005
        bend = (rig.pitch*.01+rig.nod*.015+rig.reach*.009)*h if slot in (0,9,10,11) else 0
        if slot in (0,10,11):
            bend+=rig.pitch*h*(.012 if slot==0 else .029)
        angle = rig.tilt*.012
        eye_x,eye_y = gaze*sep*.055,vertical*sep*.032
        jaw = opening*sep*.125
        tap = f.lift*1.7 if f.icon == 'typing' else 0
        left, right = (tap,-tap*.27) if f.beat else (-tap*.27,tap)
        if slot == 9:
            if rig.finger_taps:
                left, right = rig.finger_taps
            left += 3*rig.reach
        if slot==12:
            look = w*.012*sin(t*2.7)
            bend = h*.009*(.3+sin(t*1.85))
        elif slot==13:
            bend = h*.012*cos(t*2.06)
            breath = bend*.6
        if slot==15:
            angle=.048*sin(t*1.6)
            look=w*.021*sin(t*1.7)
        swing = 0
        if slot == 6:
            swing = rig.cloth*w*.17
        elif slot == 8:
            swing = .042*sin(t*3.7)*w

        balance = w*.009*(sin(rig.clock*.81)+.35*sin(rig.clock*1.41)) if slot==0 else 0
        offsets = []
        for x,y,head,tips,eye,lip,lh,rh,chest,hem,lid in nodes:
            dx = head*look + eye*eye_x + tips*sway + hem*swing + chest*balance
            dy = chest*breath + head*(bend+angle*(x-w*.5)) + eye*eye_y + lip*jaw + lh*left + rh*right
            if slot==14:
                # Restrict the wave to the raised hand; leave feet anchored.
                palm=weight(x,w*.17,w*.24)*weight(y,h*.24,h*.14)
                dx+=w*.060*palm*sin(t*12)
                dy+=h*.010*palm*cos(t*12)
            offsets.append((x-dx,y-dy+lid*rig.blink))
        mesh = [(box, (*offsets[a],*offsets[b],*offsets[b+1],*offsets[a+1])) for box,a,b in cells]
        warped = image.transform(output, Image.Transform.MESH, mesh, Image.Resampling.BILINEAR)
        data = warped.tobytes()
        result = QImage(data,output[0],output[1],output[0]*4,QImage.Format_RGBA8888_Premultiplied).copy()
        return result

    def portrait_box(self):
        image = self.images[10]
        x1, y1, x2, y2, _, mouth = self.points['10']
        scale = min(92/image.width, 66/mouth, 112/image.height)
        return QRectF(44-(x1+x2)*scale/2, min(4, 47-(y1+y2)*scale/2),
                      image.width*scale, image.height*scale)

    def daily_frame(self,slot,t,limit):
        image=self.routine_images[slot]
        scale=min(1.,(limit or 500)/300)
        w,h=round(image.width*scale),round(image.height*scale)
        key=(slot,w,int(t*(18 if slot==19 else 12)))
        if self.routine_frame and self.routine_frame[0]==key:return self.routine_frame[1]
        # The head and hands lead the action. The seated figure stays anchored below the knees.
        pulse=sin(t*2.05)
        if slot==18:
            bite=(.5+.5*cos(1.76*t+.32*sin(.83*t)))**2
            head_x=-.018*bite;head_y=.017*bite+.003*sin(t*10)*bite
            hand_x=.018*bite;hand_y=.024-.035*bite;hand_center=.36
        elif slot==19:
            dodge=sin(3.1*t)*(.6+.4*sin(.88*t))
            press=sin(15*t)*(.5+.5*cos(4*t))
            head_x=.026*dodge;head_y=.007*sin(t*4)+.009*abs(dodge)
            hand_x=.015*dodge;hand_y=.005*press+.006*sin(3.1*t);hand_center=.45
        else:
            sigh=(.5+.5*sin(1.4*t))**3
            head_x=-.009*sigh;head_y=.026*sigh+.004*pulse
            hand_x=head_x*.65;hand_y=head_y*.76;hand_center=.36
        cols=10;rows=14;points=[];mesh=[]
        for j in range(rows+1):
            v=j/rows
            for i in range(cols+1):
                u=i/cols;face=weight(u,.52,.48)*weight(v,.21,.36)
                hand=weight(u,hand_center,.33)*weight(v,.42,.19)
                dx=head_x*face+hand_x*hand
                dy=head_y*face+hand_y*hand+.0035*pulse*weight(v,.46,.29)
                points.append((image.width*(u-dx),image.height*(v-dy)))
                if not i or not j:continue
                k=len(points)-1
                mesh.append(((round((i-1)*w/cols),round((j-1)*h/rows),round(i*w/cols),round(j*h/rows)),
                             points[k-cols-2]+points[k-1]+points[k]+points[k-cols-1]))
        sprite=image.transform((w,h),Image.Transform.MESH,mesh,Image.Resampling.BILINEAR)
        frame=QImage(sprite.tobytes(),w,h,w*4,QImage.Format_RGBA8888_Premultiplied).copy()
        self.routine_frame=(key,frame);return frame

    def paint_rest(self,p,image,slot,t):
        w=144;h=w*image.height()/image.width()
        if slot==17:h+=.6*sin(t*1.55)
        # Filter thin lace and hair once at the actual device size, including fractional DPI.
        width=round(w*p.worldTransform().m11()*p.device().devicePixelRatioF())
        if slot not in self.rest_scaled or self.rest_scaled[slot].width()!=width:
            self.rest_scaled[slot]=image.scaledToWidth(width,Qt.SmoothTransformation)
        p.drawImage(QRectF(-w/2,-h,w,h),self.rest_scaled[slot])
        p.save()
        if slot==16:
            # The screen faces the actor. Keep the changing light inside the chair silhouette.
            glow=QRadialGradient(-11,-h*.53,34)
            level=round(36+11*sin(3.1*t)+6*cos(6.3*t))
            glow.setColorAt(0,QColor(145,212,255,level));glow.setColorAt(1,QColor(153,219,255,0))
            p.setPen(Qt.NoPen);p.setBrush(glow);p.drawEllipse(QPointF(-11,-h*.53),34,34)
        else:
            for j in range(2):
                u=(t/3.3+j*.5)%1
                p.save();p.translate(-38+15*u,-h-4-24*u);p.scale(.65+.5*u,.65+.5*u)
                p.setOpacity(p.opacity()*sin(pi*u))
                mark=QPainterPath();mark.moveTo(0,-8);mark.lineTo(7,-8);mark.lineTo(0,0);mark.lineTo(7,0)
                for color,size in [('#fffaf1',4),('#695577',1.8)]:
                    p.setPen(QPen(QColor(color),size,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin));p.drawPath(mark)
                p.restore()
        p.restore()

    def paint_garden(self, p, offset):
        if self.garden is None:
            self.garden = QImage(str(ART.parent/'movement'/'garden.png'))
        if self.garden.isNull():
            return
        # The mask belongs to the scenery only; never punch holes in the character or desktop.
        patch = QImage(300, 162, QImage.Format_ARGB32_Premultiplied)
        patch.fill(Qt.transparent)
        brush = QPainter(patch)
        span = self.garden.width() - patch.width()
        start = max(0, min(span, round(span/2 + 2*offset)))
        brush.drawImage(0, 0, self.garden, start, 0, patch.width(), patch.height())
        fade = QLinearGradient(0, 0, 300, 0)
        for x, a in ((0,0), (.14,255), (.86,255), (1,0)):
            fade.setColorAt(x, QColor(0,0,0,a))
        brush.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        brush.fillRect(patch.rect(), fade)
        brush.end()
        p.drawImage(QRectF(0,168,150,81), patch)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(76,51,43,48))
        p.drawEllipse(QPointF(75,237), 42, 3.5)

    def paint(self, p, view, slot, t, rig, f, gaze, vertical, opening, lights=None, now=0, hands=None):
        _,width,height = VIEWS[view]
        if view == 'full' and slot in (2, 4):
            p.save()
            garden = slot == 2 and rig.path_offset is not None and not f.zone
            if garden:
                self.paint_garden(p, rig.path_offset)
            turn = rig.pivot if garden else 0.
            if turn:
                # Blend on a transparent layer: additive mixing must not brighten the path.
                layer = QImage(300, 500, QImage.Format_ARGB32_Premultiplied)
                layer.fill(Qt.transparent)
                actor = QPainter(layer)
                actor.scale(2,2)
                actor.setRenderHint(QPainter.SmoothPixmapTransform)
                actor.setCompositionMode(QPainter.CompositionMode_Plus)
            else:
                actor = p
            if turn < 1:
                actor.save()
                actor.translate(75,125)
                actor.scale(rig.facing,1)
                actor.setOpacity(1-turn)
                actor.drawImage(QRectF(-75,-125,150,250),self.gait(slot==4,rig.stride/tau))
                actor.restore()
            if turn:
                back = self.render(1,rig,t,f,0,0,0,250)
                h = (217 if self.info['id']=='05' else 226) + 2*turn
                w = min(144, h*back.width()/back.height())
                actor.setOpacity(turn)
                actor.drawImage(QRectF(75-w/2,239-h,w,h),back)
                actor.end()
                p.drawImage(QRectF(0,0,150,250),layer)
            p.restore()
            rig.blend_pose(slot,t)
            return
        if view=='work' and hands is not None:
            rig.contacts = tuple(hands.tips)
            rig.released = hands.released
        limit = height * p.device().devicePixelRatioF() * p.worldTransform().m11()
        frame = self.render(slot,rig,t,f,gaze,vertical,opening,limit*(1.85 if view=='head' else 1.24), layered=hands is not None)
        layers = rig.blend_pose(slot,t)
        if view=='head':
            p.save()
            mask=QPainterPath();mask.addEllipse(QRectF(1,1,86,86))
            p.setClipPath(mask)
            p.fillRect(QRectF(0,0,88,88),QColor('#402f49'))
            for index,opacity in layers:
                current=frame if index==slot else self.render(index,rig,t,f,gaze,vertical,opening,limit*1.85)
                p.setOpacity(opacity)
                p.drawImage(self.portrait_box(),current)
            p.restore()
            p.setPen(QPen(QColor('#efd2b4'),1.7));p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(1.5,1.5,85,85))
            return
        if view=='work':
            p.save()
            p.scale(220/310,220/300)
            if hands is not None:
                self.table.desk(p,hands)
                if lights and lights.enabled:lights.draw(p,self.info['id'],now)
            p.drawImage(QRectF(0,0,310,300),frame)
            if hands is not None:
                self.table.accents(p,hands,None,now)
                # Let the key light tint fingertips without drawing solid caps over the hand.
                if lights and lights.enabled and lights.active:
                    p.setPen(Qt.NoPen)
                    for key in lights.active:
                        center=lights.rect(self.info['id'],key).center()
                        glow=QRadialGradient(center,11)
                        glow.setColorAt(0,QColor(35,253,255,216))
                        glow.setColorAt(.46,QColor(0,233,255,162))
                        glow.setColorAt(1,QColor(12,187,255,0))
                        p.setOpacity(lights.level(key,now));p.setBrush(glow);p.drawEllipse(center,11,8)
            p.restore()
            return
        heights = {7:139,8:195,6:238,16:169,17:36,18:185,19:184,20:157}
        h = sum(heights.get(index,233)*opacity for index,opacity in layers)
        lift = (f.lift*.73 if f.icon=='poke' else 0)+rig.dropped*5
        squash = f.squash if f.icon=='land' else 0
        if len(layers)==2:
            # Interpolate around a single floor line. Add premultiplied layers to avoid a translucent dip.
            h -= 6*sin(pi*layers[-1][1])
        p.save()
        dodge=-f.side*5*f.touch if f.zone=='waist' else 0
        p.translate(width*.5+dodge,height-7-lift)
        if len(layers)==2:
            p.setCompositionMode(QPainter.CompositionMode_Plus)
        for index,opacity in layers:
            if opacity <= .001:
                continue
            current = frame if index==slot else self.render(index,rig,t,f,gaze,vertical,opening,limit)
            if index in self.rest:
                p.setOpacity(opacity);self.paint_rest(p,current,index,t);continue
            if slot>=16 or rig.outgoing>=16:h=heights.get(index,233)
            if index>=18:h=min(h,144*current.height()/current.width())
            fw=min(144,current.width()*h/current.height())
            fh=h*(1-squash)
            p.setOpacity(opacity)
            p.drawImage(QRectF(-fw/2,-fh,fw,fh),current)
        p.restore()
