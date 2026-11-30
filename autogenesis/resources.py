"""Bounded, advisory per-process resource observations, never scheduling authority."""
from bisect import bisect_left
import time
from pathlib import Path
from .registry import REGISTRY

# Fixed buckets and registered labels bound memory independent of run length.
BUCKETS=(10000,100000,1000000,10000000,100000000,1000000000,10000000000)

class ResourceTracker:
    def __init__(self):
        self.stages={}
        self.cycles=0
        self.pending_peak=0
        self.cycle_wall_ns=0
        self.cycle_max_ns=0

    @staticmethod
    def start():return time.perf_counter_ns(),time.process_time_ns()

    def observe(self,family,stage,started):
        if family not in REGISTRY or stage not in ('execute','verify'):return
        wall=max(0,time.perf_counter_ns()-started[0])
        cpu=max(0,time.process_time_ns()-started[1])
        row=self.stages.setdefault((family,stage),{'attempts':0,'wall_ns':0,'owner_cpu_ns':0,'max_wall_ns':0,
                                                   'histogram':[0]*(len(BUCKETS)+1)})
        row['attempts']+=1;row['wall_ns']+=wall;row['owner_cpu_ns']+=cpu
        row['max_wall_ns']=max(row['max_wall_ns'],wall)
        row['histogram'][bisect_left(BUCKETS,wall)]+=1

    def cycle(self,started,pending):
        wall=max(0,time.perf_counter_ns()-started[0])
        self.cycles+=1;self.cycle_wall_ns+=wall
        self.cycle_max_ns=max(self.cycle_max_ns,wall)
        self.pending_peak=max(self.pending_peak,pending)

    def report(self,home):
        stages={}
        for (f,s),row in sorted(self.stages.items()):
            stages.setdefault(f,{'abstract_cost':REGISTRY[f].cost})[s]={**row,'histogram':list(row['histogram'])}
        sizes={}
        for suffix in ('','-wal','-shm'):
            path=Path(home)/('state.sqlite3'+suffix)
            try:sizes['db'+suffix]=path.stat().st_size
            except FileNotFoundError:sizes['db'+suffix]=0
        return {'scope':'process-local attempts; owner CPU excludes child CPU; pending peak sampled at cycle boundaries',
                'histogram_upper_ns':list(BUCKETS),'cycles':self.cycles,
                'cycle_wall_ns':self.cycle_wall_ns,'cycle_max_ns':self.cycle_max_ns,
                'pending_boundary_peak':self.pending_peak,'database_bytes':sizes,'labs':stages}
