"""Bounded namespaced retrieval and reproducible typed graph views."""
import json
from collections import defaultdict,deque
from .registry import REGISTRY
from .director_types import concepts,integer,page
from .director import available,source_goal,row_goal,scan,get,ANALOGIES,project_status

METHODS={
    **{f:'science:v1:finite_bernoulli_hoeffding' for f in ('random_walk','occupancy','sampling_estimator')},
    **{f:'science:v1:euler_verlet' for f in ('harmonic_oscillator','conservative_fall')},
}
EDGE_TYPES=('depends_on','supports','refutes','derived_from','analogous_to','reuses_method','uses_artifact','cites_source')


def edge(a,b,kind,scope):
    if kind not in EDGE_TYPES:raise ValueError('unknown edge type')
    return {'from':a,'to':b,'type':kind,'scope':scope}


def retrieve(store,terms=(),*,limit=8,after=0):
    page(after,limit)
    if type(terms) not in (tuple,list) or len(terms)>8 or any(type(t) is not str or len(t)>160 for t in terms):
        raise ValueError('bounded concept query')
    known={c for f in REGISTRY for c in concepts(f)}
    if any(t not in known for t in terms):raise ValueError('unknown namespaced concept')
    buckets=defaultdict(list)
    for f,lab in REGISTRY.items():
        overlap=len(set(terms)&set(concepts(f)))
        if terms and not overlap:continue
        rows=store.db.execute("""SELECT goal_id FROM knowledge_records WHERE family=? AND status='verified'
            AND goal_id>? ORDER BY goal_id DESC LIMIT ?""",(f,after,limit))
        for r in rows:
            src=source_goal(store,r[0])
            if src['evidence_kind'] in ('conflicting_finite_evidence','none','structural_only'):continue
            buckets[lab.domain].append((overlap,src['goal_id'],src))
    for domain in buckets:buckets[domain].sort(key=lambda x:(-x[0],-x[1]))
    order=sorted(buckets,key=lambda d:(-buckets[d][0][0],d));out=[]
    while order and len(out)<limit:
        nxt=[]
        for d in order:
            if len(out)==limit:break
            _,_,src=buckets[d].pop(0)
            out.append({**src,'concepts':concepts(src['family']),'domain':d,'method_class':REGISTRY[src['family']].method_class})
            if buckets[d]:nxt.append(d)
        order=nxt
    return out


def graph(store,gid,*,limit=20):
    integer(gid,1);integer(limit,1,50)
    row=row_goal(store,gid);node='goal:'+str(gid);edges=[]
    task=store.scheduler.task_for(gid,'execute')
    if task:
        for dep in store.scheduler._deps(task['id']):
            pre=store.scheduler._row(dep)
            edges.append(edge(node,'goal:'+str(pre['goal_id']),'depends_on','scheduler verification prerequisite'))
    if available(store):
        for r in store.db.execute("""SELECT key,payload FROM director_records WHERE kind='assessment'
            AND json_extract(payload,'$.goal')=? ORDER BY seq LIMIT ?""",(gid,limit)):
            a=get(store,'assessment',r[0])
            if a['verdict'] in ('supports','counterexample'):
                edges.append(edge(node,'hypothesis:'+a['hypothesis'],'supports' if a['verdict']=='supports' else 'refutes','finite scoped predicate assessment'))
        for r in store.db.execute("""SELECT key,payload FROM director_records WHERE kind='link'
            AND json_extract(payload,'$.target')=? ORDER BY seq LIMIT ?""",(gid,limit)):
            a=get(store,'link',r[0]);edges.append(edge(node,'goal:'+str(a['source']),'derived_from',a['adapter']))
    lab=REGISTRY[row['family']]
    if row['status'] in ('verified','evidence_checked'):
        src=source_goal(store,gid)
        for a,b,scope in ANALOGIES:
            other=b if row['family']==a else a if row['family']==b else None
            if other:
                r=store.db.execute("SELECT id FROM goals WHERE family=? AND status='verified' ORDER BY id DESC LIMIT 1",(other,)).fetchone()
                if r:
                    source_goal(store,r[0])
                    edges.append(edge(node,'goal:'+str(r[0]),'analogous_to',scope+'; not implication'))
        method=METHODS.get(lab.id,f'{lab.domain}:v{lab.version}:{lab.id}:{lab.method_class}')
        edges.append(edge(node,'method:'+method,'reuses_method','registered method identity; not logical equivalence'))
        obs=json.loads(row['result_json'])['observations']
        for field in ('artifact_sha256','source_sha256'):
            value=obs.get(field)
            if type(value) is str and len(value)==64 and all(c in '0123456789abcdef' for c in value):
                edges.append(edge(node,'sha256:'+value,'uses_artifact','sealed goal artifact reference'))
    else:src=None
    return {'goal':gid,'domain':lab.domain,'concepts':concepts(lab.id),'source':src,'edges':edges[:limit],
            'truncated':len(edges)>limit}


def packet_graph(store,key):
    p=get(store,'packet',key)
    return {'packet':key,'edges':[edge('packet:'+key,'source:'+c['source_id'],'cites_source','exact local line locator; no semantic verification') for c in p['citations']],
            'assessments':p['assessments']}


def projects(store,*,after=0,limit=20):
    out=[]
    for r in scan(store,'project',after=after,limit=limit):
        p=r['data'];link=store.db.execute("SELECT payload FROM director_records WHERE kind='link' AND key=?",(r['id'],)).fetchone()
        out.append({**r,'state':project_status(store,p),'link':json.loads(link[0]) if link else None})
    return out
