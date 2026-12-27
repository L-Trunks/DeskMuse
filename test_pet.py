import os
import sys
import unittest
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PyQt5.QtCore import QPoint, QRect, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
import desk


class ResponseTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(hasattr(desk, 'Reactions'), 'missing interaction state machine')
        self.pet = desk.Reactions(0)

    def test_keyboard_beat_and_release(self):
        self.pet.react('typing', 1)
        a = self.pet.frame(1.02)
        self.assertEqual(a.icon, 'typing')
        self.pet.react('typing', 1.19)
        b = self.pet.frame(1.21)
        self.assertNotEqual(a.beat, b.beat)
        self.assertEqual(self.pet.frame(1.85).icon, 'typing')
        self.assertFalse(self.pet.frame(2.8).icon)

    def test_direct_touch_wins_over_passive_input_and_recovers(self):
        self.pet.react('pat', 2)
        self.pet.react('click', 2.1)
        self.pet.react('typing', 2.15)
        self.assertEqual(self.pet.frame(2.25).icon, 'pat')
        self.assertFalse(self.pet.frame(4).icon)
        self.pet.react('click', 4.1)
        self.assertGreater(self.pet.frame(4.25).lift, 0)

    def test_input_wakes_sleep_and_talking_owns_mouth(self):
        self.assertEqual(self.pet.frame(90).icon, 'sleep')
        self.pet.react('move', 90.1)
        self.assertNotEqual(self.pet.frame(90.2).icon, 'sleep')
        self.pet.react('typing', 92)
        f = self.pet.frame(92.1, '担心', speaking=True)
        self.assertEqual(f.mood, '担心')
        self.assertFalse(f.icon)

    def test_typing_looks_down_towards_the_keyboard_then_relaxes(self):
        self.pet.react('typing', 1)
        frame = self.pet.frame(1.3)
        self.assertGreater(getattr(frame, 'down', 0), .5)
        self.assertLess(self.pet.frame(1.90).down, .35)
        self.assertEqual(self.pet.frame(2).down, 0)

    def test_held_pat_stays_active_until_lift_or_drag(self):
        self.assertIn('hold', self.pet.durations)
        self.pet.react('hold', 2)
        self.pet.react('typing', 3)
        self.assertEqual(self.pet.frame(12).mood, '害羞')
        self.pet.react('drag', 13)
        self.assertEqual(self.pet.frame(13.5).icon, 'drag')

    def test_drag_until_release(self):
        self.pet.react('drag', 5)
        self.pet.react('typing', 7)
        self.assertEqual(self.pet.frame(12).icon, 'drag')
        self.pet.react('land', 12.1)
        self.assertEqual(self.pet.frame(12.2).icon, 'land')
        self.assertFalse(self.pet.frame(14).icon)


class PetWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w = desk.Desk(None, 18081, 'demo')
        self.addCleanup(self.w.close)
        self.w.pet_mode(True)
        self.w.show()
        self.app.processEvents()

    def test_pet_fits_corner_and_restores_after_chat(self):
        w = self.w
        self.assertLess(w.height(), 260)
        screen = self.app.primaryScreen().availableGeometry()
        self.assertTrue(screen.contains(w.geometry()))
        self.assertLess(screen.right() - w.geometry().right(), 60)
        w.move(42, 50)
        w.pet_mode(False)
        self.assertTrue(screen.contains(w.geometry()))
        w.pet_mode(True)
        self.assertEqual(w.pos(), QPoint(42, 50))

    def test_holding_head_then_releasing_finishes_the_gesture(self):
        w = self.w
        QTest.mousePress(w, Qt.LeftButton, pos=QPoint(90, 57))
        QTest.qWait(480)
        self.assertEqual(w.motion(desk.time.monotonic()).mood, '害羞')
        QTest.mouseRelease(w, Qt.LeftButton, pos=QPoint(90, 57))
        self.assertFalse(w.motion(desk.time.monotonic()+2).icon)

    def test_touch_regions_double_click_and_quiet_mode(self):
        w = self.w
        self.assertTrue(hasattr(w, 'response'))
        QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(89, 55))
        self.assertEqual(w.response.frame(desk.time.monotonic()).icon, 'pat')
        QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(90, 164))
        self.assertEqual(w.response.frame(desk.time.monotonic()).icon, 'poke')
        w.set_linked(False)
        w.external('typing')
        self.assertNotEqual(w.response.frame(desk.time.monotonic()).icon, 'typing')
        QTest.mouseDClick(w, Qt.LeftButton, pos=QPoint(90, 90))
        self.assertFalse(w.pet)
        self.assertTrue(w.panel.isVisible())

    def test_return_to_corner_cancels_follow(self):
        w = self.w
        w.set_follow(True)
        w.move(70, 52)
        w.destination = QPoint(200, 82)
        self.assertTrue(hasattr(w, 'to_corner'))
        w.to_corner()
        w.tick()
        self.assertFalse(w.follow)
        self.assertLess((w.geometry().bottomRight()-w.work_area().bottomRight()).manhattanLength(), 65)

    def test_startup_modes(self):
        self.assertTrue(hasattr(desk, 'options'))
        self.assertTrue(desk.options(['--pet']).pet)
        self.assertFalse(desk.options(['--pet', '--chat']).pet)
        self.assertFalse(desk.options(['--pet', '--no-link']).linked)
        self.assertFalse(desk.options([]).pet)

    def test_follow_stays_in_work_area_and_off_cursor(self):
        self.assertTrue(hasattr(desk, 'follow_target'))
        area = QRect(-1920, -100, 1920, 1040)
        for pt in (area.topLeft(), area.bottomRight(), area.center()):
            r = QRect(desk.follow_target(area, self.w.size(), pt), self.w.size())
            self.assertTrue(area.contains(r))
            self.assertFalse(r.contains(pt))

    def test_expression_changes_face_for_all_seven(self):
        for info in desk.CAST:
            a = desk.Actor(info)
            for x, y, w, h in info['eyes']:
                eye = QRect(x-w, y-h, w*2, h*2)
                still = a.pose(0, 0, 0, '平静').copy(eye)
                for mood in ('害羞', '困倦', '眨眼'):
                    blink = desk.gesture(mood, .10) if mood == '眨眼' else 0
                    self.assertNotEqual(still, a.pose(blink, 0, 0, mood).copy(eye), (info['id'], mood, x))

    def test_symbol_is_visible_inside_each_dark_badge(self):
        from pet import Frame, draw_cue
        for kind in ('sleep', 'drag', 'poke', 'wheel'):
            image = desk.QImage(180, 248, desk.QImage.Format_ARGB32)
            image.fill(Qt.transparent)
            painter = desk.QPainter(image)
            draw_cue(painter, Frame(icon=kind), 0, desk.QColor('blue'))
            painter.end()
            self.assertTrue(any(image.pixelColor(x, y).lightness() > 150
                                for x in range(141, 157) for y in range(26, 42)), kind)

    def test_resize_keeps_bottom_right_and_drag_does_not_trigger_poke(self):
        from PyQt5.QtGui import QMouseEvent
        from PyQt5.QtCore import QEvent
        w = self.w
        anchor = w.geometry().bottomRight()
        for height in (198, 344, 248):
            w.set_size(height)
            self.assertEqual(w.geometry().bottomRight(), anchor)
        pos = QPoint(90, 80)
        QTest.mousePress(w, Qt.LeftButton, pos=pos)
        move = QMouseEvent(QEvent.MouseMove, pos-QPoint(45, 10),
                           w.mapToGlobal(pos)-QPoint(45, 10), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        self.app.sendEvent(w, move)
        self.assertEqual(w.motion(desk.time.monotonic()).icon, 'drag')
        QTest.mouseRelease(w, Qt.LeftButton, pos=pos)
        self.assertEqual(w.motion(desk.time.monotonic()).icon, 'land')
        self.assertEqual(w.geometry().bottomRight(), anchor-QPoint(45, 10))

    def test_keyboard_payload_never_requested_and_mouse_moves_ignored(self):
        import ctypes as c
        from ctypes import wintypes as wt
        from activity import Activity, Header, MousePacket
        events = []
        a = Activity(events.append)
        a.target, a.header, a.mouse = 42, Header(), MousePacket()
        msg = wt.MSG()
        msg.message, msg.hWnd, msg.lParam = a.WM_INPUT, 42, 123
        class FakeWindows:
            kind, buttons = 1, 0
            def GetRawInputData(self, handle, command, dest, size, header_size):
                if command == Activity.RID_HEADER:
                    dest._obj.kind = self.kind
                    return c.sizeof(Header)
                if self.kind != 0:
                    raise AssertionError('keyboard payload requested')
                dest._obj.buttons = self.buttons
                return c.sizeof(MousePacket)
        a.api = FakeWindows()
        for kind, buttons in [(1, 0), (0, 0), (0, 1), (0, 2), (0, 0x400)]:
            a.api.kind, a.api.buttons = kind, buttons
            handled, _ = a.nativeEventFilter(b'windows_generic_MSG', c.addressof(msg))
            self.assertFalse(handled)
        self.assertEqual(events, ['typing', 'click', 'wheel'])

    def test_idle_frame_rate_drops_and_input_recovers(self):
        w = self.w
        self.assertTrue(hasattr(w, 'response'))
        w.tick()
        w.response.last = desk.time.monotonic() - 100
        w.tick()
        self.assertGreaterEqual(w.timer.interval(), 120)
        w.external('typing')
        w.tick()
        self.assertLessEqual(w.timer.interval(), 40)
        w.close()
        self.assertFalse(w.timer.isActive())


if __name__ == '__main__':
    unittest.main()
