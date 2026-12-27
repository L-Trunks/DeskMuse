import os, unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtCore import Qt,QPoint
from PyQt5.QtGui import QContextMenuEvent
from PyQt5.QtWidgets import QApplication,QSystemTrayIcon,QMenu
import desk, chat_api as api


class Store(dict):
    def value(self,key,default,type=None):return self.get(key,default)
    def setValue(self,key,value):self[key]=value
    def sync(self):pass


class ResidentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        w=self.w=desk.Desk(None,18081,'demo');self.addCleanup(w.exit_app)
        w.activity.available=False;w.set_view('work');w.pet_mode(True);w.show();w.mail=desk.Mailbox(w)
        self.app.processEvents();w.timer.stop();w.hover_enabled=False
        self.store=Store()
        for item in (patch.object(api,'prefs',return_value=self.store),patch.object(desk.speech,'selected',return_value='sample')):
            item.start();self.addCleanup(item.stop)

    def install(self):
        self.assertTrue(hasattr(self.w,'install_tray'))
        with patch.object(QSystemTrayIcon,'show'):
            self.w.install_tray()
        return self.w.tray

    def test_close_to_tray_and_restore_draft_position_and_input(self):
        w=self.w;self.assertEqual(w.windowType(),Qt.Tool);tray=self.install()
        self.assertFalse(tray.icon().isNull());pos=w.pos();w.pet_mode(False);w.text.setText('没写完')
        w.close();self.assertTrue(w.pet and w.isVisible());w.close();self.assertFalse(w.isVisible())
        self.assertFalse(w.bank.closed or w.mail.stopped or w.lights.enabled or w.timer.isActive())
        tray.activated.emit(QSystemTrayIcon.Trigger);self.app.processEvents()
        self.assertTrue(w.isVisible() and w.lights.enabled and w.timer.isActive());self.assertEqual(w.pos(),pos)
        w.pet_mode(False);self.assertEqual(w.text.text(),'没写完')

    def test_only_tray_menu_can_exit_even_after_hiding(self):
        w=self.w
        with patch.object(QMenu,'exec_',return_value=None):w.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse,QPoint(70,80)))
        labels=[a.text() for a in w.findChildren(QMenu)[0].actions()]
        self.assertNotIn('退出桌宠',labels);self.assertIn('隐藏到托盘',labels)
        tray=self.install();w.close()
        actions={a.text():a for a in tray.contextMenu().actions()}
        actions['打开对话'].trigger();self.assertTrue(w.isVisible() and not w.pet)
        w.close();w.close();self.assertFalse(w.isVisible())
        actions['退出桌宠'].trigger();self.assertTrue(w.bank.closed and w.mail.stopped and w.exiting)
        self.assertFalse(tray.isVisible())

    def test_chat_opt_in_persists_and_only_applies_to_saved_destination_and_reply(self):
        w=self.w;w.pet_mode(False);d=api.Settings(w);self.addCleanup(d.close)
        self.assertTrue(hasattr(d,'direct'));self.assertFalse(d.direct.isChecked())
        d.provider.setCurrentIndex(1);d.base.setText('https://one.invalid/v1');d.model.setText('sample');d.key.setText('test-value')
        d.direct.setChecked(True)
        with patch.object(api,'save_key'):d.save()
        self.assertNotIn('test-value',str(self.store));self.assertEqual(d.result(),d.Accepted)
        other=api.Settings(w);self.addCleanup(other.close);self.assertTrue(other.direct.isChecked())
        other.model.setText('different');self.assertFalse(other.direct.isChecked());other.direct.setChecked(True)
        other.base.setText('https://two.invalid/v1');self.assertFalse(other.direct.isChecked())
        with patch.object(api,'confirm',return_value=False) as ask,patch.object(desk.speech,'confirm',return_value=False) as tts,patch.object(w,'work') as work:
            w.text.setText('讲一个故事');w.send();ask.assert_not_called();self.assertEqual(work.call_args.args[0],'reply')
            w.receive(w.generation,'reply',{'text':'这是一个故事。','mood':'平静'});tts.assert_not_called()
            self.assertEqual(work.call_args.args[0],'cloud_voice')
            w.speak_line('通知正文');tts.assert_called_once();w.text.setText('第二个故事')
            self.store['model']='another';w.send();ask.assert_called_once()
            self.store['model']='sample';self.store['base']='https://two.invalid/v1';w.send();self.assertEqual(ask.call_count,2)

    def test_local_opt_in_covers_spoken_reply_but_never_sensitive_data(self):
        w=self.w;w.pet_mode(False);d=api.Settings(w);self.addCleanup(d.close)
        self.assertTrue(hasattr(d,'direct'));d.direct.setChecked(True);d.save()
        with patch.object(w,'work') as work,patch.object(desk.speech,'confirm',return_value=False) as ask:
            w.text.setText('介绍木星');w.send();w.receive(w.generation,'reply',{'text':'木星很大。','mood':'平静'})
            self.assertEqual(work.call_args.args[0],'cloud_voice');ask.assert_not_called();work.reset_mock()
            w.receive(w.generation,'reply',{'text':'验证码 123456','mood':'平静'});work.assert_not_called()
            with patch.object(desk.speech,'selected',return_value='other'):
                w.receive(w.generation,'reply',{'text':'新的音色','mood':'平静'});ask.assert_called_once();work.assert_not_called()
            d.direct.setChecked(False);d.save();w.receive(w.generation,'reply',{'text':'已取消','mood':'平静'});self.assertEqual(ask.call_count,2)
