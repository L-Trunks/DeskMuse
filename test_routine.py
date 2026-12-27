import os,unittest
from datetime import datetime,timedelta
from random import Random
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from companion import Companion
import desk
from pet import Frame


class DayCycle(unittest.TestCase):
    def start(self,hour,minute=0):
        self.c=Companion(0,Random(7));self.c.auto=False
        self.wall=datetime(2026,12,27,hour,minute);self.t=0;self.idle=0
        self.c.clock=lambda:(self.wall+timedelta(seconds=self.t)).timetuple()

    def run_for(self,seconds,active=False,view='full',lock=False):
        poses=[]
        for _ in range(seconds):
            self.t+=1;self.idle=0 if active else self.idle+1
            if active:self.c.signal('typing',self.t)
            self.c.step(self.t,view,self.idle,lock)
            poses.append(self.c.pose)
        return poses

    def test_meal_resume_then_no_second_helping_until_next_window(self):
        self.start(7,30);self.assertIn(18,self.run_for(45))
        self.assertNotIn(18,self.run_for(20,True));self.assertIn(18,self.run_for(55))
        self.assertIn(18,self.run_for(100));self.run_for(360)
        self.assertEqual(self.c.routine.meals[self.c.routine.meal],0)
        self.run_for(10,True);self.assertNotIn(18,self.run_for(260))
        self.wall=datetime(2026,12,27,11,50);self.assertIn(18,self.run_for(80))
        self.wall=datetime(2026,12,27,17,55);self.assertIn(18,self.run_for(80))
        self.wall+=timedelta(days=1);self.assertIn(18,self.run_for(80))

    def test_active_mealtime_and_manual_action_are_not_interrupted(self):
        self.start(12);self.assertNotIn(18,self.run_for(180,True))
        self.assertNotIn(18,self.run_for(90,lock=True));self.assertIn(18,self.run_for(90))
        self.c.lively=False;self.assertEqual(set(self.run_for(300)),{None})

    def test_afternoon_and_evening_are_different_and_do_not_sleep_forever(self):
        self.start(15);day=self.run_for(1200);self.assertIn(19,day);self.assertNotIn(17,day)
        self.assertIn(2,day);self.assertIn(12,day);self.assertNotIn(16,day)
        self.start(20);evening=self.run_for(1200);self.assertIn(16,evening);self.assertIn(19,evening)
        self.assertNotIn(17,evening);self.assertGreater(len(set(evening)),5);self.assertIn(16,evening[300:])

    def test_noon_nap_ends_in_daytime(self):
        self.start(13,19);poses=self.run_for(1800);self.assertIn(7,poses[:300]);self.assertNotIn(17,poses[-300:]);self.assertTrue({12,19}.intersection(poses[-600:]));self.assertNotIn(7,poses[-600:])

    def test_overnight_idle_without_work_wakes_at_breakfast(self):
        self.start(23,56);night=self.run_for(600)
        self.assertEqual(set(night[180:]),{17});self.assertNotIn(16,night)
        self.assertEqual(self.c.routine.fatigue,0.)
        self.t+=7*3600;self.idle+=7*3600
        morning=self.run_for(150);self.assertIn(18,morning);self.assertNotIn(17,morning);self.assertEqual(self.c.routine.fatigue,0.)

    def test_late_work_crosses_midnight_and_recovers_without_reset_on_view_change(self):
        self.start(23,48);self.run_for(600,True,'work');before=self.c.routine.fatigue
        self.c.reset(self.t);self.run_for(900,True,'work');after=self.c.routine.fatigue
        self.assertGreater(before,.10);self.assertGreater(after,before+.12);self.assertGreater(self.c.routine.grump,0)
        rest=self.run_for(300);self.assertIn(20,rest);self.assertEqual(rest[-1],17)
        self.run_for(7200);self.assertLess(self.c.routine.fatigue,.08)
        self.run_for(2,True);self.assertNotEqual(self.c.pose,17)

    def test_night_wakeup_stretches_instead_of_waving_and_typing_takes_over(self):
        self.start(2);self.run_for(200);c=self.c;c.auto=True
        c.signal('move',201,24);c.step(201,'full',0)
        self.assertEqual(c.pose,6)
        changes=[]
        for i in range(5):
            now=201.12+i*.16;c.signal('typing',now);changes.append(c.step(now,'full',0))
        self.assertIn('work',changes)

    def test_long_absence_does_not_turn_into_continuous_pacing(self):
        self.start(15);day=self.run_for(3600)
        self.assertLessEqual(sum(x==2 and day[i-1]!=2 for i,x in enumerate(day) if i),9)
        self.assertIn(19,day);self.assertIn(12,day)
        self.assertLessEqual(sum(a!=b for a,b in zip(day[900:],day[901:])),12)

    def test_second_late_session_gets_a_new_reaction(self):
        self.start(0,5);self.run_for(180);self.assertEqual(self.c.pose,17)
        self.run_for(1100,True,'work');self.assertIn(20,self.run_for(50))

    def test_long_active_session_skips_missed_meal(self):
        self.start(12,58);self.run_for(200,True,'work');self.assertNotIn(18,self.run_for(260))

    def test_always_on_machine_keeps_three_meals_and_long_hobby_blocks(self):
        self.start(0);entries={18:0,19:0,16:0,2:0};prev=None
        for self.t in range(0,86400,10):
            self.c.step(self.t,'full',self.t)
            slot=self.c.pose
            if slot!=prev and slot in entries:entries[slot]+=1
            prev=slot
        self.assertEqual(entries[18],3)
        self.assertTrue(1<=entries[19]<=14,entries)
        self.assertTrue(1<=entries[16]<=8,entries)
        self.assertLessEqual(entries[2],24,entries)
        self.assertEqual(self.c.routine.fatigue,0.)

    def test_clock_jump_does_not_invent_a_night_of_typing(self):
        self.start(1);self.run_for(8,True);self.t+=10800;self.run_for(1,True)
        self.assertLess(self.c.routine.fatigue,.04)


class RoutineWindows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=desk.QApplication.instance() or desk.QApplication([])
    def setUp(self):
        w=self.w=desk.Desk(None,18081,'demo');self.addCleanup(w.exit_app);w.activity.available=False
        w.pet_mode(True);w.show();self.app.processEvents();w.timer.stop();w.hover_enabled=False

    def test_night_looks_and_daily_poses_on_every_costume(self):
        w=self.w;w.set_view('full');self.assertTrue({18,19,20}<=set(desk.POSES))
        for i,info in enumerate(desk.WARDROBE):
            w.choose(i)
            for slot in [18,19,20]:
                w.perform(slot);w.rig.previous=-1;w.timer.stop();a=w.grab().toImage()
                self.assertGreater(sum(a.pixelColor(x,y).alpha()>130 for y in range(0,w.height(),4) for x in range(0,w.width(),4)),280)
                with patch.object(desk.time,'monotonic',return_value=desk.time.monotonic()+1.21):self.assertNotEqual(a,w.grab().toImage())
            r=desk.Rig();p=w.puppet
            for pose in (0,9,10):
                source=p.plate if pose==9 else p.images[pose];marks=p.work['eyes'] if pose==9 else p.points[str(pose)]
                r.fatigue=r.grump=0.;a=p._expression(source,marks,r,Frame(),0)
                r.fatigue=r.grump=1.;b=p._expression(source,marks,r,Frame(),0)
                self.assertEqual(a.getchannel('a').tobytes(),b.getchannel('a').tobytes())
                for x,y in (marks[:2],marks[2:4]):self.assertNotEqual(a.crop((x-5,y,x+5,y+9)).tobytes(),b.crop((x-5,y,x+5,y+9)).tobytes())

    def test_background_message_does_not_wake_a_sleeping_actor(self):
        import notices,time
        w=self.w;w.mail=desk.Mailbox(w);w.mail.sound=False
        w.companion.clock=lambda:datetime(2026,12,28,2).timetuple()
        now=desk.time.monotonic()+300
        with patch.object(desk.time,'monotonic',return_value=now),patch.object(desk.QCursor,'pos',return_value=w.pointer):
            w.tick();w.timer.stop();self.assertEqual(w.pose_slot(now),17)
            w.mail.accept(notices.windows('demo',time.time(),'日历','更新','示例'))
            self.assertEqual(w.mail.box.unread,1);self.assertEqual(w.pose_slot(now),17)

    def test_daily_routine_never_triggers_automatic_speech_or_blocks_wake(self):
        w=self.w;w.set_view('work');w.mail=desk.Mailbox(w);w.companion.clock=lambda:datetime(2026,12,28,2).timetuple()
        start=desk.time.monotonic();now=start
        with patch.object(desk.time,'monotonic',new=lambda:now),patch.object(desk.QCursor,'pos',return_value=w.pointer),patch.object(w,'fixed_line') as line,patch.object(w,'play') as play:
            for i in range(220):now+=1;w.tick();w.timer.stop()
            self.assertEqual(w.pose_slot(now),17);line.assert_not_called();play.assert_not_called()
            for i in range(10):now+=.16;w.external('typing');w.tick();w.timer.stop()
            self.assertEqual(w.view,'work');self.assertTrue(w.lights.enabled)
