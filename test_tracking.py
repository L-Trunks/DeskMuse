import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from PyQt5.QtCore import QPoint,QRect
from PyQt5.QtWidgets import QApplication
import desk
import hands
from keylight import SURFACES,Lights


class MappingTests(unittest.TestCase):
    def test_virtual_desktop_negative_origin_seams_and_clamp(self):
        self.assertTrue(hasattr(hands,'desktop_position'))
        area=QRect(-1080,-480,3640,1920)
        self.assertEqual(hands.desktop_position(area,area.topLeft()),(-1,-1))
        self.assertEqual(hands.desktop_position(area,area.bottomRight()),(1,1))
        self.assertEqual(hands.desktop_position(area,QPoint(-2000,3000)),(-1,1))
        a=hands.desktop_position(area,QPoint(-1,420))
        b=hands.desktop_position(area,QPoint(0,420))
        self.assertLess(b[0]-a[0],.001)
        self.assertEqual(a[1],b[1])
        self.assertEqual(hands.desktop_position(QRect(0,0,1,1),QPoint()),(0,0))

    def test_absolute_pad_is_path_independent_and_stays_put(self):
        h=hands.Hands('13')
        self.assertTrue(hasattr(h,'track'))
        for u,v in [(1,1),(-1,1),(1,-1),(-.7,.6)]:
            h.track(u,v,1)
        other=hands.Hands('13');other.track(-.7,.6,1)
        self.assertEqual(h.aim,other.aim)
        for n in range(200):h.advance(1+n/60,1/60)
        self.assertAlmostEqual(h.offset[0],-14,delta=.02)
        self.assertAlmostEqual(h.offset[1],7.2,delta=.02)
        h.track(0,0,6)
        for n in range(20):h.advance(6+n/60,1/60)
        self.assertLess(abs(h.offset[0])+abs(h.offset[1]),.1)

    def test_hand_follows_loop_and_keys_do_not_change_pointer(self):
        from math import sin,cos,tau
        self.assertTrue(hasattr(hands.Hands,'track'))
        for key in SURFACES:
            h=hands.Hands(key);mx,my=SURFACES[key][-2:]
            for i in range(181):
                now=1+i/60;u=sin(i*tau/120);v=cos(i*tau/120)
                h.track(u,v,now)
                if i%15==0:h.strike(now,[30,38,57,28][i//15%4])
                h.advance(now,1/60)
                if i>12:
                    self.assertLess(abs(h.offset[0]-20*u)+abs(h.offset[1]-12*v),1.8)
                    self.assertLess(abs(h.tips[0][0]-mx-h.offset[0])+abs(h.tips[0][1]-my-h.offset[1]),3.5)
                    if i%15==7:
                        c=Lights.rect(key,[30,38,57,28][i//15%4]).center()
                        self.assertLess(abs(h.tips[1][0]-c.x())+abs(h.tips[1][1]-c.y()),5)

    def test_grip_never_leaves_mouse_after_stop_keypress_or_reset(self):
        for key,(l,r,t,b,mx,my) in SURFACES.items():
            h=hands.Hands(key)
            self.assertEqual(h.tips[0],(mx,my))
            h.place(-.8,.8)
            for n in range(200):
                now=1+n/60
                if n==2:h.track(.45,-.15,now)
                if n in (20,90,127,173):h.strike(now,30)
                h.advance(now,1/60)
                self.assertAlmostEqual(h.tips[0][0],mx+h.offset[0],delta=.5)
                self.assertAlmostEqual(h.tips[0][1],my+h.offset[1],delta=.5)
            h.reset();self.assertEqual(h.tips[0],(mx,my))

    def test_game_typing_has_visible_downstroke_even_at_rapid_repeat(self):
        h=hands.Hands('13','game')
        for i in range(8):
            start=4+i*.16;h.strike(start)
            ys=[]
            for j in range(10):
                h.advance(start+j*.016,.016);ys.append(h.tips[1][1])
            self.assertGreater(max(ys)-min(ys),10)
            self.assertGreater(max(ys),250)
            # The preceding stroke may end on a deeper row than this one.
            self.assertGreater(min(ys[6:9])-min(ys[:5]),8)
            self.assertAlmostEqual(ys[7],h.target[1],delta=.1)

    def test_arm_bend_is_stable_near_maximum_reach(self):
        self.assertTrue(hasattr(hands,'elbow'))
        import math
        for side in (-1,1):
            s=(155+side*58,140,-33)
            for wrist in [(155,240,45),(44,263,49),(260,264,49)]:
                point=hands.elbow(s,wrist,side)
                self.assertGreater((point[0]-(s[0]+wrist[0])/2)*side,0)
                self.assertAlmostEqual(math.dist(s,point),math.dist(wrist,point),places=4)
                self.assertLess(point[2],(s[2]+wrist[2])/2)  # back of the bending plane, independent of the world origin


class WorkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.w=w=desk.Desk(None,18081,'test');self.addCleanup(w.close)
        w.set_view('work');w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop()

    def test_all_open_eye_portraits_and_sustained_typing_looks_forward(self):
        w=self.w
        for i in range(10):
            w.choose(i)
            self.assertEqual(w.puppet.plate.size,(440,420))
            w.response=desk.Reactions(0)
            for n in range(120):
                now=n/12;w.response.react('typing',now)
                f=w.motion(now);self.assertLessEqual(f.down,.13)
                w.rig.advance(1/12,.2,-.35,f,0)
            self.assertLess(w.rig.pitch,0)
            self.assertGreater(w.rig.yaw,.12)

    def test_far_keys_do_not_drag_the_torso_or_mouse_wrist(self):
        w=self.w
        w.rig.contacts=((75,263),(150,263))
        a=w.puppet.render(9,w.rig,0,desk.Reactions(0).frame(0),0,0,0,layered=True)
        w.rig.contacts=((75,263),(274,263))
        b=w.puppet.render(9,w.rig,0,desk.Reactions(0).frame(0),0,0,0,layered=True)
        # A reaching sleeve can pass in front of the lower abdomen, but not the collar and upper bodice.
        self.assertEqual(a.copy(191,206,52,70),b.copy(191,206,52,70))
        self.assertEqual(a.copy(88,333,42,53),b.copy(88,333,42,53))
        self.assertNotEqual(a.copy(170,353,251,55),b.copy(170,353,251,55))

    def test_eye_level_is_neutral_and_vertical_tracking_is_symmetric(self):
        w=self.w
        values=[]
        for y in (0,300,599):
            with patch.object(desk.QCursor,'pos',return_value=QPoint(400,y)):
                for _ in range(14):w.last_tick-=.045;w.tick()
            values.append(w.vertical)
        self.assertLess(abs(values[1]),.02)
        self.assertAlmostEqual(values[0],-values[2],delta=.03)
        self.assertGreater(values[2],.35)
        w.set_linked(False)
        for _ in range(14):w.last_tick-=.045;w.tick()
        self.assertLess(abs(w.vertical),.02)

    def test_window_position_does_not_change_gaze_or_pad(self):
        w=self.w
        with patch.object(desk.QCursor,'pos',return_value=QPoint(400,120)):
            w.pointer=QPoint(100,50)
            for pt in (QPoint(0,0),QPoint(540,320)):
                w.move(pt)
                for n in range(18):w.last_tick-=.06;w.tick()
                self.assertLess(abs(w.gaze),.02)
                self.assertLess(w.vertical,-.25)
                self.assertLess(abs(w.hands.offset[0]),.2)

    def test_switching_to_work_maps_stationary_cursor_without_triggering_a_drag(self):
        w=self.w
        with patch.object(desk.QCursor,'pos',return_value=QPoint(799,599)):
            w.pointer=QPoint(799,599)
            w.set_view('full');w.set_view('work');w.set_lights(True)
            for _ in range(20):w.last_tick-=.03;w.tick()
            self.assertEqual(w.hands.offset,(20,12))
            self.assertEqual(w.hands.mouse_mix,0)
            self.assertFalse(w.hands.active)

    def test_simultaneous_input_real_window_and_default_key_contact(self):
        w=self.w
        origin=desk.time.monotonic()
        for n in range(60):
            p=QPoint(120+n*8,400-n*5)
            with patch.object(desk.time,'monotonic',return_value=origin+n/60),patch.object(desk.QCursor,'pos',return_value=p):
                if n in [10,30,45]:w.activity.light(17,True)
                if n in [18,38,53]:w.activity.light(17,False)
                w.tick()
                if n in [17,37,52]:
                    self.assertGreater(w.hands.mouse_mix,.94)
                    c=Lights.rect(w.hands.key,17).center()
                    self.assertEqual(w.hands.tips[1],(c.x(),c.y()))
                    self.assertIn(17,w.lights.active)
                    self.assertLess(abs(w.hands.tips[0][0]-w.hands.mx-w.hands.offset[0]),1)
        w.lights.advance(origin+1.5);self.assertFalse(w.lights.active)

    def test_actual_work_window_still_handles_anonymous_fallback(self):
        w=self.w;w.set_size(344);w.timer.stop();w.set_lights(False);self.assertFalse(w.lights.enabled)
        now=desk.time.monotonic()
        frames=[]
        with patch.object(desk.QCursor,'pos',return_value=QPoint(400,300)):
            for i in range(15):
                with patch.object(desk.time,'monotonic',return_value=now+.016*i):
                    if i==1:w.external('typing')
                    w.tick();frames.append(w.grab().toImage())
        self.assertNotEqual(frames[3].copy(160,224,96,58),frames[8].copy(160,224,96,58))
        self.assertEqual(frames[3].copy(45,243,59,40),frames[8].copy(45,243,59,40))
        self.assertEqual(frames[3].copy(125,225,25,9),frames[8].copy(125,225,25,9))

    def test_disable_stops_both_devices_and_reset_retains_no_cursor_target(self):
        w=self.w;w.set_lights(True);self.assertTrue(hasattr(w.hands,'track'))
        w.hands.track(1,1,2);w.light_position(38,True);w.set_linked(False)
        self.assertEqual(w.hands.aim,(0,0));self.assertFalse(w.lights.active)
        w.tick();self.assertFalse(w.hands.active)

if __name__=='__main__':unittest.main()
