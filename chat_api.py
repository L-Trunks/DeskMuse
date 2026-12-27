"""User-selected chat provider. No automatic endpoint discovery, credential forwarding, or retries."""
from dataclasses import dataclass
import hashlib
import http.client
import json
import re
from urllib.parse import urlsplit
from PyQt5.QtCore import Qt,QSettings
from PyQt5.QtWidgets import (QComboBox,QDialog,QLabel,QLineEdit,QMessageBox,QPushButton,
                             QVBoxLayout,QHBoxLayout,QCheckBox)
import dialogue

MODES={'chat':('OpenAI · Chat Completions','/chat/completions'),
       'responses':('OpenAI · Responses','/responses'),
       'ollama':('Ollama · Chat','/api/chat')}
LOOPBACK=('127.0.0.1','localhost','::1')
SECRET=re.compile(r'验证码|动态口令|一次性密码|bearer\s+\S+|\bsk-[\w-]{10,}|(?:api[ _-]?key|password|secret|token|密钥|密码)\s*[:=：]\s*\S+',re.I)


def endpoint(mode,base):
    if mode not in MODES or not isinstance(base,str) or not base or len(base)>500 or re.search(r'[\s\\?#@%\x00-\x1f]',base):
        raise ValueError('请填写不含密钥、参数或空格的服务地址。')
    try:
        u=urlsplit(base);host=u.hostname;port=u.port
    except ValueError:raise ValueError('主机或端口不正确。') from None
    if not host or not (host=='::1' or re.fullmatch('[a-z0-9.-]+',host)) or port==0 or u.netloc.endswith(':'):
        raise ValueError('主机或端口不正确。')
    if u.scheme!='https' and not (u.scheme=='http' and host in LOOPBACK):
        raise ValueError('远程服务必须使用 HTTPS，仅回环地址允许 HTTP。')
    path=u.path.rstrip('/')
    if not re.fullmatch(r'[a-zA-Z0-9._/-]*',path) or any(x in ('.','..') for x in path.split('/')) or '//' in path:
        raise ValueError('接口路径不正确。')
    suffix=MODES[mode][1]
    if any(path.endswith(v) and v!=suffix for _,v in MODES.values()):raise ValueError('接口路径与所选协议不匹配。')
    if not path.endswith(suffix):
        if mode=='ollama' and path.endswith('/api'):path+='/chat'
        else:path+=(('/v1' if not path and mode!='ollama' else '')+suffix)
    return f'{u.scheme}://{u.netloc.lower()}{path}'


def target(url):return 'DeskMuse/Chat/v1/'+hashlib.sha256(url.encode()).hexdigest()


def save_key(url,key):
    if not re.fullmatch(r'[!-~]{1,1000}',key):raise ValueError('请只输入密钥，不加 Bearer 或空格。')
    try:
        import win32cred as vault
        vault.CredWrite(dict(Type=vault.CRED_TYPE_GENERIC,TargetName=target(url),UserName='Chat',
                            CredentialBlob=key,Persist=vault.CRED_PERSIST_LOCAL_MACHINE),0)
    except Exception:raise ValueError('无法写入 Windows 凭据管理器，请检查 pywin32。') from None


def read_key(url):
    try:
        import win32cred as vault
        data=vault.CredRead(target(url),vault.CRED_TYPE_GENERIC,0)['CredentialBlob']
        return data.decode('utf-16le') if isinstance(data,bytes) else data
    except Exception:return ''


@dataclass(frozen=True)
class Profile:
    mode:str
    base:str
    model:str
    keyed:bool=False
    def __post_init__(self):
        endpoint(self.mode,self.base)
        if not isinstance(self.model,str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_:./@+\-]{0,159}',self.model) or SECRET.search(self.model):
            raise ValueError('请填写服务提供的模型 ID，不能包含空格或密钥。')
    @property
    def url(self):return endpoint(self.mode,self.base)
    @property
    def local(self):return urlsplit(self.url).hostname in LOOPBACK


def prefs():return QSettings('DeskMuse','Conversation')


def current():
    p=prefs()
    if not p.value('custom',False,type=bool):return None
    return Profile(p.value('protocol','',type=str),p.value('base','',type=str),p.value('model','',type=str),p.value('keyed',False,type=bool))


def direct_scope(owner,config):
    provider=owner.bank.provider
    values=([config.mode,config.url,config.model,config.keyed] if config else
            ['chat',f'http://127.0.0.1:{owner.port}/v1/chat/completions',owner.model,False])
    values.extend([provider.LABEL,provider.selected()])
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def direct_allowed(owner,config):
    return prefs().value('directScope','',type=str)==direct_scope(owner,config)


def clear_direct():
    p=prefs();p.setValue('directScope','');p.sync()


def decode(mode,body):
    try:
        if mode=='chat':return dialogue.decode(body)
        if mode=='responses' and body.get('status')=='completed':
            return dialogue.parse_reply(''.join(part['text'] for row in body['output'] if row.get('type')=='message'
                                     for part in row['content'] if part.get('type')=='output_text'))
        if mode=='ollama' and body.get('done') is True and body.get('done_reason','stop')=='stop':
            return dialogue.parse_reply(body['message']['content'])
    except (KeyError,IndexError,TypeError,ValueError,AttributeError):pass
    raise RuntimeError('回复为空、被截断或格式不匹配，请核对协议与模型。')


def respond(config,text,history,persona=None,*,writing=False):
    msgs=dialogue.messages(text,history,{},persona,writing=writing)
    if not config.local and any(SECRET.search(m['content']) for m in msgs[1:]):raise ValueError('对话中疑似包含敏感信息，未发送。')
    payload={'model':config.model,'stream':False}
    if config.mode=='responses':
        payload.update(input=msgs,store=False,max_output_tokens=768)
    else:
        payload['messages']=msgs
        if config.mode=='ollama':payload['options']={'num_predict':640}
    u=urlsplit(config.url);headers={'Content-Type':'application/json','Accept':'application/json'}
    if config.keyed:
        key=read_key(config.url)
        if not key:raise RuntimeError('没有找到该地址的凭据，请重新填写对话 API Key。')
        headers['Authorization']='Bearer '+key
    cls=http.client.HTTPSConnection if u.scheme=='https' else http.client.HTTPConnection
    conn=cls(u.hostname,u.port,timeout=50)
    try:
        conn.request('POST',u.path,json.dumps(payload,ensure_ascii=False).encode('utf8'),headers)
        result=conn.getresponse()
        if result.status!=200:
            reason={400:'请检查协议或模型参数',401:'请检查对话 API Key',402:'该服务需要额度',403:'未授权',404:'未找到接口或模型',429:'请求过于频繁'}.get(result.status,'服务未返回有效回复')
            raise RuntimeError(f'{reason}（HTTP {result.status}）')
        raw=result.read(524289)
        if len(raw)>524288:raise RuntimeError('回复过长，已停止读取。')
        return decode(config.mode,json.loads(raw))
    except (OSError,http.client.HTTPException,ValueError,RecursionError):
        raise RuntimeError('无法完成请求，请检查接口地址、网络和返回格式。') from None
    finally:conn.close()


def confirm(owner,config,text,history,persona=None,*,conversation=False):
    box=QMessageBox(owner);box.setTextFormat(Qt.PlainText);box.setWindowTitle('确认本次对话')
    box.setText(f'发送至 {urlsplit(config.url).netloc} · {config.model}？')
    extra=''
    if persona:
        extra='随本次请求发送的人设：\n'+'\n'.join(f'{k}：{v}' for k,v in persona.items())+'\n\n'
    box.setInformativeText(f'本次可能按量计费。附带最近 {len(history)} 轮，不发送记忆卡、通知或触摸记录。\n\n{extra}{text}')
    if history:box.setDetailedText('\n\n'.join(f'你：{q}\n回复：{a}' for q,a in history))
    yes=box.addButton('发送一次',QMessageBox.AcceptRole);no=box.addButton('取消',QMessageBox.RejectRole)
    if conversation:
        scope=direct_scope(owner,config);provider=owner.bank.provider
        remember=QCheckBox('记住此选择，以后对话不再询问')
        box.setCheckBox(remember)
        remember.toggled.connect(lambda enabled:yes.setText('保存并发送' if enabled else '发送一次'))
        if provider.selected():
            remember.setText('本接口对话和回复朗读不再询问（'+provider.LABEL+'）')
    box.setDefaultButton(no);box.setEscapeButton(no);box.exec_()
    if box.clickedButton()!=yes:return False
    if conversation and remember.isChecked() and scope==direct_scope(owner,config):
        p=prefs();p.setValue('directScope',scope);p.sync()
    return True


class Settings(QDialog):
    def __init__(self,owner):
        super().__init__(owner,Qt.Dialog|Qt.WindowCloseButtonHint)
        self.setWindowTitle('对话模型');self.setFixedWidth(474);self.setStyleSheet(owner.styleSheet()+' QDialog{background:#fffaf6}')
        layout=QVBoxLayout(self);layout.setContentsMargins(22,18,22,18);layout.setSpacing(9)
        def note(text,style='source'):
            l=QLabel();l.setTextFormat(Qt.PlainText);l.setText(text);l.setWordWrap(True);l.setObjectName(style);layout.addWidget(l);return l
        def add(field):field.setMinimumHeight(39);layout.addWidget(field);return field
        note('对话模型','heading')
        try:self.old=current()
        except ValueError:self.old=None
        self.owner=owner
        self.local=('chat',f'http://127.0.0.1:{owner.port}/v1',owner.model)
        self.presets=[('本机服务',self.local),('DeepSync / 自定义服务',('chat','','')),
                      ('OpenAI',('responses','https://api.openai.com/v1','')),
                      ('DeepSeek',('chat','https://api.deepseek.com/v1','deepseek-flash')),
                      ('Ollama',('ollama','http://127.0.0.1:11434',''))]
        if self.old:self.presets.insert(0,('当前服务 · '+urlsplit(self.old.url).netloc,(self.old.mode,self.old.base,self.old.model)))
        self.provider=add(QComboBox());self.provider.addItems([x[0] for x in self.presets])
        note('协议');self.protocol=add(QComboBox())
        for code,(title,_) in MODES.items():self.protocol.addItem(title,code)
        note('服务地址 · Base URL');self.base=add(QLineEdit());self.base.setPlaceholderText('https://服务域名/v1 或完整接口地址')
        note('模型 ID');self.model=add(QLineEdit());self.model.setPlaceholderText('请填写服务商提供的模型名')
        note('对话 API Key');self.key=add(QLineEdit());self.key.setEchoMode(QLineEdit.Password);self.key.setMaxLength(1000)
        self.direct=QCheckBox('发送对话和朗读回复时不再确认（保存后生效）');self.direct.setMinimumHeight(36);layout.addWidget(self.direct)
        note('对话会带上人设和最近对话，服务商可能计费。启用在线语音时，回复会发给当前语音服务。更换接口、模型或音色后需重新勾选。','muted')
        self.hint=note('','muted');self.hint.setMinimumHeight(40)
        foot=QHBoxLayout();layout.addLayout(foot);foot.addStretch()
        for title,fn in [('取消',self.reject),('保存',self.save)]:
            b=QPushButton(title);b.setMinimumHeight(38);b.setAutoDefault(False);b.clicked.connect(fn);foot.addWidget(b)
            if title=='保存':b.setObjectName('go')
        self.provider.currentIndexChanged.connect(self.fill);self.base.textChanged.connect(self.destination_changed)
        self.protocol.currentIndexChanged.connect(self.destination_changed)
        self.model.textChanged.connect(lambda:self.direct.setChecked(False))
        self.fill(0);self.direct.setChecked(direct_allowed(owner,self.old))

    def fill(self,index):
        mode,base,model=self.presets[index][1];self.protocol.setCurrentIndex(self.protocol.findData(mode))
        self.base.setText(base);self.model.setText(model);self.destination_changed(index)
    def destination_changed(self,*unused):
        self.direct.setChecked(False if unused else direct_allowed(self.owner,self.old))
        self.key.clear();self.key.setPlaceholderText('密钥只保存在本机 Windows 凭据管理器')
        try:url=endpoint(self.protocol.currentData(),self.base.text().strip())
        except ValueError:self.hint.setText('请按服务商文档填写地址和模型 ID，不要把密钥写进网址。');return
        if self.old and self.old.keyed and url==self.old.url:self.key.setPlaceholderText('留空继续使用该接口已保存的密钥')
        elif urlsplit(url).hostname in LOOPBACK:self.key.setPlaceholderText('本机接口可留空')
        self.hint.setText('请求地址：'+url+'\n只保存设置，不自动测试或发起计费请求。')
    def save(self):
        mode=self.protocol.currentData();base=self.base.text().strip();model=self.model.text().strip()
        try:
            url=endpoint(mode,base);key=self.key.text().strip()
            reuse=bool(self.old and self.old.keyed and self.old.url==url)
            cfg=Profile(mode,base,model,bool(key or reuse))
            if not cfg.local and not cfg.keyed:raise ValueError('请填写此服务的 API Key。更换地址后不会沿用其他服务的密钥。')
            if key:save_key(cfg.url,key)
        except ValueError as error:self.hint.setText(str(error));return
        p=prefs();p.setValue('protocol',mode);p.setValue('base',base);p.setValue('model',model);p.setValue('keyed',cfg.keyed)
        p.setValue('custom',cfg.keyed or (mode,base,model)!=self.local)
        p.setValue('directScope',direct_scope(self.owner,cfg) if self.direct.isChecked() else '')
        p.sync();self.key.clear();self.accept()
