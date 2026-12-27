import os
import sys
import unittest
from pathlib import Path
from random import Random
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from PyQt5.QtWidgets import QApplication,QMenu
from PyQt5.QtCore import QPoint,Qt
from PyQt5.QtGui import QContextMenuEvent
from PyQt5.QtTest import QTest
from keylight import Lights,CAPS
from companion import Companion
import desk


class PerspectiveTests(unittest.TestCase):
    def test_keyboard_faces_actor_not_observer(self):
        for info in desk.WARDROBE:
            def key(k):return Lights.rect(info['id'],k)
            self.assertLess(key(57).bottom(), key(1).top())
            self.assertGreater(key(30).x(),key(38).x())
            self.assertGreater(key(28).x(),key(0x11c).x())
            self.assertGreater(key(0x148).y(),key(0x150).y())
            for k in CAPS:
                self.assertTrue(120<key(k).left()<key(k).right()<285)
                self.assertTrue(224<key(k).top()<key(k).bottom()<275)

    def test_returning_user_gets_greeting_once_not_on_every_move(self):
        c=Companion(0,Random(9));c.signal('move',90,60);c.step(90,'full',0)
        self.assertEqual(c.pose,14)
        for i in range(10):c.signal('move',90+i*.05,4);c.step(90+i*.05,'full',0)
        self.assertEqual(c.pose,14)
        c.step(94,'full',0);self.assertNotEqual(c.pose,14)
        c.signal('move',95,20);c.step(95,'full',0);self.assertNotEqual(c.pose,14)

    def test_reading_has_a_follow_up_and_touch_cancels_it(self):
        c=Companion(0,Random(7));c.next_at=0
        with patch.object(c.rng,'choices',return_value=[12]):c.step(1,'full',5)
        end=c.until;c.step(end+.05,'full',10)
        self.assertIn(c.pose,(13,15))
        c.interrupt(end+.1);c.step(end+1,'full',0)
        self.assertIsNone(c.pose)

    def test_disabled_autonomy_does_not_select_a_hobby(self):
        c=Companion(0);c.lively=False;c.signal('move',120,80)
        for t in range(120,240):
            c.step(t,'full',t-120)
            self.assertIsNone(c.pose)


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.w=w=desk.Desk(None,18081,'test');self.addCleanup(w.close)
        w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop()

    def test_one_menu_controls_linkage_and_lighting(self):
        w=self.w
        with patch.object(w.activity,'target',1),patch.object(QMenu,'exec_',return_value=None):
            w.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse,QPoint(70,80)))
            menu=w.findChildren(QMenu)[0]
            actions=[a for a in menu.actions() if '键鼠' in a.text() or '键位' in a.text() or '灯光' in a.text()]
            self.assertEqual(len(actions),1)
            self.assertIsNone(actions[0].menu())
            w.set_view('work');self.assertTrue(actions[0].isChecked() and w.lights.enabled)
            actions[0].trigger();self.assertFalse(w.linked or w.lights.enabled)
            actions[0].trigger();self.assertTrue(w.linked and w.lights.enabled)

    def test_work_zones_and_hand_ownership(self):
        w=self.w;w.set_view('work');w.set_size(344)
        self.assertTrue(hasattr(w,'hit_zone'))
        for pos,region in [((152,45),'crown'),((150,92),'eyes'),((153,114),'cheek'),((184,161),'shoulder'),((73,266),'mouse'),((208,253),'keyboard')]:
            self.assertEqual(w.hit_zone(QPoint(*pos)),region,pos)
            QTest.mouseClick(w,Qt.LeftButton,pos=QPoint(*pos))
            self.assertEqual(w.response.zone,region)
        self.assertTrue(w.hands.active)
        self.assertIn(38,w.lights.active)
        w.lights.advance(desk.time.monotonic()+.3)
        self.assertFalse(w.lights.active)

    def test_full_zones_greet_stretch_and_step(self):
        w=self.w;w.set_view('full')
        self.assertTrue(hasattr(w,'hit_zone'))
        for x,y,region,slot in [(74,25,'crown',5),(53,93,'shoulder',6),(50,131,'hand',14),(75,229,'feet',2)]:
            QTest.mouseClick(w,Qt.LeftButton,pos=QPoint(x,y))
            self.assertEqual(w.response.zone,region)
            self.assertEqual(w.pose_slot(desk.time.monotonic()),slot)

    def test_work_upper_left_and_lower_right_are_signed_large_and_symmetric(self):
        w=self.w;w.set_view('work');w.companion.lively=False
        samples=[]
        for x,y in [(0,0),(400,300),(799,599)]:
            with patch.object(desk.QCursor,'pos',return_value=QPoint(x,y)):
                for n in range(28):w.last_tick-=.05;w.tick()
            samples.append((w.rig.yaw,w.rig.pitch))
        self.assertLess(samples[0][0],-.94);self.assertLess(samples[0][1],-.9)
        self.assertLess(sum(map(abs,samples[1])),.03)
        self.assertGreater(samples[2][0],.94);self.assertGreater(samples[2][1],.9)

    def test_iris_moves_inside_the_eye_not_the_entire_socket(self):
        from PIL import ImageChops
        self.assertTrue(hasattr(self.w.puppet,'look_plate'))
        for info in desk.WARDROBE:
            p=desk.Puppet(info)
            a=p.look_plate(-1,-1);b=p.look_plate(1,1)
            box=ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox()
            x1,y1,x2,y2,_,_=p.work['eyes']
            self.assertTrue(box and box[0]<x1 and box[2]>x2, info['id'])
            self.assertGreaterEqual(box[1],min(y1,y2)-11)
            self.assertLessEqual(box[3],max(y1,y2)+10)

    def test_lively_off_holds_pose_without_legacy_idle_overrides(self):
        w=self.w;w.set_view('full');w.set_lively(False)
        w.response=desk.Reactions(0)
        self.assertEqual([w.pose_slot(t) for t in (10,29,42,89)],[0]*4)
        w.response.touch('hand',1,90)
        self.assertEqual(w.pose_slot(90.1),14)

    def test_touch_uses_per_costume_eye_centre(self):
        w=self.w;w.set_view('full')
        for i in range(len(desk.WARDROBE)):
            w.choose(i)
            eye_y=w.puppet.points['0'][1]
            y=round(10+233*eye_y/w.puppet.images[0].height)
            self.assertEqual(w.hit_zone(QPoint(75,y)),'eyes',i)

    def test_wakeup_gesture_beats_legacy_stretch(self):
        w=self.w;w.set_view('full');w.response=desk.Reactions(0)
        w.companion.reset(0);w.companion.signal('move',92,50)
        w.response.react('move',92);w.companion.step(92,'full',0)
        self.assertEqual(w.pose_slot(92.1),14)

    def test_keyboard_contact_agrees_with_rotated_layout(self):
        w=self.w;w.set_view('work');w.set_lights(True)
        for code in (30,38,57,0x11c,1):
            w.hands.strike(10,code);w.hands.advance(10.1,.02)
            pt=Lights.rect('13',code).center()
            self.assertEqual(w.hands.tips[1],(pt.x(),pt.y()))
            if code==57:self.assertLess(pt.y(),245)

if __name__=='__main__':unittest.main()
