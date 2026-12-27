"""Serial voice generation, with at most one pending foreground reaction."""
from collections import deque
from pathlib import Path
import threading
import time
from PyQt5.QtCore import QObject, Qt, pyqtSignal
from PyQt5.QtWidgets import QMessageBox
import replies,voice

STOCK={line:f'{key}-{i:02}' for key,lines in replies.LINES.items() for i,line in enumerate(lines)}
FOLDER=Path(__file__).resolve().parent/'art'/'touch'


class Bank(QObject):
    ready=pyqtSignal(str,str,object,str)

    def __init__(self,owner,provider):
        super().__init__(owner)
        self.owner=owner;self.provider=provider;self.ready.connect(self.finish)
        self.batch=deque();self.total=0;self.active=None;self.latest=None
        self.prefix_waiter=None
        self.closed=False;self.error='';self.retry_after=0.;self.batch_ref=None

    @property
    def running(self):return bool(self.batch or self.active)

    def cached(self,ref,text):
        if not ref:return None
        if ref==getattr(self.provider,'PRESET',None) and text in STOCK:
            try:
                data=(FOLDER/(STOCK[text]+'.wav')).read_bytes();voice.check_recording(data);return data
            except (OSError,ValueError):pass
        return self.owner.book.audio(self.provider.LABEL,ref,text)

    def needs_prefix(self):
        ref=self.provider.selected();prefix=self.owner.identity().prefix()
        return bool(self.owner.book.path and ref and prefix and not self.cached(ref,prefix))

    def prefix_pending(self,ref,prefix):
        return self.active==(ref,prefix) or self.batch_ref==ref and prefix in self.batch

    def offer_prefix(self,parent):
        ref=self.provider.selected();prefix=self.owner.identity().prefix()
        if not self.needs_prefix() or self.provider.SENSITIVE.search(prefix):return False
        if self.prefix_pending(ref,prefix):return True
        if not self.provider.confirm(parent,prefix,ref):return False
        if ref!=self.provider.selected() or prefix!=self.owner.identity().prefix():return False
        if self.batch_ref!=ref:self.stop()
        self.batch_ref=ref;self.batch.appendleft(prefix);self.total+=1
        self.error='';self.retry_after=0.;self.next();return True

    def missing(self):
        ref=self.provider.selected()
        if not ref:return []
        w=self.owner;actor=w.actor.info['name'];role=w.identity()
        texts=[role.prefix()]
        for group in w.book.lines(actor).values():texts.extend(role.render(actor,t) for t in group)
        texts.extend(STOCK)
        return [s for s in dict.fromkeys(texts) if s and not self.provider.SENSITIVE.search(s) and not self.cached(ref,s)]

    def stop(self):
        self.prefix_waiter=None
        self.batch.clear();self.total=0;self.latest=None;self.batch_ref=None

    def close(self):
        self.closed=True;self.stop()

    def title(self):
        if self.total:return f'暂停配音 · 剩余 {len(self.batch)} 句'
        return '补齐互动配音…' if not self.error else '配音中断 · 继续…'

    def review(self):
        if self.total:self.stop();return
        ref=self.provider.selected()
        if not ref:self.owner.voice_settings();return
        lines=self.missing()
        if not lines:
            QMessageBox.information(self.owner,'互动配音','当前音色的内置台词和当前角色可配音的台词均已就绪。');return
        box=QMessageBox(self.owner);box.setTextFormat(Qt.PlainText);box.setWindowTitle('互动配音')
        box.setText(f'用 {self.provider.LABEL} 为 {len(lines)} 句台词配音？')
        box.setInformativeText('逐条发送下方清单中的文字，含你设置的称呼和当前角色的专属台词。不会发送人设、聊天和通知。语音只保存在本机。'+('\n'+self.error if self.error else ''))
        box.setDetailedText('\n'.join(lines))
        yes=box.addButton('开始配音',QMessageBox.AcceptRole);no=box.addButton('取消',QMessageBox.RejectRole);box.setDefaultButton(no);box.setEscapeButton(no);box.exec_()
        if box.clickedButton()==yes and ref==self.provider.selected():self.prepare(lines)

    def prepare(self,lines):
        self.batch_ref=self.provider.selected();self.batch=deque(dict.fromkeys(lines));self.total=len(self.batch)
        self.error='';self.retry_after=0.;self.next()

    def request(self,ref,text,callback):
        # Only built-in public phrases can be sent automatically, never edited or expanded text.
        if text not in STOCK or self.provider.SENSITIVE.search(text):return False
        if time.monotonic()<self.retry_after:return False
        self.latest=(ref,text,callback);self.next();return True

    def next(self):
        if self.closed or self.active:return
        ref=self.provider.selected()
        if not ref or self.batch_ref and self.batch_ref!=ref:self.stop();return
        while self.batch and self.cached(ref,self.batch[0]):self.batch.popleft()
        if not self.batch:self.total=0;self.batch_ref=None
        if self.latest and self.latest[0]!=ref:self.latest=None
        if not self.latest and not self.batch:return
        text=self.latest[1] if self.latest else self.batch[0]
        self.active=(ref,text)
        def run():
            try:
                if self.provider.SENSITIVE.search(text):raise ValueError()
                audio=self.provider.synthesize(text,ref);voice.check_recording(audio);error=''
            except Exception as exc:
                audio=None;error='配音失败，请检查网络或音色权限'
                if isinstance(exc,RuntimeError) and str(exc)==getattr(self.provider,'TIMEOUT_MESSAGE',None):
                    error=self.provider.TIMEOUT_MESSAGE
            try:self.ready.emit(ref,text,audio,error)
            except RuntimeError:pass
        threading.Thread(target=run,name='InteractionSpeech',daemon=True).start()

    def finish(self,ref,text,audio,error):
        self.active=None
        if self.closed:return
        if audio and self.owner.book.path:
            try:self.owner.book.store_audio(self.provider.LABEL,ref,text,audio)
            except (OSError,ValueError):error='语音缓存写入失败'
        if self.prefix_waiter and self.prefix_waiter[:2]==(ref,text):
            callback=self.prefix_waiter[2];self.prefix_waiter=None
            if self.provider.selected()==ref:callback(audio,error)
        if self.latest and self.latest[:2]==(ref,text):
            callback=self.latest[2];self.latest=None
            if self.provider.selected()==ref:callback(audio,error)
        if error:
            if self.latest:self.latest[2](None,error)
            self.error=error;self.retry_after=time.monotonic()+30;self.stop();return
        if self.batch and self.batch[0]==text:self.batch.popleft()
        self.next()
