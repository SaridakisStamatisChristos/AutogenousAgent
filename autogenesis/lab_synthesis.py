"""Operator-gated, append-only controlled laboratory lifecycle (protocol v1).

The sole durable authority is a sealed event history in the habitat. Model
transport can supply only an inert proposal. The engine cannot approve or
activate it. All dispatch uses the ordinary scheduler and goal budgets.
"""
import json
import re
from .store import canon
from . import composition as c

PREFIX='lab_synthesis_'
MAX_PROPOSALS=16
MAX_ATTEMPTS=32
MAX_REVIEWS=2
HEX=re.compile(r'[0-9a-f]{64}')
ACTIONS=('attempt','invalid','proposal','review','approval','revoke','dispatch','activate','quarantine','disable','retire')
CAPS=(c.CAPABILITY,)


def fail(message):raise ValueError(message)


def key(value):
    if type(value) is not str or HEX.fullmatch(value) is None:fail('invalid proposal digest')
    return value


def event(store,tick,action,data,*,goal=None):
    if action not in ACTIONS:fail('unknown synthesis event')
    store.event(tick,PREFIX+action,data,goal_id=goal)


def goal(store,gid):
    row=store._checked_row('goals',store.db.execute('SELECT * FROM goals WHERE id=?',(gid,)).fetchone())
    if row is None or row['family']!=c.FAMILY:fail('missing composed goal')
    return row


def params(item,run):
    p=item['proposal'];q=p['parameters']
    return {'version':1,'proposal':item['seq'],'run':run,
            'seed':int(c.digest({'proposal':item['digest'],'run':run,'version':1}),16)%1000000,
            'metric':p['metric'],'size_min':q['size_min'],'size_max':q['size_max'],
            'shape':q['shape'],'cases':p['termination']['cases']}


def compiled(item):
    plan,missing=c.compile_plan(item['proposal'],CAPS)
    if missing or plan is None:fail('composition not available')
    return plan


def verified_goal(store,gid,before=None):
    row=goal(store,gid)
    if row['status']!='verified':return False
    p=json.loads(row['parameters_json']);obs=json.loads(row['result_json'])['observations']
    ev=json.loads(row['verification_json'])
    if ev.get('valid') is not True or not c.verify(p,obs) or not c.verify_hidden(p,ev.get('composition_hidden')):return False
    if not store.scheduler.task_for(gid,'verify') or store.scheduler.task_for(gid,'verify')['state']!='succeeded':return False
    matches=store.db.execute("SELECT data_json FROM events WHERE type='experiment_verified' AND goal_id=? AND seq<?",
                                 (gid,before if before is not None else 2**63-1)).fetchall()
    return len(matches)==1 and c.graph_lab.same(json.loads(matches[0][0]),ev)


def terminal_failure(store,gid):
    row=goal(store,gid)
    t=store.scheduler.task_for(gid,'verify')
    return row['status'] in ('rejected','blocked') and t is not None and t['state'] in ('failed','cancelled')


def review_data(item,caps):
    if type(caps) not in (tuple,list) or tuple(caps) not in ((),CAPS):fail('invalid host capability set')
    return {'digest':item['digest'],'capabilities':list(caps),'report':c.review(item['proposal'],tuple(caps))}


def approval_data(item,runs):
    c.integer(runs,1,c.MAX_RUNS)
    plan=compiled(item)
    return {'digest':item['digest'],'version':1,'review_sha256':c.digest(item['review']),
            'plan_sha256':c.digest(plan),'capabilities':list(CAPS),'runs':runs,
            'budget_cost':runs*plan['cost'],'authority':'local_operator'}


def exact(a,b):
    if not c.graph_lab.same(a,b):fail('synthesis journal contract mismatch')


def history(store,*,check_goals=True):
    """Replay the finite state machine and bind each run to sealed goal evidence."""
    items={};seen=set();attempts=0;last_attempt=None
    for row in store.db.execute("SELECT seq,type,goal_id,data_json FROM events WHERE type GLOB 'lab_synthesis_*' ORDER BY seq"):
        action=row['type'][len(PREFIX):];data=json.loads(row['data_json']);seq=row['seq'];gid=row['goal_id']
        if action not in ACTIONS or type(data) is not dict:fail('invalid synthesis journal event')
        if action=='attempt':
            if gid is not None or last_attempt is not None or attempts>=MAX_ATTEMPTS or not c.graph_lab.same(data,{'version':1,'attempt':attempts+1}):fail('proposal attempt budget')
            attempts+=1;last_attempt=seq;continue
        if action=='invalid':
            if gid is not None or set(data)!={'attempt_seq','response_sha256','reason'} or data['attempt_seq']!=last_attempt or data['reason'] not in ('invalid_schema','duplicate','transport_unavailable'):
                fail('invalid proposal rejection record')
            key(data['response_sha256']);last_attempt=None;continue
        digest=key(data.get('digest'))
        if action=='proposal':
            if gid is not None or digest in items or len(items)>=MAX_PROPOSALS or seq>2**31-1:fail('proposal cap or duplicate')
            p=c.normalize(data['proposal'])
            if digest!=c.digest(p):fail('proposal digest mismatch')
            origin=data['origin']
            if origin not in ('procedural','model','operator'):fail('invalid proposal origin')
            if origin in ('procedural','model'):
                if last_attempt is None or data.get('attempt_seq')!=last_attempt:fail('missing proposal attempt')
                last_attempt=None
            else:
                if data.get('attempt_seq') is not None:fail('operator attempt mismatch')
            exact(data,{'digest':digest,'proposal':p,'origin':origin,'attempt_seq':data.get('attempt_seq')})
            items[digest]={'digest':digest,'seq':seq,'proposal':p,'origin':origin,'phase':'submitted','runs':[],'review_count':0}
            continue
        if digest not in items:fail('unknown proposal')
        item=items[digest];phase=item['phase']
        if action!='dispatch' and gid is not None:fail('unexpected goal binding')
        if action=='review':
            if phase not in ('submitted','missing') or item['review_count']>=MAX_REVIEWS:fail('invalid review transition or review cap')
            exact(data,review_data(item,data['capabilities']))
            item['review_count']+=1
            item['review']=data;item['phase']={'passed':'reviewed','missing':'missing','rejected':'rejected'}[data['report']['state']]
        elif action=='approval':
            if phase!='reviewed' or tuple(item['review']['capabilities'])!=CAPS:fail('approval requires successful host review')
            exact(data,approval_data(item,data['runs']))
            item['approval']=data;item['approval_seq']=seq;item['phase']='approved'
        elif action=='revoke':
            exact(data,{'digest':digest,'authority':'local_operator'})
            if phase!='approved' or item['runs']:fail('approval already consumed')
            item['phase']='revoked'
        elif action=='dispatch':
            run=len(item['runs']);p=params(item,run)
            if (phase!='approved' if run==0 else phase!='active') or run>=item['approval']['runs']:
                fail('dispatch without scoped approval')
            if type(gid) is not int or gid in seen:fail('duplicate or absent goal binding')
            exact(data,{'digest':digest,'approval_seq':item['approval_seq'],'run':run,'parameters':p,
                        'cost':item['proposal']['cost']['per_run']})
            r=goal(store,gid)
            exact(json.loads(r['parameters_json']),p)
            created=store.db.execute("SELECT seq FROM events WHERE type='goal_self_generated' AND goal_id=?",(gid,)).fetchone()
            if created is None or not item['approval_seq']<created[0]<seq:fail('goal creation precedes approval')
            first=store.db.execute("SELECT 1 FROM events WHERE type='task_transition' AND goal_id=? AND seq<? AND json_extract(data_json,'$.to')='running'",(gid,seq)).fetchone()
            if first:fail('run started before dispatch authorization')
            if run and not verified_goal(store,item['runs'][-1],before=seq):fail('prior run has no verified evidence')
            execute=store.scheduler.task_for(gid,'execute');verify=store.scheduler.task_for(gid,'verify')
            deps=[] if run==0 else [store.scheduler.task_for(item['runs'][-1],'verify')['id']]
            if execute is None or verify is None or execute['max_attempts']!=1 or verify['max_attempts']!=1:
                fail('composed scheduler budget differs')
            if list(store.scheduler._deps(execute['id']))!=deps or list(store.scheduler._deps(verify['id']))!=[execute['id']]:
                fail('composed scheduler dependency mismatch')
            seen.add(gid);item['runs'].append(gid)
            if not run:item['phase']='canary_pending'
        elif action=='activate':
            exact(data,{'digest':digest,'authority':'local_operator','canary_goal':item['runs'][0] if item['runs'] else None,
                        'approval_seq':item.get('approval_seq')})
            if phase!='canary_pending' or len(item['runs'])!=1 or not verified_goal(store,item['runs'][0],before=seq):
                fail('activation requires independently verified canary')
            item['phase']='active'
        elif action=='quarantine':
            exact(data,{'digest':digest,'failed_goal':item['runs'][-1] if item['runs'] else None,'reason':'terminal_run_failure'})
            if phase not in ('canary_pending','active') or not item['runs'] or not terminal_failure(store,item['runs'][-1]):
                fail('quarantine lacks terminal failed run')
            item['phase']='quarantined'
        elif action=='disable':
            exact(data,{'digest':digest,'authority':'local_operator'})
            if phase not in ('active','canary_pending') or not item['runs'] or not verified_goal(store,item['runs'][-1],before=seq):fail('disable requires drained verified lab')
            item['phase']='disabled'
        elif action=='retire':
            exact(data,{'digest':digest,'authority':'local_operator'})
            if phase not in ('disabled','quarantined','revoked','rejected','missing','submitted','reviewed'):
                fail('disable or resolve the lab before retirement')
            item['phase']='retired'
    if check_goals:
        actual={r[0] for r in store.db.execute('SELECT id FROM goals WHERE family=?',(c.FAMILY,))}
        if actual!=seen:fail('unregistered composed goal')
        for item in items.values():
            for gid in item['runs']:
                r=goal(store,gid)
                if r['status']=='verified' and not verified_goal(store,gid):fail('invalid composed finite evidence')
    return items,attempts,last_attempt


def replay(store,gid):
    row=goal(store,gid)
    if not verified_goal(store,gid):fail('verified historical composition required')
    p=json.loads(row['parameters_json']);obs=json.loads(row['result_json'])['observations']
    items,_,_=history(store)
    item=next(x for x in items.values() if x['seq']==p['proposal'])
    return {'goal':gid,'digest':item['digest'],'version':p['version'],'parameters':p,
            'observation':obs,'independent_replay':True,'phase':view(store,item)['phase']}


def audit(store):
    try:
        items,_,_=history(store)
        return True,f'{len(items)} controlled laboratory proposals reconciled'
    except (ValueError,TypeError,KeyError,IndexError,RuntimeError,ArithmeticError) as exc:
        return False,'controlled synthesis audit: '+str(exc)


def lookup(store,digest):
    items,_,_=history(store)
    if key(digest) not in items:fail('unknown proposal digest')
    return items[digest]


def view(store,item):
    result={**item,'runs':list(item['runs'])}
    if item['phase']=='canary_pending' and verified_goal(store,item['runs'][0]):result['phase']='canary_passed'
    if item['phase'] in ('canary_pending','active') and terminal_failure(store,item['runs'][-1]):result['phase']='quarantine_pending'
    if result['phase']=='active' and len(item['runs'])==item['approval']['runs'] and verified_goal(store,item['runs'][-1]):
        result['phase']='exhausted'
    return result


def catalog(store,after=0,limit=16):
    c.integer(after,0,2**31-1);c.integer(limit,1,MAX_PROPOSALS)
    items,_,_=history(store)
    return [view(store,x) for x in items.values() if x['seq']>after][:limit]


def submit(store,p,origin='operator',attempt_seq=None):
    p=c.normalize(p);digest=c.digest(p)
    with store.atomic():
        items,_,last=history(store)
        if digest in items:fail('duplicate immutable proposal')
        if len(items)>=MAX_PROPOSALS:fail('proposal cap')
        if origin not in ('operator','procedural','model') or (origin=='operator' and attempt_seq is not None) or (origin!='operator' and (last is None or attempt_seq!=last)):
            fail('invalid submission origin')
        event(store,store.latest_tick()+1,'proposal',{'digest':digest,'proposal':p,'origin':origin,'attempt_seq':attempt_seq})
    return digest


def review(store,digest,capabilities=CAPS):
    with store.atomic():
        item=lookup(store,digest)
        if item['phase'] not in ('submitted','missing') or item['review_count']>=MAX_REVIEWS:fail('proposal not reviewable or review cap reached')
        data=review_data(item,capabilities)
        event(store,store.latest_tick()+1,'review',data)
    return data['report']


def approve(store,digest,runs):
    with store.atomic():
        item=lookup(store,digest)
        if item['phase']!='reviewed' or tuple(item['review']['capabilities'])!=CAPS:fail('approval requires passed review')
        data=approval_data(item,runs)
        event(store,store.latest_tick()+1,'approval',data)
    return data


def operator_action(store,digest,action):
    with store.atomic():
        item=lookup(store,digest);phase=item['phase']
        data={'digest':digest,'authority':'local_operator'}
        if action=='revoke':
            if phase!='approved' or item['runs']:fail('approval already consumed or unavailable')
        elif action=='activate':
            if phase!='canary_pending' or not verified_goal(store,item['runs'][0]):fail('canary not independently verified')
            data.update(canary_goal=item['runs'][0],approval_seq=item['approval_seq'])
        elif action=='disable':
            if phase not in ('active','canary_pending') or not item['runs'] or not verified_goal(store,item['runs'][-1]):fail('disable requires drained verified lab')
        elif action=='retire':
            if phase not in ('disabled','quarantined','revoked','rejected','missing','submitted','reviewed'):fail('resolve or disable first')
        else:fail('unknown operator action')
        event(store,store.latest_tick()+1,action,data)
    return view(store,lookup(store,digest))


def reconcile(store,tick):
    # Derive quarantine from terminal scheduler failure; no dependent research
    # is admitted before canary activation or before the prior verified run.
    with store.atomic():
        items,_,_=history(store)
        for item in items.values():
            if item['phase'] in ('canary_pending','active') and item['runs'] and terminal_failure(store,item['runs'][-1]):
                event(store,tick,'quarantine',{'digest':item['digest'],'failed_goal':item['runs'][-1],'reason':'terminal_run_failure'})


def authorize(store,gid,p):
    c.validate_params(p)
    items,_,_=history(store)
    item=next((x for x in items.values() if x['seq']==p['proposal']),None)
    if item is None or p['run']>=len(item['runs']) or item['runs'][p['run']]!=gid:fail('run lacks scoped dispatch')
    exact(p,params(item,p['run']))
    if item['phase'] not in ('canary_pending','active') or item['runs'][-1]!=gid:fail('proposal is not executable')
    plan=compiled(item)
    if plan['proposal_sha256']!=item['digest'] or item['approval']['plan_sha256']!=c.digest(plan):fail('plan identity changed')
    return item


def dispatch(engine,tick,founder):
    store=engine.store;cfg=engine.cfg
    if not cfg.lab_synthesis:return None
    with store.atomic():
        if store.scheduler.active_family(c.FAMILY):return None
        from .registry import REGISTRY,EXPANSION_PENDING_COST_LIMIT
        from .portfolio import allowance,control
        if not allowance(engine,c.FAMILY) or control(cfg.home)['paused']:return None
        if store.scheduler.active_count()+2>cfg.max_pending_tasks or engine._expansion_pending_cost()+2*REGISTRY[c.FAMILY].cost>EXPANSION_PENDING_COST_LIMIT:return None
        if (cfg.max_experiments is not None and store.budget_count()>=cfg.max_experiments) or store.budget_today_count()>=cfg.daily_experiment_limit:return None
        items,_,_=history(store)
        for item in items.values():
            run=len(item['runs'])
            if item['phase']=='approved' or (item['phase']=='active' and run<item['approval']['runs'] and verified_goal(store,item['runs'][-1])):
                from .brains import assemble
                p=params(item,run)
                # Private trusted admission path; no public candidate scheduling
                # or model planner can submit the special K family.
                candidate=assemble(c.FAMILY,p)
                gid=store.add_goal(tick,founder,candidate)
                store.event(tick,'intrinsic_choice',{'score':0.0,'basis':'operator-scoped controlled composition'},agent_id=founder,goal_id=gid)
                deps=() if run==0 else (store.scheduler.task_for(item['runs'][-1],'verify')['id'],)
                store.scheduler.enqueue(gid,tick,max_attempts=1,dependencies=deps)
                event(store,tick,'dispatch',{'digest':item['digest'],'approval_seq':item['approval_seq'],
                     'run':run,'parameters':p,'cost':item['proposal']['cost']['per_run']},goal=gid)
                return gid
    return None


def propose_running(engine,tick):
    """At most one open proposal; bounded attempts and no model authority."""
    store=engine.store
    if not engine.cfg.lab_synthesis:return None
    with store.atomic():
        items,attempts,last=history(store)
        if len(items)>=MAX_PROPOSALS or attempts>=MAX_ATTEMPTS:return None
        if any(x['phase'] in ('submitted','reviewed','approved','canary_pending','active','missing') and
               view(store,x)['phase']!='exhausted' for x in items.values()):return None
        if last is not None:
            event(store,tick,'invalid',{'attempt_seq':last,'response_sha256':c.digest(None),'reason':'transport_unavailable'})
        event(store,tick,'attempt',{'version':1,'attempt':attempts+1})
        attempt=store.db.execute('SELECT MAX(seq) FROM events').fetchone()[0]
    # The configured provider still uses the existing quota router. The
    # procedural default does not request a model or read any credentials.
    raw=None;origin='procedural'
    if engine.cfg.lab_synthesis_model:
        raw,_=engine._complete('lab_proposal','Return only a strict JSON proposal matching this inert example. No code, approval, paths, or tools. '+canon(c.proposal()),tick)
        if raw is not None:origin='model'
    try:
        if raw is not None:
            from .cognition import strict_json
            p=strict_json(raw)
        else:
            p=c.proposal(metric=attempts%2,lo=1,hi=4+(attempts//2)%5,shape=7 if attempts<10 else (attempts//10-1)%7,cases=4)
        digest=submit(store,p,origin,attempt)
    except (ValueError,TypeError,KeyError,UnicodeError):
        import hashlib
        h=hashlib.sha256(raw.encode('utf-8',errors='replace') if isinstance(raw,str) else canon(p if 'p' in locals() else None).encode()).hexdigest()
        with store.atomic():
            event(store,tick,'invalid',{'attempt_seq':attempt,'response_sha256':h,'reason':'invalid_schema'})
        return None
    review(store,digest)
    return digest
