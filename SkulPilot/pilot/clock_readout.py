"""Passive accounting for native player replies. No reads from any agent policy."""
from __future__ import annotations
import math

class Readout:
    """Keep the game's integer counter separate from host time and control count."""
    def __init__(self):
        self.samples=0
        self.origin=None
        self.start=None
        self.elapsed=0.
        self.previous=None
        self.tick=-1
        self.positive=0
        self.drop=0
        self.resets=0
        self.missing=0
        self.disordered=0

    def sample(self,frame,now):
        if self.origin is None:self.origin=now
        elapsed=now-self.origin
        t=frame.get('frame')
        if type(t)is not int or t<=self.tick or not math.isfinite(elapsed)or (self.samples and elapsed<=self.elapsed):
            self.disordered+=1
        else:
            self.tick=t;self.elapsed=elapsed
        value=frame.get('playSeconds')
        if type(value)is not int or value<0:
            self.missing+=1;self.previous=None
        else:
            if not self.samples:self.start=value
            if self.previous is not None:
                delta=value-self.previous
                self.positive+=max(0,delta)
                if delta<0:
                    self.drop-=delta;self.resets+=1
            self.previous=value
        self.samples+=1
        return self.elapsed

    def result(self):
        reliable=bool(self.samples>1 and self.elapsed>0 and not self.disordered)
        valid=bool(reliable and not(self.missing or self.resets))
        delta=self.previous-self.start if valid else None
        return dict(samples=self.samples,controls=self.tick,active_seconds=self.elapsed,first=self.start,last=self.previous,
            observed_increase=self.positive,observed_drop=self.drop,decreases=self.resets,missing=self.missing,
            nonmonotone_host=self.disordered,game_seconds=delta,
            controls_per_second=self.tick/self.elapsed if reliable else None,
            nominal_x=self.tick/60/self.elapsed if reliable else None,
            game_x=delta/self.elapsed if valid else None)

def describe(c):
    if not c or c.get('controls_per_second') is None:
        return '本段计时范围不足'
    left='实测每秒 {:.1f} 次控制，操作段耗时 {:.1f} 秒'.format(c['controls_per_second'],c['active_seconds'])
    if c.get('game_x') is None:
        return left+'。游戏计时中断或重置，不换算倍率。'
    return left+'。游戏内计时增加 {} 秒，约 {:.2f} 倍。'.format(c['game_seconds'],c['game_x'])
