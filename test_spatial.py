import os,unittest,math
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtWidgets import QApplication,QMenu
from PyQt5.QtGui import QContextMenuEvent
from PyQt5.QtCore import QPoint
from unittest.mock import patch
import desk
from hands import Hands
from keylight import Lights

class SpatialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        w=self.w=desk.Desk(None,18081,'test');self.addCleanup(w.close)
        w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop()

    def test_visible_desk_automatically_taps_and_lights_same_key(self):
        w=self.w;self.assertIsNone(w.activity.light)
        w.set_view('work');self.assertTrue(w.lights.enabled)
        t=desk.time.monotonic();w.activity.light(30,True);w.hands.advance(t+.11,.016)
        self.assertIn(30,w.lights.active)
        self.assertAlmostEqual(w.hands.tips[1][0],259.97,places=1)
        w.hide();self.assertIsNone(w.activity.light);self.assertFalse(w.lights.active)
        w.show();self.assertTrue(w.lights.enabled);self.assertFalse(w.lights.active)
        w.set_view('head');self.assertIsNone(w.activity.light)
        w.set_linked(False);w.set_view('work');self.assertIsNone(w.activity.light)
        w.set_linked(True);self.assertTrue(w.lights.enabled)

    def test_no_input_profile_submenus(self):
        w=self.w
        with patch.object(QMenu,'exec_',return_value=None):
            w.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse,QPoint(65,85)))
        self.assertFalse([m.title() for m in w.findChildren(QMenu) if m.title().startswith(('双手分工','键鼠联动'))])

    def test_wrist_rests_on_home_row_and_lifts_before_contact(self):
        h=Hands('13');x,y=h.tips[1]
        self.assertTrue(247<x<263 and 250<=y<=259,h.tips)
        h.strike(3,30);h.advance(3.04,.02);self.assertLess(h.tips[1][1],y-6)
        h.advance(3.1,.02);self.assertAlmostEqual(h.tips[1][1],250.2,places=1)
        h.advance(3.5,.02);self.assertEqual(h.tips[1],(x,y))
        for i in range(10):h.strike(4+i*.18,38)
        h.advance(7,.02)
        self.assertTrue(all(250<=b<=259 for a,b in h.tips),h.tips)

    def test_actual_depth_geometry_for_every_primary_view(self):
        for info in desk.WARDROBE:
            p=desk.Puppet(info)
            self.assertTrue(hasattr(p,'models'))
            for slot in (0,9,10):
                m=p.models[slot];self.assertGreater(m.nfaces,500)
                self.assertGreater(m.depth,20)
                self.assertTrue(m.native)
                self.assertEqual(m.size,(p.plate if slot==9 else p.images[slot]).size)

    def test_torso_never_covers_keyboard_after_projection(self):
        w=self.w;w.set_view('work')
        for i in range(10):
            w.choose(i);w.rig.yaw=1;w.rig.pitch=1
            im=w.puppet.render(9,w.rig,0,desk.Reactions(0).frame(0),1,1,0,layered=True)
            self.assertEqual(im.pixelColor(221,332).alpha(),0,i)

    def test_turns_do_not_zoom_silhouette_or_move_anchored_collar(self):
        w=self.w;w.set_view('work');p=w.puppet;rig=w.rig
        frames=[];spans=[]
        for yaw in (-1,0,1):
            rig.yaw=rig.hair=yaw
            im=p.render(9,rig,0,desk.Reactions(0).frame(0),yaw,0,0,layered=True)
            frames.append(im)
            spans.append(sum(im.pixelColor(x,125).alpha()>128 for x in range(440)))
        self.assertLess(max(spans)-min(spans),8,spans)
        self.assertEqual(frames[0].copy(192,212,60,80),frames[-1].copy(192,212,60,80))
        self.assertNotEqual(frames[0].copy(180,95,90,65),frames[-1].copy(180,95,90,65))

if __name__=='__main__':unittest.main()
