import sys,unittest,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
os.environ['QT_QPA_PLATFORM']='offscreen'
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QImage
try:import desk
except ModuleNotFoundError as e:
    if e.name!='desk':raise
    desk=None

class DeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):self.assertIsNotNone(desk,'No desktop application')
    def test_dynamic_characters(self):
        ids=[c['id'] for c in desk.CAST];self.assertEqual(ids,['13','02','09','10','08','16','15'])
        for c in desk.CAST:
            a=desk.Actor(c);still=a.pose(0,0,0,'平静');talk=a.pose(0,.9,0,'开心');blink=a.pose(1,0,0,'平静');look=a.pose(0,0,1,'平静');self.assertEqual(still.pixelColor(0,0).alpha(),0)
            x,y,_=c['mouth'];self.assertNotEqual(still.copy(x-14,y-6,28,17),talk.copy(x-14,y-6,28,17))
            for x,y,w,h in c['eyes']:
                self.assertNotEqual(still.copy(x-w,y-h,w*2,h*2),blink.copy(x-w,y-h,w*2,h*2));self.assertNotEqual(still.copy(x-w,y-h,w*2,h*2),look.copy(x-w,y-h,w*2,h*2))
    def test_memory_survives_another_window_without_chat_history(self):
        from uuid import uuid4
        folder = Path(os.getenv('MUSE_TEST_DATA') or (Path.home()/'.deskmuse'/'tests'))
        path = folder / ('test-' + uuid4().hex + '.json')
        w=desk.Desk(path,18081,'demo');w.edit_note('饮品','热美式');w.edit_note('饮品','冰乌龙');w.close()
        w=desk.Desk(path,18081,'demo');self.assertEqual(w.notes,{'饮品':'冰乌龙'});self.assertEqual(w.history,[]);self.assertIn('冰乌龙',w.recall());w.close()
    def test_late_audio_cannot_override_new_turn(self):
        w=desk.Desk(None,18081,'demo');old=w.generation;w.stop();w.receive(old,'reply',{'text':'旧消息','mood':'开心'});self.assertNotIn('旧消息',w.line.text());self.assertEqual(w.history,[]);w.close()
    def test_character_switch_and_pet(self):
        w=desk.Desk(None,18081,'demo');w.choose(4);self.assertEqual(w.actor.info['id'],'08');w.pet_mode(True);self.assertTrue(w.panel.isHidden());w.pet_mode(False);self.assertFalse(w.panel.isHidden());w.close()

if __name__=='__main__':unittest.main()
