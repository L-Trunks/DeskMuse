import os, unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
import desk


class QuietReplies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        w=self.w=desk.Desk(None,18081,'demo');self.addCleanup(w.exit_app)
        w.activity.available=False;w.hover_enabled=False;w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop()
        self.mail=w.mail=desk.Mailbox(w);self.mail.live=True;self.b=self.mail.bubble
        for mocked in (patch.object(desk.speech,'selected',return_value=''),patch.object(w.deck,'draw',return_value=('hello-00','你好呀'))):
            mocked.start();self.addCleanup(mocked.stop)

    def test_muted_text_only_and_busy_match_plain_reply(self):
        b=self.b;w=self.w;m=self.mail
        with patch.object(desk.time,'monotonic',return_value=100.):
            b.reply('绯月','你好呀');b.start=98;plain=b.grab().toImage()
            for interaction,allowed,cue in [(False,False,None),(True,False,None),(True,True,(1,99)),(True,True,None)]:
                m.interaction=interaction;m.cue=cue
                with patch.object(m,'allow_interaction_audio',return_value=allowed),patch.object(w.bank,'request') as submit:
                    w.fixed_line('hello');b.start=98;self.assertEqual(b.grab().toImage(),plain)
                    self.assertFalse(b.toolTip());self.assertFalse(b.waiting);submit.assert_not_called()

    def test_async_state_changes_never_add_a_caption_or_resize(self):
        b=self.b
        with patch.object(desk.time,'monotonic',return_value=100.):
            b.reply('绯月','今天要不要一起出去走走？');b.start=98;plain=b.grab().toImage();area=b.geometry()
            for message,waiting in [('正在配音',True),('语音请求超时，请稍后再试',False),('',False)]:
                b.voice_status(message,waiting)
                self.assertEqual(b.geometry(),area);self.assertEqual(b.grab().toImage(),plain);self.assertEqual(b.waiting,waiting)

    def test_chat_never_replaces_reply_with_voice_or_model_status(self):
        w=self.w;w.pet_mode(False);self.assertNotIn('双击',w.line.text())
        with patch.object(self.mail,'allow_interaction_audio',return_value=True):
            w.fixed_line('hello',chat=True)
        self.assertEqual(w.line.text(),'你好呀');self.assertNotIn('仅文字',w.badge.text())
        w.text.setText('给我讲一个故事')
        with patch.object(desk.chat_api,'current',return_value=None),patch.object(w,'work'):
            w.send();self.assertEqual(w.line.text(),'你好呀')
        w.busy=True;w.stop();self.assertEqual(w.line.text(),'你好呀')
        w.receive(w.generation,'error','无法连接');self.assertEqual(w.line.text(),'你好呀')
        self.assertIn('无法连接',w.feedback.text())

    def test_voice_failure_does_not_erase_reply_or_leak_into_next_bubble(self):
        w=self.w;w.say('周末见。')
        with patch.object(desk,'QAudioOutput') as audio,patch.object(desk.wave,'open') as wav:
            wav.return_value.__enter__.return_value.readframes.return_value=bytes(8000)
            audio.return_value.error.return_value=desk.QAudio.OpenError;w.play(b'fixture')
        self.assertEqual(w.line.text(),'周末见。')
        b=self.b;b.reply('绯月','早呀');b.voice_status('没有音频输出');b.dismiss();b.reply('绯月','晚上好')
        self.assertEqual(b.visible_rows[-1].line,'晚上好');self.assertFalse(b.waiting)
        self.assertEqual(b.height(),72)

    def test_clickable_prefix_keeps_one_confirmation_without_footer(self):
        w=self.w;b=self.b;w.book.save('绯月',desk.persona.Identity('队长'),{})
        with patch.object(self.mail,'allow_interaction_audio',return_value=True),patch.object(desk.speech,'selected',return_value='demo'),patch.object(w.bank,'offer_prefix',return_value=False) as offer:
            w.fixed_line('hello');self.assertEqual(b.height(),72);self.assertEqual(b.visible_rows[-1].line,'队长，你好呀')
            self.assertTrue(b.on_voice_click);offer.assert_not_called();QTest.mouseClick(b,Qt.LeftButton)
            offer.assert_called_once();self.assertFalse(b.on_voice_click);self.assertEqual(b.height(),72)
            self.assertEqual(b.visible_rows[-1].line,'队长，你好呀')
