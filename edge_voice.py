"""Microsoft Edge online voices. Optional dependencies: edge-tts and av, loaded on demand."""
import asyncio,io,wave
from PyQt5.QtCore import QSettings,Qt
from PyQt5.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QMessageBox
from notices import SENSITIVE

LABEL='微软 Edge 在线语音'
AUDIO_TIMEOUT=90
TIMEOUT_MESSAGE='微软在线语音请求超时，已保留文字。'
VOICES={'zh-CN-XiaoxiaoNeural':'晓晓 · 普通话','zh-CN-YunxiNeural':'云希 · 普通话','zh-CN-XiaoyiNeural':'晓伊 · 普通话'}


def prefs():return QSettings('DeskMuse','EdgeOnline')


def selected():
    value=prefs().value('voice','zh-CN-XiaoxiaoNeural',type=str)
    return value if value in VOICES else ''


def confirm(parent,text,ref):
    box=QMessageBox(parent);box.setTextFormat(Qt.PlainText);box.setWindowTitle(LABEL)
    box.setText('发送以下文字至微软在线合成一次？\n'+VOICES[ref]);box.setInformativeText(text)
    yes=box.addButton('确认朗读',QMessageBox.AcceptRole);no=box.addButton('不发送',QMessageBox.RejectRole)
    box.setDefaultButton(no);box.setEscapeButton(no);box.exec_();return box.clickedButton()==yes


def decode(raw):
    import av
    samples=bytearray()
    with av.open(io.BytesIO(raw),format='mp3') as media:
        sampler=av.AudioResampler(format='s16',layout='mono',rate=16000)
        def append(frame):
            for sound in sampler.resample(frame):
                samples.extend(bytes(sound.planes[0])[:sound.samples*2])
                if len(samples)>4000000:raise ValueError('音频过长')
        for frame in media.decode(audio=0):append(frame)
        append(None)
    if len(samples)<1600:raise ValueError('音频为空')
    buf=io.BytesIO()
    with wave.open(buf,'wb') as output:
        output.setparams((1,2,16000,0,'NONE',''));output.writeframes(samples)
    return buf.getvalue()


def _request(text,ref,emit=None):
    if ref not in VOICES or not isinstance(text,str) or not 1<=len(text.strip())<=600 or SENSITIVE.search(text):
        raise ValueError('音色无效或文本包含敏感信息，未发送。')
    try:
        import edge_tts,av
    except ImportError:raise RuntimeError('请在当前环境安装 edge-tts 和 av，然后重试。') from None
    async def fetch():
        raw=bytearray();received=0;produced=0
        if emit:
            decoder=av.CodecContext.create('mp3','r')
            sampler=av.AudioResampler(format='s16',layout='mono',rate=16000)
        def convert(frame):
            nonlocal produced
            for sound in sampler.resample(frame):
                pcm=bytes(sound.planes[0])[:sound.samples*2];produced+=len(pcm)
                if produced>4000000:raise ValueError('音频过长')
                if emit(pcm) is False:return False
            return True
        async for event in edge_tts.Communicate(text.strip(),ref,receive_timeout=AUDIO_TIMEOUT).stream():
            if event['type']!='audio':continue
            block=event['data'];received+=len(block)
            if received>2500000:raise ValueError('音频过长')
            if not emit:raw.extend(block);continue
            for packet in decoder.parse(block):
                for frame in decoder.decode(packet):
                    if not convert(frame):return
        if not emit:return raw
        for packet in decoder.parse(None):
            for frame in decoder.decode(packet):
                if not convert(frame):return
        for frame in decoder.decode(None):
            if not convert(frame):return
        convert(None)
        if produced<1600:raise ValueError('音频为空')
    try:
        result=asyncio.run(asyncio.wait_for(fetch(),timeout=AUDIO_TIMEOUT))
        if not emit:return decode(result)
    except asyncio.TimeoutError:raise RuntimeError(TIMEOUT_MESSAGE) from None
    except Exception:raise RuntimeError('微软在线语音不可用，已保留文字。') from None


def synthesize(text,ref):return _request(text,ref)


def stream_pcm(text,ref,emit):_request(text,ref,emit)


class Settings(QDialog):
    def __init__(self,owner):
        super().__init__(owner,Qt.Dialog|Qt.WindowCloseButtonHint);self.audition=False
        self.setWindowTitle('语音与音色');self.setFixedWidth(408);self.setStyleSheet(owner.styleSheet()+' QDialog{background:#fffaf6}')
        layout=QVBoxLayout(self);layout.setContentsMargins(22,18,22,20);layout.setSpacing(14)
        title=QLabel(LABEL);title.setObjectName('heading');layout.addWidget(title)
        self.engine=QComboBox();self.engine.setMinimumHeight(40);self.engine.addItem('仅文字 · 静音','')
        for key,name in VOICES.items():self.engine.addItem(name,key)
        self.engine.setCurrentIndex(self.engine.findData(selected()));layout.addWidget(self.engine)
        info=QLabel('通过 edge-tts 使用微软在线语音，需安装 edge-tts 和 av。仅在确认后发送本次朗读文字，通知不会自动上传。');info.setWordWrap(True);layout.addWidget(info)
        foot=QHBoxLayout();layout.addLayout(foot);foot.addStretch()
        for name,action in [('取消',self.reject),('保存并试听',self.preview),('保存',self.save)]:
            b=QPushButton(name);b.setMinimumHeight(38);b.setAutoDefault(False);b.clicked.connect(action);foot.addWidget(b)
            if name=='保存并试听':self.test=b
            if name=='保存':b.setObjectName('go')
        self.test.setEnabled(bool(selected()));self.engine.currentIndexChanged.connect(lambda index:self.test.setEnabled(index>0))
    def save(self):
        p=prefs();p.setValue('voice',self.engine.currentData());p.sync();self.accept()
    def preview(self):self.audition=True;self.save()
