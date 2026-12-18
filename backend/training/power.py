"""Bounded summaries of measured one-second power; no GPS or raw time series."""
from collections import Counter, deque
from datetime import datetime

DURATIONS = (5, 15, 30, 60, 300, 600, 1200, 3600)

class PowerAccumulator:
    def __init__(self):
        self.hist = Counter()
        self.windows = {n: deque() for n in DURATIONS}
        self.sums = dict.fromkeys(DURATIONS, 0)
        self.best = {}
        self.last = None
        self.active = True

    def reset(self):
        for n in DURATIONS:
            self.windows[n].clear()
            self.sums[n] = 0

    def timer(self, event_type):
        if event_type == "start":
            self.active = True
        elif event_type in ("stop", "stop_all", "stop_disable", "stop_disable_all"):
            self.active = False
        else:
            return
        self.last = None
        self.reset()

    def add(self, stamp, watts):
        if not isinstance(stamp, datetime):
            self.reset()
            self.last = None
            return
        if self.last is not None and stamp <= self.last:
            self.reset()
            return
        if self.last is not None and (stamp-self.last).total_seconds() != 1:
            self.reset()
        self.last = stamp
        if not self.active or type(watts) is not int or not 0 <= watts <= 2000:
            self.reset()
            return
        self.hist[watts] += 1
        for n, window in self.windows.items():
            if len(window) == n:
                self.sums[n] -= window.popleft()
            window.append(watts)
            self.sums[n] += watts
            if len(window) == n:
                self.best[n] = max(self.best.get(n, 0), self.sums[n])

    def summary(self):
        return {"version": 1, "histogram": {str(k): v for k,v in sorted(self.hist.items())},
                "samples": sum(self.hist.values()),
                "best": {str(n): round(total/n, 1) for n,total in self.best.items()}}
