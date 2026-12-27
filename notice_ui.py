"""DeskMuse message rail, anchored speech and a session-only inbox."""
import ctypes as c
import os, sys, time, threading
from collections import deque
from pathlib import Path
import voice
from PyQt5.QtCore import (Qt, QObject, QRect, QRectF, QPoint, QPointF, QTimer, pyqtSignal,
                          QSettings, QEvent, QSize)
from PyQt5.QtGui import (QColor, QPainter, QPainterPath, QFont, QPen,
                         QFontMetrics, QKeySequence)
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QTextEdit,
    QListWidget, QListWidgetItem, QPushButton, QLineEdit, QShortcut, QMenu, QAbstractItemView)
import notices as n
import notice_links as links
import edge_voice as speech

INK='#352639';SUB='#705d6b';PAPER='#fffaf6'
TONES={'绯月':'#963459','闻溪':'#81502f','千绫':'#963e30','霓可':'#196767','青萝':'#24674f','夜蔷':'#883453'}


def theme(actor):
    accent=TONES.get(actor.info['name'],'#963459')
    rgb=QColor(accent)
    tint=QColor(*[round(239*.9+x*.1) for x in rgb.getRgb()[:3]]).name()
    return '''
QWidget {color:#352639; font-family:"Microsoft YaHei UI"; font-size:14px; selection-background-color:ACC; selection-color:white}
QPushButton,QLineEdit,QComboBox {border:1px solid transparent;border-radius:10px;background:#f4eef0;padding:0 9px}
QPushButton:hover,QPushButton:checked {background:TINT;color:ACC}
QPushButton:pressed {background:#e3cfd4}
QPushButton#tab:checked {color:white;background:ACC;font-weight:600}
QTextEdit {background:#f6edef;border:none;border-radius:9px;padding:7px;color:#352639}
QPushButton:focus,QLineEdit:focus,QComboBox:focus {border-color:ACC}
QPushButton:disabled {color:#8a7c84;background:transparent}
QPushButton#go{background:ACC;color:white;font-weight:600}
QPushButton#go:hover{background:#572941}
QLabel#caption{font-size:16px;font-weight:600}
QMenu {background:#fffaf6;border:1px solid #ddcfd2;padding:6px;color:#392a3a}
QMenu::item {padding:8px 30px 8px 28px;border-radius:6px;min-width:156px}
QMenu::item:selected {background:TINT;color:ACC}
QMenu::item:disabled {color:#77616e}
QMenu::separator {height:1px;margin:5px 9px;background:#e9dde0}
QMenu::indicator {width:13px;height:13px;left:7px}
QMenu::indicator:checked {width:8px;height:8px;border-radius:4px;background:ACC;left:10px}
QFrame#paper {background:#fffaf6;border:1px solid #d8cbd1;border-radius:18px}
QLabel#heading {font-size:21px;font-weight:600}
QLabel#muted {color:#705d6b;font-size:13px}
QLabel#source {font-size:13px;font-weight:600;color:ACC}
QPushButton#flat {background:transparent;color:ACC;padding:0 6px}
QPushButton#flat:hover {background:TINT}
QPushButton#flat:disabled {color:#80717b}
QListWidget {background:transparent;border:none;outline:0}
QListWidget::item {border-bottom:1px solid #ebdfe0}
QListWidget::item:hover {background:#faf1ee}
QListWidget::item:selected {background:TINT}
QScrollBar:vertical {width:6px;margin:0;border:none;background:transparent}
QScrollBar::handle:vertical {background:#cbb9c1;min-height:22px;border-radius:3px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
'''.replace('ACC',accent).replace('TINT',tint)


def fit(x,a,b):return max(a,min(x,b))


def bubble_rect(area,mouth,width,height,left=None):
    a=area.adjusted(8,8,-8,-8)
    width=min(width,a.width());height=min(height,a.height())
    if left is None:left=mouth.x()>a.center().x()
    x=mouth.x()-width if left else mouth.x()
    y=fit(mouth.y()-height+42,a.top(),a.bottom()-height+1)
    rect=QRect(fit(x,a.left(),a.right()-width+1),y,width,height)
    return rect,left,fit(mouth.y()-y,18,height-18)


def mouth_position(w):
    if not w.pet:return w.mapToGlobal(QPoint(74 if w.x()>w.work_area().center().x() else w.width()-74,245))
    p=w.puppet
    if w.view=='work':
        *_,x,y=p.work['eyes'];u=(x+w.rig.yaw*21)/440;v=(y+w.rig.pitch*12)/420
    elif w.view=='head':
        *_,x,y=p.points['10'];box=p.portrait_box();im=p.images[10]
        u=(box.x()+box.width()*x/im.width)/88;v=(box.y()+box.height()*y/im.height)/88
    else:
        *_,x,y=p.points['0'];im=p.images[0];u=.5+(x/im.width-.5)*min(144,233*im.width/im.height)/150
        slot=w.rig.previous
        if slot==17:u=.21
        v={7:.59,8:.36,6:.31,2:.31,4:.31,16:.52,17:.90,18:.48,19:.48,20:.55}.get(slot,(10+233*y/im.height)/250)
    pt=w.mapToGlobal(QPoint(round(w.width()*u),round(w.height()*v)))
    area=w.work_area();sign=-1 if w.geometry().center().x()>area.center().x() else 1
    # Start the tail at the near cheek, not in front of the eyes or keyboard.
    offset={"head":.29,"work":.11,"full":.16}[w.view]
    anchor=pt+QPoint(sign*max(20,round(w.width()*offset)),0)
    return anchor


def lines(text,font,width,count=2):
    fm=QFontMetrics(font);out=[]
    while text and len(out)<count:
        if len(out)==count-1:
            out.append(fm.elidedText(text,Qt.ElideRight,width));break
        lo,hi=1,len(text)
        while lo<hi:
            mid=(lo+hi+1)//2
            if fm.horizontalAdvance(text[:mid])<=width:lo=mid
            else:hi=mid-1
        out.append(text[:lo]);text=text[lo:].lstrip()
    if len(out)==2 and len(out[1])<=3 and len(out[0])>6:
        split=max(out[0].rfind(ch) for ch in '，。！：」')+1
        if split<5 or split>=len(out[0]):split=len(out[0])-4
        out=[out[0][:split],out[0][split:]+out[1]]
    return out


def font(px,bold=False):
    f=QFont('Microsoft YaHei UI');f.setPixelSize(px);f.setWeight(QFont.DemiBold if bold else QFont.Normal);return f


def clock_text(item):return time.strftime('%H:%M',time.localtime(item.when))


class Bubble(QWidget):
    def __init__(self,mail):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
        self.mail=mail;self.visible_rows=[];self.until=0;self.start=0;self.hovered=False;self.pressed=None
        self.status='';self.waiting=False;self.on_voice_click=None
        self.setAttribute(Qt.WA_TranslucentBackground);self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor);self.setAccessibleName('打开桌宠消息列表');self.setToolTip('点击查看消息 · 右键收起')
        self.clock=QTimer(self);self.clock.timeout.connect(self.step)

    def end_reply(self):
        if self.visible_rows and self.visible_rows[-1].kind=='gesture':self.dismiss()

    def reply(self,name,text):
        if not self.mail.can_show() or self.mail.panel.isVisible():return
        if self.visible_rows and self.visible_rows[-1].kind!='gesture':return
        self.status='';self.waiting=False;self.on_voice_click=None
        self.setToolTip('');self.setAccessibleName(name+'，'+text)
        now=time.monotonic()
        # Reusing an open speech balloon must not replay its transparent first frame.
        self.start=now-.5 if self.isVisible() else now
        self.until=now+fit(7.5+len(text)*.19,9.,20.)
        self.visible_rows=[n.Notice('gesture',time.time(),name,'','',text,'gesture',True)]
        self.relocate();self.show();self.step()

    def voice_status(self,status='',waiting=False):
        if not self.visible_rows or self.visible_rows[-1].kind!='gesture':return
        # Keep diagnostics for the voice settings. They must not resize or redraw dialogue text.
        self.status=status;self.waiting=waiting
        self.until=max(self.until,time.monotonic()+(3 if status else 2))
        self.relocate();self.update()

    def offer_voice(self,callback):
        self.on_voice_click=callback
        self.setAccessibleName('给称呼配音并朗读');self.setCursor(Qt.PointingHandCursor)
        self.relocate();self.update()

    def push(self,item):
        self.end_reply()
        self.pressed=None;self.setAccessibleName('打开消息来源');self.setToolTip('点击该条打开来源 · 右键收起')
        now=time.monotonic();self.start=now;self.until=now+9
        self.visible_rows=(self.visible_rows+[item])[-3:]
        self.relocate();self.show();self.step()

    def relocate(self):
        w=self.mail.owner;area=w.work_area();mouth=mouth_position(w)
        left=w.geometry().center().x()>area.center().x()
        self.stem=round(w.width()*{'work':.35,'full':.24,'head':.21}[w.view]) if w.pet else 72
        if self.visible_rows and self.visible_rows[-1].kind=='gesture':
            row=self.visible_rows[-1]
            width=fit(max(QFontMetrics(font(15)).horizontalAdvance(row.line)+46,
                          QFontMetrics(font(13,True)).horizontalAdvance(row.source)+54+(24 if self.on_voice_click else 0)),152,316)
            count=len(lines(row.line,font(15),width-36,4))
            rect,self.left,self.tail=bubble_rect(area,mouth,width+self.stem,72+21*(count-1),left)
        else:rect,self.left,self.tail=bubble_rect(area,mouth,324+self.stem,16+len(self.visible_rows)*79,left)
        if rect!=self.geometry():self.setGeometry(rect)

    def dismiss(self):
        self.clock.stop();self.pressed=None;self.on_voice_click=None;self.visible_rows.clear();self.hovered=False;self.waiting=False;self.hide()

    def step(self):
        now=time.monotonic()
        if self.visible_rows and self.visible_rows[-1].kind=='gesture':
            owner=self.mail.owner
            if self.waiting and now-self.start>speech.AUDIO_TIMEOUT+30:self.voice_status('合成超时，请稍后再试')
            if self.waiting or (owner.audio is not None and owner.audio is owner.reaction_audio):
                self.until=max(self.until,now+3.5)
        if not self.mail.can_show() or (not self.hovered and now>=self.until):return self.dismiss()
        self.relocate();self.update();delay=16 if now-self.start<.48 or (not self.hovered and self.until-now<.55) else 45
        if self.clock.interval()!=delay or not self.clock.isActive():self.clock.start(delay)

    def enterEvent(self,event):self.hovered=True
    def leaveEvent(self,event):self.hovered=False;self.until=max(self.until,time.monotonic()+3.)
    def row_at(self,pos):
        if not self.visible_rows or self.visible_rows[-1].kind=='gesture':return None
        if not self.rect().contains(pos):return None
        if self.left and pos.x()>self.width()-self.stem or not self.left and pos.x()<self.stem:return None
        age=time.monotonic()-self.start
        shift=(1-fit(age/.27,0,1))**3*(79 if len(self.visible_rows)>1 else 10)
        i=int((pos.y()-6-shift)//79)
        return self.visible_rows[i] if 0<=i<len(self.visible_rows) else None

    def mousePressEvent(self,event):
        self.pressed=None
        if self.visible_rows and self.visible_rows[-1].kind=='gesture':
            if event.button()==Qt.RightButton:self.dismiss()
            else:self.until=max(self.until,time.monotonic()+5.)
        elif event.button()==Qt.LeftButton:self.pressed=self.row_at(event.pos())
        else:self.dismiss()

    def mouseReleaseEvent(self,event):
        item,self.pressed=self.pressed,None
        if event.button()==Qt.LeftButton and self.on_voice_click and self.rect().contains(event.pos()):
            callback=self.on_voice_click;self.on_voice_click=None
            self.setAccessibleName(self.visible_rows[-1].line);self.update();callback();return
        if event.button()==Qt.LeftButton and item is not None and self.row_at(event.pos()) is item:
            self.mail.activate(item)

    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        now=time.monotonic();gesture=bool(self.visible_rows and self.visible_rows[-1].kind=='gesture')
        phase=1-(1-fit((now-self.start)/(.46 if gesture else .27),0,1))**3
        fade=1 if self.hovered else fit((self.until-now)/(.52 if gesture else .25),0,1)
        p.setOpacity(fade*(.16+.84*fit((now-self.start)/.29,0,1) if gesture else 1.))
        w=self.width();h=self.height();x=5 if self.left else self.stem;right=w-self.stem if self.left else w-5
        path=QPainterPath();path.addRoundedRect(QRectF(x,3,right-x,h-9),16,16)
        tip=QPainterPath();tx=right if self.left else x;tip.moveTo(tx,self.tail-9)
        end=w-2 if self.left else 2
        tip.quadTo((tx+end)*.5,self.tail-2,end,self.tail);tip.quadTo((tx+end)*.5,self.tail+2,tx,self.tail+9);tip.closeSubpath()
        path=path.united(tip);p.setPen(Qt.NoPen)
        for i in range(4,0,-1):p.fillPath(path.translated(0,i),QColor(51,23,41,12))
        p.fillPath(path,QColor(PAPER));p.setClipPath(path)
        accent=self.mail.accent();p.translate(0,(1-phase)*(79 if len(self.visible_rows)>1 else 10))
        for i,item in enumerate(self.visible_rows):
            y=9+i*79;start=x+16;space=right-start-15
            if i:p.setPen(QColor('#e9dbe0'));p.drawLine(start,y-3,right-15,y-3)
            color='#af3a40' if item.kind=='job.failed' else accent
            p.setPen(Qt.NoPen);p.setBrush(QColor(color));p.drawEllipse(QPointF(start+3,y+13),3,3)
            op=links.action(item)
            if gesture and self.on_voice_click:
                p.save();p.translate(right-25,y+13)
                speaker=QPainterPath();speaker.moveTo(-8,-3);speaker.lineTo(-5,-3);speaker.lineTo(0,-7)
                speaker.lineTo(0,7);speaker.lineTo(-5,3);speaker.lineTo(-8,3);speaker.closeSubpath()
                p.fillPath(speaker,QColor(color));p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(color),1.6,Qt.SolidLine,Qt.RoundCap))
                for r in (4,8):p.drawArc(QRectF(-r,-r,2*r,2*r),-45*16,90*16)
                p.restore()
            reserve=(38 if self.on_voice_click else 14) if gesture else 153 if op else 72
            p.setFont(font(13,True));p.setPen(QColor(color));p.drawText(start+13,y+18,p.fontMetrics().elidedText(item.source,Qt.ElideRight,space-reserve))
            if op:
                p.setFont(font(12,True));p.drawText(QRect(right-155,y+2,91,22),Qt.AlignRight|Qt.AlignVCenter,op.label)
            if item.kind!='gesture':
                p.setFont(font(12));p.setPen(QColor(SUB));p.drawText(QRect(right-69,y+2,54,22),Qt.AlignRight|Qt.AlignVCenter,clock_text(item))
            p.setFont(font(15));p.setPen(QColor(INK))
            text=item.line.removeprefix(n.clip(item.source,14)+' 提醒你：')
            for j,line in enumerate(lines(text,p.font(),space,4 if item.kind=='gesture' else 2)):
                p.drawText(start,y+41+21*j,line)
        p.end()


def label(text,kind=''):
    l=QLabel();l.setTextFormat(Qt.PlainText);l.setText(text);l.setObjectName(kind);return l


def button(text,fn,kind='flat'):
    b=QPushButton(text);b.clicked.connect(lambda checked=False:fn());b.setMinimumHeight(34);b.setCursor(Qt.PointingHandCursor);b.setObjectName(kind);return b


class Panel(QWidget):
    def __init__(self,m):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground);self.setWindowTitle('DeskMuse 消息');self.mail=m
        self.scope='全部';self.drag=None
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);paper=QFrame();paper.setObjectName('paper');outer.addWidget(paper)
        layout=QVBoxLayout(paper);layout.setContentsMargins(18,13,18,14);layout.setSpacing(9)
        top=QHBoxLayout();layout.addLayout(top);top.addWidget(label('消息','heading'));self.count=label('','source');top.addWidget(self.count);top.addStretch()
        self.mark=button('全部已读',self.mark_all);top.addWidget(self.mark);top.addWidget(button('收起',self.hide))
        self.search=QLineEdit();self.search.setPlaceholderText('搜索应用、任务或消息');self.search.setMinimumHeight(38);self.search.setClearButtonEnabled(True);self.search.textChanged.connect(self.refresh);layout.addWidget(self.search)
        bar=QHBoxLayout();layout.addLayout(bar);bar.setSpacing(5);self.tabs={}
        for key in ['全部','未读','天枢','Windows']:
            b=button(key,lambda k=key:self.select(k),'tab');b.setCheckable(True);bar.addWidget(b);self.tabs[key]=b
        self.rows=QListWidget();self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.rows.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel);self.rows.itemClicked.connect(self.open_item);self.rows.itemActivated.connect(self.open_item);layout.addWidget(self.rows,1)
        self.empty=label('','muted');self.empty.setWordWrap(True);self.empty.setAlignment(Qt.AlignCenter);layout.addWidget(self.empty,1)
        self.detail=QTextEdit();self.detail.setReadOnly(True);self.detail.setAcceptRichText(False);self.detail.setFixedHeight(112);self.detail.setAccessibleName('消息详情');layout.addWidget(self.detail);self.detail.hide()
        self.current=None;self.read_aloud=button('朗读本条',self.read_current,'go')
        actions=QHBoxLayout();layout.addLayout(actions)
        self.go=button('打开来源',self.open_current,'go');self.go.hide();actions.addWidget(self.go)
        self.read_aloud.setObjectName('flat');self.read_aloud.hide();actions.addWidget(self.read_aloud)
        self.feedback=label('','muted');self.feedback.setWordWrap(True);self.feedback.hide();layout.addWidget(self.feedback)
        self.sources=label('','muted');layout.addWidget(self.sources)
        foot=QHBoxLayout();layout.addLayout(foot);self.options=button('设置',self.configure);foot.addWidget(self.options);foot.addStretch();foot.addWidget(button('清空本次列表',self.clear))
        self.resize(400,555);QShortcut(QKeySequence('Escape'),self,activated=self.hide)
        QShortcut(QKeySequence('Ctrl+F'),self,activated=self.search.setFocus)

    def configure(self):
        self.hide();self.mail.owner.settings(5)
    def select(self,k):
        self.scope=k;self.current=None;self.detail.hide();self.refresh();self.rows.scrollToTop()
    def clear(self):
        self.mail.box.items.clear();self.current=None;self.detail.clear();self.mail.silence();self.detail.hide();self.refresh();self.mail.update_count()
    def mark_all(self):
        self.mail.box.mark_all();self.refresh();self.mail.update_count()
    def read_current(self):
        item=self.current;w=self.mail.owner
        if not item or not item.speakable or w.busy or w.mic or w.voice_dialog:return
        if not speech.selected():
            self.hide();w.voice_settings();return
        w.stop();w.speak_line(item.line)
    def open_current(self):
        if self.current and self.detail.isVisible():self.mail.activate(self.current)
    def open_item(self,row):
        self.show_item(row.data(Qt.UserRole))
    def show_item(self,item,reason=''):
        if not item:return
        item.read=True;self.current=item
        self.feedback.setText(reason);self.feedback.setVisible(bool(reason))
        text='\n'.join(s for s in [item.title,item.body] if s)
        self.detail.setPlainText(text);self.detail.show();self.refresh();self.mail.update_count()
    def refresh(self,*args):
        top=self.rows.verticalScrollBar().value();self.rows.clear();q=self.search.text().casefold().strip()
        for k,b in self.tabs.items():b.setChecked(self.scope==k)
        self.count.setText(str(self.mail.box.unread)+' 条未读');self.mark.setEnabled(bool(self.mail.box.unread))
        self.sources.setText(self.mail.status_text())
        for m in self.mail.box.items:
            if self.scope=='未读' and m.read:continue
            if self.scope=='天枢' and not m.hub or self.scope=='Windows' and m.hub:continue
            if q and q not in ' '.join((m.line,m.title,m.source,m.body)).casefold():continue
            row=QListWidgetItem();row.setSizeHint(QSize(0,91));row.setData(Qt.UserRole,m);row.setData(Qt.AccessibleTextRole,m.source+' '+m.line)
            self.rows.addItem(row);record=QWidget();record.setAttribute(Qt.WA_TransparentForMouseEvents)
            block=QVBoxLayout(record);block.setContentsMargins(6,8,9,7);block.setSpacing(3)
            meta=QHBoxLayout();meta.setSpacing(8);block.addLayout(meta)
            op=links.action(m);source=label(n.clip(m.source,11 if op else 16),'muted' if m.read else 'source');meta.addWidget(source);meta.addStretch()
            if op:
                record.setAttribute(Qt.WA_TransparentForMouseEvents,False)
                jump=button(op.label,lambda item=m:self.mail.activate(item),'flat');jump.setMinimumHeight(28)
                jump.setAccessibleName(op.label+' · '+m.source);meta.addWidget(jump)
            if not m.read:meta.addWidget(label('未读','source'))
            meta.addWidget(label(clock_text(m),'muted'))
            body=label('');body.setWordWrap(False);body.setText('\n'.join(lines(m.line.removeprefix(n.clip(m.source,14)+' 提醒你：'),font(14),self.width()-74)));body.setAlignment(Qt.AlignTop|Qt.AlignLeft);block.addWidget(body,1)
            self.rows.setItemWidget(row,record)
        has=self.rows.count()>0;self.rows.setVisible(has);self.empty.setVisible(not has)
        self.empty.setText('没有匹配的消息' if q else ('未读消息都看完了' if self.scope=='未读' else '暂时没有新消息\n\n新通知会出现在这里，最多保留本次运行的 100 条。'))
        if self.sender() is self.search:self.detail.hide()
        if self.detail.isHidden():self.feedback.hide()
        op=links.action(self.current)
        self.go.setVisible(bool(op) and not self.detail.isHidden())
        if op:self.go.setText(op.label)
        self.read_aloud.setVisible(not self.detail.isHidden())
        self.read_aloud.setEnabled(bool(self.current and self.current.speakable))
        self.read_aloud.setText('朗读本条…' if speech.selected() else '配置在线语音…')
        self.rows.verticalScrollBar().setValue(top)
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton and e.pos().y()<60:self.drag=e.globalPos()-self.pos()
    def mouseMoveEvent(self,e):
        if self.drag is not None:self.move(e.globalPos()-self.drag)
    def mouseReleaseEvent(self,e):self.drag=None


class _SessionPrefix(c.Structure):
    # WTSINFOEXW has an eight-byte-aligned level union. Only the first three fields are needed.
    _fields_=[('level',c.c_uint32),('padding',c.c_uint32),('session',c.c_uint32),
              ('state',c.c_int32),('flags',c.c_int32)]


_wts=c.WinDLL('Wtsapi32.dll') if sys.platform=='win32' else None


def session_unlocked():
    api=_wts
    ptr=c.c_void_p();size=c.c_uint32()
    if not api.WTSQuerySessionInformationW(None,-1,25,c.byref(ptr),c.byref(size)):return False
    try:
        if not ptr.value or size.value<c.sizeof(_SessionPrefix):return False
        info=_SessionPrefix.from_address(ptr.value)
        return info.level==1 and info.state==0 and info.flags==1
    finally:api.WTSFreeMemory(ptr)


def unlocked():
    if sys.platform!='win32':return True
    u=c.windll.user32;u.OpenInputDesktop.restype=c.c_void_p
    h=u.OpenInputDesktop(0,False,0x100)
    if not h:return False
    # An ordinary foreground transition can have no active HWND. That is not a lock event.
    try:return session_unlocked()
    finally:u.CloseDesktop(c.c_void_p(h))


class Mailbox(QObject):
    prepared=pyqtSignal(int,object,str)
    opened=pyqtSignal(object,bool)
    def __init__(self,owner,live=False):
        super().__init__(owner);self.owner=owner;self.box=n.Inbox();self.live=live
        self.settings=QSettings('DeskMuse','Notices') if live else None
        read=lambda k,default:self.settings.value(k,default,type=bool) if self.settings else default
        self.paused=read('paused',False);self.smart=read('smart',False)
        self.interaction=read('interaction',True)
        self.sound=read('sound',True);self.cue=None;self.last_cue=-100.;self.cue_audio=None
        self.last_open=None;self.open_time=-10.;self.opening=None
        self.opened.connect(self.after_open)
        self.win=self.hub='连接中';self.pending=deque(maxlen=6);self.epoch=0;self.busy=False;self.stopped=False
        self.bubble=Bubble(self);self.panel=Panel(self);self.panel.setStyleSheet(theme(owner.actor))
        self.badge=button('',self.open_list,'unread');self.badge.setParent(owner)
        self.badge.setMinimumHeight(0);self.badge.setFocusPolicy(Qt.NoFocus);self.badge.setToolTip('查看未读消息');self.badge.hide()
        owner.installEventFilter(self)
        self.prepared.connect(self.finish);self.source=None;self.clock=QTimer(self);self.clock.timeout.connect(self.pump)
        if live:
            self.source=n.Receiver(self);self.source.arrived.connect(self.accept);self.source.status.connect(self.status);self.source.start();self.clock.start(300)

    def eventFilter(self,obj,event):
        if obj is getattr(self,'owner',None) and not getattr(self,'stopped',True) and event.type() in (QEvent.Resize,QEvent.Show):
            self.update_count()
        return False
    def update_count(self):
        count=self.box.unread;w=self.owner
        w.inbox_button.setText('消息' if not count else '消息 '+str(count))
        self.badge.setText(str(count) if count<100 else '99+')
        self.badge.setAccessibleName(f'查看 {count} 条未读消息')
        self.badge.setStyleSheet('QPushButton#unread{background:'+self.accent()+';color:white;font-size:12px;font-weight:600;border-radius:11px;border:1px solid #fffaf6;padding:0}')
        size=22 if w.view=='head' and count<10 else 29
        self.badge.setFixedSize(size,22);self.badge.move(w.width()-size,0);self.badge.setVisible(bool(w.pet and count and not self.paused and not self.stopped))
        w.update()
    def accent(self):return TONES.get(self.owner.actor.info['name'],'#963459')
    def status_text(self):return f'Windows · {self.win}      天枢 · {self.hub}'
    def status(self,win,hub):
        previous=self.win
        self.win,self.hub=win,hub
        if self.panel.isVisible():self.panel.sources.setText(self.status_text())
        if win!=previous and win in ('访问被拒绝','待授权','不可用'):
            self.accept(n.Notice('status:'+win,time.time(),'DeskMuse','Windows 通知未接入',
                '请检查通知访问权限。若已开启请勿打扰，请先恢复系统横幅。',
                '我收不到 Windows 通知了，请先检查权限或恢复系统横幅。',private=True))
    def can_show(self):
        w=self.owner
        return not (self.stopped or self.paused or w.isMinimized() or not w.isVisible())
    def allow_interaction_audio(self):
        # Quiet hours apply to unsolicited notification sounds, not user interactions.
        return self.interaction and self.can_show() and (not self.live or unlocked())
    def accept(self,item):
        if self.stopped or not self.box.add(item):return
        self.update_count()
        if self.panel.isVisible():self.panel.refresh()
        if item.silent or not self.can_show() or (self.live and (time.time()-item.when>45 or not unlocked())):return
        if not self.panel.isVisible():self.bubble.push(item)
        if item.speakable and self.sound and n.can_speak(time.localtime().tm_hour) and speech.selected():
            # A burst gets one short alert. No notification text ever goes into the sound queue.
            priority={'job.needs_attention':3,'job.failed':2,'job.cancelled':2,'job.completed':1}.get(item.kind,0)
            now=time.monotonic()
            if (now-self.last_cue>=6 or priority>0) and (not self.cue or priority>=self.cue[0]):
                self.cue=priority,now
        if item.speakable and self.smart:
            self.pending.append((time.monotonic(),item))
        if self.owner.pet and self.owner.companion.pose in (7,17,18,19,20):return
        if not self.owner.busy and not self.owner.audio and not self.owner.mic and self.owner.mood=='平静':
            self.owner.select_mood('浅笑' if item.kind=='job.completed' else '好奇')
            self.owner.mood_end=time.monotonic()+.85

    def cancel_cue(self):
        self.cue=None
        if self.cue_audio is not None and self.owner.audio is self.cue_audio:
            self.cue_audio.stop();self.owner.audio=None;self.owner.opening=0
        self.cue_audio=None

    def play_cue(self):
        if not self.cue:return
        priority,when=self.cue;now=time.monotonic();w=self.owner
        if now-when>8 or not self.sound or not n.can_speak(time.localtime().tm_hour):
            self.cue=None;return
        if w.audio or w.mic or w.busy or now-self.last_cue<3:return
        self.cue=None
        ref=speech.selected()
        if not ref:return
        self.last_cue=now
        if ref!=getattr(speech,'PRESET',None):
            QApplication.beep();return
        filename=('message','done','failed','attention')[priority]+'.wav'
        try:
            audio=(Path(__file__).resolve().parent/'art'/'alerts'/filename).read_bytes()
            voice.check_recording(audio)
        except (OSError,ValueError):
            QApplication.beep();return
        w.play(audio);self.cue_audio=w.audio

    def pump(self):
        w=self.owner
        if self.cue_audio is not w.audio:self.cue_audio=None
        if w.voice_dialog:return
        if not self.can_show() or ((self.cue or self.cue_audio or self.pending or self.panel.isVisible() or self.bubble.isVisible()) and self.live and not unlocked()):
            self.cancel_cue()
            if w.reaction_audio is not None or w.line_due or self.bubble.waiting:w.cancel_line()
            if self.pending or self.busy or self.bubble.isVisible():self.silence()
            if self.panel.isVisible() and not (self.paused and unlocked()):self.panel.hide()
            return
        self.play_cue()
        if self.busy or not self.pending or (w.audio and w.audio is not self.cue_audio) or w.mic or w.busy:return
        then,item=self.pending.popleft()
        if time.monotonic()-then>20:return
        ticket=self.epoch;self.busy=True
        port,model=w.port,w.model
        def task():
            try:text=n.rewrite(item,port,model)
            except Exception:text=item.line
            try:self.prepared.emit(ticket,item,text)
            except RuntimeError:pass
        threading.Thread(target=task,daemon=True,name='NoticeRewrite').start()

    def finish(self,ticket,item,text):
        if ticket!=self.epoch or self.stopped:return
        self.busy=False
        if not self.can_show() or (self.live and not unlocked()):return
        item.line=text;self.bubble.update()
        if self.panel.isVisible():self.panel.refresh()

    def silence(self):
        self.cancel_cue()
        self.epoch+=1;self.busy=False;self.pending.clear();self.bubble.dismiss()
    def set_paused(self,value):self.change('paused',value)
    def change(self,key,value):
        setattr(self,key,value)
        if self.settings:self.settings.setValue(key,value)
        if key=='sound' and not value:self.cancel_cue()
        if (key=='interaction' and not value) or (key=='paused' and value):self.owner.cancel_line()
        if key=='paused' and value:self.silence()
        if key=='smart' and not value:
            self.epoch+=1;self.pending.clear();self.busy=False
        self.update_count()
    def activate(self,item):
        if self.stopped or self.opening is not None or not any(item is row for row in self.box.items):return
        now=time.monotonic()
        if self.last_open==item.uid and now-self.open_time<.8:return
        self.last_open,self.open_time=item.uid,now
        op=links.action(item)
        if not op:
            self.open_list();self.panel.show_item(item,'此通知没有可用的跳转入口。');return
        self.opening=item
        def start():
            try:ok=links.open_source(item)
            except Exception:ok=False
            try:self.opened.emit(item,bool(ok))
            except RuntimeError:pass
        threading.Thread(target=start,name='OpenNotice',daemon=True).start()

    def after_open(self,item,ok):
        self.opening=None
        if self.stopped or not any(item is row for row in self.box.items):return
        if ok:
            item.read=True;self.update_count()
            if self.panel.isVisible():self.panel.hide()
            if item in self.bubble.visible_rows:
                self.bubble.visible_rows.remove(item)
                if self.bubble.visible_rows:
                    self.bubble.relocate();self.bubble.update()
                else:self.bubble.dismiss()
            return
        self.open_list()
        self.panel.show_item(item,'未能打开来源，已保留详情。可在原应用或系统通知中心查看。')

    def open_list(self):
        self.bubble.dismiss();p=self.panel;w=self.owner;a=w.work_area();p.setStyleSheet(theme(w.actor))
        p.detail.hide();p.search.clear();p.scope='全部';p.rows.scrollToTop()
        p.resize(min(400,a.width()-20),min(555,a.height()-20));x=w.x()-p.width()-8 if w.x()>a.center().x() else w.x()+w.width()+8
        p.move(fit(x,a.left()+6,a.right()-p.width()-5),fit(w.y(),a.top()+6,a.bottom()-p.height()-5))
        p.refresh();p.show();p.raise_();p.activateWindow()
    def close(self):
        if self.stopped:return
        self.owner.removeEventFilter(self)
        self.stopped=True;self.clock.stop()
        if self.source:self.source.halt.set()
        self.silence();self.badge.hide();self.panel.close();self.bubble.close()
