import os, time, unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtWidgets import QApplication,QMenu
from PyQt5.QtCore import Qt,QPoint
from PyQt5.QtTest import QTest
from PyQt5.QtGui import QPainter,QImage
import desk

class Fit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.w=w=desk.Desk(None,18081,'test');self.addCleanup(w.exit_app);w.activity.available=False
        w.set_view('work');w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop();w.mail=desk.Mailbox(w)

    def test_sleeve_width_is_limited_and_keeps_wrist_and_elbow_connected(self):
        for info in desk.WARDROBE:
            puppet=desk.Puppet(info)
            img=QImage(440,420,QImage.Format_ARGB32_Premultiplied);img.fill(0);p=QPainter(img)
            puppet._typing_arm(p,213,250,(440,420));p.end()
            # The upper arm overlaps the elbow until x=178; measure the shaft beyond it.
            bands=[sum(img.pixelColor(x,y).alpha()>120 for y in range(247,359)) for x in range(180,233,6)]
            self.assertGreater(bands[0],bands[-1],(info['id'],bands))
            self.assertLessEqual(max(bands),47,(info['id'],bands))
            self.assertGreaterEqual(min(bands),29,(info['id'],bands))

    def test_left_pinky_not_cut_off_at_keyboard(self):
        for info in desk.WARDROBE:
            puppet=desk.Puppet(info);arm=puppet.arms[1];tx,ty=puppet.work['tip'];x=round(tx*440/750);y=round(ty*420/750)
            outline=[]
            for row in range(y-12,y-3):
                points=[col-x for col in range(x+10,x+37) if arm.getpixel((col,row))[3]>155]
                outline.append(max(points,default=0))
            self.assertGreaterEqual(sum(v>=18 for v in outline),5,(info['id'],outline))

    def test_try_on_all_outfits_stays_in_settings(self):
        w=self.w;w.move(5,80);panel=desk.control_center.Center(w,desk.speech,desk.PET_SIZES,desk.EXPRESSIONS,4)
        self.addCleanup(panel.close);panel.show();QTest.qWait(80)
        self.assertFalse(panel.frameGeometry().intersects(w.geometry()))
        self.assertEqual(len(panel.outfits),len(desk.WARDROBE));position=w.pos()
        with patch.object(QMenu,'exec_',side_effect=AssertionError('unexpected popup')):
            for i in [1,2,4,9,5,3,8,7,6,0,9]:
                QTest.mouseClick(panel.outfits[i],Qt.LeftButton);self.app.processEvents()
                self.assertTrue(panel.isVisible());self.assertEqual(panel.pages.currentIndex(),4)
                self.assertEqual(w.index,i);self.assertEqual(w.actor.info['name'],panel.role.actor)
                self.assertEqual(w.pos(),position);self.assertEqual(w.view,'work')
                self.assertEqual([j for j,b in enumerate(panel.outfits) if b.isChecked()],[i])
            panel.restore_outfit.click();self.assertEqual(w.index,0);self.assertTrue(panel.isVisible())

    def test_persona_drafts_follow_actor_and_not_costume(self):
        w=self.w;panel=desk.control_center.Center(w,desk.speech,desk.PET_SIZES,desk.EXPRESSIONS,4);self.addCleanup(panel.close)
        panel.show();panel.role.alias.setText('星星');panel.outfits[7].click();self.assertEqual(panel.role.alias.text(),'星星')
        panel.outfits[1].click();self.assertFalse(panel.role.alias.text());panel.role.alias.setText('小溪');panel.outfits[0].click()
        self.assertEqual(panel.role.alias.text(),'星星');self.assertFalse(w.book.get('绯月').alias)

    def test_only_last_deliberate_followup_plays_after_short_cooldown(self):
        w=self.w;pos=QPoint(110,48)
        with patch.object(desk.time,'monotonic',return_value=10.) as clock,patch.object(w,'fixed_line') as play:
            w.touch('crown',pos,10);w.line_timer.stop();w.deliver_line()
            for i,key in enumerate(['arm','chest','shoulder','arm']):
                clock.return_value=11.25+.19*i;w.touch(key,pos,clock.return_value)
            self.assertEqual(play.call_count,1);clock.return_value=12.6;w.tick()
            self.assertEqual([v.args[0] for v in play.call_args_list],['crown','arm'])
            clock.return_value=14;w.tick();self.assertEqual(play.call_count,2)

    def test_faster_replies_without_new_tap_storm(self):
        w=self.w;pos=QPoint(110,48)
        with patch.object(desk.time,'monotonic',return_value=10.) as clock,patch.object(w,'fixed_line') as play:
            w.hover_sample(pos,10.);clock.return_value=10.68;w.hover_sample(pos,clock.return_value);self.assertEqual(play.call_count,1)
            self.assertFalse(w.reply_busy(13.25));self.assertTrue(w.reply_busy(11.9))
            w.hover_sample(None,11.);w.hover_sample(pos,11.55);w.hover_sample(pos,12.3);self.assertEqual(play.call_count,1)
            clock.return_value=13.3;w.hover_sample(pos,13.3);self.assertEqual(play.call_count,2)
            for i in range(8):w.touch('arm',pos,13.5+i*.19)
            self.assertIsNone(w.line_due)
