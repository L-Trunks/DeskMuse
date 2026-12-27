import unittest
from PIL import ImageChops
import desk
from pet import Frame, Reactions


class Expressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=desk.QApplication.instance() or desk.QApplication([])

    def test_eye_touch_blinks_both_eyes_then_reopens(self):
        for info in desk.WARDROBE:
            p=desk.Puppet(info)
            for side in (-1,1):
                response=Reactions(0)
                response.touch('eyes',side,1)
                for src,marks in [(p.plate,p.work['eyes']), (p.images[10],p.points['10']), (p.images[0],p.points['0'])]:
                    shut=p._expression(src,marks,desk.Rig(),response.frame(1.095),0)
                    back=p._expression(src,marks,desk.Rig(),response.frame(1.6),0)
                    for x,y in (marks[:2],marks[2:4]):
                        box=x-4,y-2,x+4,y+2
                        self.assertNotEqual(src.crop(box).tobytes(),shut.crop(box).tobytes(),(info['id'],side,x))
                        self.assertEqual(src.crop(box).tobytes(),back.crop(box).tobytes())

    def test_hover_is_not_a_held_wink(self):
        r=Reactions(0);r.react('hover',2)
        self.assertEqual(r.frame(2.32).mood,'好奇')
        self.assertEqual(r.frame(3).mood,'平静')

    def test_different_cheek_crown_and_resting_lids(self):
        p=desk.Puppet(desk.WARDROBE[0]);r=Reactions(0)
        def face(f):return p._expression(p.plate,p.work['eyes'],desk.Rig(),f,0)
        states=[face(Frame(m)) for m in ('平静','困倦','笑弯眼','好奇','惊讶')]
        for zone in ('crown','cheek'):
            r.touch(zone,1,1);states.append(face(r.frame(1.5)))
        self.assertEqual(len({a.tobytes() for a in states}),len(states))
        for a in states:
            self.assertIsNone(ImageChops.difference(a.getchannel('a'),p.plate.getchannel('a')).getbbox())
            self.assertEqual(a.crop((0,180,440,400)).tobytes(),p.plate.crop((0,180,440,400)).tobytes())

    def test_chat_has_no_fixed_wink(self):
        actor=desk.Actor(desk.WARDROBE[0]);a=actor.pose(0,0,0,'眨眼')
        for x,y,w,h in actor.info['eyes']:
            self.assertEqual(a.copy(x-7,y-3,14,6),actor.raw.copy(x-7,y-3,14,6))

    def test_menu_blink_is_brief_even_if_mood_is_still_selected(self):
        w=desk.Desk(None,18081,'test');self.addCleanup(w.close);w.select_mood('眨眼')
        start=desk.time.monotonic()
        p=w.puppet; marks=p.work['eyes']
        for t,closed in ((.1,True),(.6,False)):
            img=p._expression(p.plate,marks,w.rig,w.motion(start+t),0)
            for x,y in (marks[:2],marks[2:4]):
                box=x-4,y-3,x+4,y+3
                self.assertEqual(img.crop(box).tobytes()!=p.plate.crop(box).tobytes(),closed)
