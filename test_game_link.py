import ctypes as c
from ctypes import wintypes as wt
import os, unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import desk
from activity import Activity, Header, PositionPacket


class GameLink(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=desk.QApplication.instance() or desk.QApplication([])

    def setUp(self):
        self.w=w=desk.Desk(None,18081,'test');self.addCleanup(w.close)
        w.activity.available=False
        w.set_view('work');w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop()
        self.t=desk.time.monotonic()
        clock=patch.object(desk.time,'monotonic',side_effect=lambda:self.t)
        cursor=patch.object(desk.QCursor,'pos',return_value=w.pointer)
        clock.start();cursor.start();self.addCleanup(clock.stop);self.addCleanup(cursor.stop)

    def step(self,captured=False):
        self.t+=.1;self.w.activity.mouse_motion=captured;self.w.tick()

    def test_locked_pointer_keeps_automatic_desk_awake_until_motion_stops(self):
        w=self.w;w.set_auto(True)
        for i in range(650):self.step(True)
        self.assertEqual(w.view,'work');self.assertNotEqual(w.motion(self.t).icon,'sleep')
        for i in range(120):self.step()
        self.assertEqual(w.view,'full')

    def test_repeat_keeps_work_alive_without_restriking(self):
        w=self.w;w.set_auto(True);w.activity.light(17,True)
        for i in range(650):
            self.step()
            self.assertEqual(w.view,'work')
            w.activity.light(17,True)
        self.assertTrue(w.lights.held(17,self.t));self.assertNotEqual(w.motion(self.t).icon,'sleep')
        self.assertEqual(w.hands.beat,1)
        w.activity.light(17,False)
        for i in range(120):self.step()
        self.assertEqual(w.view,'full')

    def test_only_existing_held_switch_is_verified_and_lost_up_is_cleared(self):
        w=self.w;checks=[]
        w.activity.still_down=lambda key:checks.append(key) or True
        w.activity.light(17,True);w.activity.light(30,True);w.activity.light(30,False)
        for i in range(660):self.step()
        self.assertTrue(w.lights.held(17,self.t));self.assertEqual(set(checks),{17})
        self.assertLess(len(checks),70);self.assertEqual(w.hands.beat,2)
        self.assertNotEqual(w.motion(self.t).icon,'sleep')
        w.activity.still_down=lambda key:False
        for i in range(20):self.step()
        self.assertFalse(w.lights.active)
        w.activity.light(17,True);w.set_linked(False)
        w.activity.still_down=lambda key:self.fail('paused input queried')
        for i in range(160):self.step()
        self.assertFalse(w.lights.active)

    def test_native_read_failures_distinguished_from_no_events_and_success(self):
        w=self.w;a=w.activity;a.target=42;a.header=Header()
        msg=wt.MSG();msg.message=255;msg.hWnd=42;msg.lParam=999
        class Windows:
            valid=False
            def GetRawInputData(self,handle,command,dest,count,size):
                if command==Activity.RID_HEADER:
                    dest._obj.kind=1;dest._obj.size=c.sizeof(PositionPacket);return c.sizeof(Header)
                if not self.valid:return 0xffffffff
                dest._obj.position=17;return c.sizeof(PositionPacket)
        a.api=Windows()
        self.assertTrue(hasattr(w,'keyboard_status'))
        self.assertIn('未收到',w.keyboard_status())
        for i in range(3):a.nativeEventFilter(b'windows_generic_MSG',c.addressof(msg))
        self.assertIn('读取失败',w.keyboard_status());self.assertFalse(w.lights.active)
        self.assertTrue(a.needs_refresh)
        a.api.valid=True;a.nativeEventFilter(b'windows_generic_MSG',c.addressof(msg))
        self.assertIn('已收到',w.keyboard_status());self.assertFalse(a.needs_refresh)
        w.set_linked(False);self.assertNotIn('已收到',w.keyboard_status())
