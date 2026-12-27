"""Local-time activities. Only monotonic elapsed time can earn fatigue or meal progress."""
from math import sin


# Slots: stroll, stretch, doze, sit, read, tea, TV, sleep, meal, handheld, sulk.
MEALS={'breakfast':420, 'lunch':720, 'dinner':900}
PERIODS=((405,'night'), (420,'wake'), (540,'breakfast'), (690,'morning'),
         (780,'lunch'), (815,'nap'), (1065,'afternoon'), (1170,'dinner'),
         (1335,'evening'), (1380,'wind_down'), (1440,'night'))
HOBBIES={
    'wake': (6,13,2,8,12),
    'breakfast': (13,2,12,15,6),
    'morning': (2,12,13,15,6,8),
    'lunch': (13,2,8,12,6),
    'nap': (7,6,13,12),
    'afternoon': (2,19,12,13,15,8,6),
    'dinner': (13,16,8,2,19),
    'evening': (2,16,19,13,8,12,6),
    'wind_down': (13,12,8,7,6),
}
DURATION={2:5.,6:3.,7:65.,8:22.,12:55.,13:16.,15:12.,16:95.,19:70.,20:18.}


# After fifteen minutes away, let a hobby last a chapter or a TV episode.
LONG_BLOCKS={7:1050.,8:560.,12:1280.,13:175.,15:85.,16:1440.,19:920.}


class Routine:
    def __init__(self,now):
        self.last=now;self.engaged_until=now;self.engaged_since=now
        self.fatigue=self.grump=0.
        self.period=None;self.meals={};self.day=None
        self.first=True;self.choices=[];self.meal=None;self.last_walk=-1000.
        self.next_grumble=0.;self.grumble_until=0.

    def engage(self,now):
        if now>=self.engaged_until:self.first=True;self.engaged_since=now
        self.engaged_until=now+12.

    def update(self,now,local,pose):
        day=local.tm_year,local.tm_yday
        minute=local.tm_hour*60+local.tm_min
        phase=next(name for end,name in PERIODS if minute<end)
        changed=phase!=self.period
        elapsed=max(0.,now-self.last)
        if self.meal and pose==18:
            self.meals[self.meal]=max(0.,self.meals[self.meal]-elapsed)
        self.meal=None
        if changed:
            self.first=True;self.choices.clear();self.period=phase
        if day!=self.day:
            self.day=day
            if len(self.meals)>9:self.meals=dict(list(self.meals.items())[-6:])
        if phase in MEALS:
            self.meal=(day,phase);self.meals.setdefault(self.meal,MEALS[phase])
        # A suspended machine, an idle monitor or a wall-clock jump is not overtime.
        active=max(0.,min(now,self.engaged_until)-max(self.last,self.engaged_since)) if elapsed<=15 else 0.
        if phase=='night':
            rate=1/1150 if 60<=minute<330 else 1/1950
        elif phase=='wind_down':rate=1/5400
        else:rate=-1/3600
        recovery=1/1250 if pose in (7,17) or elapsed>60 else 1/4500
        self.fatigue=max(0.,min(1.,self.fatigue+active*rate-(elapsed-active)*recovery))
        if phase=='night' and self.fatigue>.24 and active and now>=self.next_grumble:
            self.grumble_until=now+11;self.next_grumble=now+135
        irritation=max(0.,min(1.,(self.fatigue-.18)*1.9))
        pulse=max(0.,sin((self.grumble_until-now)*.285)) if now<self.grumble_until else 0.
        self.grump=irritation*(.28+.72*pulse)
        self.last=now
        return changed

    def next_pose(self,now,idle,previous,rng):
        if self.period=='night':
            if idle>=95:return 17,float('inf')
            if idle>=48:return 7,95-idle
            if self.first and self.fatigue>.24:pose=20
            else:pose=8 if previous==6 else 6
            self.first=False
            return pose,min(48-idle,DURATION[pose])
        if self.meal and self.meals[self.meal]>0:
            self.first=False
            return 18,self.meals[self.meal]
        if self.first:
            self.first=False
            if self.fatigue>.69:return 20,16.
            if self.period=='nap':return 7,1050. if idle>=900 else 180.
            if self.period=='wake':return 6,4.
        if not self.choices:
            self.choices=list(HOBBIES[self.period]);rng.shuffle(self.choices)
            # Start a break with a short walk or stretch, not a new long activity.
            if idle<30 and 2 in self.choices:
                self.choices.remove(2);self.choices.append(2)
            if self.choices[-1]==previous:self.choices.reverse()
        pose=self.choices.pop()
        if pose==2:
            if idle>300 and now-self.last_walk<(1920 if idle>=900 else 600):
                pose=13 if previous!=13 else 8
            else:
                self.last_walk=now;return 2,5.
        # Long breaks favour settling into a book or game, rather than constant motion.
        if idle>=900 and pose in LONG_BLOCKS:return pose,LONG_BLOCKS[pose]*rng.uniform(.84,1.18)
        scale=2.5 if idle>300 and pose in (7,8,12,16,19) else 1.
        return pose,DURATION[pose]*scale*rng.uniform(.82,1.23)
