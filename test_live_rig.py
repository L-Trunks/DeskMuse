import math,os,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from array import array
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QRect
from pet import Frame
from hands import Hands
import desk


class LiveRig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def test_pupils_track_through_blink_until_occluded(self):
        for d in desk.WARDROBE:
            a=desk.Actor(d)
            for shut in (.16,.46,1.):
                left=a.pose(shut,.4,-1,'平静');right=a.pose(shut,.4,1,'平静')
                for x,y,w,h in d['eyes']:
                    area=QRect(x-22,y-8,44,19)
                    self.assertEqual(left.copy(area)==right.copy(area),shut==1.,(d['id'],shut))
                    self.assertEqual(left.copy(x-31,y-34,62,12),right.copy(x-31,y-34,62,12))

    def test_rounding_never_moves_the_neck_or_cuts_the_chin(self):
        for d in desk.WARDROBE:
            a=desk.Actor(d);x,y,r=d['mouth']
            for opened in (.12,.45,.95):
                neutral=a.pose(0,opened,0,'平静',0);rounded=a.pose(0,opened,0,'平静',1)
                self.assertNotEqual(neutral.copy(x-r,y-8,2*r,20),rounded.copy(x-r,y-8,2*r,20))
                self.assertEqual(rounded.copy(x-66,y+85,132,20),a.raw.copy(x-66,y+85,132,20),d['id'])
                self.assertEqual(rounded.copy(x-79,y-43,158,4),a.raw.copy(x-79,y-43,158,4),d['id'])

    def test_equal_volume_different_articulation_and_silence(self):
        self.assertTrue(hasattr(desk,'SpeechMotion'))
        def shape(freq):
            v=desk.SpeechMotion();pcm=array('h',[round(5000*math.sin(i*freq*math.tau/16000)) for i in range(640)]).tobytes()
            for i in range(12):v.step(pcm,.025)
            return v
        low,mid,high=map(shape,(330,980,4300))
        self.assertGreater(low.rounded,mid.rounded+.23)
        self.assertLess(high.opening,mid.opening*.65)
        for i in range(9):mid.step(b'',.025)
        self.assertLess(mid.opening,.02)

    def test_wider_reach_loads_the_shoulder_not_the_wrist(self):
        def simulate(key):
            h=Hands('13','type');r=desk.Rig();h.strike(1.,key)
            for step in range(1,9):
                now=1.+step*.015;h.advance(now,.015);r.articulate(.015,now,h,0)
                r.advance(.015,0,0,Frame(),0)
            return r,h
        near,hn=simulate(38);far,hf=simulate(57)
        self.assertGreater(far.left_load,near.left_load+.03)
        self.assertEqual(hf.tips[0],hf.strokes[0].target)

    def test_layer_inertia_settles_and_keeps_anchor(self):
        r=desk.Rig();self.assertTrue(hasattr(r,'fringe'))
        for i in range(15):r.advance(.016,1,0,Frame(),0)
        self.assertGreater(r.fringe,r.hair);self.assertLess(r.fringe,r.yaw)
        for _ in range(180):r.advance(.016,0,0,Frame(),0)
        self.assertLess(abs(r.fringe)+abs(r.hair)+abs(r.drape),.025)
        for d in desk.WARDROBE:
            w=desk.Puppet(d);a=w.render(9,r,0,Frame(),0,0,0,layered=True)
            r.fringe=.45;r.drape=.4
            b=w.render(9,r,0,Frame(),0,0,0,layered=True)
            self.assertNotEqual(a.copy(140,40,170,95),b.copy(140,40,170,95),d['id'])
            self.assertEqual(a.copy(0,323,440,97),b.copy(0,323,440,97))
            r.fringe=r.drape=0
