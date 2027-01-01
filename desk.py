"""DeskMuse / Windows, Python 3.10+, PyQt5. Online speech only after explicit per-utterance confirmation."""
import argparse,io,json,math,sys,threading,time,wave
from pathlib import Path
from PyQt5.QtCore import Qt,QPointF,QRectF,QTimer,QBuffer,QByteArray,QIODevice,pyqtSignal
from PyQt5.QtGui import QColor,QImage,QPainter,QPainterPath,QPen,QBrush,QLinearGradient,QCursor,QFont,QIcon,QPixmap
from PyQt5.QtWidgets import (QApplication,QWidget,QPushButton,QLineEdit,QLabel,QVBoxLayout,QHBoxLayout,QDialog,QMenu,QMessageBox,QSystemTrayIcon)
from PyQt5.QtMultimedia import QAudioInput,QAudioOutput,QAudioFormat,QAudioDeviceInfo,QAudio
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import voice,dialogue,replies,chat_api,persona,interaction_audio,control_center
import edge_voice as speech
from notice_ui import Mailbox, theme
from activity import Activity
from faces import gesture
from lip_rig import LipRig,EyeRig,SpeechMotion
from mesh3d import Surface
from pet import Frame
from keylight import Lights
from companion import Companion
from hands import Hands, desktop_position
from feiyue import Puppet, Rig, VIEWS, POSES
from pet import Reactions, bounded, follow_target, draw_cue
from PyQt5.QtCore import QPoint,QRect,QSettings
from ctypes.wintypes import MSG
from PyQt5.QtGui import QRadialGradient

EXPRESSIONS = dialogue.MOODS + ('浅笑', '笑弯眼', '好奇', '眨眼', '害羞', '专注', '犯困', '困倦')
PET_SIZES = {'迷你': 198, '袖珍': 248, '舒展': 344}

ART=ROOT/'art'
CAST=json.loads((ART/'cast.json').read_text('utf8'))
WARDROBE = [dict(CAST[0], look='蔷薇洋装', portrait='13-gown',
                  eyes=[[380,418,39,18],[510,390,39,18]], mouth=[462,500,30], angle=-11),
            *CAST[1:],
            dict(id='18', name='绯月', look='暗夜玫瑰', eyes=[[368,430,39,18],[504,402,39,18]],
                 mouth=[450,502,32], angle=-10),
            dict(id='05', name='青萝', look='碧玉', eyes=[[378,347,35,15],[502,345,35,15]],
                 mouth=[440,457,36], angle=-1),
            dict(id='06', name='夜蔷', look='绯夜', eyes=[[371,348,35,15],[486,333,35,15]],
                 mouth=[436,433,30], angle=-7)]


def portrait_path(info):
    return ART / (info.get('portrait', info['id'])+'.png')


class Actor:
    def __init__(self,info):
        self.info=info
        self.raw=QImage(str(portrait_path(info))).convertToFormat(QImage.Format_ARGB32_Premultiplied)
        if self.raw.width()!=864 or self.raw.height()!=1536:raise ValueError('角色素材不完整')
        self.cache={}
        self.lids=EyeRig(info,ART/'rig')
        self.lips=LipRig(info,self.raw);self.model=Surface.portrait(info)
        self.small=None
        self.accent=QColor({'绯月':'#e65c7d','霓可':'#24b5bd','闻溪':'#b47e4e','千绫':'#e58948','青萝':'#397766','夜蔷':'#9c2f50'}[info['name']])

    def pose(self, blink, opening, gaze, mood, rounded=0.,vertical=0.,spread=0.,speaking=False,fatigue=0.,grump=0.):
        key = (round(blink*22),round(opening*24),round(gaze*7),mood,round(rounded*7),round(vertical*3),round(spread*5),speaking,round(fatigue*18),round(grump*8))
        if key in self.cache:
            return self.cache[key]
        if key[:3] == (0, 0, 0) and not key[5] and not fatigue and mood == '平静':
            return self.raw
        img = self.raw.copy()
        p = QPainter(img)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.features(p,blink,opening,gaze,vertical,mood,rounded,spread,speaking,fatigue,grump)
        p.end()
        if len(self.cache) >= 3:
            self.cache.clear()
        self.cache[key] = img
        return img


    def features(self,p,blink,opening,gaze,vertical,mood,rounded=0.,spread=0.,speaking=False,fatigue=0.,grump=0.):
        blink = max(
            blink,
            {'开心': 0.12, '得意': 0.22, '担心': 0.08, '害羞': 0.17, '困倦': 1, '犯困': 0.58, '专注': 0.17}.get(mood, 0),
        )
        for i, (x, y, w, h) in enumerate(self.info['eyes']):
            shut = max(blink,.115*opening,.43*fatigue+.13*grump)
            p.save()
            p.translate(x, y)
            p.rotate(self.info['angle'])
            if opening>.03 or mood in ('害羞', '开心', '眨眼', '笑弯眼', '浅笑', '好奇'):
                cx, cy = (1 if i else -1) * w * 0.45, h + 23
                blush = QRadialGradient(cx, cy, w * 1.25)
                blush.setColorAt(0, QColor(253, 68, 105, 125 if mood=='害羞' else round((42 if mood!='平静' else 0)+36*opening)))
                blush.setColorAt(1, QColor(245, 91, 115, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(blush)
                p.drawEllipse(QRectF(cx - w * 1.3, cy - 22, w * 2.6, 44))
            p.restore()
            self.lids.draw(p,i,shut,mood in ('笑弯眼','开心','害羞'),gaze,vertical)
            if fatigue>.01:
                p.save();p.translate(x,y);p.rotate(self.info['angle']);p.scale(w*1.05,h*.89)
                shade=QRadialGradient(0,1.28,1.)
                shade.setColorAt(0,QColor(63,38,85,round(145*fatigue)));shade.setColorAt(1,QColor(72,43,88,0))
                p.setPen(Qt.NoPen);p.setBrush(shade);p.drawEllipse(QRectF(-1,.28,2,2));p.restore()
        expression={'惊讶':.45,'好奇':.19,'笑弯眼':.55}.get(mood,0)
        amount=min(1,opening) if speaking else max(expression,min(1,opening))
        form={'浅笑':.55,'笑弯眼':1.,'开心':.87,'得意':.65,'担心':-.7,'害羞':.65,'专注':-.3}.get(mood,0.)
        p.save();p.setCompositionMode(QPainter.CompositionMode_Source)
        self.lips.draw(p,amount,max(-1.,min(1.,form+.50*spread-grump)),max(rounded,.85 if mood=='惊讶' and not speaking else 0.))
        p.restore()

    def paint_pet(self, p, t, gaze, vertical, opening, frame):
        # Scale once per display size. Only the facial details need full-resolution samples.
        width = min(864, round(320 * p.device().devicePixelRatioF() * p.worldTransform().m11()))
        if self.small is None or self.small.width() != width:
            self.small = self.raw.scaledToWidth(width, Qt.SmoothTransformation)
        gaze *= 1 - frame.down * 0.8
        vertical = vertical * (1 - frame.down) + frame.down
        breath = math.sin(t * (1.4 if frame.icon == 'sleep' else 2.4))
        phase = t % 10.7
        blink = max(0, 1 - min(abs(phase - b) for b in (2.1, 5.8, 6.12, 9.6)) / 0.13)
        p.save()
        base = QPainterPath()
        base.addRoundedRect(QRectF(3, -35, 174, 275), 35, 35)
        p.setClipPath(base)
        p.translate(90 + gaze * 3, 240 - frame.lift + vertical * 3 + frame.down * 2)
        p.scale(1 + frame.squash * 0.4, 1 + 0.008 * breath - frame.squash)
        p.translate(0, -115)
        if frame.icon in ('pat', 'poke', 'drag'):
            p.rotate(frame.tilt * .35)
        p.translate(-80, -106)
        p.scale(160 / 864, 160 / 864)
        p.drawImage(QRectF(0, 0, 864, 1536), self.small)
        self.features(p, blink, opening, gaze, vertical, frame.mood)
        p.restore()
        draw_cue(p, frame, t, self.accent)

    def paint(self,p,bounds,t,opening=0,gaze=0,mood='平静',age=0,rig=None):
        if rig is None:rig=Rig(clock=t,yaw=.34*gaze,breath=t*1.8)
        blink=max(rig.blink,gesture(mood,age),.13*rig.expression)
        img=self.pose(blink,opening,gaze-.35*rig.yaw+rig.glance,mood,rig.rounded,
                      rig.pitch*.9,rig.spread,rig.speech>.04,rig.fatigue,rig.grump)
        if self.model.native:
            tex=img.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
            width=min(864,round(bounds.width()*p.device().devicePixelRatioF()*1.12))
            img=self.model.draw(tex,(width,round(width*1536/864)),rig,Frame(mood))
        p.save();p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(bounds,img);p.restore()


def sound_format():
    fmt=QAudioFormat();fmt.setCodec('audio/pcm');fmt.setSampleRate(16000);fmt.setChannelCount(1);fmt.setSampleSize(16);fmt.setByteOrder(QAudioFormat.LittleEndian);fmt.setSampleType(QAudioFormat.SignedInt);return fmt


def button(text,slot):
    b=QPushButton(text);b.setCursor(Qt.PointingHandCursor);b.setMinimumHeight(40);b.clicked.connect(lambda _=False:slot());return b


RESTORE_MESSAGE=0x8000+0x4D5


class Desk(QWidget):
    wardrobe=WARDROBE
    REPLY_GAP=2.4
    done=pyqtSignal(int,str,object)
    pcm_ready=pyqtSignal(int,bytes)
    quit_requested=pyqtSignal()
    def __init__(self,data,port,model):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.tray=None;self.direct_reply=None
        self.setAttribute(Qt.WA_TranslucentBackground);self.setWindowTitle('DeskMuse · 本地桌面搭档')
        self.setFont(QFont('Microsoft YaHei',10));self.resize(434,738);self.data=data;self.port=port;self.model=model
        self.book=persona.Book(data.parent/'personas.json' if data else None)
        self.notes={};self.history=[];self.generation=0;self.pending='';self.drag=None;self.pet=False
        if data and data.is_file():
            for k,v in json.loads(data.read_text('utf8')).items():self.notes=dialogue.memorize(self.notes,k,v)
        self.origin=self.mood_start=time.monotonic();self.mood='平静';self.mood_end=0;self.opening=0;self.gaze=0;self.audio=None;self.mic=None;self.pcm=b'';self.soundbuf=None;self.busy=False
        self.view = 'full'
        self.companion = Companion(self.origin)
        self.rig = Rig()
        self.puppet = None
        self.deck=replies.Deck()
        self.reaction_audio=None;self.line_due=None;self.line_ticket=0
        self.bank=interaction_audio.Bank(self,speech)
        self.line_timer=QTimer(self);self.line_timer.setSingleShot(True);self.line_timer.setTimerType(Qt.PreciseTimer)
        self.line_timer.timeout.connect(self.deliver_line)
        self.response = Reactions(self.origin)
        self.lights = Lights()
        self.activity = Activity(self.external)
        self.next_input_check = self.next_hold_check = 0.
        self.keyboard_recent = self.keyboard_error = 0.
        self.linked = True
        self.stroll_home = None
        self.follow = False
        self.destination = None
        self.dragging = False
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.timeout.connect(self.hold_head)
        self.pet_height = PET_SIZES['袖珍']
        self.pet_pos = self.chat_pos = None
        self.pointer = QCursor.pos()
        self.vertical = 0.0
        self.last_tick = self.origin

        self.mail=None
        self.voice_dialog=False;self.exiting=False
        self.hover_enabled=QSettings('DeskMuse','Interaction').value('hover',True,type=bool) if self.data else True
        self.hover_origin=None;self.hover_fired=False;self.hover_since=0.;self.hover_out=None
        self.last_tap=-10.;self.next_line=0.;self.followup=None;self.hover_anchor=None;self.drag_speaks=False
        self.last_physical_zone=None;self.last_physical_time=-10.
        self.title=QLabel('DeskMuse',self);self.title.setStyleSheet('font: bold 23px Georgia;color:#fff1eb')
        self.title.setGeometry(19,12,160,40)
        self.inbox_button=button('消息',lambda:self.mail.open_list() if self.mail else None);self.inbox_button.setParent(self);self.inbox_button.setGeometry(207,12,78,40)
        self.switch=button('设置',self.settings);self.switch.setParent(self);self.switch.setGeometry(294,12,70,40)
        self.quit=button('×',self.close_chat);self.quit.setToolTip('关闭对话，返回桌宠');self.quit.setAccessibleName('关闭对话，返回桌宠');self.quit.setParent(self);self.quit.setGeometry(377,12,40,40);self.quit.setStyleSheet('font-size:22px')
        self.panel=QWidget(self);self.panel.setObjectName('dialogue');self.panel.setStyleSheet('#dialogue{background:#fffafa;border-radius:22px;}');self.panel.setGeometry(10,480,414,248)
        layout=QVBoxLayout(self.panel);layout.setContentsMargins(13,11,13,13);layout.setSpacing(6)
        self.badge=QLabel();self.badge.setStyleSheet('color:#8b3456;font-weight:bold;font-size:14px;');layout.addWidget(self.badge)
        self.line=QLabel();self.line.setObjectName('caption');self.line.setTextFormat(Qt.PlainText);self.line.setWordWrap(True);self.line.setMinimumHeight(54);self.line.setAlignment(Qt.AlignLeft|Qt.AlignVCenter);self.line.setTextInteractionFlags(Qt.TextSelectableByMouse);layout.addWidget(self.line,1)
        bar=QHBoxLayout();bar.setSpacing(4);layout.addLayout(bar);self.picks=[]
        for i,info in enumerate(WARDROBE[:len(CAST)]):
            b=button('',lambda i=i:self.choose(i));b.setToolTip(info['name']+' · '+info['look']);b.setAccessibleName(b.toolTip());pix=QPixmap(str(portrait_path(info)));pix=pix.copy(195,info['eyes'][0][1]-255,475,475).scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation);b.setIcon(QIcon(pix));b.setIconSize(pix.size());b.setFixedSize(44,46);bar.addWidget(b);self.picks.append(b)
        self.more = button('•••',lambda:self.settings(4))
        self.more.setFixedSize(44,46)
        self.more.setAccessibleName('全部造型')
        self.more.setToolTip('全部造型')
        bar.addWidget(self.more)
        edit=QHBoxLayout();layout.addLayout(edit);self.text=QLineEdit();self.text.setPlaceholderText('跟我说点什么…');self.text.setMaxLength(600);self.text.setMinimumHeight(40);self.text.returnPressed.connect(self.send);edit.addWidget(self.text)
        self.go=button('发送',self.send);self.go.setObjectName('go');edit.addWidget(self.go)
        tools=QHBoxLayout();tools.setSpacing(5);layout.addLayout(tools);self.record=button('说话',self.toggle_mic);tools.addWidget(self.record)
        tools.addWidget(button('停止',self.stop))
        self.feedback=QLabel();self.feedback.setTextFormat(Qt.PlainText);self.feedback.setObjectName('muted')
        self.feedback.setMaximumWidth(236);tools.addWidget(self.feedback);self.feedback.hide()
        self.speech_motion=SpeechMotion()
        self.sink=None;self.written=0;self.streaming=False
        self.pcm_ready.connect(self.receive_pcm)
        self.done.connect(self.receive);self.choose(0);self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(40)

    def show_error(self,message):
        self.feedback.setToolTip(message)
        self.feedback.setText(self.feedback.fontMetrics().elidedText(message,Qt.ElideRight,230))
        self.feedback.show()

    def say(self,text):
        self.line.setToolTip(text);self.line.setText(text if len(text)<=60 else text[:57]+'…')

    def select_mood(self,mood):
        self.mood=mood;self.mood_start=time.monotonic()
        self.mood_end=self.mood_start+(.57 if mood=='眨眼' else 3.5)
        name=self.identity().alias or self.actor.info['name']
        self.badge.setText(f"{name}  /  {self.actor.info['look']}")
        if self.tray:self.tray.setToolTip('DeskMuse · '+name)

    def choose(self, index):
        info = WARDROBE[index]
        puppet = Puppet(info)
        self.stop()
        self.index = index
        self.puppet = puppet
        self.hands = Hands(info['id'])
        self.companion.interrupt(time.monotonic(),0)
        if hasattr(self,'actor') and self.actor.info['name']!=info['name']:
            self.history=[];self.pending=''
        self.actor = Actor(info)
        if self.tray:self.update_tray_icon()
        self.setStyleSheet(theme(self.actor))
        if self.mail:
            self.mail.panel.setStyleSheet(theme(self.actor));self.mail.update_count()
        self.rig = Rig()
        self.response = Reactions(time.monotonic())
        self.select_mood('平静')
        if self.pet:
            self.set_size(self.pet_height)
        for i, b in enumerate(self.picks+[self.more]):
            color = '#ac3861' if min(index,len(self.picks)) == i else 'transparent'
            b.setStyleSheet(f'padding:0;border:2px solid {color};border-radius:10px;background:#f2e9ef')
        role=self.identity()
        self.say(role.format_default(f"我是{role.alias or info['name']}，今天想聊点什么？"))
        self.update()

    def work_area(self, point=None):
        if point is None:
            point = self.geometry().center() if self.isVisible() else QCursor.pos()
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        return screen.availableGeometry()


    def corner(self, area):
        return bounded(
            area, self.size(), area.bottomRight() - QPoint(self.width() + 19, self.height() + 11)
        )


    def to_corner(self):
        self.set_follow(False)
        self.move(self.corner(self.work_area()))


    def pet_dimensions(self, height):
        _, width, base = VIEWS[self.view]
        return round(width*height/248), round(base*height/248)

    def finish_stroll(self):
        self.rig.path_offset = None
        self.rig.pivot = 0.
        if self.stroll_home is not None:
            self.move(bounded(self.work_area(self.stroll_home),self.size(),self.stroll_home))
            self.stroll_home=None

    def stroll(self, now):
        c, rig = self.companion, self.rig
        rig.walk_cycle = 86. if self.actor.info['id'] in ('05', '06', '09', '15') else 124.
        if self.view != 'full' or self.drag is not None or self.destination is not None:
            self.finish_stroll()
            return 0
        if c.stroll_start is None:
            self.finish_stroll()
            if rig.manual == 2 and now < rig.until:
                # In the pose picker the window is stationary, so move the path instead.
                rig.path_offset = (now - rig.until + 1.3) * rig.walk_cycle / rig.walk_period
            return 0
        if self.stroll_home is None:
            self.stroll_home = self.pos()
            area = self.work_area()
            left = self.x() - area.left()
            right = area.right() + 1 - self.width() - self.x()
            reach = min(max(left, right), round(2 * rig.walk_cycle * self.width() / 150))
            self.stroll_span = reach if right >= left else -reach
            rig.manual = 0
            rig.stride = math.tau * .27  # Pass the support foot before turning, not mid-split.
        # Ease only the first and last fraction of a step. Hold the feet still at the turn.
        u = min(1., max(0., (now - c.stroll_start) / max(.01, c.until - c.stroll_start)))
        progress = min(1., min(u, 1-u) / .448)
        ramp = .105
        edge = min(progress, 1-progress)
        travel = (edge*edge/(2*ramp) if edge < ramp else edge-ramp/2) / (1-ramp)
        offset = round(self.stroll_span * (travel if progress < .5 else 1-travel))
        x = self.stroll_home.x() + offset
        distance = abs(x-self.x()) * 150 / self.width()
        rig.running = False
        rig.facing = (1 if self.stroll_span >= 0 else -1) * (1 if u < .5 else -1)
        rig.path_offset = (offset - self.stroll_span/2) * 150 / self.width()
        rig.pivot = min(1., max(0., (.052 - abs(u-.5)) / .019))
        if distance:
            self.move(x,self.stroll_home.y())
        return distance

    def set_view(self, view, automatic=False):
        if view not in VIEWS:
            raise ValueError('Unknown pet view')
        if not automatic:
            if view!='work':self.companion.auto=False
            self.companion.reset(time.monotonic())
            self.companion.desk_selected=view=='work'
            self.companion.working=self.companion.auto and view=='work'
        if automatic and self.mail and self.mail.bubble.isVisible() and self.mail.bubble.visible_rows and self.mail.bubble.visible_rows[-1].kind=='gesture':
            return
        self.finish_stroll()
        self.set_lights(False)
        self.cancel_line()
        self.view = view
        self.sync_input()
        self.rig = Rig()
        self.hold.stop()
        self.drag = None
        self.dragging = False
        self.response = Reactions(time.monotonic())
        if self.pet:
            self.set_size(self.pet_height)

    def set_size(self, height):
        self.finish_stroll()
        anchor = self.geometry().bottomRight()
        area = self.work_area()
        self.pet_height = height
        self.resize(*self.pet_dimensions(height))
        self.move(bounded(area, self.size(), anchor - QPoint(self.width() - 1, self.height() - 1)))
        self.destination = None
        self.update()

    def pet_mode(self, enabled):
        if enabled == self.pet:
            return
        self.finish_stroll()
        if self.pet:
            self.pet_pos = self.pos()
        elif self.isVisible():
            self.chat_pos = self.pos()
        self.hold.stop()
        self.set_lights(False)
        self.rig = Rig()
        self.companion.reset(time.monotonic())
        self.companion.working = self.view == 'work' and self.companion.auto
        self.cancel_line()
        self.pet = enabled
        self.setAttribute(Qt.WA_ShowWithoutActivating, enabled)
        self.drag = self.destination = None
        self.dragging = False
        self.response = Reactions(time.monotonic())
        self.vertical = 0
        for child in (self.panel, self.title, self.inbox_button, self.switch, self.quit):
            child.setVisible(not enabled and (child is not self.inbox_button or self.mail is not None))
        pos = self.pet_pos if enabled else self.chat_pos
        area = self.work_area(pos)
        if enabled:
            self.resize(*self.pet_dimensions(self.pet_height))
            if pos is None:
                pos = self.corner(area)
        else:
            self.resize(434, min(738, area.height()))
            self.panel.move(10, self.height() - 258)
            if pos is None:
                pos = self.pet_pos + QPoint(0, self.pet_dimensions(self.pet_height)[1] - self.height())
        self.move(bounded(area, self.size(), pos))
        self.sync_input()
        if not enabled and self.isVisible():
            self.activateWindow()
            self.text.setFocus()
        self.update()


    def sync_input(self):
        active = self.pet and self.isVisible() and not self.isMinimized() and self.linked and not self.voice_dialog
        recovering = self.activity.needs_refresh and active and self.view=='work'
        changed = self.activity.bind(int(self.winId()) if active and self.activity.available else None)
        self.next_input_check = time.monotonic()+1.
        ready = not self.activity.available or bool(self.activity.target)
        light = active and self.view=='work' and ready
        if self.lights.enabled!=light or (changed and light):
            self.set_lights(light)
        if recovering:self.keyboard_error = time.monotonic()+8.
        if active and not ready:
            self.setWindowTitle('DeskMuse · 键鼠联动重连中')
        elif not light and self.windowTitle()=='DeskMuse · 键鼠联动重连中':
            self.setWindowTitle('DeskMuse · 本地桌面搭档')


    def showEvent(self, event):
        super().showEvent(event)
        self.pointer = QCursor.pos()
        self.sync_input()
        self.timer.start(40)


    def hideEvent(self, event):
        self.finish_stroll()
        self.cancel_line()
        if self.mail:
            self.mail.silence();self.mail.panel.hide()
        self.set_lights(False)
        self.companion.reset(time.monotonic())
        self.companion.working = self.companion.auto and self.view=='work'
        self.hold.stop()
        self.drag = self.destination = None
        self.dragging = False
        self.response = Reactions(time.monotonic())
        self.activity.bind()
        if not self.audio and not self.mic:
            self.timer.stop()
        super().hideEvent(event)


    def set_lights(self, enabled):
        self.lights.clear()
        self.hands.reset()
        self.setWindowTitle('DeskMuse · 本地桌面搭档')
        self.rig.finger_taps = ()
        self.activity.light = None
        self.keyboard_recent = self.keyboard_error = 0.
        self.activity.read_errors = self.captured_frames = 0
        if (enabled and self.linked and self.pet and self.view == 'work'
                and self.isVisible() and not self.isMinimized()):
            self.lights.enabled = True
            self.setWindowTitle('DeskMuse · 正在显示系统键位')
            self.activity.light = self.light_position
        self.update()

    def keyboard_status(self):
        if not self.lights.enabled:return '键盘 · 未启用'
        now=time.monotonic()
        if self.activity.read_errors or now<self.keyboard_error:
            return '键盘 · 读取失败，正在重试' if self.activity.read_errors else '键盘 · 读取失败后已重连'
        if now<self.keyboard_recent or any(self.lights.held(k,now) for k in self.lights.active):
            return '键盘 · 已收到按键'
        return '键盘 · 近 8 秒未收到按键'

    def light_position(self, position, down):
        if not self.lights.enabled or (down and (QApplication.activePopupWidget() or
                self.mail and self.mail.panel.isActiveWindow())):
            return
        now = time.monotonic()
        repeated = self.lights.held(position,now)
        self.lights.press(position,down,now)
        if down and position in self.lights.active:
            self.keyboard_recent = now+8.
            self.keyboard_error = 0.
        if down and not repeated and position in self.lights.active:
            self.hands.strike(now,position)
            self.external('typing')
        self.update()

    def set_linked(self, enabled):
        if not enabled:
            self.set_lights(False)
            if self.companion.working and not self.companion.desk_selected and self.view=='work':
                self.set_view('full',automatic=True)
            self.companion.reset(time.monotonic())
        self.pointer = QCursor.pos()
        self.linked = enabled
        self.response = Reactions(time.monotonic())
        self.destination = None
        self.sync_input()
        self.update()


    def set_follow(self, enabled):
        self.follow = enabled
        self.destination = None


    def screen_target(self, cursor):
        # Qt exposes a shared logical rectangle for all displays of one virtual desktop.
        return desktop_position(QApplication.primaryScreen().virtualGeometry(),cursor)

    def gaze_target(self, cursor):
        # Each screen has its own visual centre; only the pad uses the complete virtual rectangle.
        screen=QApplication.screenAt(cursor) or QApplication.primaryScreen()
        u,v=desktop_position(screen.geometry(),cursor)
        return math.tanh(1.32*u)/math.tanh(1.32),math.tanh(1.22*v)/math.tanh(1.22)

    def external(self, kind):
        if not self.pet or not self.linked or not self.isVisible() or QApplication.activePopupWidget():
            return
        if kind == 'click':
            cursor = QCursor.pos()
            if self.geometry().contains(cursor) or self.drag is not None:
                return
            if self.follow and self.view == 'full':
                self.stroll_home=None
                self.destination = follow_target(self.work_area(cursor), self.size(), cursor)
        now = time.monotonic()
        self.companion.signal(kind,now)
        if self.view=='work':
            if kind in ('click','wheel'):
                self.hands.track(*self.screen_target(QCursor.pos()),now,kind)
            elif kind=='typing' and not self.lights.enabled:
                self.hands.strike(now)
        self.response.react(kind, now)
        if self.timer.interval() > 33:
            self.timer.start(17 if self.lights.enabled else 33)
        self.update()


    def motion(self, now):
        frame = self.response.frame(now, self.mood, self.talking())
        if self.mood!='平静':frame.age=max(0.,now-self.mood_start)
        if self.view != 'work' and frame.icon == 'typing':
            frame.icon = ''
            frame.lift = frame.tilt = 0
            frame.down = 0.
        if not self.companion.lively and self.mood=='平静' and (frame.icon in ('sleep','wake') or not frame.icon):
            frame = type(frame)()
        attention = self.companion.pose
        if self.view=='full' and attention not in (None,7,17) and frame.icon=='sleep':
            return type(frame)()
        if self.view=='work':
            frame.down = 0.
            if frame.icon=='typing':
                frame.tilt = 0.
            if attention and self.mood=='平静' and frame.icon in ('','typing'):
                frame.tilt = {6:-3,8:3,5:1,12:-2,13:2}.get(attention,0)
        elif self.view=='head' and attention and not frame.icon and self.mood=='平静' and not (self.audio or self.mic or self.busy):
            frame.tilt = {6:-5,8:4,5:2,12:-3,13:3}.get(attention,0)
            frame.mood = {6:'浅笑',5:'害羞',13:'开心'}.get(attention,frame.mood)
        return frame

    def set_lively(self, enabled):
        self.companion.lively = enabled
        self.companion.interrupt(time.monotonic(),0)

    def set_auto(self, enabled):
        self.companion.auto = enabled
        self.companion.desk_selected=False
        self.companion.reset(time.monotonic())
        self.companion.working = enabled and self.view == 'work'
        if enabled and self.view=='head':
            self.set_view('full',automatic=True)

    def perform(self, slot):
        if slot not in POSES:
            raise ValueError('Unknown pose')
        self.cancel_line()
        self.set_view('full',automatic=True)
        now = time.monotonic()
        self.companion.interrupt(now,3)
        self.rig.manual = slot
        self.rig.until = now + (12 if slot in (16,17,18,19,20) else 8 if slot in (7,8,12) else 4 if slot in (13,15) else 2.6)
        self.timer.start(33)
        self.update()

    def pose_slot(self, now):
        f = self.motion(now)
        speaking = self.talking()
        if (self.view=='full' and self.companion.pose==14 and f.icon=='wake' and not speaking):
            return 14
        if (not speaking and self.mood=='平静' and self.destination is None and self.drag is None
                and now>=self.rig.until and f.icon not in ('pat','land','drag','poke','wake','hover')):
            pose = self.companion.pose
            if self.view=='full' and pose is not None:
                return pose
            if self.view=='head' and pose==11:
                return 11
        idle = now-self.response.last if self.companion.lively else 0
        return self.rig.slot(self.view,now,idle,f,self.destination is not None,speaking)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        if not self.pet:
            g = QLinearGradient(0, 0, 390, 470)
            g.setColorAt(0, QColor('#291e39'))
            g.setColorAt(0.64, QColor('#80536c'))
            g.setColorAt(1, QColor('#e8b2a0'))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(self.rect()), 25, 25)
            p.setBrush(QColor('#fce6d8'))
            p.drawEllipse(QRectF(55, 82, 324, 324))
            p.setPen(QPen(QColor('#f7dedd'), 1))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(43, 70, 348, 348))
            p.setClipRect(0, 0, self.width(), 516)
        now = time.monotonic()
        if self.pet:
            _, width, height = VIEWS[self.view]
            p.scale(self.width()/width, self.height()/height)
            self.puppet.paint(p, self.view, self.pose_slot(now), now-self.origin, self.rig,
                              self.motion(now), self.gaze, self.vertical, self.opening, self.lights, now, self.hands)
        else:
            self.actor.paint(
                p, QRectF(8, 19, 418, 739), now - self.origin, self.opening, self.gaze, self.mood, now-self.mood_start,self.rig
            )
        p.end()


    def nativeEvent(self, event_type, message):
        if event_type == b'windows_generic_MSG':
            msg = MSG.from_address(int(message))
            if msg.message==RESTORE_MESSAGE and getattr(self,'tray',None):
                QTimer.singleShot(0,self.show_from_tray);return True,0
            # WM_MOUSEACTIVATE: keep typing focus where it was, but deliver the pet gesture.
            if getattr(self,'pet',False) and msg.message == 0x21 and (msg.lParam >> 16) & 0xFFFF == 0x201:
                return True, 3
        return super().nativeEvent(event_type, message)


    def set_hover(self,enabled):
        self.hover_enabled=enabled;self.hover_origin=None;self.hover_fired=False
        if self.data:QSettings('DeskMuse','Interaction').setValue('hover',enabled)

    def reply_busy(self,now):
        if (now<self.next_line or self.line_due or self.audio or self.busy or self.mic
                or self.voice_dialog or not self.pet or not self.mail or self.mail.panel.isVisible()
                or self.mail.paused or self.mail.cue or QApplication.activePopupWidget()):return True
        b=self.mail.bubble
        return b.waiting or bool(b.visible_rows and (b.visible_rows[-1].kind!='gesture' or b.hovered))

    def hover_sample(self,pos,now):
        if pos is None or not self.rect().contains(pos):
            self.hover_origin=None
            if self.hover_out is None:self.hover_out=now
            if now-self.hover_out>=.45:self.hover_fired=False
            return
        if self.hover_out is not None and now-self.hover_out>=.45:self.hover_fired=False
        self.hover_out=None
        if not self.hover_enabled or self.drag is not None or self.destination is not None or self.stroll_home is not None or self.voice_dialog or not self.pet:
            self.hover_origin=None;return
        if self.hover_fired:
            # Staying on one spot never loops. A deliberate move to a new part is a new visit.
            if self.hover_anchor is None or (pos-self.hover_anchor).manhattanLength()<max(15,self.width()//9):return
            self.hover_fired=False;self.hover_origin=None
        if self.hover_origin is None or (pos-self.hover_origin).manhattanLength()>5:
            self.hover_origin=QPoint(pos);self.hover_since=now;return
        # A return during cooldown stays pending, rather than being marked as already spoken.
        if now-self.hover_since<.60 or now-self.last_tap<.5 or self.reply_busy(now):return
        self.hover_origin=QPoint(pos);self.hover_since=now
        zone=self.hit_zone(pos)
        if zone in ('mouse','keyboard'):return
        pixel=self.grab(QRect(pos.x(),pos.y(),1,1)).toImage()
        if pixel.isNull() or pixel.pixelColor(0,0).alpha()<155:return
        self.hover_fired=True;self.hover_anchor=QPoint(pos)
        self.next_line=now+self.REPLY_GAP
        self.companion.routine.engage(now)
        self.response.touch(zone,-1 if pos.x()<self.width()/2 else 1,now)
        if self.mood!='平静':self.select_mood('平静')
        self.companion.interrupt(now,3)
        self.fixed_line(zone);self.update()

    def hit_zone(self, pos):
        u,v=pos.x()/self.width(), pos.y()/self.height()
        if self.view=='work':
            x,y=310*u,300*v
            if y>=227:
                return 'mouse' if x<125 else 'keyboard'
            left,top,right,bottom,_,mouth=self.puppet.work['eyes']
            eye_y=(top+bottom)*150/420+self.rig.pitch*9
            if y<eye_y-12:
                return 'crown'
            if y<eye_y+9:
                return 'eyes'
            if y<mouth*300/420+16+self.rig.pitch*7:
                return 'cheek'
            center=(left+right)*155/440
            if abs(x-center)>24 and y<170:return 'shoulder'
            if abs(x-center)>50:return 'hand' if y>=215 else 'arm'
            return 'chest' if y<202 else 'waist'
        if self.view=='head':
            return 'crown' if v<.39 else 'eyes' if v<.62 else 'cheek'
        # Normalize full-body zones to the visible height of the current pose, including sitting.
        slot=self.pose_slot(time.monotonic())
        height={7:139,8:195,6:238}.get(slot,233)
        if slot==17:return 'crown' if u<.43 else 'shoulder'
        if slot in (18,19,20):
            img=self.puppet.routine_images[slot]
            height=min({18:185,19:184,20:157}[slot],144*img.height/img.width)
            rel=1-(243-v*250)/height
            if rel<.20:return 'crown'
            if rel<.33:return 'cheek'
            if rel<.59:return 'hand'
            return 'leg' if rel<.83 else 'feet'
        if slot==16:
            if v<.47:return 'crown'
            if v<.59:return 'cheek'
            return 'hand' if v<.75 else 'feet'
        relative=1-(243-v*250)/height
        distance=abs(u-.5)
        points=self.puppet.points['0']
        eye_line=(points[1]+points[3])/(2*self.puppet.images[0].height)
        if slot==7:
            if relative<.19:return 'crown'
            if relative<.38:return 'cheek'
            if relative<.55:return 'arm' if distance>.12 else 'hand'
            return 'leg' if relative<.86 else 'feet'
        if relative<eye_line-.05:return 'crown'
        if relative<eye_line+.030:return 'eyes'
        # Shoulder line, waist seam and wrist measured on the 150 x 250 stage.
        shoulder,seam,wrist={
            '13':(92,112,139),'02':(87,116,150),'09':(79,101,132),
            '10':(69,99,130),'08':(62,91,147),'16':(64,101,133),
            '15':(70,96,137),'18':(68,95,132),'05':(63,89,112),'06':(62,93,130),
        }[self.puppet.info['id']]
        y=10+relative*233
        if y<shoulder-9:return 'cheek'
        dx=abs(150*u-75)
        if slot==6 and dx>10 and relative<.32:return 'arm'
        if dx>=15 and y<shoulder+8:return 'shoulder'
        if abs(y-wrist)<12 and (dx>=14 or self.puppet.info['id'] in ('09','05')):return 'hand'
        if dx>=16 and y<wrist-10:return 'arm'
        if y<seam:return 'chest'
        if y<seam+24:return 'waist'
        return 'leg' if y<216 else 'feet'

    def talking(self):
        return bool(self.mic or self.busy or (self.audio and self.audio is not self.reaction_audio))

    def cancel_line(self):
        self.line_ticket+=1;self.bank.latest=None;self.bank.prefix_waiter=None
        self.response.end_speech()
        self.line_timer.stop();self.line_due=None;self.followup=None
        self.hover_origin=None;self.hover_anchor=None;self.last_physical_zone=None;self.drag_speaks=False
        if self.reaction_audio is not None and self.audio is self.reaction_audio:
            self.audio.stop();self.audio=None;self.opening=0
        self.reaction_audio=None
        if self.mail:self.mail.bubble.end_reply()

    def react_line(self,key):
        if self.voice_dialog or self.talking() or not self.pet:return
        # Only a landing can replace its own pending pickup.
        if self.mail and self.mail.bubble.waiting:return
        if self.line_due and not (key=='land' and self.line_due=='drag'):return
        if self.audio and key!='land':return
        self.followup=None;self.line_due=key
        delay={'drag':190,'land':65}.get(key,QApplication.doubleClickInterval()+20)
        self.line_timer.start(delay)

    def deliver_line(self):
        key,self.line_due=self.line_due,None
        if not key or not self.pet or self.voice_dialog or self.talking() or not self.isVisible() or self.isMinimized():return
        if self.audio and self.audio is self.reaction_audio:
            if key=='land':self.line_due=key;self.line_timer.start(100)
            return
        if self.mail and self.mail.bubble.waiting:return
        if key=='land' and not self.drag_speaks:return
        self.next_line=time.monotonic()+self.REPLY_GAP
        self.fixed_line(key)

    def identity(self):return self.book.get(self.actor.info['name'])

    def fixed_line(self,key,chat=False):
        actor=self.actor.info['name'];role=self.identity()
        text=self.book.pick(actor,key);custom=bool(text)
        if not custom:
            _,base=self.deck.draw(key);text=role.format_default(base)
        if chat:
            self.select_mood({'care':'担心','night':'犯困','praise':'害羞'}.get(key,'开心'))
            self.say(text);self.text.clear()
            self.history=(self.history+[[self.pending,text]])[-5:]
        elif self.mail:self.mail.bubble.reply(role.alias or actor,text)
        if not self.mail or not self.mail.live:return
        self.line_ticket+=1;ticket=self.line_ticket
        ref=speech.selected();bubble=self.mail.bubble
        def visible():
            return chat or bool(bubble.visible_rows and bubble.visible_rows[-1].kind=='gesture' and bubble.visible_rows[-1].line==text)
        def status(message='',waiting=False):
            if chat:bubble.status=message
            else:bubble.voice_status(message,waiting)
        if not visible() or not self.mail.allow_interaction_audio() or self.mail.cue or self.talking() or not ref:return
        prefix=role.prefix() if not custom else ''
        intro=self.bank.cached(ref,prefix) if prefix else None
        def start(data,error=''):
            if ticket!=self.line_ticket or self.bank.closed or not visible() or self.pet==chat:return
            if not data:status(error or '配音不可用');return
            if not self.mail.allow_interaction_audio() or self.talking() or self.mail.cue or self.voice_dialog:
                status();return
            if intro:data=persona.join_voice(intro,data)
            if self.audio is not None and self.audio is self.reaction_audio:self.audio.stop()
            self.play(data);self.reaction_audio=self.audio
            if self.audio is None:
                if not chat:status('没有音频输出，请检查扬声器')
                return
            status()
            if chat:return
            length=len(self.pcm)/32000;now=time.monotonic()
            bubble.until=max(bubble.until,now+length+2.2)
            self.response.speak(key,now,length)
        def play_phrase():
            phrase=text if custom else base
            data=self.bank.cached(ref,phrase)
            if data:start(data);return
            if custom:
                status('尚未配音 · 设置 → 语音与音色');return
            if not self.bank.request(ref,phrase,start):
                status('配音暂不可用，请稍后重试');return
            status(waiting=True)
        if not prefix or intro:
            play_phrase();return

        def prefix_ready(data,error):
            nonlocal intro
            if ticket!=self.line_ticket or not visible() or self.pet==chat:return
            if not data or error:status(error or '称呼配音失败');return
            intro=data;play_phrase()
        def wait_for_prefix():
            self.bank.prefix_waiter=(ref,prefix,prefix_ready)
            status(waiting=True)
        def authorize():
            if self.voice_dialog or ticket!=self.line_ticket or not visible() or speech.selected()!=ref:return
            self.voice_dialog=True;self.sync_input()
            try:accepted=self.bank.offer_prefix(self)
            finally:self.voice_dialog=False;self.sync_input()
            if ticket!=self.line_ticket or not visible():return
            if accepted:wait_for_prefix()
            else:status('称呼尚未配音')
        if self.bank.prefix_pending(ref,prefix):wait_for_prefix()
        else:
            status('称呼未配音 · 人设与台词 → 给称呼配音')
            if not chat:bubble.offer_voice(authorize)

    def touch(self, zone, pos, now):
        side = -1 if pos.x()<self.width()/2 else 1
        if self.view=='work' and zone in ('eyes','cheek'):
            face_x=(self.puppet.work['eyes'][0]+self.puppet.work['eyes'][2])/2+27*self.rig.yaw
            side=-1 if pos.x()*440/self.width()<face_x else 1
        self.companion.routine.engage(now)
        self.hover_fired=True;self.hover_anchor=QPoint(pos);self.hover_origin=None;self.hover_out=None
        quiet=now-self.last_tap>=.48;self.last_tap=now
        # Keep immediate physical feedback separate from the shared throttle for text and audio.
        if zone!=self.last_physical_zone or now-self.last_physical_time>=.38:
            if not self.talking() and self.mood!='平静':self.select_mood('平静')
            self.response.touch(zone,side,now)
            self.last_physical_zone,self.last_physical_time=zone,now
        if zone in replies.LINES and not self.line_due and self.mail and not self.voice_dialog:
            if quiet and not self.reply_busy(now):
                self.react_line(zone)
            elif (not self.talking() and not self.mail.bubble.waiting and not self.mail.paused
                  and now>=self.next_line-self.REPLY_GAP+1.05 and not self.mail.cue):
                # One recent follow-up survives a busy player. Never enqueue an entire click burst.
                self.followup=(zone,now,side)
        if zone in ('leg','feet'):
            self.rig.facing=side
        elif zone=='keyboard':
            k=self.puppet.table.closest_key(pos.x()*310/self.width(),pos.y()*300/self.height())
            self.hands.strike(now,k)
            if self.lights.enabled:
                self.lights.press(k,True,now)
                self.lights.press(k,False,now)
        elif zone=='mouse':
            self.hands.track(self.hands.aim[0]/20,self.hands.aim[1]/12,now,'click')
        elif zone=='hand' and self.view=='work':
            self.hands.strike(now)

    def hold_head(self):
        if self.pet and self.drag is not None and not self.dragging:
            self.response.react('hold', time.monotonic())
            self.timer.start(33)
            self.update()


    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.stroll_home=None
            self.hover_fired=True;self.hover_origin=None;self.hover_anchor=QPoint(event.pos());self.hover_out=None
            self.pressed_zone=self.hit_zone(event.pos()) if self.pet else 'body'
            self.destination = None
            self.drag = event.globalPos() - self.pos()
            self.dragging = False
            self.rig.until = 0
            self.companion.interrupt(time.monotonic())
            self.on_head=self.pressed_zone in ('crown','eyes','cheek')
            if self.pet and self.on_head:
                self.hold.start(310)


    def mouseMoveEvent(self, event):
        if self.drag is None or not event.buttons() & Qt.LeftButton:
            return
        target = event.globalPos() - self.drag
        if not self.dragging:
            if (target - self.pos()).manhattanLength() < max(12,QApplication.startDragDistance()):
                return
            self.hold.stop()
            self.dragging = True
            if self.pet:
                now=time.monotonic()
                self.followup=None
                self.drag_speaks=not self.reply_busy(now) and now-self.last_tap>=.48
                self.response.react('drag',now)
                if self.drag_speaks:self.react_line('drag')
        if self.pet:
            self.rig.pull((target.x()-self.x()) * 248/self.pet_height)
            if self.timer.interval()>17:
                self.timer.start(17)
        self.move(bounded(self.work_area(event.globalPos()), self.size(), target))


    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self.drag is None:
            return
        self.hold.stop()
        if self.pet:
            now=time.monotonic()
            if self.dragging:
                self.response.react('land',now)
                self.hover_fired=True;self.hover_anchor=QPoint(event.pos());self.hover_out=None
                if self.drag_speaks:self.react_line('land')
            else:
                self.touch(self.pressed_zone,event.pos(),now)
            self.timer.start(17)
            self.update()
        self.drag = None
        self.dragging = False


    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.pet:self.pet_mode(False)
            else:self.close_chat()


    def contextMenuEvent(self, event):
        self.destination = None
        menu = QMenu(self)
        menu.addAction('打开对话' if self.pet else '返回桌宠',lambda:self.pet_mode(False) if self.pet else self.close_chat())
        if self.mail:
            count=self.mail.box.unread
            menu.addAction('消息列表'+(f'    {count} 条未读' if count else ''),self.mail.open_list)
        menu.addAction('设置…',self.settings)
        menu.addSeparator()
        if self.pet:
            views=menu.addMenu('形态 · '+VIEWS[self.view][0])
            for key,(label,_,_) in VIEWS.items():
                item=views.addAction(label,lambda checked=False,key=key:self.set_view(key))
                item.setCheckable(True);item.setChecked(self.view==key)
            views.addSeparator()
            auto=views.addAction('自动切换 · 忙时工作，闲时离桌')
            auto.setCheckable(True);auto.setChecked(self.companion.auto);auto.toggled.connect(self.set_auto)
            link=menu.addAction('键鼠联动 · 敲键并亮灯')
            link.setCheckable(True);link.setChecked(self.linked);link.toggled.connect(self.set_linked)
            menu.setToolTipsVisible(True)
            link.setToolTip(self.keyboard_status() if self.lights.enabled else '桌前显示按键位置，取消勾选可暂停联动')
        menu.addSeparator();menu.addAction('隐藏到托盘',self.hide_to_tray)
        menu.exec_(event.globalPos())
        menu.deleteLater()

    def recall(self):return '，'.join(f'{k}是{v}' for k,v in self.notes.items()) or '还没有偏好，点记忆卡就能添加。'

    def edit_note(self,key,value):
        notes=dialogue.memorize(self.notes,key,value)
        if self.data:
            self.data.parent.mkdir(exist_ok=True,parents=True)
            self.data.write_text(json.dumps(notes,ensure_ascii=False,indent=2),encoding='utf8')
        self.stop();self.notes=notes;self.history=[]

    def settings(self,start=0):
        if self.voice_dialog:return
        self.stop();self.voice_dialog=True;self.sync_input()
        try:
            dialog=control_center.Center(self,speech,PET_SIZES,EXPRESSIONS,int(start))
            dialog.exec_();preview=dialog.preview;review=dialog.review
            dialog.api.key.clear()
            if hasattr(dialog.voice,'key'):dialog.voice.key.clear()
            dialog.deleteLater()
        finally:
            self.voice_dialog=False;self.sync_input();self.hover_fired=True
        if preview:self.audition()
        elif review and self.data and speech.selected() and self.bank.missing():self.bank.review()

    def voice_settings(self):self.settings(1)
    def chat_settings(self):self.settings(0)
    def persona_settings(self):self.settings(2)
    def preferences(self):self.settings(3)

    def update_tray_icon(self):
        icon=QPixmap(96,96);icon.fill(Qt.transparent)
        p=QPainter(icon);p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        clip=QPainterPath();clip.addEllipse(QRectF(1,1,94,94));p.setClipPath(clip)
        p.fillRect(icon.rect(),QColor('#452c45'))
        portrait=QPixmap(str(ART/'poses'/self.actor.info['id']/'10.png'))
        box=self.puppet.portrait_box();p.scale(96/88,96/88);p.drawPixmap(box,portrait,QRectF(portrait.rect()));p.end()
        self.tray.setIcon(QIcon(icon));self.tray.setToolTip('DeskMuse · '+(self.identity().alias or self.actor.info['name']))

    def install_tray(self):
        if self.tray:return
        self.tray=QSystemTrayIcon(self);self.update_tray_icon()
        menu=QMenu(self);menu.setStyleSheet(theme(self.actor))
        toggle=menu.addAction('显示桌宠',self.toggle_visibility)
        menu.aboutToShow.connect(lambda:toggle.setText('隐藏到托盘' if self.isVisible() else '显示桌宠'))
        menu.addAction('打开对话',self.open_chat);menu.addAction('设置…',self.settings)
        menu.addSeparator();menu.addAction('退出桌宠',self.exit_app)
        self.tray.setContextMenu(menu);self.tray.activated.connect(self.tray_activated);self.tray.show()

    def tray_activated(self,reason):
        if reason in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick):self.show_from_tray()

    def toggle_visibility(self):
        if self.isVisible():self.hide_to_tray()
        else:self.show_from_tray()

    def show_from_tray(self):
        if self.exiting:return
        if self.isMinimized():self.showNormal()
        if not self.isVisible():self.show()
        self.raise_()
        if not self.pet:self.activateWindow();self.text.setFocus()

    def open_chat(self):
        self.show_from_tray()
        if self.pet:self.pet_mode(False)

    def hide_to_tray(self):
        if not self.pet:self.close_chat()
        else:self.stop()
        self.hide()

    def close_chat(self):
        if self.pet:return
        self.stop();self.pet_mode(True);self.hover_fired=True;self.hover_out=None

    def exit_app(self):
        if self.exiting:return
        self.exiting=True
        if self.tray:self.tray.hide()
        self.close()
        if self.tray:self.quit_requested.emit()

    def keyPressEvent(self,event):
        if not self.pet and event.key()==Qt.Key_Escape:
            self.close_chat();event.accept();return
        super().keyPressEvent(event)

    def speak_line(self,text,*,reply=False):
        ref=speech.selected()
        if not ref:return
        if speech.SENSITIVE.search(text):
            self.show_error('可能含敏感信息，未发送至云端。');return
        previous=self.generation
        allowed=False
        if reply and self.direct_reply:
            try:cfg=chat_api.current()
            except ValueError:return
            allowed=self.direct_reply==chat_api.direct_scope(self,cfg) and chat_api.direct_allowed(self,cfg)
        if not allowed:
            self.voice_dialog=True;self.sync_input()
            try:allowed=speech.confirm(self,text,ref)
            finally:self.voice_dialog=False;self.sync_input()
        if allowed and previous==self.generation:
            if reply:
                self.streaming=True;self.pcm=bytearray();self.written=0
                def emit(pcm):
                    if previous!=self.generation or not self.streaming:return False
                    self.pcm_ready.emit(previous,pcm);return True
                self.work('cloud_voice',lambda:speech.stream_pcm(text,ref,emit))
            else:self.work('cloud_voice',lambda:speech.synthesize(text,ref))

    def audition(self):
        if not speech.selected():
            self.voice_settings();return
        self.stop();self.select_mood('开心')
        t='你好呀，今天有什么想聊的吗？'
        self.say(t);self.speak_line(t)
    def work(self,kind,fn):
        generation=self.generation;self.busy=True
        if kind=='reply':self.go.setText('…')
        if kind=='heard':self.record.setText('识别中…')
        def execute():
            try:data=fn();tag=kind
            except Exception as error:
                if kind=='cloud_voice':
                    tag='cloud_error';data=str(error) if type(error) in (RuntimeError,ValueError) else '云端语音不可用。'
                else:
                    tag='error';data='本机模型未连接。请打开「设置 → 对话 API」配置服务。' if kind=='reply' and isinstance(error,OSError) else str(error)[:150]
            self.done.emit(generation,tag,data)
        threading.Thread(target=execute,daemon=True).start()
    def send(self):
        t=self.text.text().strip()
        if not t:return
        self.stop();self.pending=t
        self.companion.routine.engage(time.monotonic())
        intent=replies.intent(t)
        if intent:
            self.fixed_line(intent,chat=True);return
        try:config=chat_api.current()
        except ValueError:
            self.show_error('请检查设置中的对话 API。');return
        self.direct_reply=chat_api.direct_scope(self,config) if chat_api.direct_allowed(self,config) else None
        history=list(self.history)
        context=self.identity().context(self.actor.info['name'])
        if config:
            if not self.direct_reply and (not config.local or config.keyed):
                self.voice_dialog=True;self.sync_input()
                try:allowed=chat_api.confirm(self,config,t,history,context,conversation=True)
                finally:self.voice_dialog=False;self.sync_input()
                if not allowed:return
                if chat_api.direct_allowed(self,config):self.direct_reply=chat_api.direct_scope(self,config)
            self.work('reply',lambda:chat_api.respond(config,t,history,context))
        else:
            notes=dict(self.notes)
            self.work('reply',lambda:dialogue.respond(self.port,self.model,t,history,notes,context))
    def receive(self,generation,tag,data):
        if generation!=self.generation:return
        self.busy=False;self.go.setText('发送');self.record.setText('说话')
        if tag=='cloud_error':
            if self.streaming:
                self.streaming=False;self.flush_pcm();self.show_error(data);return
            QMessageBox.warning(self,speech.LABEL,data+'\n没有自动重试。');return
        if tag=='error':self.show_error(data);return
        if tag=='heard':self.text.setText(data);self.send();return
        if tag=='reply':
            self.history=(self.history+[[self.pending,data['text']]])[-5:];self.select_mood(data['mood']);self.say(data['text'])
            if self.text.text().strip()==self.pending:self.text.clear()
            self.speak_line(data['text'],reply=True)
        if tag=='cloud_voice':
            if self.streaming:
                self.streaming=False;self.flush_pcm()
            elif data:self.play(data)

    def receive_pcm(self,generation,chunk):
        if generation!=self.generation or not self.busy or self.pet or self.exiting:return
        if not self.streaming:return
        self.pcm.extend(chunk)
        self.flush_pcm()

    def flush_pcm(self):
        # Push only on the GUI thread. Keep an initial 160 ms cushion for network jitter.
        if self.sink is None:
            if not self.pcm or (self.streaming and len(self.pcm)<5120):return
            self.audio=QAudioOutput(sound_format());self.audio.setBufferSize(8192)
            self.sink=self.audio.start()
            if self.sink is None or self.audio.error()!=QAudio.NoError:
                self.stop();self.show_error('请检查默认扬声器。');return
        count=min(len(self.pcm)-self.written,self.audio.bytesFree())&~1
        if count>0:
            sent=self.sink.write(bytes(self.pcm[self.written:self.written+count]))
            if sent<0:
                self.stop();self.show_error('音频输出中断。');return
            self.written+=sent

    def play(self,data):
        with wave.open(io.BytesIO(data)) as w:self.pcm=w.readframes(w.getnframes())
        self.soundbuf=QBuffer();self.soundbuf.setData(QByteArray(self.pcm));self.soundbuf.open(QIODevice.ReadOnly)
        self.audio=QAudioOutput(sound_format());self.audio.start(self.soundbuf)
        if self.audio.error()!=QAudio.NoError:
            self.audio.stop();self.audio=None;self.opening=0
            if not self.pet:self.show_error('请检查默认扬声器。')
            if self.mail:self.mail.panel.sources.setText('播放失败，请检查 Windows 默认扬声器。')
    def stop(self):
        self.cancel_line()
        if self.mail:self.mail.silence()
        self.generation+=1;self.opening=0;self.direct_reply=None
        self.speech_motion=SpeechMotion()
        self.sink=None;self.streaming=False;self.written=0
        if self.audio:self.audio.stop();self.audio=None
        if self.mic:self.mic.stop();self.mic=None;self.record.setText('说话')
        self.go.setText('发送');self.record.setText('说话');self.feedback.hide()
        self.busy=False
    def toggle_mic(self):
        if self.mic:
            self.mic.stop();self.mic=None;self.record.setText('说话')
            b=io.BytesIO()
            with wave.open(b,'wb') as w:w.setparams((1,2,16000,0,'NONE',''));w.writeframes(bytes(self.recbuf.data())[:640000])
            self.work('heard',lambda:voice.listen(b.getvalue()));return
        self.stop();fmt=sound_format();dev=QAudioDeviceInfo.defaultInputDevice()
        if not dev.isFormatSupported(fmt):self.show_error('需要支持 16 kHz 单声道的麦克风。');return
        self.recbuf=QBuffer();self.recbuf.open(QIODevice.WriteOnly);self.mic=QAudioInput(dev,fmt);self.mic.start(self.recbuf)
        if self.mic.error()!=QAudio.NoError:self.stop();self.show_error('无法访问麦克风。');return
        self.record.setText('● 说完发送 · 最长 20 秒')
    def deliver_followup(self,now):
        key,when,side=self.followup
        if now-when>2.25 or not self.pet or self.voice_dialog or self.talking() or not self.mail or self.mail.paused:
            self.followup=None;return
        if now-when<max(.30,QApplication.doubleClickInterval()/1000+.02) or self.drag is not None or self.reply_busy(now):return
        self.followup=None;self.next_line=now+self.REPLY_GAP
        self.response.touch(key,side,now);self.fixed_line(key)

    def tick(self):
        if self.mic and self.recbuf.size() >= 636800:
            self.toggle_mic()
        now = time.monotonic()
        dt = min(0.15, max(0, now - self.last_tick))
        self.last_tick = now
        if (self.activity.available and self.pet and self.linked and self.isVisible()
                and not self.isMinimized() and now>=self.next_input_check):
            self.sync_input()
        cursor = QCursor.pos() if self.linked else self.pointer
        delta_cursor = cursor-self.pointer
        captured=self.activity.mouse_motion and delta_cursor.isNull() and self.lights.enabled
        self.activity.mouse_motion=False
        self.captured_frames=min(3,getattr(self,'captured_frames',0)+1) if captured else 0
        if self.lights.enabled and self.isVisible() and not self.isMinimized():
            if now>=self.next_hold_check:
                self.next_hold_check=now+1.
                self.lights.verify_holds(now,self.activity.still_down)
            if self.drag is None and not QApplication.activePopupWidget():
                locked_motion=self.captured_frames==3
                if locked_motion:self.hands.mouse_use(now)
                if locked_motion or any(self.lights.held(k,now) for k in self.lights.active):
                    # Keep the desk awake without counting repeats as new typing beats.
                    self.response.react('move',now)
                    self.companion.routine.engage(now)
                    self.companion.last_busy=self.companion.last=now
        if self.pet and not delta_cursor.isNull() and self.linked and self.isVisible() and not self.isMinimized():
            self.response.react('move', now)
            if self.drag is None and not QApplication.activePopupWidget():
                self.companion.signal('move',now,delta_cursor.manhattanLength())
                if self.view=='work':
                    self.hands.track(*self.screen_target(cursor),now)
        self.pointer = cursor
        if not self.pet and self.isVisible():
            self.companion.routine.update(now,self.companion.clock(),None)
        if self.pet and self.isVisible() and not self.isMinimized():
            if self.followup:self.deliver_followup(now)
            if self.hover_enabled and self.mail and not self.voice_dialog:
                point=cursor if self.linked else QCursor.pos()
                inside=self.geometry().contains(point) and QApplication.widgetAt(point) is self
                self.hover_sample(self.mapFromGlobal(point) if inside else None,now)
            locked = (self.drag is not None or self.destination is not None or self.busy
                      or self.audio or self.mic or self.mood!='平静' or self.rig.until>now
                      or QApplication.activePopupWidget() or self.motion(now).icon in ('pat','drag','land','poke'))
            locked=locked or self.voice_dialog or bool(self.line_due or self.followup or self.mail and self.mail.bubble.isVisible() and self.mail.bubble.visible_rows and self.mail.bubble.visible_rows[-1].kind=='gesture')
            may_switch = self.linked and not (self.follow and self.view=='full')
            change = self.companion.step(now,self.view,now-self.response.last,locked,may_switch)
            if change:
                self.set_view(change,automatic=True)
                if change=='work':
                    if not delta_cursor.isNull():
                        self.hands.track(*self.screen_target(cursor),now)
                    else:
                        self.hands.strike(now)
            if self.view=='work':
                if self.linked and not self.hands.active and self.drag is None:
                    self.hands.place(*self.screen_target(cursor))
                self.hands.advance(now,dt)
        distance = self.stroll(now) if self.pet else 0
        if self.destination is not None:
            delta = self.destination - self.pos()
            length = math.hypot(delta.x(), delta.y())
            if abs(delta.x()) > 2:
                self.rig.facing = 1 if delta.x()>0 else -1
            self.rig.running = length>320
            step = max(1, dt * min(490, 125+length*.55))
            if length <= step:
                self.move(self.destination)
                self.destination = None
            else:
                self.move(self.pos()+delta*(step/length))
            distance = min(step, length)*248/self.pet_height
        local = self.mapFromGlobal(cursor)
        dx = local.x() - self.width() / 2
        eye_line = {'full': .18, 'head': .6, 'work': .33}[self.view] if self.pet else .36
        dy = local.y() - self.height()*eye_line
        response = 1 - math.exp((-19 if self.pet else -9) * dt)
        goal = math.tanh(dx / 330) if self.linked else 0
        up = math.tanh(dy / 300) if self.linked else 0
        if self.pet:
            goal,up = self.gaze_target(cursor) if self.linked else (0.,0.)
        self.gaze += response * (goal - self.gaze)
        self.vertical += response * (up - self.vertical)
        samples=b''
        if self.sink is not None:self.flush_pcm()
        if self.audio:
            # processedUSecs includes audio already queued to the device.
            queued=max(0,self.audio.bufferSize()-self.audio.bytesFree())
            ix=max(0,int(self.audio.processedUSecs()*.016)*2-queued+480)&~1
            samples=self.pcm[ix:ix+1024]
            state=self.audio.state()
            draining=self.sink is not None and (self.streaming or self.written<len(self.pcm))
            if state==QAudio.StoppedState or state==QAudio.IdleState and not draining:
                self.sink=None
                self.audio.stop()
                self.audio = None
                self.reaction_audio = None
        routine=self.companion.routine
        self.rig.fatigue=routine.fatigue if self.companion.lively else 0.
        self.rig.grump=routine.grump if self.companion.lively and self.mood=='平静' else 0.
        speech_pose=self.speech_motion
        speech_pose.step(samples,dt);self.opening=speech_pose.opening
        self.rig.spread=speech_pose.spread;self.rig.emphasis=speech_pose.emphasis
        self.rig.articulate(dt,now,self.hands if self.pet and self.view=='work' else None,self.opening,speech_pose.rounded)
        if not self.audio and not self.busy and self.mood != '平静' and time.monotonic() > self.mood_end:
            self.select_mood('平静')
        self.update()
        interval = 22 if self.audio else 40
        if not self.pet:
            self.rig.advance(dt,.38*self.gaze,.28*self.vertical,self.motion(now),0)
        if self.pet:
            frame = self.motion(now)
            moving = self.destination is not None or abs(goal - self.gaze) + abs(up - self.vertical) > 0.025
            if self.lights.enabled:
                self.lights.advance(now)
            self.rig.advance(dt, self.gaze, self.vertical, frame, distance)
            moving |= self.rig.walking > .01 or abs(self.rig.hair-self.rig.yaw) > .02
            moving |= frame.mood == '专注' or self.rig.until > now
            if self.companion.pose in (18,19,20):interval=55 if self.companion.pose==19 else 80
            elif (self.stroll_home is not None or self.destination is not None or self.lights.active or self.rig.blink or self.hands.active
                    or self.rig.until>now or self.dragging or frame.zone or abs(self.rig.cloth)>.012
                    or self.rig.transition and self.view == 'full'):
                interval = 17
            elif frame.icon == 'sleep':
                interval = 166
            elif moving or self.audio or self.busy or self.mic or self.mood != '平静':
                interval = 33
            elif frame.icon or frame.mood == '眨眼':
                interval = 33
            else:
                interval = 32 if self.view=='work' and self.linked else 83
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        if (not self.isVisible() or self.isMinimized()) and not self.mic and not self.audio:
            self.timer.stop()


    def closeEvent(self, event):
        if not self.pet and not self.exiting and self.isVisible() and not QApplication.closingDown():
            event.ignore();self.close_chat();return
        if self.tray and not self.exiting and not QApplication.closingDown():
            event.ignore();self.hide_to_tray();return
        self.bank.close()
        if self.mail:self.mail.close()
        self.set_lights(False)
        self.activity.bind()
        self.timer.stop()
        self.stop()
        event.accept()

def claim_session(name='DeskMuse.Desktop.v1'):
    # On Windows the mapping disappears when its last handle closes, even on a crash.
    from PyQt5.QtCore import QSharedMemory
    import os
    session=QSharedMemory(name)
    if session.create(4):
        session.data()[:4]=os.getpid().to_bytes(4,'little')
        return session
    if session.error()!=QSharedMemory.AlreadyExists:
        raise RuntimeError(session.errorString())
    if session.attach(QSharedMemory.ReadOnly):
        try:
            if session.size()>=4:
                owner=int.from_bytes(session.constData().asstring(4),'little')
                if owner and owner!=os.getpid():restore_session(owner)
        finally:
            session.detach()
    return None


def restore_session(owner):
    import ctypes as c
    user=c.windll.user32
    # An older build or preview can have the same title as the real session owner.
    @c.WINFUNCTYPE(c.c_bool,c.c_void_p,c.c_void_p)
    def visit(window,_):
        pid=c.c_ulong()
        user.GetWindowThreadProcessId(window,c.byref(pid))
        if pid.value==owner:
            title=c.create_unicode_buffer(64)
            user.GetWindowTextW(window,title,len(title))
            if title.value.startswith('DeskMuse · '):
                if user.IsIconic(window):user.ShowWindowAsync(window,9)
                else:user.PostMessageW(window,RESTORE_MESSAGE,0,0)
                return False
        return True
    user.EnumWindows(visit,0)


def options(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=18081)
    ap.add_argument('--model', default='local-model')
    ap.add_argument('--pet', action='store_true', default=bool(getattr(sys,'frozen',False)))
    ap.add_argument('--view', choices=VIEWS)
    ap.add_argument('--chat', dest='pet', action='store_false')
    ap.add_argument('--no-link', dest='linked', action='store_false')
    ap.add_argument('--no-notices',action='store_true')
    return ap.parse_args(argv)


if __name__ == '__main__':
    args = options()
    dialogue.endpoint(args.port)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication([])
    if sys.platform=='win32':
        session=claim_session()
        if session is None:
            sys.exit(0)
    win = Desk(Path.home() / '.deskmuse' / 'notes.json', args.port, args.model)
    if args.view:
        win.set_view(args.view)
    win.set_linked(args.linked)
    win.pet_mode(args.pet)
    if args.no_notices:win.inbox_button.hide()
    else:win.mail = Mailbox(win,live=True)
    app.setQuitOnLastWindowClosed(False)
    win.quit_requested.connect(app.quit)
    win.install_tray();win.show()
    sys.exit(app.exec_())
