"""Bounded autonomous algorithm research, with explicit project and approval evidence.

Search operates on typed compare-exchange networks, not arbitrary source code.
The discovery fitness uses binary bitsets; the independent verifier enumerates
ternary inputs using scalar compare/exchange and a sorted reference. No timing,
optimality, novelty or universal correctness claim is inferred from this evidence.
"""
from __future__ import annotations
from itertools import product
from functools import lru_cache
import json
import hashlib
import sqlite3
import random
from .store import canon

FAMILY = 'algorithm_invention'
EVENT = 'invention_project'
PROPOSAL = 'invention_extension_proposed'
APPROVAL = 'invention_extension_approved'
SOURCE_CHECK = 'invention_source_checked'
SOURCE_STARTED = 'invention_source_started'
SOURCE_FAILED = 'invention_source_failed'
SOURCE_ATTEMPTS = 3
STAGES = (0, 1, 2)
MAX_EFFORT = 128


def baseline(width):
    return [[j-1,j] for i in range(1,width) for j in range(i,0,-1)]


def apply(network, values):
    result=list(values)
    for i,j in network:
        if result[i]>result[j]:
            result[i],result[j]=result[j],result[i]
    return result


def _valid_network(network,width):
    return (type(network) is list and 0<len(network)<=len(baseline(width)) and
            all(type(pair) is list and len(pair)==2 and all(type(x) is int for x in pair)
                and 0<=pair[0]<pair[1]<width for pair in network))


@lru_cache(maxsize=4)
def _binary_columns(width):
    return tuple(sum(1<<x for x in range(1<<width) if x & (1<<i)) for i in range(width))


def _binary_valid(network,width):
    cols=list(_binary_columns(width))
    for i,j in network:
        a,b=cols[i],cols[j]
        cols[i],cols[j]=a&b,a|b
    return all(not (a & ~b) for a,b in zip(cols,cols[1:]))


def search(width,seed,effort,initial=None):
    """Deterministic bounded stochastic search; retain only verified improvements."""
    rng=random.Random(seed)
    best=baseline(width)
    if initial is not None:
        if not _valid_network(initial,width) or not _binary_valid(initial,width):raise ValueError('invalid model seed')
        if (len(initial),initial)<(len(best),best):best=[pair[:] for pair in initial]
    for _ in range(effort):
        # Explore a longer candidate, then greedily prune unnecessary comparators.
        trial=[p[:] for p in best]
        for _ in range(1+rng.randrange(3)):
            i,j=sorted(rng.sample(range(width),2))
            trial.insert(rng.randrange(len(trial)+1),[i,j])
        order=list(range(len(trial))); rng.shuffle(order)
        removed=set()
        for index in order:
            candidate=[p for k,p in enumerate(trial) if k not in removed and k!=index]
            if _binary_valid(candidate,width):
                removed.add(index)
        candidate=[p for k,p in enumerate(trial) if k not in removed]
        if len(candidate)<len(best) or (len(candidate)==len(best) and candidate<best):
            best=candidate
    return best


def discover(p,initial=None):
    width,seed,effort,stage=(p[k] for k in ('width','seed','effort','stage'))
    network=baseline(width) if stage==0 else search(width,seed,effort,initial)
    return {'network':network,'comparators':len(network),'baseline_comparators':len(baseline(width)),
            'binary_cases':1<<width,'improved':len(network)<len(baseline(width))}


def verify(p,obs):
    """A different representation and exhaustive ternary oracle; no search replay."""
    width=p['width']
    fields={'network','comparators','baseline_comparators','binary_cases','improved'}
    if type(obs) is not dict or set(obs)!=fields or not _valid_network(obs['network'],width):
        return False,'invalid network structure'
    network=obs['network']; bound=width*(width-1)//2
    if (type(obs['comparators']) is not int or obs['comparators']!=len(network) or
        type(obs['baseline_comparators']) is not int or obs['baseline_comparators']!=bound or
        type(obs['binary_cases']) is not int or obs['binary_cases']!=2**width or
        type(obs['improved']) is not bool or obs['improved']!=(len(network)<bound) or
        (p['stage']==0 and network!=baseline(width))):
        return False,'inconsistent exact cost or baseline'
    for values in product((-1,0,1),repeat=width):
        if apply(network,values)!=sorted(values):
            return False,'independent ternary counterexample: '+repr(values)
    return True,f'independent scalar ternary oracle: {3**width} cases; comparator count exact'


def render_source(network,width):
    """Trusted renderer; exported source never executed by the host orchestrator."""
    if not _valid_network(network,width):
        raise ValueError('invalid comparator network')
    lines=['def solve(data):',f'    if len(data) != {width}:','        return None','    a = list(data)']
    for i,j in network:
        lines.extend((f'    if a[{i}] > a[{j}]:',f'        a[{i}], a[{j}] = a[{j}], a[{i}]'))
    return '\n'.join(lines+['    return a',''])


def _event_rows(store,kind,after=0,limit=200):
    if type(after) is not int or not 0<=after<=2**63-1 or type(limit) is not int or not 1<=limit<=200:
        raise ValueError('page requires after>=0 and limit 1..200')
    return [dict(seq=r['seq'],**json.loads(r['data_json'])) for r in store.db.execute(
        'SELECT seq,data_json FROM events WHERE type=? AND seq>? ORDER BY seq LIMIT ?', (kind,after,limit))]


def projects(store,after=0,limit=50):
    result=[]
    for row in _event_rows(store,EVENT,after,limit):
        goals=[store._checked_row('goals',store.db.execute('SELECT * FROM goals WHERE id=?',(gid,)).fetchone()) for gid in row['goals']]
        states=[g['status'] for g in goals]
        status='failed' if any(s in ('rejected','blocked') for s in states) else 'active'
        if all(s=='verified' for s in states):
            a,b=(json.loads(g['result_json'])['observations'] for g in goals[1:])
            status='replicated' if a==b else 'contradicted'
        source_checked=store.db.execute('SELECT 1 FROM events WHERE type=? AND goal_id=?',(SOURCE_CHECK,row['goals'][0])).fetchone() is not None
        metrics={}
        if states[1]=='verified':
            obs=json.loads(goals[1]['result_json'])['observations']
            metrics={k:obs[k] for k in ('comparators','baseline_comparators','improved')}
        result.append({**row,'status':status,'goal_states':states,'source_checked':source_checked,**metrics})
    return result


def extensions(store,after=0,limit=50):
    result=[]
    for row in _event_rows(store,PROPOSAL,after,limit):
        approved=store.db.execute('SELECT 1 FROM events WHERE type=? AND goal_id=?',(APPROVAL,row['project'])).fetchone() is not None
        consumed=store.db.execute("SELECT 1 FROM events WHERE type=? AND json_extract(data_json,'$.extension')=?",(EVENT,row['project'])).fetchone() is not None
        result.append({**row,'status':'consumed' if consumed else 'approved' if approved else 'pending'})
    return result


def _project(store,project):
    r=store.db.execute('SELECT data_json FROM events WHERE type=? AND goal_id=?',(EVENT,project)).fetchone()
    if r is None: raise ValueError('unknown project')
    return json.loads(r[0])


def _replicated(store,row):
    results=[]
    for gid in row['goals']:
        g=store._checked_row('goals',store.db.execute('SELECT * FROM goals WHERE id=?',(gid,)).fetchone())
        if g is None or g['status']!='verified':return False
        results.append(json.loads(g['result_json'])['observations'])
    return results[1]==results[2]


def approve(store,project):
    if type(project) is not int or project<1:raise ValueError('invalid project')
    with store.atomic():
        r=store.db.execute('SELECT data_json FROM events WHERE type=? AND goal_id=?',(PROPOSAL,project)).fetchone()
        if r is None or not _replicated(store,_project(store,project)):raise ValueError('no eligible extension')
        if store.db.execute('SELECT 1 FROM events WHERE type=? AND goal_id=?',(APPROVAL,project)).fetchone():
            raise ValueError('extension already approved')
        store.event(store.latest_tick()+1,APPROVAL,json.loads(r[0]),goal_id=project)


def _extension_recipe(project):
    # Widen the typed input domain or increase bounded search effort. No new tools.
    width=min(6,project['width']+1);effort=min(MAX_EFFORT,project['effort']*2)
    if (width,effort)==(project['width'],project['effort']):return None
    return {'project':project['goals'][0], 'width':width,'effort':effort}


def propose_extension(store,goal_id,tick):
    """Called in the same transaction as the final stage verification."""
    r=store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.goals[2]')=?",(EVENT,goal_id)).fetchone()
    if r is None:return
    project=json.loads(r[0]); first=project['goals'][0]
    if not _replicated(store,project) or store.db.execute('SELECT 1 FROM events WHERE type=? AND goal_id=?',(PROPOSAL,first)).fetchone():return
    recipe=_extension_recipe(project)
    if recipe is not None:store.event(tick,PROPOSAL,recipe,goal_id=first)


def decode_seed(raw,width):
    from .cognition import strict_json
    value=strict_json(raw)
    if type(value) is not dict or set(value)!={'network'} or not _valid_network(value['network'],width) or not _binary_valid(value['network'],width):
        raise ValueError('invalid comparator-network seed')
    return value['network']


def _model_seed(engine,tick,width):
    from .cognition import RoleContract
    from .fleet import CallBudget
    budget=CallBudget(1)
    role=RoleContract('invention_seed','invention_seed',3,1024)
    prompt=(f'Propose a fixed comparator network sorting exactly {width} integer wires. '
            f'Return JSON only: {{"network":[[0,1]]}} with at most {width*(width-1)//2} comparators; '
            'each pair is increasing and in range. No code, tools, claims, or commands. '
            'The host will independently validate every candidate.')
    validator=lambda raw:decode_seed(raw,width)
    answer=engine.cognition._request(role,prompt,tick,validator,budget)
    return {'network':validator(answer.text) if answer.text is not None else None,
            'provider':answer.provider if answer.text is not None else 'procedural','calls':1-budget.remaining}


def _admission_allowed(engine):
    s=engine.store;cfg=engine.cfg
    from .portfolio import allowance
    return (cfg.invention and allowance(engine,FAMILY,3) and not s.db.execute("SELECT 1 FROM goals WHERE family=? AND status IN ('proposed','running','needs_verification') LIMIT 1",(FAMILY,)).fetchone() and
            engine.scheduler.active_count()+6<=cfg.max_pending_tasks and cfg.daily_experiment_limit-s.budget_today_count()>=3 and
            (cfg.max_experiments is None or cfg.max_experiments-s.budget_count()>=3))


def _next_extension(store):
    row=store.db.execute("SELECT data_json FROM events a WHERE type=? AND NOT EXISTS (SELECT 1 FROM events p WHERE p.type=? AND json_extract(p.data_json,'$.extension')=a.goal_id) ORDER BY a.seq LIMIT 1",(APPROVAL,EVENT)).fetchone()
    return json.loads(row[0]) if row else None


def admit(engine,tick,actor):
    """Atomic three-stage admission. Each phase depends on predecessor verification.

    At most one model attempt before the transaction, under existing quota
    reservation rules. Interruption before admission cannot leave a partial graph.
    """
    from .brains import assemble
    s=engine.store;cfg=engine.cfg
    if not _admission_allowed(engine):return ()
    extension=_next_extension(s)
    width=extension['width'] if extension else engine.rng.randint(3,5)
    effort=extension['effort'] if extension else 32
    for _ in range(32):
        seed=engine.rng.randrange(1_000_000)
        params=[{'width':width,'seed':seed,'effort':effort,'stage':stage} for stage in STAGES]
        if not any(s.exists(FAMILY,p) for p in params):break
    else:return ()
    model_seed=_model_seed(engine,tick,width)
    with s.atomic():
        if not _admission_allowed(engine) or _next_extension(s)!=extension or any(s.exists(FAMILY,p) for p in params):return ()
        ids=[]; deps=()
        for p in params:
            gid=engine.schedule_candidate(tick,actor,assemble(FAMILY,p),dependencies=deps)
            ids.append(gid);deps=(engine.scheduler.task_for(gid,'verify')['id'],)
        s.event(tick,EVENT,{'goals':ids,'width':width,'seed':seed,'effort':effort,'extension':extension['project'] if extension else None,
                            'model_seed':model_seed},agent_id=actor,goal_id=ids[0])
        return tuple(ids)


def execute_project_stage(store,goal_id,p):
    row=store.db.execute("SELECT data_json FROM events WHERE type=? AND (goal_id=? OR json_extract(data_json,'$.goals[1]')=? OR json_extract(data_json,'$.goals[2]')=?)",(EVENT,goal_id,goal_id,goal_id)).fetchone()
    if row is None:raise ValueError('missing invention project')
    project=json.loads(row[0])
    expected={k:project[k] for k in ('width','seed','effort')};expected['stage']=project['goals'].index(goal_id)
    if p!=expected:raise ValueError('project stage parameters mismatch')
    return discover(p,project['model_seed']['network'])


def audit(store):
    """Reconcile project/approval journal, exact dependencies, and complete coverage."""
    from .labs import validate
    seen=set(); prior={}; proposals={}; approvals=set(); consumed=set(); checked=set(); verified_at=set(); attempts={}; outcomes=set(); terminal=set()
    try:
        for r in store.db.execute('SELECT type,goal_id,data_json FROM events WHERE type IN (?,?,?,?,?,?,?) ORDER BY seq',(EVENT,PROPOSAL,APPROVAL,SOURCE_CHECK,SOURCE_STARTED,SOURCE_FAILED,'experiment_verified')):
            d=json.loads(r['data_json']); gid=r['goal_id']; kind=r['type']
            if kind=='experiment_verified':
                if gid in seen:verified_at.add(gid)
                continue
            if kind==EVENT:
                if set(d)!={'goals','width','seed','effort','extension','model_seed'} or type(d['goals']) is not list or len(d['goals'])!=3 or gid!=d['goals'][0] or any(type(g) is not int or g<1 or g in seen for g in d['goals']) or len(set(d['goals']))!=3:raise ValueError('project IDs')
                ext=d['extension']
                if ext is not None:
                    if type(ext) is not int or ext not in approvals or ext in consumed or any(d[k]!=proposals[ext][k] for k in ('width','effort')):raise ValueError('unapproved extension')
                    consumed.add(ext)
                elif not (3<=d['width']<=5 and d['effort']==32):raise ValueError('unapproved research scope')
                seed=d['model_seed']
                if (type(seed) is not dict or set(seed)!={'network','provider','calls'} or type(seed['calls']) is not int or seed['calls'] not in (0,1) or
                    type(seed['provider']) is not str or not 1<=len(seed['provider'])<=128):raise ValueError('model seed provenance')
                if seed['network'] is None:
                    if seed['provider']!='procedural':raise ValueError('missing model seed')
                elif seed['calls']!=1 or not (seed['provider']=='local' or seed['provider'].startswith('gemini:')) or not _valid_network(seed['network'],d['width']) or not _binary_valid(seed['network'],d['width']):raise ValueError('invalid model seed')
                for i,g in enumerate(d['goals']):
                    p={k:d[k] for k in ('width','seed','effort')};p['stage']=i;validate(FAMILY,p)
                    goal=store.db.execute('SELECT * FROM goals WHERE id=?',(g,)).fetchone()
                    if goal is None or goal['family']!=FAMILY or json.loads(goal['parameters_json'])!=p:raise ValueError('project goal mismatch')
                    execute=store.scheduler.task_for(g,'execute');verify_task=store.scheduler.task_for(g,'verify')
                    if execute is None or verify_task is None:raise ValueError('missing task')
                    # Task dependency schema belongs to Campaign B.
                    expected=[] if i==0 else [store.scheduler.task_for(d['goals'][i-1],'verify')['id']]
                    deps=[x[0] for x in store.db.execute('SELECT prerequisite_id FROM task_dependencies WHERE task_id=? ORDER BY prerequisite_id',(execute['id'],))]
                    if deps!=expected:raise ValueError('project dependency mismatch')
                    if goal['status']=='verified':
                        observation=json.loads(goal['result_json'])['observations']
                        if not verify(p,observation)[0] or observation!=discover(p,seed['network']):raise ValueError('invalid verified invention or search replay mismatch')
                    seen.add(g)
                prior[gid]=d
            elif kind==PROPOSAL:
                if gid not in prior or gid in proposals or not set(prior[gid]['goals'])<=verified_at or _extension_recipe(prior[gid]) is None or d!=_extension_recipe(prior[gid]) or not _replicated(store,prior[gid]):raise ValueError('invalid extension proposal')
                proposals[gid]=d
            elif kind==SOURCE_STARTED:
                n=attempts.get(gid,0)+1
                if (gid not in prior or gid in checked or gid in terminal or not set(prior[gid]['goals'])<=verified_at or
                    not _replicated(store,prior[gid]) or n>SOURCE_ATTEMPTS or d!={'project':gid,'attempt':n}):raise ValueError('invalid source attempt')
                attempts[gid]=n
            elif kind in (SOURCE_CHECK,SOURCE_FAILED):
                n=attempts.get(gid,0)
                if not n or gid in checked or (gid,n) in outcomes or d.get('attempt')!=n or type(d.get('attempt')) is not int:raise ValueError('invalid source outcome')
                if kind==SOURCE_CHECK:
                    if d!={**_source_evidence(store,gid),'attempt':n}:raise ValueError('invalid source check evidence')
                    checked.add(gid)
                else:
                    if d not in ({'project':gid,'attempt':n,'reason':reason} for reason in ('unavailable','rejected','counterexample')):raise ValueError('invalid source failure')
                    if d['reason']!='unavailable':terminal.add(gid)
                outcomes.add((gid,n))
            else:
                if gid not in proposals or gid in approvals or d!=proposals[gid]:raise ValueError('invalid extension approval')
                approvals.add(gid)
        actual={r[0] for r in store.db.execute('SELECT id FROM goals WHERE family=?',(FAMILY,))}
        if actual!=seen:raise ValueError('unregistered invention goal')
        for gid,d in prior.items():
            if _replicated(store,d) and _extension_recipe(d) is not None and gid not in proposals:raise ValueError('missing extension proposal')
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,RuntimeError,sqlite3.Error) as exc:
        return False,'invention journal mismatch: '+str(exc)
    return True,f'{len(prior)} invention projects and {len(approvals)} approvals reconciled'


def export_project(store,project):
    if store.db.execute("SELECT 1 FROM events WHERE type=? AND goal_id=? AND json_extract(data_json,'$.reason')!='unavailable'",(SOURCE_FAILED,project)).fetchone():
        raise ValueError('source failed isolated verification; export refused')
    return _render_project(store,project)

def _render_project(store,project):
    row=_project(store,project)
    if not _replicated(store,row):raise ValueError('project is not independently replicated')
    g=store._checked_row('goals',store.db.execute('SELECT * FROM goals WHERE id=?',(row['goals'][2],)).fetchone())
    obs=json.loads(g['result_json'])['observations']
    p=json.loads(g['parameters_json'])
    if not verify(p,obs)[0] or obs!=discover(p,row['model_seed']['network']):raise ValueError('invalid source provenance')
    return render_source(obs['network'],row['width'])


def _digest(value):
    return hashlib.sha256(canon(value).encode('utf-8')).hexdigest()


def holdout(width,seed):
    """Disjoint from binary discovery and ternary verification alphabets."""
    rng=random.Random(seed ^ 0xC0FFEE)
    cases=[[10**12]*width,[-10**12]*width,list(range(10,10+width)),list(range(10+width,10,-1))]
    for i in range(92):
        cases.append([rng.choice((-10**12,10**12,rng.randint(-10**9,10**9))) for _ in range(width)])
    return cases


def _source_evidence(store,project):
    row=_project(store,project);source=_render_project(store,project)
    cases=holdout(row['width'],row['seed'])
    return {'project':project,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),
            'cases_sha256':_digest(cases),'outputs_sha256':_digest([sorted(x) for x in cases]),'cases':len(cases)}


def _source_state(store,project):
    n=store.db.execute('SELECT COUNT(*) FROM events WHERE type=? AND goal_id=?',(SOURCE_STARTED,project)).fetchone()[0]
    stop=store.db.execute("SELECT 1 FROM events WHERE goal_id=? AND (type=? OR (type=? AND json_extract(data_json,'$.reason')!='unavailable')) LIMIT 1",(project,SOURCE_CHECK,SOURCE_FAILED)).fetchone()
    return n,bool(stop)


def pending_source(store):
    """Oldest replicated project with remaining isolated-source attempts."""
    rows=store.db.execute("""SELECT p.goal_id,p.data_json FROM events p
        JOIN goals g ON g.id=json_extract(p.data_json,'$.goals[2]') AND g.status='verified'
        WHERE p.type=? AND NOT EXISTS (SELECT 1 FROM events e WHERE e.goal_id=p.goal_id
          AND (e.type=? OR (e.type=? AND json_extract(e.data_json,'$.reason')!='unavailable')))
        AND (SELECT COUNT(*) FROM events e WHERE e.goal_id=p.goal_id AND e.type=?)<?
        ORDER BY p.seq""",(EVENT,SOURCE_CHECK,SOURCE_FAILED,SOURCE_STARTED,SOURCE_ATTEMPTS))
    for r in rows:
        if _replicated(store,json.loads(r['data_json'])):return r['goal_id']
    return None


def check_source(store,project,sandbox):
    """Run rendered code only through the existing Docker boundary, never host eval.

    An interrupted attempt stays charged. A counterexample or code rejection
    is terminal; only unavailable transport can consume another bounded attempt.
    Caller owns the habitat. No model or external network is involved.
    """
    from .coding import SandboxUnavailable,CodeRejected
    source=export_project(store,project);row=_project(store,project)
    n,stop=_source_state(store,project)
    if stop or n>=SOURCE_ATTEMPTS:raise ValueError('source verification terminal or attempt limit reached')
    n+=1
    store.event(store.latest_tick()+1,SOURCE_STARTED,{'project':project,'attempt':n},goal_id=project)
    cases=holdout(row['width'],row['seed'])
    reason=None
    try:
        actual=sandbox.execute(source,cases)
        if canon(actual)!=canon([sorted(x) for x in cases]):reason='counterexample'
    except SandboxUnavailable:
        reason='unavailable'
    except CodeRejected:
        reason='rejected'
    if reason:
        store.event(store.latest_tick()+1,SOURCE_FAILED,{'project':project,'attempt':n,'reason':reason},goal_id=project)
        if reason=='unavailable':raise SandboxUnavailable('isolated invention source unavailable')
        raise ValueError('isolated source '+reason)
    evidence={**_source_evidence(store,project),'attempt':n}
    store.event(store.latest_tick()+1,SOURCE_CHECK,evidence,goal_id=project)
    return evidence
