import os,unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtWidgets import QApplication,QMessageBox
from PyQt5.QtCore import QPoint
import desk,chat_api as api
from pet import Frame
from test_tray import Store


class Expressive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        w=self.w=desk.Desk(None,18081,'demo');self.addCleanup(w.exit_app);w.activity.available=False
        w.show();self.app.processEvents();w.timer.stop()

    def test_approve_in_send_dialog_remembers_this_turn_and_future_ones(self):
        w=self.w;store=Store(custom=True,protocol='chat',base='https://one.invalid/v1',model='demo',keyed=True)
        def approve(box):
            if box.checkBox():box.checkBox().setChecked(True)
            next(b for b in box.buttons() if box.buttonRole(b)==QMessageBox.AcceptRole).click()
        with patch.object(api,'prefs',return_value=store),patch.object(desk.speech,'selected',return_value='mock'),patch.object(QMessageBox,'exec_',approve),patch.object(w,'work') as work,patch.object(desk.speech,'confirm',return_value=False) as ask:
            w.text.setText('介绍木星');w.send();self.assertTrue(api.direct_allowed(w,api.current()))
            w.receive(w.generation,'reply',{'text':'木星很大。','mood':'开心'});ask.assert_not_called()
            with patch.object(api,'confirm',return_value=False) as confirm:
                w.text.setText('讲讲木卫二');w.send();confirm.assert_not_called();self.assertEqual(work.call_args.args[0],'reply')
                store['model']='other';w.send();confirm.assert_called_once()

    def test_text_only_and_cancel_do_not_authorize_voice_or_other_services(self):
        w=self.w;store=Store(custom=True,protocol='chat',base='https://one.invalid/v1',model='demo',keyed=True)
        def dismiss(box):
            if box.checkBox():box.checkBox().setChecked(True)
            box.reject()
        with patch.object(api,'prefs',return_value=store),patch.object(QMessageBox,'exec_',dismiss),patch.object(w,'work') as work:
            w.text.setText('请介绍水星');w.send();work.assert_not_called();self.assertFalse(api.direct_allowed(w,api.current()))

    def test_typing_moves_upper_body_not_table_and_settles(self):
        w=self.w;w.pet_mode(True);w.set_view('work');w.timer.stop();w.companion.lively=False
        now=desk.time.monotonic();w.last_tick=now;w.pointer=QPoint(400,300)
        with patch.object(desk.time,'monotonic',new=lambda:now),patch.object(desk.QCursor,'pos',return_value=w.pointer):
            for i in range(65):
                now+=.02
                if i%8==0:w.light_position(30 if i%16==0 else 38,True)
                if i%8==2:w.light_position(30,False);w.light_position(38,False)
                w.tick();w.timer.stop()
            r=w.rig;self.assertGreater(getattr(r,'lean',0),.35)
            neutral=desk.Rig(breath=r.breath,clock=r.clock,contacts=r.contacts,released=r.released)
            def render(rig):return w.puppet.render(9,rig,0,Frame(),0,0,0,layered=True)
            before,after=render(neutral),render(r)
            self.assertNotEqual(before.copy(162,196,130,87),after.copy(162,196,130,87))
            self.assertEqual(before.copy(0,343,440,74),after.copy(0,343,440,74))
            for i in range(150):now+=.02;w.tick();w.timer.stop()
            self.assertLess(r.lean,.03)

    def test_chat_changes_eyes_and_jaw_while_speaking(self):
        for info in desk.WARDROBE:
            a=desk.Actor(info);idle=a.pose(0,0,0,'平静');talk=a.pose(0,.93,0,'平静')
            x,y,_=info['mouth'];ex,ey,_,_=info['eyes'][0]
            self.assertNotEqual(idle.copy(ex-34,ey-44,68,60),talk.copy(ex-34,ey-44,68,60),info['id'])
            self.assertNotEqual(idle.copy(x-24,y+29,48,46),talk.copy(x-24,y+29,48,46),info['id'])
            self.assertEqual(idle.copy(10,1140,800,210),talk.copy(10,1140,800,210))
            self.assertEqual(idle,a.pose(0,0,0,'平静'))

    def test_partial_voice_starts_before_completion_and_stop_discards_late_audio(self):
        w=self.w;self.assertTrue(hasattr(w,'receive_pcm'))
        ticket=w.generation;chunk=b'\x10\x08'*4800
        class Output:
            def __init__(self,*args):self.played=bytearray()
            def setBufferSize(self,size):pass
            def start(self):return self
            def bytesFree(self):return 16384
            def write(self,data):self.played.extend(data);return len(data)
            def error(self):return desk.QAudio.NoError
            def state(self):return desk.QAudio.ActiveState
            def stop(self):pass
        with patch.object(desk,'QAudioOutput',Output):
            with patch.object(w,'work'),patch.object(desk.speech,'selected',return_value='mock'),patch.object(desk.speech,'confirm',return_value=True):
                w.speak_line('早上好',reply=True)
            w.busy=True;w.receive_pcm(ticket,chunk);self.assertEqual(w.audio.played,chunk);self.assertTrue(w.busy)
            w.stop();w.receive_pcm(ticket,chunk);self.assertIsNone(w.audio)
