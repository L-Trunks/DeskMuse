import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from PIL import Image

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import desk
from PyQt5.QtCore import QPoint


class WalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = desk.QApplication.instance() or desk.QApplication([])

    def window(self):
        w = desk.Desk(None, 18081, 'demo')
        w.activity.available = False
        w.pet_mode(True)
        w.set_view('full')
        w.set_size(248)
        w.move(10, 20)
        w.show()
        w.timer.stop()
        self.addCleanup(w.close)
        return w

    def test_near_arm_and_far_arm_exchange_at_opposite_contacts(self):
        # Track the visible hand, not the silhouette of the trailing hair or sleeve.
        with Image.open(Path(desk.__file__).parent/'art/movement/13-walk.png') as sheet:
            def hand_x(row):
                band = sheet.crop((0,row*320+172,192,row*320+201)).convert('RGBA')
                xs = sorted(i%192 for i,(r,g,b,a) in enumerate(band.getdata())
                            if a>160 and r>200 and g>120 and r-g>25)
                self.assertGreater(len(xs), 18)
                return xs[len(xs)//2]
            self.assertGreater(hand_x(3)-hand_x(0), 40)

    def test_turn_has_a_planted_pause_between_directions(self):
        w = self.window()
        for x in [10, w.work_area().right()-w.width()]:
            w.move(x, 20)
            w.companion.stroll_start, w.companion.until = 10., 15.
            positions = []
            for elapsed in (1.,2.3,2.5,2.7,4.,5.):
                w.stroll(10+elapsed)
                positions.append(w.x())
            self.assertEqual(len(set(positions[1:4])), 1)
            self.assertGreater(abs(positions[0]-x), 70)
            self.assertEqual(positions[0], positions[-2])
            self.assertEqual(positions[-1], x)
            w.finish_stroll()

    def test_garden_only_during_stroll_not_follow_or_leg_touches(self):
        w = self.window()
        now = desk.time.monotonic()
        def roadside():
            im = w.grab().toImage()
            return sum(im.pixelColor(x,y).alpha()>100 for x in (19,20,129,130) for y in range(217,244))
        with patch.object(desk.time,'monotonic',side_effect=lambda:now):
            w.perform(2)
            now += .65
            w.tick()
            self.assertGreater(roadside(), 60)
            w.destination = w.pos()+QPoint(160,0)
            now += .04
            w.tick()
            self.assertEqual(w.pose_slot(now), 2)
            self.assertLess(roadside(), 24)
            w.destination = None
            w.set_view('full')
            w.touch('feet',QPoint(75,230),now)
            self.assertLess(roadside(), 24)
