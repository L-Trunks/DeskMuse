"""Single settings surface shared by pet, chat and inbox. No network calls on open."""
import os,sys
from PyQt5.QtCore import Qt,QTimer,QSize
from PyQt5.QtGui import QPixmap,QIcon
from pathlib import Path
from PyQt5.QtWidgets import (QDialog,QWidget,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,
    QStackedWidget,QScrollArea,QFrame,QComboBox,QLineEdit,QCheckBox,QSizePolicy,QToolButton,QGridLayout,QTabWidget)
import chat_api,persona
from feiyue import VIEWS,POSES
from notice_ui import label,button,theme


class Center(QDialog):
    def __init__(self,w,speech,sizes,expressions,start=0):
        super().__init__(w,Qt.Dialog|Qt.WindowCloseButtonHint|Qt.WindowMinMaxButtonsHint)
        self.w=w;self.speech=speech;self.nav=[];self.preview=False;self.review=False
        self.setWindowTitle('DeskMuse · 设置');self.setStyleSheet(theme(w.actor)+'''
QDialog#center,QWidget#page,QScrollArea {background:#fffaf6;border:none}
QFrame#rail {background:#f5ebeb;border-right:1px solid #e8d8dd}
QPushButton#nav {background:transparent;border:none;text-align:left;padding:0 13px;color:#5c4757;font-size:15px}
QPushButton#nav:hover {background:#f0dfe1}
QPushButton#nav:checked {background:#fffaf6;color:#852a4d;font-weight:600}
QLabel#brand {font: bold 21px Georgia;color:#702441;padding:10px 12px 18px}
QCheckBox {spacing:10px;min-height:34px}
QTabWidget::pane {border:none}
QTabBar::tab {padding:9px 14px;border-bottom:2px solid transparent;color:#705d6b}
QTabBar::tab:selected {border-color:#923758;color:#782744;font-weight:600}
QToolButton#look {background:#f7eeee;color:#553346;border:2px solid transparent;border-radius:12px;font-size:12px;padding:2px}
QToolButton#look:hover {background:#f2e0df;border-color:#c593a5}
QToolButton#look:checked {background:#f7e3e6;border-color:#953957;color:#76223f;font-weight:600}
QLabel#saved {padding:8px;color:#2b6651;background:#e1efe6;border-radius:8px}
''');self.setObjectName('center')
        base=QHBoxLayout(self);base.setContentsMargins(0,0,0,0);base.setSpacing(0)
        rail=QFrame();rail.setObjectName('rail');rail.setFixedWidth(177);base.addWidget(rail)
        side=QVBoxLayout(rail);side.setContentsMargins(12,16,12,14);side.setSpacing(6)
        side.addWidget(label('DeskMuse','brand'));self.pages=QStackedWidget();base.addWidget(self.pages,1)
        self.api=chat_api.Settings(w);self.voice=speech.Settings(w);self.role=persona.Editor(w,speech)
        self.role.sync_requested.connect(self.sync_roles)
        self.prefix_job=None;w.bank.ready.connect(self.prefix_finished)
        self.roles={w.actor.info['name']:self.role};self.outfit_start=w.index
        self.pack=button(w.bank.title(),self.prepare)
        self.voice.layout().addWidget(self.pack)
        if w.mail:
            self.check(self.voice.layout(),'互动语音 · 触摸和内置对话（全天）',w.mail.interaction,lambda value:w.mail.change('interaction',value))
            if w.mail.bubble.status:
                issue=label('上次互动 · '+w.mail.bubble.status,'muted');issue.setWordWrap(True)
                self.voice.layout().addWidget(issue)
        self.before=w.identity(),w.book.lines(w.actor.info['name']);self.prior=speech.selected()
        self.api.base.setAccessibleName('服务器地址 Base URL');self.api.key.setAccessibleName('对话 API Key')
        for l in self.api.findChildren(QLabel):
            if l.text()=='对话模型':l.setText('对话 API')
            if l.text().startswith('服务地址'):l.setText('服务器地址 · Base URL')
        for name,page in [('对话 API',self.api),('语音与音色',self.voice),('人设与台词',self.role),
                          ('记忆卡',self.memory()),('外观与互动',self.behavior(sizes,expressions)),('消息通知',self.notifications())]:
            index=len(self.nav);b=button(name,lambda i=index:self.show_page(i),'nav');b.setMinimumHeight(44);b.setCheckable(True);b.setAutoDefault(False)
            self.nav.append(b);side.addWidget(b)
            area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.NoFrame);area.setAlignment(Qt.AlignHCenter|Qt.AlignTop)
            shell=QWidget();shell.setObjectName('page');box=QVBoxLayout(shell);box.setContentsMargins(0,0,0,0)
            if isinstance(page,QDialog):
                page.setParent(shell,Qt.Widget);page.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Preferred)
                page.accepted.connect(lambda i=index:self.applied(i));page.rejected.connect(self.reject)
                for btn in page.findChildren(QPushButton):
                    if btn.text()=='保存':btn.setText('保存此页')
                    if btn.text()=='取消':btn.hide()
            box.addWidget(page,0,Qt.AlignHCenter|Qt.AlignTop);box.addStretch();area.setWidget(shell);self.pages.addWidget(area)
        side.addStretch();self.status=label('','saved');self.status.hide();side.addWidget(self.status)
        close=button('关闭设置',self.accept,'go');close.setMinimumHeight(39);close.setAutoDefault(False);side.addWidget(close)
        a=w.work_area();self.resize(min(710,a.width()-28),min(680,a.height()-48));self.show_page(start)
        self.place_clear()

    def place_clear(self):
        w=self.w;a=w.work_area();p=w.geometry();space=28
        room=max(p.left()-a.left(),a.right()-p.right())-space-12
        if 490<=room<self.width() and max(p.top()-a.top(),a.bottom()-p.bottom())<self.height()+42:
            self.resize(room,self.height())
        x=p.left()-self.width()-space if p.center().x()>a.center().x() else p.right()+space
        y=p.center().y()-self.height()//2
        if x<a.left() or x+self.width()>a.right():
            if p.top()-a.top()>self.height()+42:y=p.top()-self.height()-42
            elif a.bottom()-p.bottom()>self.height()+42:y=p.bottom()+space
        self.move(max(a.left()+6,min(x,a.right()-self.width()-12)),max(a.top()+6,min(y,a.bottom()-self.height()-42)))

    def try_on(self,index):
        w=self.w;actor=w.wardrobe[index]['name']
        if w.index!=index:
            if self.role.waiting:
                self.status.setText('正在生成，请稍后试穿');self.status.show();self.update_outfit();return
            w.choose(index)
            if actor!=self.role.actor:
                previous=self.role;self.role=self.roles.get(actor)
                if self.role is None:
                    self.role=persona.Editor(w,self.speech);self.roles[actor]=self.role
                    self.role.sync_requested.connect(self.sync_roles)
                    self.role.setParent(previous.parentWidget(),Qt.Widget)
                    self.role.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Preferred)
                    self.role.accepted.connect(lambda:self.applied(2));self.role.rejected.connect(self.reject)
                    for b in self.role.findChildren(QPushButton):
                        if b.text()=='保存':b.setText('保存此页')
                        if b.text()=='取消':b.hide()
                previous.hide();layout=previous.parentWidget().layout();layout.removeWidget(previous)
                layout.insertWidget(0,self.role,0,Qt.AlignHCenter|Qt.AlignTop);self.role.show()
                self.role.call.setText(previous.call.text());self.role.user.setPlainText(previous.user.toPlainText())
                self.before=w.identity(),w.book.lines(actor)
            self.status.hide()
        self.update_outfit()

    def sync_roles(self):
        src=self.role;book=self.w.book
        if src.waiting:return
        try:profile=src.role()
        except ValueError as exc:src.hint.setText(str(exc));return
        if not profile.pet and profile.tone=='自然':
            src.hint.setText('请先填写桌宠人设或选择语气。');return
        missing=[];configured=[];pending=[]
        for name in dict.fromkeys(row['name'] for row in self.w.wardrobe):
            if name==src.actor:continue
            editor=self.roles.get(name);old=book.get(name)
            if editor and (editor.pet.toPlainText(),editor.tone.currentText())!=(old.pet,old.tone):
                pending.append(name);continue
            (configured if book.configured(name) else missing).append(name)
        dialog=QDialog(self);dialog.setWindowTitle('同步到其他角色');dialog.setFixedWidth(410)
        dialog.setStyleSheet('QDialog{background:#fffaf6}')
        layout=QVBoxLayout(dialog);layout.setContentsMargins(20,20,20,18);layout.setSpacing(12)
        layout.addWidget(label('同步'+src.actor+'的人设与语气','heading'))
        note=label('保存当前页，并把人设和语气复制给其他角色。各自的昵称和专属台词保留，之后仍可单独修改。','muted')
        note.setWordWrap(True);layout.addWidget(note)
        layout.addWidget(label('待补充 · '+('、'.join(missing) or '没有空白角色'),'source'))
        if pending:layout.addWidget(label('有未保存的人设，已跳过 · '+'、'.join(pending),'muted'))
        replace=QCheckBox('同时替换已设定的角色');replace.setObjectName('replaceProfiles')
        if configured:
            layout.addWidget(replace);layout.addWidget(label('已设定 · '+'、'.join(configured),'muted'))
        footer=QHBoxLayout();layout.addLayout(footer);footer.addStretch()
        footer.addWidget(button('取消',dialog.reject));ok=button('',dialog.accept,'go');ok.setObjectName('applyProfiles');footer.addWidget(ok)
        ok.setStyleSheet('QPushButton:enabled{background:#923758;color:white;font-weight:600}');ok.setMinimumHeight(40)
        def update():
            count=len(missing)+(len(configured) if replace.isChecked() else 0)
            ok.setText(('替换并同步' if replace.isChecked() else '只补空白')+f'（{count} 位）');ok.setEnabled(count>0)
        replace.toggled.connect(update);update()
        accepted=dialog.exec_();overwrite=replace.isChecked();dialog.deleteLater()
        if not accepted:return
        names=missing+(configured if overwrite else [])
        if not names or not src.save(sync=names,replace=overwrite):return
        for name in names:
            if name in self.roles:
                editor=self.roles[name];editor.pet.setPlainText(profile.pet);editor.tone.setCurrentText(profile.tone)
        self.status.setText(f'已同步 {len(names)} 位角色')

    def update_outfit(self):
        w=self.w
        for idx,b in enumerate(self.outfits):b.setChecked(idx==w.index)
        self.outfit_name.setText(w.actor.info['name']+' · '+w.actor.info['look'])
        self.restore_outfit.setEnabled(w.index!=self.outfit_start)
        pic=QPixmap(str(Path(__file__).resolve().parent/'art'/'poses'/w.actor.info['id']/'0.png'))
        self.look_preview.setPixmap(pic.scaled(125,210,Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def show_page(self,index):
        self.status.hide();self.pages.setCurrentIndex(index)
        for i,b in enumerate(self.nav):b.setChecked(i==index)
        if index==1:self.pack.setText(self.w.bank.title())
        if index==5 and self.w.mail:self.sources.setText(self.w.mail.status_text())

    def applied(self,index):
        w=self.w;page=(self.api,self.voice,self.role)[index]
        page.show()
        if index==0:
            self.api.old=chat_api.current();self.api.destination_changed();w.history=[];w.pending=''
        elif index==1:
            if hasattr(self.voice,'key'):self.voice.key.clear()
            changed=self.prior!=self.speech.selected();self.prior=self.speech.selected()
            if changed:
                w.bank.stop();self.review=True;self.api.direct.setChecked(False)
                chat_api.clear_direct()
            self.pack.setText(w.bank.title())
            if self.voice.audition:self.preview=True;self.accept();return
        else:
            w.history=[];w.pending='';w.select_mood('平静');role=w.identity()
            after=role,w.book.lines(w.actor.info['name'])
            if self.before!=after:w.bank.stop();self.review=True;self.before=after
        self.saved()
        if index in (1,2) and w.bank.needs_prefix():
            self.review=False
            accepted=w.bank.offer_prefix(self)
            self.prefix_job=(self.speech.selected(),w.identity().prefix()) if accepted else None
            self.status.setText('称呼正在配音' if accepted else '已保存 · 称呼未配音')
            self.pack.setText(w.bank.title())

    def prefix_finished(self,ref,text,audio,error):
        if self.prefix_job!=(ref,text):return
        self.prefix_job=None;self.pack.setText(self.w.bank.title())
        if ref==self.speech.selected() and text==self.w.identity().prefix():
            ready=audio and not error and not self.w.bank.needs_prefix()
            self.status.setText('称呼已配音' if ready else '称呼配音超时，请重试' if '超时' in error else '称呼配音失败，请重试')

    def saved(self):
        self.status.setText('已保存当前页');self.status.show()

    def section(self,title):
        page=QWidget();page.setFixedWidth(482);v=QVBoxLayout(page);v.setContentsMargins(22,20,22,18);v.setSpacing(11);v.addWidget(label(title,'heading'));return page,v

    def memory(self):
        page,v=self.section('记忆卡');w=self.w
        v.addWidget(label('偏好名称','source'));key=QComboBox();key.setEditable(True);key.addItems(list(w.notes) or ['饮品']);key.setMinimumHeight(40);key.lineEdit().setMaxLength(20);v.addWidget(key)
        v.addWidget(label('内容','source'));value=QLineEdit();value.setMinimumHeight(40);value.setMaxLength(100);v.addWidget(value)
        key.currentTextChanged.connect(lambda k:value.setText(w.notes.get(k,'')));value.setText(w.notes.get(key.currentText(),''))
        info=label('只保存在本机。内容留空并保存可移除该条。','muted');info.setWordWrap(True);v.addWidget(info)
        summary=label(w.recall());summary.setWordWrap(True)
        def store():
            try:w.edit_note(key.currentText(),value.text())
            except (ValueError,OSError) as error:info.setText(str(error));return
            summary.setText(w.recall());key.clear();key.addItems(list(w.notes) or ['饮品']);self.saved()
        v.addWidget(button('保存此页',store,'go'));v.addWidget(label('现有偏好','source'));v.addWidget(summary);v.addStretch();return page

    def check(self,v,text,initial,fn):
        b=QCheckBox(text);b.setChecked(initial);b.toggled.connect(fn);v.addWidget(b);return b

    def behavior(self,sizes,expressions):
        page,v=self.section('外观与互动');v.setSpacing(6);w=self.w
        tabs=QTabWidget();v.addWidget(tabs)
        closet=QWidget();tabs.addTab(closet,'换装试穿');tab=QWidget();tabs.addTab(tab,'动作与联动')
        rack=QVBoxLayout(closet);rack.setContentsMargins(0,12,0,0);rack.setSpacing(10)
        row=QHBoxLayout();rack.addLayout(row);self.look_preview=QLabel();self.look_preview.setFixedSize(128,214);self.look_preview.setAlignment(Qt.AlignCenter);row.addWidget(self.look_preview)
        intro=QVBoxLayout();row.addLayout(intro,1);intro.setSpacing(10);intro.addStretch()
        self.outfit_name=label('','heading');intro.addWidget(self.outfit_name)
        tip=label('点击下方造型，桌宠同步换装。\n关闭设置后保留当前造型。','muted');tip.setFixedWidth(235);intro.addWidget(tip)
        self.restore_outfit=button('换回原造型',lambda:self.try_on(self.outfit_start),'go');self.restore_outfit.setFixedWidth(132);intro.addWidget(self.restore_outfit);intro.addStretch()
        grid=QGridLayout();grid.setSpacing(6);rack.addLayout(grid);self.outfits=[]
        for index,look in enumerate(w.wardrobe):
            btn=QToolButton();btn.setObjectName('look');btn.setFixedSize(82,118);btn.setIconSize(QSize(72,82));btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            btn.setText(look['look']);btn.setCheckable(True);btn.setCursor(Qt.PointingHandCursor)
            title=look['name']+' · '+look['look'];btn.setToolTip(title);btn.setAccessibleName(title)
            icon=QPixmap(str(Path(__file__).resolve().parent/'art'/'poses'/look['id']/'10.png'))
            btn.setIcon(QIcon(icon.scaled(72,82,Qt.KeepAspectRatio,Qt.SmoothTransformation)))
            btn.clicked.connect(lambda checked=False,i=index:self.try_on(i));grid.addWidget(btn,index//5,index%5);self.outfits.append(btn)
        self.update_outfit();rack.addStretch()
        v=QVBoxLayout(tab);v.setContentsMargins(0,10,0,0);v.setSpacing(5)
        if sys.platform=='win32':
            import login_start
            self.login=QCheckBox('登录 Windows 后自动启动桌宠')
            self.login.setToolTip('仅当前账户，自动以桌前形态启动。移动文件夹后请重新勾选。')
            v.addWidget(self.login)
            try:self.login.setChecked(login_start.enabled())
            except Exception:
                self.login.setEnabled(False);self.login.setText('请在 Windows 启动文件夹检查已有的 DeskMuse.lnk')
            self.login.clicked.connect(self.set_login)
        else:v.addWidget(label('更改后立即生效','muted'))
        def combo(title,items,chosen,fn):
            v.addWidget(label(title,'source'));b=QComboBox();b.setMinimumHeight(38)
            for k,t in items:b.addItem(t,k)
            b.setCurrentIndex(b.findData(chosen));b.activated.connect(lambda i:fn(b.itemData(i)));v.addWidget(b);return b
        def shape(key):
            w.set_view(key);auto.setChecked(w.companion.auto);follow.setEnabled(key=='full');self.place_clear()
        view=combo('桌宠形态',[(k,item[0]) for k,item in VIEWS.items()],w.view,shape)
        def resize(height):
            if w.pet:w.set_size(height);self.place_clear()
            else:w.pet_height=height
        combo('大小',[(h,t) for t,h in sizes.items()],w.pet_height,resize)
        def switch(value):
            w.set_auto(value);view.setCurrentIndex(view.findData(w.view));follow.setEnabled(w.view=='full')
        auto=self.check(v,'自动切换 · 忙时工作，闲时离桌',w.companion.auto,switch)
        auto.setToolTip('取消勾选可固定当前形态。自动模式下选桌前工作，空闲约 45 秒后离桌。')
        daily=self.check(v,'自主活动 · 按本地时间吃饭、玩耍和睡觉',w.companion.lively,w.set_lively)
        daily.setToolTip('全身模式下闲时按作息活动。深夜持续工作会犯困，睡醒后逐渐恢复。关闭可停用作息和疲态。')
        self.check(v,'键鼠联动 · 桌前显示按键位置',w.linked,w.set_linked)
        follow=self.check(v,'点击后走到落点旁 · 仅全身',w.follow,w.set_follow);follow.setEnabled(w.view=='full')
        self.check(v,'鼠标停稳后回应一次',w.hover_enabled,w.set_hover)
        combo('表情',[(x,x) for x in expressions],w.mood,w.select_mood)
        def perform(slot):
            self.accept()
            def play():
                if not w.pet:w.close_chat()
                w.perform(slot)
            QTimer.singleShot(0,play)
        combo('全身动作',[(None,'选择动作后回到桌面播放'),*POSES.items()],None,lambda slot:perform(slot) if slot is not None else None)
        def park():
            if not w.pet:w.close_chat()
            w.to_corner();self.accept()
        v.addWidget(button('停靠右下角',park));v.addStretch();return page

    def set_login(self,enabled):
        import login_start
        try:login_start.set_enabled(enabled)
        except Exception:
            self.login.setChecked(not enabled)
            self.status.setText('未能更改登录启动项，请检查 Windows 启动文件夹。')
        else:self.status.setText('已开启登录启动' if enabled else '已关闭登录启动')
        self.status.show()

    def notifications(self):
        page,v=self.section('消息通知');w=self.w;m=w.mail
        if m:
            self.sources=label(m.status_text(),'muted');v.addWidget(self.sources)
            for key,text in [('sound','新消息提醒音 · 8–23 时'),('paused','暂停通知'),('smart','本机模型润色')]:
                self.check(v,text,getattr(m,key),lambda value,k=key:m.change(k,value))
        else:v.addWidget(label('本次启动未启用消息接收。','muted'))
        v.addWidget(label('仅保留本次运行的消息。语音及配音选项已移至「语音与音色」。','muted'))
        if sys.platform=='win32':
            v.addWidget(button('Windows 通知设置',lambda:os.startfile('ms-settings:notifications')))
            if m and m.win in ('访问被拒绝','待授权'):v.addWidget(button('通知访问权限',lambda:os.startfile('ms-settings:privacy-notifications')))
        v.addStretch();return page

    def prepare(self):
        if not self.speech.selected():self.show_page(1);return
        self.w.bank.review();self.pack.setText(self.w.bank.title());self.review=False
