import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import desk
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QPoint
from keylight import SURFACES, CAPS


class CompanionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.w=w=desk.Desk(None,18081,'demo')
        self.addCleanup(w.close)
        w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop()
        self.assertTrue(hasattr(w,'companion'))
        self.start=desk.time.monotonic()

    def simulate(self, seconds, event=None, interval=.1):
        w=self.w
        pointer=QPoint(10,10)
        poses=[]
        views=[]
        with patch.object(desk.time,'monotonic',side_effect=lambda:self.start), patch.object(desk.QCursor,'pos',side_effect=lambda:pointer):
            for i in range(round(seconds/interval)):
                self.start+=interval
                if event=='move':
                    pointer=QPoint(20+(i*17)%220,30+i%7)
                elif event and i%2==0:
                    w.external(event)
                w.tick();poses.append(w.pose_slot(self.start));views.append(w.view)
        return views,poses

    def test_default_tracks_a_burst_but_not_an_isolated_key(self):
        anchor=self.w.geometry().bottomRight()
        self.w.external('typing')
        self.assertEqual(self.simulate(.5)[0][-1],'full')
        self.assertIn('work',self.simulate(3,'typing')[0])
        self.assertEqual(self.w.geometry().bottomRight(),anchor)
        self.assertTrue(self.w.lights.enabled)
        self.assertEqual(self.simulate(18)[0][-1],'full')
        self.assertIsNone(self.w.activity.light)

    def test_mouse_interrupts_idle_and_drives_a_hand(self):
        w=self.w
        self.assertIn('work',self.simulate(6,'move')[0])
        self.assertGreater(w.hands.mouse_mix,.8)
        self.assertNotEqual(w.hands.offset,(0.,0.))
        w.set_linked(False)
        self.assertEqual(w.hands.mouse_mix,0)

    def test_pinned_and_unattended_behavior_are_not_frozen(self):
        w=self.w;w.set_view('full')
        views,states=self.simulate(90,'move')
        self.assertEqual(set(views),{'full'})
        self.assertGreaterEqual(len(set(states)),3)
        _,rest=self.simulate(190)
        self.assertIn(7,rest)
        self.assertTrue(any(x!=7 for x in rest[900:]))
        w.set_view('head');self.assertEqual(set(self.simulate(16,'typing')[0]),{'head'})

    def test_drag_and_speech_outrank_autonomy(self):
        w=self.w;w.drag=QPoint(20,10);w.dragging=True
        w.response.react('drag',self.start)
        views,poses=self.simulate(15,'typing')
        self.assertEqual(set(views),{'full'});self.assertEqual(set(poses),{6})
        w.drag=None;w.dragging=False;w.response.react('land',self.start)
        w.busy=True
        self.assertEqual(set(self.simulate(16,'typing')[0]),{'full'})

    def test_lights_and_fingertips_share_geometry_on_all_outfits(self):
        w=self.w;w.set_view('work')
        for i,info in enumerate(desk.WARDROBE):
            w.choose(i);w.set_lights(True)
            for key in (30,38,57,28,0x11c,0x148):
                w.hands.reset()
                w.lights.clear();w.lights.enabled=True
                with patch.object(desk.time,'monotonic',return_value=self.start):
                    w.light_position(key,True)
                for step in range(1,8):w.hands.advance(self.start+step*.016,.016)
                c=w.lights.rect(info['id'],key).center()
                dist=min(abs(x-c.x())+abs(y-c.y()) for x,y in w.hands.tips)
                self.assertLess(dist,6,(info['id'],key,w.hands.tips,c))
                w.light_position(key,False)

    def test_keyboard_and_mouse_have_independent_targets(self):
        w=self.w;w.set_view('work');w.set_lights(True)
        self.simulate(1,'move')
        with patch.object(desk.time,'monotonic',return_value=self.start):w.light_position(30,True)
        for step in range(1,9):w.hands.advance(self.start+step*.016,.016)
        (x,y),(a,b)=w.hands.tips
        mx,my=SURFACES['13'][-2:];dx,dy=w.hands.offset
        self.assertLess(abs(x-mx-dx)+abs(y-my-dy),8)
        c=w.lights.rect('13',30).center()
        self.assertLess(abs(a-c.x())+abs(b-c.y()),6)
        self.assertGreater(w.lights.level(30,self.start+.15),.9)
        w.set_view('head');self.assertFalse(w.lights.active)

    def test_mouse_after_strike_transfers_the_contact(self):
        w=self.w;w.set_view('work');w.set_lights(True)
        with patch.object(desk.time,'monotonic',return_value=self.start):w.light_position(30,True)
        w.hands.pointer(32,8,self.start+.01)
        for n in range(1,10):w.hands.advance(self.start+n*.016,.016)
        c=w.lights.rect('13',30).center()
        x,y=w.hands.tips[1]
        self.assertLess(abs(x-c.x())+abs(y-c.y()),6)

    def test_unlinked_or_hidden_never_resumes_stale_auto_work(self):
        w=self.w;self.simulate(4,'typing');self.assertEqual(w.view,'work')
        w.set_linked(False)
        self.assertEqual(w.view,'full')
        w.set_linked(True)
        self.assertNotIn('work',self.simulate(3)[0])

    def test_direct_touch_cancels_book_and_no_immediate_repeat(self):
        w=self.w;c=w.companion
        c.rng.seed(940);c.next_at=self.start
        last=None
        for i in range(10):
            t=self.start+30*i
            c.step(t,'full',5)
            self.assertNotEqual(c.pose,last)
            last=c.pose
        c.interrupt(self.start,2)
        self.assertIsNone(c.pose)
        self.assertIsNone(c.step(self.start+1,'full',0))

    def test_auto_lights_do_not_lock_desk_but_manual_desk_stays(self):
        w=self.w
        self.simulate(4,'typing');self.assertTrue(w.lights.enabled)
        self.assertEqual(self.simulate(16)[0][-1],'full')
        self.assertFalse(w.lights.enabled)
        w.set_view('work')
        self.assertEqual(self.simulate(16)[0][-1],'work')
        self.assertTrue(w.lights.enabled)

    def test_drag_disables_switch_but_hobby_does_not_suppress_user(self):
        w=self.w;c=w.companion
        c.pose=12;c.until=self.start+10;c.next_at=self.start+12
        self.assertEqual(w.pose_slot(self.start),12)
        w.perform(6)
        self.assertEqual(w.pose_slot(self.start+.2),6)
        self.assertIsNone(w.companion.pose)

    def test_typing_keeps_screen_contact_during_attention_breaks(self):
        w=self.w;w.set_view('work');w.companion.rng.seed(30)
        tilts=[]
        for i in range(100):
            self.simulate(.4,'typing')
            self.assertEqual(w.motion(self.start).down,0)
            tilts.append(w.motion(self.start).tilt)
        self.assertGreater(max(tilts)-min(tilts),1)

    def test_work_blinks_are_local_to_the_face(self):
        w=self.w;w.set_view('work')
        for i in range(len(desk.WARDROBE)):
            w.choose(i);r=w.rig
            r.blink=0
            a=w.puppet.render(9,r,0,desk.Reactions(0).frame(0),0,0,0,layered=True)
            r.blink=1
            b=w.puppet.render(9,r,0,desk.Reactions(0).frame(0),0,0,0,layered=True)
            self.assertNotEqual(a.copy(0,0,a.width(),165), b.copy(0,0,b.width(),165))
            self.assertEqual(a.copy(0,200,a.width(),80),b.copy(0,200,b.width(),80))

    def test_layout_is_bounded_and_key_centres_unique(self):
        for key in SURFACES:
            places=set()
            for code in CAPS:
                c=self.w.lights.rect(key,code).center();places.add((round(c.x()),round(c.y())))
            self.assertEqual(len(places),104)

if __name__=='__main__':unittest.main()
