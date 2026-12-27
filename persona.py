"""Local personas and reviewed scene dialogue, independent of memory cards and inbox data."""
from dataclasses import dataclass
import hashlib, io, json, random, re, threading, wave
from pathlib import Path
from PyQt5.QtCore import Qt, QSaveFile, QIODevice, pyqtSignal
from PyQt5.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QWidget,QLabel,QPushButton,
                             QComboBox,QLineEdit,QPlainTextEdit,QTabWidget)
import dialogue, chat_api, voice, replies

SCENES={'hello':'打招呼','praise':'被夸奖','thanks':'收到感谢','care':'你说累了','night':'互道晚安',
        'crown':'摸头','eyes':'碰眼睛','cheek':'戳脸颊','shoulder':'拍肩','arm':'碰手臂','hand':'牵手',
        'chest':'碰胸口','waist':'戳腰侧','leg':'碰腿','feet':'碰鞋尖','drag':'被提起','land':'被放下',
        'keyboard':'点键盘','mouse':'点鼠标'}
TONES={'自然':'自然亲切，像熟悉的搭档','俏皮':'爱开小玩笑，偶尔撒娇或嗔怪','温柔':'细腻耐心，先回应感受','简洁':'利落直接，少用语气词','傲娇':'有点嘴硬但很关心人，不贬低人'}


def validate(s,limit):
    if not isinstance(s,str) or len(s)>limit or re.search(r'[<>\x00-\x1f\u202a-\u202e\u2066-\u2069]',s):
        raise ValueError(f'请使用不超过 {limit} 字的纯文本。')
    if chat_api.SECRET.search(s) or re.search(r'https?://|www\.',s,re.I):raise ValueError('请勿填写密钥、验证码或链接。')
    if '{' in s or '}' in s:raise ValueError('变量仅支持 {称呼} 和 {我}，且只能用在台词里。')
    return s.strip()


@dataclass(frozen=True)
class Identity:
    call:str=''
    user:str=''
    alias:str=''
    pet:str=''
    tone:str='自然'

    def __post_init__(self):
        for name,limit in [('call',16),('alias',16),('user',400),('pet',400)]:
            object.__setattr__(self,name,validate(getattr(self,name),limit))
        if self.tone not in TONES:raise ValueError('请选择有效的语气。')

    def context(self,actor):
        if self==Identity():return None
        return {k:v for k,v in [('桌宠名字',self.alias or actor),('称呼用户',self.call),('用户人设',self.user),
                                ('桌宠人设',self.pet),('说话方式',TONES[self.tone])] if v}

    def render(self,actor,text):
        return text.replace('{称呼}',self.call or '你').replace('{我}',self.alias or actor)

    def prefix(self):
        if not self.call:return ''
        return {'俏皮':'嘿，','温柔':'','简洁':'','傲娇':'哼，','自然':''}[self.tone]+self.call+('，' if self.tone!='简洁' else '。')

    def format_default(self,text):
        return self.prefix()+text


def parse_lines(raw):
    if not isinstance(raw,str) or len(raw)>1600:raise ValueError('每个场景最多 20 条台词。')
    result=[]
    for text in raw.splitlines():
        text=text.strip()
        if not text or text in result:continue
        validate(text.replace('{称呼}','称呼').replace('{我}','我'),48)
        result.append(text)
    if len(result)>20:raise ValueError('每个场景最多 20 条台词。')
    return result


def generated(raw):
    lines=parse_lines(re.sub(r'^\s*(?:[-*]|\d{1,2}[、.．)）])\s*','',raw,flags=re.M))
    if not 3<=len(lines)<=5 or any(len(s)>32 for s in lines):raise ValueError('返回格式不合适，原台词未改动。')
    return lines


def check_scenes(scenes):
    if not isinstance(scenes,dict):raise ValueError('场景数据格式无效。')
    out={}
    for key,values in scenes.items():
        if key not in SCENES or not isinstance(values,list) or not all(isinstance(v,str) for v in values):raise ValueError('台词格式无效。')
        checked=parse_lines('\n'.join(values))
        if checked:out[key]=checked
    return out


class Book:
    def __init__(self,path):
        self.path=path;self.people={};self.custom={};self.shared=('','');self.bags={};self.broken=False
        self.saved_bytes=None
        if not path or not path.exists():return
        try:
            if path.stat().st_size>1024*1024:raise ValueError()
            self.saved_bytes=path.read_bytes()
            doc=json.loads(self.saved_bytes);shared=doc['user'];roles=doc['actors']
            common=Identity(*shared) if isinstance(shared,list) and len(shared)==2 else None
            if common is None or not isinstance(roles,dict):raise ValueError()
            people={};custom={}
            for actor,row in roles.items():
                people[actor]=Identity(*shared,row['alias'],row['pet'],row['tone'])
                custom[actor]=check_scenes(row['scenes'])
            self.shared=common.call,common.user;self.people=people;self.custom=custom
        except (OSError,ValueError,TypeError,KeyError,RecursionError):self.broken=True

    def get(self,actor):
        role=self.people.get(actor,Identity())
        return Identity(*self.shared,role.alias,role.pet,role.tone)

    def lines(self,actor):return {k:list(v) for k,v in self.custom.get(actor,{}).items()}

    def configured(self,actor):
        r=self.get(actor)
        return bool(r.pet or r.tone!='自然')

    def save(self,actor,role,scenes,*,sync=(),replace=False):
        if self.broken:raise ValueError('本机人设文件不可读，已保留原文件，请先检查。')
        people=dict(self.people);people[actor]=role
        custom=dict(self.custom);custom[actor]=check_scenes(scenes)
        shared=role.call,role.user
        for name in sync:
            if name==actor or (not replace and self.configured(name)):continue
            people[name]=Identity(*shared,self.get(name).alias,role.pet,role.tone)
            custom.setdefault(name,{})
        if self.path:
            doc={'user':shared,'actors':{a:dict(alias=r.alias,pet=r.pet,tone=r.tone,scenes=custom[a]) for a,r in people.items()}}
            data=json.dumps(doc,ensure_ascii=False).encode('utf8')
            if (self.path.read_bytes() if self.path.exists() else None)!=self.saved_bytes:
                raise ValueError('本机人设已在其他窗口更新，请重启桌宠后再保存。')
            self.path.parent.mkdir(parents=True,exist_ok=True);file=QSaveFile(str(self.path))
            if not file.open(QIODevice.WriteOnly) or file.write(data)!=len(data) or not file.commit():raise OSError('保存人设失败。')
            self.saved_bytes=data
        self.people,self.custom,self.shared=people,custom,shared;self.bags.clear()

    def pick(self,actor,key):
        options=self.custom.get(actor,{}).get(key)
        if not options:return None
        bag,last=self.bags.get((actor,key),([],None))
        if not bag:
            bag=list(options);random.shuffle(bag)
            if len(bag)>1 and bag[-1]==last:bag[0],bag[-1]=bag[-1],bag[0]
        line=bag.pop();self.bags[actor,key]=bag,line
        return self.get(actor).render(actor,line)

    def audio_path(self,provider,ref,text):
        if not self.path or not ref or not text:return None
        key=hashlib.sha256(json.dumps([provider,ref,text],ensure_ascii=False).encode()).hexdigest()
        return self.path.parent/'persona-audio'/(key+'.wav')

    def audio(self,provider,ref,text):
        path=self.audio_path(provider,ref,text)
        if not path or not path.is_file():return None
        try:
            if path.stat().st_size>650000:return None
            data=path.read_bytes();voice.check_recording(data);return data
        except (ValueError,OSError):return None

    def store_audio(self,provider,ref,text,data):
        voice.check_recording(data);path=self.audio_path(provider,ref,text)
        if not path:raise ValueError('当前没有本机保存目录。')
        path.parent.mkdir(exist_ok=True,parents=True)
        if not path.exists():
            with path.open('xb') as stream:stream.write(data)


def join_voice(first,second):
    if not first:return second
    result=io.BytesIO()
    with wave.open(result,'wb') as target:
        target.setparams((1,2,16000,0,'NONE',''))
        for data in [first,second]:
            with wave.open(io.BytesIO(data)) as wav:target.writeframes(wav.readframes(wav.getnframes()))
    return result.getvalue()


def suggest(role,key):
    # Only use fixed vocabulary here: private biography fragments never become spoken text.
    themes=[('星舰|星际|太空|宇宙|星空','星舰','星际频道'),('猫|喵','猫窝','猫咪频道'),
            ('骑士|魔法|精灵','城堡','魔法频道'),('船长|海盗|航海','甲板','航海频道'),
            ('机器人|助手|管家','工作台','助手频道'),('侦探|推理','事务所','秘密频道')]
    interests=[('咖啡|拿铁','咖啡'),('茶|乌龙','茶'),('编程|程序员|代码|开发','代码'),('画画|绘画|插画','画笔'),
               ('夜跑|跑步|运动','跑鞋'),('读书|阅读|小说','书签'),('游戏|打游戏','手柄'),('音乐|听歌','耳机')]
    place,channel=next(((place,channel) for pattern,place,channel in themes if re.search(pattern,role.pet)),('小窝','专属频道'))
    token=next((word for pattern,word in interests if re.search(pattern,role.user)),'小心思')
    tone={'自然':'嗯，','俏皮':'嘿嘿，','温柔':'别急呀，','傲娇':'哼，','简洁':''}[role.tone]
    you='{称呼}，' if role.call else ''
    first,second=random.sample(replies.LINES[key],2)
    details={
        'arm':'袖口收到信号了','hand':'这次换我牵你','crown':'摸头奖励收到了','eyes':'眨眼暗号收到',
        'cheek':'脸颊有点发烫','shoulder':'肩膀放松了','chest':'先打招呼再靠近嘛','waist':'怕痒开关被你找到了',
        'leg':'准备出门走走','feet':'小步子已经就位','drag':'准备转移阵地','land':'顺利着陆',
        'mouse':'鼠标交给我吧','keyboard':'键盘准备好了','care':'先把烦恼放一放','hello':'我来报到啦',
        'thanks':'能帮上忙就好','night':'该熄灯睡觉啦','praise':'夸奖我收下啦'}
    aside={'代码':'代码可以等一会儿。','咖啡':'咖啡凉了可别怪我哦。','茶':'喝口茶再继续吧。','跑鞋':'跑鞋今天也能歇一会儿。',
           '画笔':'画笔先放一放吧。','书签':'别忘了夹好书签。','手柄':'手柄先放一放。','耳机':'耳机借我一边？','小心思':'我在这儿陪你。'}
    here=details[key]
    return [you+first,tone+second,'{我}在'+place+'，'+here+'。',channel+'：'+here+'，'+aside[token]]


def generate_prompt(key):
    return ('为桌宠编写场景「'+SCENES[key]+'」的四条简短口语回应。结合双方人设，各有不同的切入点。'
            '每句一行，每句不超过 24 字，不加编号、引号、表情标记或旁白。用 {称呼} 代替用户的称呼，用 {我} 代替桌宠名字。'
            '只写台词，避免链接、命令、敏感内容。')


class Editor(QDialog):
    ready=pyqtSignal(str,object,object)
    sync_requested=pyqtSignal()
    def __init__(self,owner,speech):
        super().__init__(owner,Qt.Dialog|Qt.WindowCloseButtonHint)
        self.owner=owner;self.speech=speech;self.actor=owner.actor.info['name'];self.book=owner.book
        self.original=self.book.get(self.actor);self.drafts=self.book.lines(self.actor);self.key='hello';self.waiting=False
        self.setWindowTitle('人设与台词');self.setFixedWidth(486)
        self.setStyleSheet(owner.styleSheet()+'''
QDialog{background:#fffaf6} QTabWidget::pane {border:none}
QTabBar::tab {padding:9px 16px;border-bottom:2px solid transparent;color:#705d6b}
QTabBar::tab:selected{border-color:#993659;color:#762a45;font-weight:600}
QPlainTextEdit {border:1px solid #ebdfe1;border-radius:9px;padding:6px;background:#fffdfc}
QPlainTextEdit:focus {border-color:#993659}
QLabel#preview {background:#f7eded;border-radius:10px;padding:10px;color:#613348}
''')
        outer=QVBoxLayout(self);outer.setContentsMargins(20,15,20,16);outer.setSpacing(9)
        def label(layout,text,style='source'):
            l=QLabel();l.setTextFormat(Qt.PlainText);l.setText(text);l.setObjectName(style);l.setWordWrap(True);layout.addWidget(l);return l
        def action(layout,text,fn):
            b=QPushButton(text);b.setMinimumHeight(36);b.setAutoDefault(False);b.clicked.connect(fn);layout.addWidget(b);return b
        def field(layout,value,hint):
            e=QLineEdit(value);e.setPlaceholderText(hint);e.setMaxLength(16);e.setMinimumHeight(38);layout.addWidget(e);return e
        def area(layout,value,hint,h):
            e=QPlainTextEdit();e.setPlainText(value);e.setPlaceholderText(hint);e.setFixedHeight(h);layout.addWidget(e);return e
        label(outer,'我和'+self.actor,'heading')
        self.tabs=QTabWidget();outer.addWidget(self.tabs)
        def page(title):
            pane=QWidget();self.tabs.addTab(pane,title);layout=QVBoxLayout(pane);layout.setContentsMargins(1,10,1,1);layout.setSpacing(7);return layout
        a=page('彼此设定');b=page('专属台词')
        label(a,'怎么称呼你  ·  全员共用');r=QHBoxLayout();a.addLayout(r)
        self.call=field(r,self.original.call,'例如：队长、小林、学长');self.call_btn=action(r,'给称呼配音',self.record_call)
        label(a,'你的人设');self.user=area(a,self.original.user,'例如：我是夜猫子程序员，喜欢科幻，忙起来容易忘记喝水。',72)
        r=QHBoxLayout();a.addLayout(r);label(r,'桌宠昵称');label(r,'说话语气')
        r=QHBoxLayout();a.addLayout(r);self.alias=field(r,self.original.alias,self.actor)
        self.tone=QComboBox();self.tone.addItems(list(TONES));self.tone.setCurrentText(self.original.tone);self.tone.setMinimumHeight(38);r.addWidget(self.tone);r.setStretch(0,1);r.setStretch(1,1)
        label(a,self.actor+'的人设  ·  同角色换装沿用');self.pet=area(a,self.original.pet,'例如：是我的星舰副驾驶。爱开玩笑，提醒休息时像汇报航程。',80)
        self.preview=label(a,'','preview');self.preview.setMinimumHeight(50)
        label(b,'互动场景');self.scene=QComboBox();self.scene.setMinimumHeight(38);b.addWidget(self.scene)
        for key,title in SCENES.items():self.scene.addItem(title,key)
        label(b,'每行一句，最多 20 句。留空使用原声库。','muted')
        self.script=area(b,'','{称呼}，今天的航线由你决定！\n{我}已就位，随时可以出发。',138)
        r=QHBoxLayout();b.addLayout(r)
        action(r,'插入称呼',lambda:self.script.insertPlainText('{称呼}'));action(r,'插入昵称',lambda:self.script.insertPlainText('{我}'));r.addStretch();action(r,'本地灵感',self.suggest);action(r,'模型生成',self.generate)
        self.line_preview=label(b,'','preview');self.line_preview.setMinimumHeight(54)
        r=QHBoxLayout();b.addLayout(r);label(r,'光标所在行','muted');r.addStretch();self.record_btn=action(r,'给这句配音',self.record_line)
        label(b,'保存后可一次补齐当前音色的配音。未确认发送的专属台词只显示文字。','muted')
        self.hint=label(outer,'','muted');self.hint.setMinimumHeight(38)
        footer=QHBoxLayout();outer.addLayout(footer);action(footer,'重置当前角色',self.reset_role)
        self.sync_btn=action(footer,'同步到其他角色…',self.sync_requested.emit)
        footer.addStretch();action(footer,'取消',self.reject);self.save_btn=action(footer,'保存',self.save);self.save_btn.setObjectName('go')
        self.scene.currentIndexChanged.connect(self.change_scene);self.script.setPlainText('\n'.join(self.drafts.get(self.key,[])))
        for signal in (self.call.textChanged,self.alias.textChanged,self.tone.currentTextChanged,self.user.textChanged,self.pet.textChanged,self.script.textChanged,self.script.cursorPositionChanged,self.tabs.currentChanged):signal.connect(self.refresh)
        self.ready.connect(self.complete);self.refresh()

    def role(self):
        def flat(e):return ' '.join(e.toPlainText().splitlines())
        return Identity(self.call.text(),flat(self.user),self.alias.text(),flat(self.pet),self.tone.currentText())

    def current_line(self):
        text=self.script.textCursor().block().text().strip()
        if not text:return ''
        parse_lines(text);return self.role().render(self.actor,text)

    def refresh(self,*_):
        if self.waiting:return
        try:
            role=self.role();example=self.current_line()
            demo={'自然':'你来啦，今天想聊什么？','温柔':'辛苦啦，先歇一会儿吧。','俏皮':'猜猜我刚才在想谁？','简洁':'我在，随时出发。','傲娇':'我才没有一直等你呢。'}[role.tone]
            self.preview.setText((role.alias or self.actor)+'：'+role.format_default(demo))
            self.line_preview.setText(example or '原声库示例：'+role.format_default(replies.LINES[self.key][0]))
            self.call_btn.setEnabled(bool(role.call));self.record_btn.setEnabled(bool(example))
            self.hint.setText('人设和台词仅保存在本机，在线发送前会展示人设。' if not self.tabs.currentIndex() else '本地灵感按关键词组合，模型生成按完整人设创作。两者都先加入草稿。')
        except ValueError as error:self.hint.setText(str(error))

    def change_scene(self,*_):
        try:self.drafts[self.key]=parse_lines(self.script.toPlainText())
        except ValueError as error:
            self.scene.blockSignals(True);self.scene.setCurrentIndex(self.scene.findData(self.key));self.scene.blockSignals(False);self.hint.setText(str(error));return
        self.key=self.scene.currentData();self.script.setPlainText('\n'.join(self.drafts.get(self.key,[])));self.refresh()

    def reset_role(self):
        self.alias.clear();self.pet.clear();self.tone.setCurrentIndex(0);self.drafts={};self.script.clear();self.refresh()
        self.hint.setText('已在草稿中重置当前角色。保存后生效，取消可撤销。')

    def start(self,kind,work):
        self.waiting=True;self.tabs.setEnabled(False);self.save_btn.setEnabled(False);self.sync_btn.setEnabled(False)
        self.hint.setText('正在生成台词…' if kind=='lines' else '正在合成语音…')
        def run():
            try:value=work();error=None
            except (OSError,TimeoutError):value=None;error='服务未连接，请在聊天窗口的「模型」里配置接口。'
            except (RuntimeError,ValueError) as exc:value=None;error=str(exc)[:90]
            except Exception:value=None;error='未取得有效结果，原设置未改动。'
            try:self.ready.emit(kind,value,error)
            except RuntimeError:pass
        threading.Thread(target=run,name='PersonaPreview',daemon=True).start()

    def suggest(self):
        try:lines=suggest(self.role(),self.key)
        except ValueError as error:self.hint.setText(str(error));return
        self.complete('lines',lines,None)

    def generate(self):
        try:
            role=self.role();config=chat_api.current();prompt=generate_prompt(self.key)
            context=role.context(self.actor) or {'桌宠名字':self.actor}
            parse_lines(self.script.toPlainText())
        except ValueError as error:self.hint.setText(str(error));return
        if config and (not config.local or config.keyed) and not chat_api.confirm(self,config,prompt,[],context):return
        port,model=self.owner.port,self.owner.model
        def request():
            if config:reply=chat_api.respond(config,prompt,[],context,writing=True)
            else:reply=dialogue.respond(port,model,prompt,[],{},context,writing=True)
            return generated(reply['text'])
        self.start('lines',request)

    def record_call(self):
        try:self.record(self.role().prefix())
        except ValueError as error:self.hint.setText(str(error))
    def record_line(self):
        try:self.record(self.current_line())
        except ValueError as error:self.hint.setText(str(error))
    def record(self,text):
        ref=self.speech.selected();name=self.speech.LABEL
        if not ref:self.hint.setText('请先在「通知与声音」中选择在线音色。');return
        if not text or self.speech.SENSITIVE.search(text):self.hint.setText('台词为空或可能含敏感信息，未发送。');return
        known=self.book.audio(name,ref,text)
        if known:self.hint.setText('这句已有配音，直接播放，不再请求。');self.owner.stop();self.owner.play(known);return
        if not self.speech.confirm(self,text,ref):return
        backend=self.speech
        self.start('audio',lambda:(name,ref,text,backend.synthesize(text,ref)))

    def complete(self,kind,value,error):
        if not self.isVisible():return
        self.waiting=False;self.tabs.setEnabled(True);self.save_btn.setEnabled(True);self.sync_btn.setEnabled(True)
        if error:self.hint.setText(error);return
        try:
            if kind=='lines':
                previous=parse_lines(self.script.toPlainText());merged=parse_lines('\n'.join(previous+value))
                self.script.setPlainText('\n'.join(merged));self.hint.setText(f'新增 {len(merged)-len(previous)} 句，请检查后保存。')
            else:
                self.book.store_audio(*value);self.owner.stop();self.owner.play(value[-1]);self.hint.setText('已另存此句语音。保存人设后，互动将自动使用。')
        except (ValueError,OSError) as exc:self.hint.setText(str(exc) if isinstance(exc,ValueError) else '本机语音保存失败。')

    def save(self,*,sync=(),replace=False):
        if self.waiting:return False
        try:
            self.drafts[self.key]=parse_lines(self.script.toPlainText())
            self.book.save(self.actor,self.role(),self.drafts,sync=sync,replace=replace)
        except (ValueError,OSError) as exc:self.hint.setText(str(exc) if isinstance(exc,ValueError) else '本机人设保存失败。');return False
        self.accept();return True
