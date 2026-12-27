"""Independent attention, idle decisions and work sessions, driven by monotonic time."""
from math import exp
from random import Random
import time
from routine import Routine


class Companion:
    def __init__(self, now, rng=None):
        self.rng = rng or Random()
        self.clock=time.localtime
        self.routine=Routine(now)
        self.auto = True
        self.desk_selected = False
        self.lively = True
        self.reset(now)

    def reset(self,now):
        self.last = self.last_busy = self.entered = now
        self.next_at = now+self.rng.uniform(4.8,7.3)
        self.score = 0.
        self.until = 0
        self.pose = self.previous = None
        self.cooldown = {}
        self.working = False
        self.priority_until = 0
        self.after = None
        self.returned = False
        self.drowsy_return = False
        self.last_kind = ''
        self.run_start = now
        self.rest_stage = 0
        self.rest_offset = self.rng.uniform(0,8)
        self.stroll_start = None

    def end_rest(self,now):
        if self.rest_stage:
            self.rest_stage=0
            self.next_at=now+self.rng.uniform(4,7)
            self.rest_offset=self.rng.uniform(0,8)
            self.stroll_start=None
            self.pose=self.after=None
            self.until=0

    def rest(self,now,idle):
        if idle<18+self.rest_offset:
            self.end_rest(now);return False
        if self.rest_stage and now<self.until:return True
        pose,duration=self.routine.next_pose(now,idle,self.previous,self.rng)
        self.rest_stage=pose;self.pose=self.previous=pose;self.after=None
        self.stroll_start=now if pose==2 else None
        self.until=now+duration;self.next_at=self.until
        return True

    def interrupt(self,now,delay=3):
        self.end_rest(now)
        self.last=now
        self.until = 0
        self.pose = None
        self.after = None
        self.returned = False
        self.drowsy_return = False
        self.priority_until = now+delay
        self.next_at = self.priority_until+self.rng.uniform(3,6)
        self.score = 0

    def signal(self,kind,now,pixels=0):
        if now<self.priority_until:
            return
        if kind=='move' and pixels<2:
            return
        self.routine.engage(now)
        if self.pose in (7,17) and self.routine.period=='night':self.drowsy_return=True
        self.end_rest(now)
        if self.lively and kind!='typing' and now-self.last >= 45 and self.cooldown.get(14,0)<=now:
            self.returned = True
        if not self.returned:self.drowsy_return=False
        if kind!=self.last_kind or now-self.last>1.8:
            self.run_start=now
        self.last_kind=kind
        self.score *= exp(-max(0,now-self.last)/1.4)
        self.last=now
        self.score=min(8,self.score+({'typing':1.,'click':.92,'wheel':.68}.get(kind,min(.46,pixels/65))))
        if kind!='move' or self.score>.75:
            self.last_busy=now
        if self.pose == 7:
            self.pose=self.after=None
            self.until=0

    def step(self,now,view,idle,locked=False,may_switch=True):
        if self.routine.update(now,self.clock(),self.pose):
            self.end_rest(now)
        if locked:
            self.interrupt(now,.6)
            return None
        if now<self.priority_until:
            return None
        if self.returned:
            self.returned=False
            if self.lively:
                self.after=None
                greeting=14 if view=='full' and not self.drowsy_return else 6
                self.pose=self.previous=greeting
                self.priority_until=now if self.drowsy_return else now+1.5
                self.drowsy_return=False
                self.until=now+2.2
                self.next_at=now+6
                self.cooldown[14]=now+55
                return None
        score=self.score*exp(-max(0,now-self.last)/1.4)
        if self.auto and may_switch:
            if view=='full' and score>=2.45:
                self.end_rest(now)
                self.working=True
                self.entered=now
                self.pose=self.after=None
                self.next_at=now+4
                return 'work'
            if view=='work' and now-self.last_busy>(45 if self.desk_selected else 10) and now-self.entered>9:
                self.working=False
                self.entered=now
                self.next_at=now+1.4
                self.pose=self.after=None
                if self.lively:
                    self.pose=6 if now-self.run_start>30 else 15
                    self.until=now+2.3
                    self.next_at=self.until+2.8
                    self.previous=self.pose
                return 'full'
        if not self.lively:
            self.end_rest(now)
            self.pose=None
            return None
        if view=='full' and self.rest(now,min(idle,now-self.last)):return None
        if now>=self.until:
            self.pose=None
            if self.after is not None and view=='full' and now-self.until<1.5:
                self.pose=self.previous=self.after
                self.after=None
                self.until=now+self.rng.uniform(2.3,3.8)
                self.cooldown[self.pose]=self.until+14
                self.next_at=self.until+self.rng.uniform(5,9)
                return None
            self.after=None
        if now<self.next_at:
            return None
        if view=='head':
            weights={5:3,11:1,6:2}
        elif view=='work':
            if score>.8:
                weights={6:2,8:4,15:5} if self.last_kind=='typing' else {6:3,8:5,12:3}
            else:
                weights={5:2,6:2,8:2,12:3,13:2,15:4}
        elif score>1:
            weights={8:3,12:4,13:3,5:1,6:1,15:5}
        else:
            weights={1:1,6:2,8:3,12:5,13:4,5:1,14:1,15:4}
        eligible=[k for k in weights if k!=self.previous and self.cooldown.get(k,0)<=now]
        if not eligible:
            self.next_at=now+2
            return None
        k=self.rng.choices(eligible,weights=[weights[i] for i in eligible])[0]
        duration={1:2.1,5:1.6,6:2.2,7:18,8:6,11:1.3,12:7.5,13:4.1,14:2.2,15:3.9}[k]
        if view!='full':
            duration=min(duration,2.7)
        if view=='full':
            follow={12:(15,13),7:(6,),13:(8,),15:(12,)}.get(k,())
            choices=[i for i in follow if i!=self.previous and self.cooldown.get(i,0)<=now]
            self.after=self.rng.choice(choices) if choices else None
        self.pose=self.previous=k
        self.until=now+duration*self.rng.uniform(.85,1.15)
        self.cooldown[k]=self.until+12
        self.next_at=self.until+self.rng.uniform(4,9)
        return None
