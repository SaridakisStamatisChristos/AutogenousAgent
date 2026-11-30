"""Deterministic bounded traces with representation-independent reference semantics."""
import random
from heapq import heappush, heappop
from bisect import bisect_left, insort
from .graph_lab import same


def trace(seed,length,pattern):
    r=random.Random(seed)
    out=[]
    for i in range(length):
        key=(i%16 if pattern==1 else 15-i%16 if pattern==2 else r.randrange(16))
        out.append((r.randrange(3),key,r.randrange(16)))
    return out


def queue_trace(ops, variant=False):
    a=[]; results=[]
    for op,x,_ in ops:
        if op==0:
            (insort if variant else heappush)(a,x); results.append(None)
        elif op==1:
            results.append((a.pop(0) if variant else heappop(a)) if a else None)
        else:
            results.append(a[0] if a else None)
    return results


def dsu_trace(ops):
    p=list(range(16)); size=[1]*16
    def root(x):
        while p[x]!=x:
            p[x]=p[p[x]]; x=p[x]
        return x
    out=[]
    for op,a,b in ops:
        x,y=root(a),root(b)
        if op==0:
            if x!=y:
                if size[x]<size[y]: x,y=y,x
                p[y]=x; size[x]+=size[y]
            out.append(x!=y)
        elif op==1: out.append(x==y)
        else: out.append(size[x])
    return out


def word(x):
    return format(x,'04b').lstrip('0') or '0'


def trie_trace(ops):
    root={}; out=[]
    for op,x,_ in ops:
        w=word(x); node=root; path=[]
        if op==0:
            for c in w:
                path.append((node,c)); node=node.setdefault(c,{})
            existed='end' in node
            node['end']=True; out.append(not existed)
        elif op==1:
            for c in w:
                if c not in node:
                    node=None; break
                path.append((node,c)); node=node[c]
            existed=node is not None and 'end' in node
            if existed:
                del node['end']
                for parent,c in reversed(path):
                    if parent[c]: break
                    del parent[c]
            out.append(existed)
        else:
            for c in w:
                node=node.get(c,{})
            stack=[node]; count=0
            while stack:
                current=stack.pop(); count+=int('end' in current)
                stack.extend(v for k,v in current.items() if k!='end')
            out.append(count)
    return out


def interval_trace(ops):
    # Sorted multiset of point keys; inclusive range-count queries.
    a=[]; out=[]
    for op,x,y in ops:
        pos=bisect_left(a,x)
        if op==0:
            a.insert(pos,x); out.append(None)
        elif op==1:
            found=pos<len(a) and a[pos]==x
            if found: a.pop(pos)
            out.append(found)
        else:
            lo,hi=sorted((x,y))
            out.append(bisect_left(a,hi+1)-bisect_left(a,lo))
    return out


def reference(family,ops):
    a=[]; groups=[{i} for i in range(16)]; words=set(); out=[]
    for op,x,y in ops:
        if family=='priority_queue':
            if op==0: a.append(x); out.append(None)
            elif not a: out.append(None)
            else:
                m=min(a); out.append(m)
                if op==1: a.remove(m)
        elif family=='disjoint_set':
            u=next(g for g in groups if x in g)
            v=next(g for g in groups if y in g)
            if op==0:
                out.append(u!=v)
                if u!=v: groups.remove(v); u.update(v)
            elif op==1: out.append(u==v)
            else: out.append(len(u))
        elif family=='trie_prefix':
            w=word(x)
            if op==0: out.append(w not in words); words.add(w)
            elif op==1: out.append(w in words); words.discard(w)
            else: out.append(sum(v.startswith(w) for v in words))
        elif family=='interval_query':
            if op==0: a.append(x); out.append(None)
            elif op==1:
                found=x in a; out.append(found)
                if found: a.remove(x)
            else:
                lo,hi=sorted((x,y)); out.append(sum(lo<=v<=hi for v in a))
        else:
            raise ValueError('unknown trace family')
    return out


PRODUCERS={'priority_queue':queue_trace,'disjoint_set':dsu_trace,
           'trie_prefix':trie_trace,'interval_query':interval_trace}


def execute(family,p):
    ops=trace(p['seed'],p['length'],p['pattern'])
    outputs=PRODUCERS[family](ops)
    return dict(outputs=outputs,operation_count=len(ops),
                updates=sum(op!=2 for op,_,_ in ops))


def verify(family,p,obs):
    ops=trace(p['seed'],p['length'],p['pattern'])
    expected=dict(outputs=reference(family,ops),operation_count=len(ops),
                  updates=sum(op!=2 for op,_,_ in ops))
    return same(obs,expected)
