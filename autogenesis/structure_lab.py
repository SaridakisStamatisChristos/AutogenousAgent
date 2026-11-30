"""Bounded deterministic representation comparisons with separate semantic oracles."""
from __future__ import annotations

import heapq
import random
from .graph_lab import _same

KEYS=16
# Costs count specified operations, not wall time or memory bytes.
COST_MODELS=(
    {'baseline_work':'minimum_scan_comparisons','candidate_work':'heap_key_comparisons',
     'baseline_peak':'items','candidate_peak':'items'},
    {'baseline_work':'label_slots_scanned_or_compared','candidate_work':'parent_traversal_iterations',
     'baseline_peak':'labels','candidate_peak':'parent_nodes'},
    {'baseline_work':'membership_queries_or_word_scans','candidate_work':'prefix_dictionary_operations',
     'baseline_peak':'words','candidate_peak':'logical_trie_nodes'},
    {'baseline_work':'membership_queries_or_interval_scans','candidate_work':'coverage_index_updates_or_queries',
     'baseline_peak':'intervals','candidate_peak':'intervals_plus_coverage_memberships'},
)


def trace(length,seed,kind,split):
    # Namespaces are disjoint; no candidate selection depends on held-out traces.
    r=random.Random(seed+split*1000003+kind*3000017)
    out=[]
    for i in range(length):
        op=r.randrange(4)
        a,b=r.randrange(KEYS),r.randrange(KEYS)
        if split==2:  # ordered adversarial replay, duplicates, empty and absent queries
            op,a,b=i%4,(i//4)%KEYS,KEYS-1-(i//4)%KEYS
        if kind==3:
            a,b=min(a,b),max(a,b)
        out.append([op,a,b])
    return out


class Counted:
    def __init__(self,value,counts):
        self.value=value
        self.counts=counts

    def __lt__(self,other):
        self.counts[0]+=1
        return self.value<other.value


def variant(kind,ops):
    output=[]
    work=[0]
    peak=0
    if kind==0:
        heap=[]
        for op,a,b in ops:
            if op in (0,3):
                heapq.heappush(heap,Counted(a,work));value=None
            elif op==1:
                value=heapq.heappop(heap).value if heap else None
            else:
                value=heap[0].value if heap else None
            output.append(value);peak=max(peak,len(heap))
    elif kind==1:
        parent=list(range(KEYS))
        size=[1]*KEYS
        def root(a):
            while parent[a]!=a:
                work[0]+=1
                parent[a]=parent[parent[a]]
                a=parent[a]
            return a
        for op,a,b in ops:
            x,y=root(a),root(b)
            if op in (0,3):
                if x!=y:
                    if size[x]<size[y]:
                        x,y=y,x
                    parent[y]=x;size[x]+=size[y]
                value=None
            elif op==1:
                value=x==y
            else:
                value=size[x]
            output.append(value)
        peak=KEYS
    elif kind==2:
        # Fixed two-symbol words over alphabet 0..15.
        root={}
        for op,a,b in ops:
            if op==0:
                root.setdefault(a,set()).add(b);value=None
            elif op==1:
                if a in root:
                    root[a].discard(b)
                    if not root[a]:
                        del root[a]
                value=None
            elif op==2:
                value=b in root.get(a,())
            else:
                value=len(root.get(a,()))
            work[0]+=1
            peak=max(peak,1+len(root)+sum(map(len,root.values())))
            output.append(value)
    elif kind==3:
        intervals=set()
        covers=[set() for _ in range(KEYS)]
        for op,a,b in ops:
            pair=(a,b)
            if op==0 and pair not in intervals:
                intervals.add(pair)
                for x in range(a,b+1):
                    covers[x].add(pair);work[0]+=1
                value=None
            elif op==1 and pair in intervals:
                intervals.remove(pair)
                for x in range(a,b+1):
                    covers[x].remove(pair);work[0]+=1
                value=None
            elif op==2:
                value=len(covers[a]);work[0]+=1
            elif op==3:
                value=pair in intervals;work[0]+=1
            else:
                value=None
            peak=max(peak,len(intervals)+sum(map(len,covers)))
            output.append(value)
    else:
        raise ValueError('unknown structure')
    return output,{'work':work[0],'peak_entries':peak,'operations':len(ops)}


def reference(kind,ops):
    """Simple representation, deliberately no heap, parent forest, trie or interval index."""
    output=[]
    work=peak=0
    if kind==0:
        items=[]
        for op,a,b in ops:
            if op in (0,3):
                items.append(a);value=None
            else:
                work+=max(0,len(items)-1)
                value=min(items) if items else None
                if op==1 and items:
                    items.remove(value)
            output.append(value);peak=max(peak,len(items))
    elif kind==1:
        labels=list(range(KEYS))
        for op,a,b in ops:
            if op in (0,3):
                x,y=labels[a],labels[b]
                labels=[x if c==y else c for c in labels]
                work+=KEYS;value=None
            elif op==1:
                value=labels[a]==labels[b];work+=1
            else:
                value=labels.count(labels[a]);work+=KEYS
            output.append(value)
        peak=KEYS
    else:
        items=set()
        for op,a,b in ops:
            if op==0:
                items.add((a,b));value=None
            elif op==1:
                items.discard((a,b));value=None
            elif kind==2 and op==2 or kind==3 and op==3:
                value=(a,b) in items;work+=1
            elif kind==2:
                value=sum(x==a for x,y in items);work+=len(items)
            else:
                value=sum(x<=a<=y for x,y in items);work+=len(items)
            output.append(value);peak=max(peak,len(items))
    return output,{'work':work,'peak_entries':peak,'operations':len(ops)}


def experiment(p):
    split=p['phase']
    ops=trace(p['length'],p['seed'],p['kind'],split)
    expected,base=reference(p['kind'],ops)
    actual,candidate=variant(p['kind'],ops)
    return {'version':1,'phase':split,'trace':ops,'baseline':expected,'candidate':actual,
            'baseline_cost':base,'candidate_cost':candidate,'cost_model':dict(COST_MODELS[p['kind']]),
            'all_passed':_same(expected,actual),'operations':p['length']}


def verify(p,obs):
    if type(obs) is not dict or set(obs)!={'version','phase','trace','baseline','candidate',
                                         'baseline_cost','candidate_cost','cost_model','all_passed','operations'}:
        return False,'structure observation fields mismatch'
    split=p['phase']
    ops=trace(p['length'],p['seed'],p['kind'],split)
    expected,base=reference(p['kind'],ops)
    if not all(_same(obs[k],v) for k,v in {'version':1,'phase':split,'trace':ops,
        'baseline':expected,'candidate':expected,'baseline_cost':base,
        'cost_model':COST_MODELS[p['kind']],'all_passed':True,'operations':p['length']}.items()):
        return False,'independent reference trace mismatch'
    # Candidate instrumentation is reproducible, not independent performance evidence.
    _,cost=variant(p['kind'],ops)
    if not _same(obs['candidate_cost'],cost):
        return False,'candidate instrumentation replay mismatch'
    return True,'Independent list/partition/set reference; candidate instrumentation replayed (not timing evidence)'
