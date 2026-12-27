import os,time,unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtCore import Qt,QPoint,QTimer,QEvent
from PyQt5.QtGui import QContextMenuEvent,QCloseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication,QMenu,QLineEdit,QPushButton
import desk


class SettingsAndHover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        w=self.w=desk.Desk(None,18081,'demo');self.addCleanup(w.close);w.activity.available=False
        w.set_view('work');w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop();w.mail=desk.Mailbox(w)
    def test_close_chat_goes_back_to_pet_without_stopping_services(self):
        w=self.w;w.move(40,70);pos=w.pos();w.pet_mode(False);w.text.setText('还没发出去');w.quit.click()
        self.assertTrue(w.pet and w.isVisible());self.assertEqual(w.pos(),pos);self.assertTrue(w.lights.enabled)
        self.assertFalse(w.bank.closed or w.mail.stopped);w.pet_mode(False);self.assertEqual(w.text.text(),'还没发出去')
        w.close();self.assertTrue(w.pet and w.isVisible());w.exit_app();self.assertFalse(w.isVisible());self.assertTrue(w.bank.closed and w.mail.stopped)
    def test_hover_stable_one_per_entry_cooldown_and_movement(self):
        w=self.w;p=QPoint(110,50)
        with patch.object(w,'fixed_line') as line:
            for i in range(16):w.hover_sample(QPoint(80+i*4,53),10+.06*i)
            self.assertFalse(line.called)
            w.hover_sample(p,12);w.hover_sample(p,12.45);self.assertFalse(line.called)
            w.hover_sample(p,13.1);self.assertEqual(line.call_count,1);self.assertEqual(line.call_args.args[0],'crown')
            for t in (14,18,31,49):w.hover_sample(p,t)
            self.assertEqual(line.call_count,1)
            w.hover_sample(None,50);w.hover_sample(None,51);w.hover_sample(p,52);w.hover_sample(p,53.2);self.assertEqual(line.call_count,2)
            w.hover_sample(None,53.4);w.hover_sample(None,54);w.hover_sample(p,54.3);w.hover_sample(p,55.3);self.assertEqual(line.call_count,2)
            w.hover_sample(p,55.7);self.assertEqual(line.call_count,3)
    def test_transparent_corners_and_desk_surface_do_not_speak(self):
        w=self.w
        with patch.object(w,'fixed_line') as line:
            for i,pt in enumerate((QPoint(0,0),QPoint(216,2),QPoint(134,185))):
                w.hover_sample(pt,10+i*20);w.hover_sample(pt,11.2+i*20)
            self.assertFalse(line.called)
    def test_click_repeats_keep_the_first_bubble_and_dont_requeue(self):
        w=self.w;pt=QPoint(110,50)
        QTest.mouseClick(w,Qt.LeftButton,pos=pt);b=w.mail.bubble
        self.assertEqual(w.response.zone,'crown');self.assertFalse(b.isVisible())
        QTest.qWait(self.app.doubleClickInterval()+90)
        self.assertTrue(b.isVisible());start=b.start;self.assertGreaterEqual(b.until-start,9.)
        for i in range(4):QTest.mouseClick(w,Qt.LeftButton,pos=pt);QTest.qWait(110)
        self.assertEqual(start,b.start);self.assertIsNone(w.line_due)
    def test_automatic_view_change_preserves_read_time(self):
        w=self.w;b=w.mail.bubble;b.reply('绯月','刚刚这句话还没有读完呢。');w.set_view('full',automatic=True)
        self.assertTrue(b.isVisible());self.assertTrue(b.visible_rows);self.assertGreater(b.until-time.monotonic(),8)
    def test_right_click_settings_first_page_exposes_server_and_masked_key(self):
        w=self.w
        with patch.object(QMenu,'exec_',return_value=None):w.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse,QPoint(45,45)))
        menu=w.findChildren(QMenu)[0];actions=[a for a in menu.actions() if a.isVisible() and not a.isSeparator()]
        self.assertLessEqual(len(actions),7);settings=next(a for a in actions if a.text().startswith('设置'))
        results=[]
        def inspect():
            d=self.app.activeModalWidget()
            try:
                results.extend([d.pages.currentIndex(),d.api.base.isVisible(),d.api.key.echoMode(),w.lights.enabled,d.pages.count()])
                for i in range(d.pages.count()):d.nav[i].click();self.assertEqual(d.pages.currentIndex(),i)
            finally:d.reject()
        QTimer.singleShot(50,inspect);settings.trigger();self.assertEqual(results,[0,True,QLineEdit.Password,False,6]);self.assertTrue(w.lights.enabled)
        w.pet_mode(False);self.assertIn('设置',[b.text() for b in w.findChildren(QPushButton) if b.isVisible()])

    def test_explicit_interactions_work_at_night_but_notifications_stay_quiet(self):
        import notices
        w=self.w;m=w.mail;m.live=True
        with patch('notice_ui.unlocked',return_value=True),patch('notices.can_speak',return_value=False), \
                patch.object(desk.speech,'selected',return_value='fixture'),patch.object(w.bank,'cached',return_value=b'audio'), \
                patch.object(w,'play') as play,patch.object(desk.speech,'synthesize') as online:
            m.accept(notices.windows('night',time.time(),'日历','明天','回顾'))
            self.assertIsNone(m.cue);m.pump();play.assert_not_called();m.bubble.dismiss()
            w.fixed_line('crown');self.assertEqual(play.call_count,1)
            w.pet_mode(False);w.fixed_line('hello',chat=True);self.assertEqual(play.call_count,2)
            m.change('interaction',False);w.fixed_line('hello',chat=True);self.assertEqual(play.call_count,2)
            m.change('interaction',True);w.fixed_line('hello',chat=True);self.assertEqual(play.call_count,3)
            with patch('notice_ui.unlocked',return_value=False):w.fixed_line('hello',chat=True)
            self.assertEqual(play.call_count,3);online.assert_not_called()
            w.close_chat()
