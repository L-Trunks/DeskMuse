import os
import sys
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtCore import QPoint
from PyQt5.QtWidgets import QApplication
import desk
from hands import Hands
from keylight import CAPS, Lights


def run(h,start,count=14):
    for i in range(count):
        h.advance(start+(i+1)*.016,.016)


class HandModes(unittest.TestCase):
    def test_auto_takes_mouse_hand_off_only_for_sustained_typing(self):
        h=Hands('13');h.place(.6,-.5)
        for i in range(3):h.strike(1+.16*i)
        run(h,1.32)
        self.assertEqual(h.tips[0],(87,257))
        for i in range(9):
            t=2+.16*i;h.strike(t);run(h,t,10)
        self.assertGreater(h.tips[0][0],175)
        self.assertEqual(h.offset,(12,-6))
        run(h,3.28,140)
        self.assertGreater(h.tips[0][0],175)
        self.assertFalse(h.active)
        h.place(.6,-.5);self.assertGreater(h.tips[0][0],175)
        h.track(.61,-.5,6);run(h,6)
        self.assertGreater(h.tips[0][0],175)
        h.track(-1,1,7);run(h,7,22)
        self.assertAlmostEqual(h.tips[0][0],55,delta=.1)
        self.assertAlmostEqual(h.tips[0][1],275,delta=.1)

    def test_fast_anonymous_press_release_pairs_are_not_a_held_key(self):
        for pace in (.25,.18,.155,.135,.115,.10,.08):
            for held in (.05,.075,.095):
                h=Hands('13')
                for t in sorted(1+i*pace+edge for i in range(20) for edge in (0,held)):
                    h.strike(t)
                run(h,t,18)
                self.assertGreater(h.tips[0][0],170,(pace,held))

    def test_auto_ignores_held_key_repeat_and_shortcuts(self):
        h=Hands('13')
        for i in range(65):
            h.strike(1+i*.033);h.advance(1+i*.033,.033)
        self.assertEqual(h.tips[0],(75,263))
        for i in range(8):h.strike(4+i*.008,30+i)
        run(h,4.1);self.assertEqual(h.tips[0],(75,263))

    def test_click_and_wheel_reclaim_mouse_without_waiting_for_motion(self):
        for kind in ('click','wheel'):
            h=Hands('13')
            for i in range(9):h.strike(2+i*.17,38)
            run(h,3.36)
            self.assertGreater(h.tips[0][0],160)
            h.track(0,0,4,kind);run(h,4,4)
            self.assertTrue(75<h.tips[0][0]<180)
            run(h,4.064);self.assertEqual(h.tips[0],(75,263))

    def test_switching_stroke_lands_before_next_typing_beat(self):
        h=Hands('13')
        for i in range(5):
            t=1+i*.16;h.strike(t,38);run(h,t,10)
        self.assertAlmostEqual(h.tips[0][0],212.86,places=1)
        self.assertAlmostEqual(h.tips[0][1],250.20,places=1)

    def test_game_motion_only_stays_on_character_left_letter_cluster(self):
        h=Hands('13','game')
        for i in range(8):
            t=2+i*.16;h.strike(t);run(h,t,7)
            self.assertTrue(240<h.tips[1][0]<268,h.tips)

    def test_game_and_invalid_mode(self):
        h=Hands('13');self.assertTrue(hasattr(h,'set_mode'))
        with self.assertRaises(ValueError):h.set_mode('other',1)
        h.set_mode('game',1)
        for i in range(24):
            t=1+i*.16;h.strike(t,38);run(h,t,7)
            self.assertEqual(h.tips[0],(75,263))
            self.assertAlmostEqual(h.tips[1][0],212.86,places=1)

    def test_two_independent_contacts_on_rotated_board(self):
        h=Hands('13');self.assertTrue(hasattr(h,'set_mode'))
        h.set_mode('type',1);run(h,1,20)
        h.track(1,-1,2);h.strike(2,30);h.strike(2.01,38);run(h,2,7)
        self.assertAlmostEqual(h.tips[0][0],212.86,places=1)
        self.assertAlmostEqual(h.tips[1][0],259.97,places=1)
        for n,key in enumerate(CAPS):
            t=3+n*.4;h.strike(t,key);run(h,t,7)
            p=Lights.rect('13',key).center()
            self.assertIn((p.x(),p.y()),h.tips)
            run(h,t+.112,16)
        h.reset();self.assertGreater(h.tips[0][0],180)

    def test_both_hands_take_turns_without_key_positions(self):
        h=Hands('13');peaks=[[],[]]
        for i in range(16):
            t=2+i*.16;h.strike(t);run(h,t,7)
            if i>=9:
                for j in (0,1):peaks[j].append(h.tips[j][1])
            run(h,t+.112,3)
        for ys in peaks:self.assertGreater(max(ys)-min(ys),7)


class WindowModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    @unittest.skipUnless(sys.platform=='win32','Windows session')
    def test_session_claim_is_exclusive_and_released(self):
        self.assertTrue(hasattr(desk,'claim_session'))
        name='DeskMuse.test.'+str(os.getpid())
        first=desk.claim_session(name)
        self.assertIsNotNone(first)
        self.assertIsNone(desk.claim_session(name))
        first.detach();self.assertIsNotNone(desk.claim_session(name))

    def test_auto_handoff_survives_costume_change_without_a_profile_menu(self):
        w=desk.Desk(None,18081,'test');self.addCleanup(w.close)
        w.pet_mode(True);w.set_view('work');w.show();self.app.processEvents();w.timer.stop()
        w.choose(3);self.assertTrue(w.lights.enabled)
        now=desk.time.monotonic()
        for i in range(9):
            with patch.object(desk.time,'monotonic',return_value=now+.16*i):
                w.activity.light(38,True);w.activity.light(38,False)
            run(w.hands,now+.16*i,10)
        self.assertGreater(w.hands.tips[0][0],180)
        w.hands.track(1,1,now+2);run(w.hands,now+2)
        self.assertAlmostEqual(w.hands.tips[0][0],95,delta=.1)

    def test_game_with_a_captured_pointer_stays_on_mouse(self):
        w=desk.Desk(None,18081,'test');self.addCleanup(w.close)
        w.pet_mode(True);w.set_view('work');w.show();self.app.processEvents();w.timer.stop()
        now=desk.time.monotonic();w.pointer=QPoint(400,300)
        with patch.object(desk.QCursor,'pos',return_value=w.pointer):
            for i in range(100):
                with patch.object(desk.time,'monotonic',return_value=now+i*.02):
                    w.activity.mouse_motion=True
                    if i%8==0:w.external('typing')
                    w.tick()
            self.assertLess(w.hands.tips[0][0],100)
            self.assertFalse(w.activity.mouse_motion)

    def test_reaching_sleeve_retains_width_between_elbow_and_wrist(self):
        w=desk.Desk(None,18081,'test');self.addCleanup(w.close)
        for i in range(10):
            w.choose(i);w.rig.contacts=((213,250),(250,245));w.rig.released=True
            plate=w.puppet.plate
            # Isolate the painted sleeves so an opaque bodice cannot hide a gap or a thin stretched band.
            with patch.object(w.puppet,'plate',plate.copy()):
                w.puppet.plate.paste((0,0,0,0),(0,0,440,420))
                layer=w.puppet.render(9,w.rig,0,w.motion(5),0,0,0,layered=True)
                for x in (160,195,225):
                    self.assertGreater(sum(layer.pixelColor(x,y).alpha()>120 for y in range(260,343)),28,(i,x))

    def test_mouse_is_visible_and_stationary_when_both_hands_type(self):
        w=desk.Desk(None,18081,'test');self.addCleanup(w.close)
        w.pet_mode(True);w.set_view('work');w.show();self.app.processEvents();w.timer.stop()
        for i in range(10):
            w.choose(i);h=w.hands
            for n in range(10):h.strike(3+.16*n)
            run(h,4.44,25)
            self.assertGreater(h.tips[0][0],160)
            a=w.grab().toImage();h.strike(5,38);run(h,5,7);b=w.grab().toImage()
            layer=w.puppet.render(9,w.rig,0,w.motion(5),0,0,0,layered=True)
            # L is at (302,350) in the original 440x420 working plate, beyond the old grip clip.
            self.assertGreater(sum(layer.pixelColor(x,y).alpha()>128 for x in range(290,315) for y in range(333,354)),70,i)
            self.assertEqual(a.copy(40,179,26,22),b.copy(40,179,26,22))
            self.assertNotEqual(a.pixel(53,193),a.pixel(31,193))
            self.assertNotEqual(a.copy(125,161,38,41),b.copy(125,161,38,41))


if __name__=='__main__':unittest.main()
