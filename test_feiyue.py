import os
import sys
import unittest
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parent))
import desk
from PyQt5.QtCore import QPoint, QRect, QSize, Qt
from PyQt5.QtTest import QTest
from pet import Frame


class FeiyueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = desk.QApplication.instance() or desk.QApplication([])

    def setUp(self):
        self.win = w = desk.Desk(None, 18081, 'demo')
        self.addCleanup(w.close)
        w.set_view('full')
        w.pet_mode(True)
        w.show()
        self.app.processEvents()
        w.timer.stop()

    def test_full_body_has_shoes_but_no_floating_keyboard(self):
        w = self.win
        self.assertEqual(w.size(), QSize(150, 250))
        image = w.grab().toImage()
        self.assertGreater(max(image.pixelColor(x, 232).alpha() for x in range(40, 110)), 180)
        self.assertFalse(image.pixelColor(15, 224).alpha())
        w.external('typing')
        self.assertFalse(w.motion(desk.time.monotonic()).icon)

    def test_modes_keep_anchor_and_chat_returns_to_correct_view(self):
        w = self.win
        self.assertTrue(hasattr(w, 'set_view'))
        anchor = w.geometry().bottomRight()
        for view, size in [('work', (220, 220)), ('head', (88, 88)), ('full', (150, 250))]:
            w.set_view(view)
            self.assertEqual(w.size(), QSize(*size))
            self.assertEqual(w.geometry().bottomRight(), anchor)
            w.pet_mode(False)
            w.pet_mode(True)
            self.assertEqual(w.size(), QSize(*size))
            self.assertEqual(w.geometry().bottomRight(), anchor)

    def test_work_typing_and_head_react_differently(self):
        w = self.win
        self.assertTrue(hasattr(w, 'set_view'))
        w.set_view('work')
        w.external('typing')
        self.assertEqual(w.motion(desk.time.monotonic()).icon, 'typing')
        w.set_view('head')
        w.external('typing')
        self.assertFalse(w.motion(desk.time.monotonic()).icon)
        QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(45, 67))
        self.assertEqual(w.motion(desk.time.monotonic()).icon, 'pat')

    def test_all_costumes_keep_the_current_mode_and_show_distinct_art(self):
        w = self.win
        self.assertTrue(hasattr(desk, 'WARDROBE'))
        self.assertEqual({x['name'] for x in desk.WARDROBE}, {'青萝','夜蔷','绯月','闻溪','千绫','霓可'})
        self.assertEqual(len(desk.WARDROBE), 10)
        for view, size in [('full',(150,250)), ('head',(88,88)), ('work',(220,220))]:
            w.set_view(view)
            seen = []
            for i, item in enumerate(desk.WARDROBE):
                w.choose(i)
                self.assertEqual(w.size(), QSize(*size))
                self.assertEqual(w.actor.info['name'], item['name'])
                art = w.grab().toImage()
                self.assertFalse(art.pixelColor(0,0).alpha())
                self.assertGreater(art.pixelColor(art.width()//2, art.height()//2).alpha(), 130)
                self.assertNotIn(art, seen)
                seen.append(art)

    def test_work_both_hands_move_but_table_stays_still(self):
        w = self.win
        w.set_view('work')
        self.assertTrue(hasattr(w.puppet, 'render'))
        a = w.puppet.render(9, w.rig, 0, Frame(icon='typing', beat=0, lift=2.8), 0, 0, 0)
        b = w.puppet.render(9, w.rig, 0, Frame(icon='typing', beat=1, lift=2.8), 0, 0, 0)
        self.assertNotEqual(a.copy(89, 266, 48, 38), b.copy(89, 266, 48, 38))
        self.assertNotEqual(a.copy(150, 266, 48, 38), b.copy(150, 266, 48, 38))
        self.assertEqual(a.copy(0, 326, 250, 15), b.copy(0, 326, 250, 15))

    def test_pose_priority_and_idle_sequence(self):
        w = self.win
        self.assertTrue(hasattr(w, 'pose_slot'))
        w.response = desk.Reactions(0)
        self.assertEqual([w.pose_slot(t) for t in (0, 29, 46, 65)], [0,6,8,7])
        w.response.react('pat', 67)
        self.assertEqual(w.pose_slot(67.2), 5)
        w.set_view('work')
        w.response.react('typing', 68)
        self.assertEqual(w.pose_slot(68.2), 9)
        w.set_view('head')
        w.response.react('poke', 70)
        self.assertEqual(w.pose_slot(70.1), 11)

    def test_long_distance_follow_uses_run_and_faces_left(self):
        w = self.win
        self.assertTrue(hasattr(w, 'pose_slot'))
        w.destination = w.pos()-QPoint(620,0)
        w.last_tick -= .04
        w.tick()
        self.assertEqual(w.rig.facing, -1)
        self.assertIn(w.pose_slot(desk.time.monotonic()), [3,4])
        w.set_follow(False)
        self.assertIsNone(w.destination)

    def test_manual_moods_have_visible_reactions_and_return_to_face(self):
        w = self.win
        for mood, expected in [('开心', 5), ('担心', 1), ('困倦', 7), ('得意', 8)]:
            w.select_mood(mood)
            self.assertEqual(w.pose_slot(desk.time.monotonic()), expected)
        w.select_mood('平静')
        self.assertEqual(w.pose_slot(desk.time.monotonic()), 0)

    def test_table_front_edge_is_anchored_after_tapping_and_dragging(self):
        w = self.win
        w.set_view('work')
        w.rig.dropped = .8
        a = w.puppet.render(9, w.rig, .3, Frame(icon='drag'), 0, 0, 0)
        w.rig.dropped = 0
        b = w.puppet.render(9, w.rig, .3, Frame(), 0, 0, 0)
        self.assertEqual(a.copy(0, 325, 250, 16), b.copy(0, 325, 250, 16))

    def test_menu_with_registered_input_and_view_switch(self):
        from PyQt5.QtGui import QContextMenuEvent
        from unittest.mock import patch
        w = self.win
        with patch.object(w.activity, 'target', 1), patch.object(desk.QMenu, 'exec_', return_value=None):
            w.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(70, 90)))
            menu = w.findChildren(desk.QMenu)[0]
            from PyQt5.QtWidgets import QCheckBox
            panel=desk.control_center.Center(w,desk.speech,desk.PET_SIZES,desk.EXPRESSIONS,4)
            self.addCleanup(panel.close)
            follow=next(a for a in panel.findChildren(QCheckBox) if '点击后走到落点旁' in a.text())
            self.assertTrue(follow.isEnabled());follow.click();self.assertTrue(w.follow);follow.click()
            views = next(a.menu() for a in menu.actions() if '形态' in a.text())
            views.actions()[1].trigger()
            self.assertEqual(w.view, 'work')

    def test_walk_and_run_keep_a_stable_body_scale(self):
        w = self.win
        w.choose(8)
        for k in (2, 4):
            w.rig.manual, w.rig.until = k, float('inf')
            image = w.grab().toImage()
            top = next(y for y in range(249) if any(image.pixelColor(x,y).alpha()>150 for x in range(150)))
            self.assertLess(top, 50)

    def test_portrait_mouth_fits_the_circle_for_each_costume(self):
        w = self.win
        w.set_view('head')
        for i in range(len(desk.WARDROBE)):
            w.choose(i)
            self.assertTrue(hasattr(w.puppet, 'portrait_box'))
            rect = w.puppet.portrait_box()
            x, y = w.puppet.points['10'][-2:]
            height = w.puppet.images[10].height
            self.assertLess(rect.top()+y*rect.height()/height, 73)

    def test_every_chat_portrait_has_a_full_resolution_lip_rig(self):
        for info in desk.WARDROBE:
            self.assertIn('mouth', info)
            actor = desk.Actor(info)
            self.assertEqual(actor.raw.size(), QSize(864,1536))
            x,y,_ = info['mouth']
            self.assertEqual(actor.raw.pixelColor(x,y).alpha(),255)
            self.assertNotEqual(actor.pose(0,0,0,'平静').copy(x-12,y-8,24,16),
                                actor.pose(0,1,0,'平静').copy(x-12,y-8,24,16))

    def test_unavailable_pose_is_rejected(self):
        self.assertTrue(hasattr(self.win, 'perform'))
        with self.assertRaises(ValueError):
            self.win.perform(98)
        self.assertIsNone(self.win.destination)

    def test_eyes_lead_head_and_hair_settles_last(self):
        self.assertTrue(hasattr(desk, 'Rig'))
        rig = desk.Rig()
        rig.advance(.033, 1, .8, Frame(), 0)
        self.assertGreater(rig.yaw, 0)
        self.assertLess(rig.yaw, .45)
        self.assertLess(rig.hair, rig.yaw)
        for _ in range(60):
            rig.advance(.033, 1, .8, Frame(), 0)
        self.assertAlmostEqual(rig.yaw, 1, places=2)
        self.assertAlmostEqual(rig.hair, 1, places=2)

    def test_standing_feet_do_not_rotate_with_head(self):
        w = self.win
        self.assertEqual(w.width(), 150)
        w.gaze = -1
        a = w.grab().toImage()
        w.gaze = 1
        b = w.grab().toImage()
        self.assertEqual(a.copy(QRect(0, 211, 150, 35)), b.copy(QRect(0, 211, 150, 35)))
        self.assertNotEqual(a.copy(QRect(45, 20, 60, 40)), b.copy(QRect(45, 20, 60, 40)))

    def test_no_slide_when_changing_view_mid_stride(self):
        w = self.win
        self.assertTrue(hasattr(w, 'set_view'))
        w.set_follow(True)
        w.destination = w.pos() - QPoint(120, 0)
        w.last_tick -= .033
        w.tick()
        self.assertGreater(w.rig.stride, 0)
        w.set_view('work')
        self.assertIsNone(w.destination)
        self.assertEqual(w.rig.stride, 0)


if __name__ == '__main__':
    unittest.main()
