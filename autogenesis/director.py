"""Evidence-closed, opt-in research director.

The append-only director journal is authoritative; its indexed records are
reconciled to the global event chain. No legacy record or predicate is rewritten.
"""
from __future__ import annotations
import json
import sqlite3
from .store import canon,fingerprint
from .registry import REGISTRY,EXPANSION_FAMILIES,EXPANSION_PENDING_COST_LIMIT
from .director_types import (ADAPTERS,UNITS,adapt,assess,hypothesis,concepts,
                             digest,exact_keys,integer,page,project_plan,make_plan,revision_from_observation)
from .director_corpus import normalized,check_citation,cite,MAX_SOURCES
from .opportunity import MODES,POLICIES,choose
from .brains import assemble

MAX_HYPOTHESES=64
MAX_DISCOVERY_REVISIONS=8
MAX_PACKET_CITATIONS=8
MAX_PACKET_HYPOTHESES=4
RECORD='director_record_v1'
KINDS=('hypothesis','assessment','proposal_origin','project','link','opportunity','source','packet')
TERMINAL=('verified','evidence_checked','rejected','blocked')
# A reviewed analogy is a navigational relationship, never an assessment.
ANALOGIES=(('graph_invariants','network_diffusion','finite graph topology'),
           ('cellular_automaton','network_diffusion','discrete synchronous state updates'),
           ('random_walk','sampling_estimator','synthetic finite sampling'))
DEFAULT_HYPOTHESES=(
    dict(family='graph_invariants',field='edge_count',unit='edges',op='le',value=10),
    dict(family='cellular_automaton',field='active_cells',unit='cells',op='le',value=8),
    dict(family='sampling_estimator',field='holdout_effect_ppm',unit='signed_probability_ppm',op='le',value=0),
    dict(family='knapsack',field='search_complete',unit='boolean',op='eq',value=True),
)


def available(store):
    tables=store.db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='director_records'").fetchone()[0]
    marker=store.db.execute("SELECT COUNT(*) FROM events WHERE type='director_baseline_v1'").fetchone()[0]
    if tables!=marker or marker>1:
        raise RuntimeError('director projection or baseline missing')
    return bool(tables)


def initialize(store):
    with store.atomic():
        if available(store):
            store.director_active=True
            return
        if store.db.execute("SELECT 1 FROM events WHERE type=? LIMIT 1",(RECORD,)).fetchone():
            raise RuntimeError('unanchored director records')
        store.db.execute('''CREATE TABLE director_records(
            kind TEXT NOT NULL, key TEXT NOT NULL, seq INTEGER NOT NULL UNIQUE,
            payload TEXT NOT NULL, PRIMARY KEY(kind,key))''')
        store.db.execute('CREATE INDEX ix_director_kind_seq ON director_records(kind,seq)')
        store.db.execute("CREATE INDEX ix_director_assessment_goal ON director_records(kind,json_extract(payload,'$.goal'),seq)")
        store.db.execute("CREATE INDEX ix_director_assessment_hypothesis ON director_records(kind,json_extract(payload,'$.hypothesis'),seq)")
        store.db.execute("CREATE INDEX ix_director_link_target ON director_records(kind,json_extract(payload,'$.target'),seq)")
        store.db.execute("CREATE INDEX IF NOT EXISTS ix_director_event_type ON events(type,seq)")
        store.event(store.latest_tick(),'director_baseline_v1',{'schema':1})
        store.director_active=True


def row_goal(store,gid):
    integer(gid,1)
    row=store._checked_row('goals',store.db.execute('SELECT * FROM goals WHERE id=?',(gid,)).fetchone())
    if row is None: raise ValueError('unknown goal')
    return row


def source_goal(store,gid,*,before=None):
    row=row_goal(store,gid)
    src=store.knowledge._checked(gid)
    if src is None: raise ValueError('terminal source required')
    if src['evidence_kind']=='conflicting_finite_evidence':raise ValueError('conflicting source evidence')
    if before is not None:
        seal=store.db.execute("SELECT data_json FROM events WHERE type='state_snapshot' AND goal_id=? AND seq<? ORDER BY seq DESC LIMIT 1",(gid,before)).fetchone()
        if seal is None or json.loads(seal[0])!={'table':'goals','sha256':src['source_state_sha256']}:
            raise ValueError('stale or future source seal')
    return src


def get(store,kind,key,before=2**63-1):
    if not available(store): raise ValueError('director not initialized')
    row=store.db.execute('SELECT seq,payload FROM director_records WHERE kind=? AND key=? AND seq<?',(kind,key,before)).fetchone()
    if row is None: raise ValueError('unknown or future director record')
    data=json.loads(row[1]); event=store.db.execute('SELECT type,data_json FROM events WHERE seq=?',(row[0],)).fetchone()
    if event is None or tuple(event)!=(RECORD,canon({'kind':kind,'key':key,'payload':data})):
        raise ValueError('director projection differs from sealed record')
    return data


def scan(store,kind,*,after=0,limit=50):
    page(after,limit)
    if kind not in KINDS: raise ValueError('unknown record kind')
    if not available(store): return []
    return [{'id':r[0],'seq':r[1],'data':get(store,kind,r[0])} for r in store.db.execute(
        'SELECT key,seq,payload FROM director_records WHERE kind=? AND seq>? ORDER BY seq LIMIT ?', (kind,after,limit))]


def count(store,kind,before=2**63-1):
    return store.db.execute('SELECT COUNT(*) FROM director_records WHERE kind=? AND seq<?',(kind,before)).fetchone()[0]


def validate_packet(store,data,before):
    exact_keys(data,'claim citations hypotheses assessments semantics')
    if (type(data['claim']) is not str or not 1<=len(data['claim'])<=500 or
        data['semantics']!='structural_source_check_not_expert_validation'):
        raise ValueError('invalid packet claim/scope')
    cs=data['citations'];hs=data['hypotheses'];asmt=data['assessments']
    if (type(cs) is not list or not 1<=len(cs)<=MAX_PACKET_CITATIONS or
        type(hs) is not list or len(hs)>MAX_PACKET_HYPOTHESES or
        any(type(h) is not str for h in hs) or len(set(hs))!=len(hs)):
        raise ValueError('bounded packet references required')
    for c in cs:
        exact_keys(c,'source_id sha256 first last quote kind semantic_validation')
        src=get(store,'source',c['source_id'],before)
        if not check_citation(src,c): raise ValueError('forged citation')
    expected=[]
    for h in hs:
        get(store,'hypothesis',h,before)
        # Exact counts and a bounded oldest-first sample, prioritizing negative
        # evidence; the source view is historical as of the packet event.
        rows=store.db.execute("""SELECT key,payload FROM director_records WHERE kind='assessment'
            AND json_extract(payload,'$.hypothesis')=? AND seq<?
            ORDER BY CASE json_extract(payload,'$.verdict') WHEN 'counterexample' THEN 0
            WHEN 'unknown' THEN 1 ELSE 2 END,seq LIMIT 8""",(h,before)).fetchall()
        counts=dict(store.db.execute("""SELECT json_extract(payload,'$.verdict'),COUNT(*)
            FROM director_records WHERE kind='assessment' AND json_extract(payload,'$.hypothesis')=?
            AND seq<? GROUP BY 1""",(h,before)))
        expected.append({'hypothesis':h,'counts':counts,'sample':[r[0] for r in rows]})
    if asmt!=expected: raise ValueError('contradictions or assessment provenance omitted')


def evidence_role(store,hid,gid):
    proposed=store.db.execute("SELECT seq FROM director_records WHERE kind='hypothesis' AND key=?",(hid,)).fetchone()
    generated=store.db.execute("SELECT seq FROM events WHERE type='goal_self_generated' AND goal_id=? ORDER BY seq LIMIT 1",(gid,)).fetchone()
    if proposed is None or generated is None:raise ValueError('missing hypothesis or goal origin')
    return 'prospective' if generated[0]>proposed[0] else 'retrospective'


def validate_record(store,kind,key,data,seq):
    if kind not in KINDS or type(key) is not str or not 1<=len(key)<=160: raise ValueError('invalid record identity')
    if kind=='hypothesis':
        h=hypothesis(data)
        if key!=digest(h) or h!=data or count(store,kind,seq)>=MAX_HYPOTHESES: raise ValueError('hypothesis identity or cap')
        if h['parent'] is not None:
            parent=get(store,kind,h['parent'],seq)
            if any(parent[k]!=h[k] for k in ('family','field','unit')):
                raise ValueError('revision changes typed subject')
    elif kind=='assessment':
        exact_keys(data,'hypothesis goal seal verdict evidence_role')
        if data['evidence_role']!=evidence_role(store,data['hypothesis'],data['goal']):
            raise ValueError('assessment temporal role mismatch')
        h=get(store,'hypothesis',data['hypothesis'],seq)
        src=source_goal(store,data['goal'],before=seq)
        origin=store.db.execute("SELECT payload FROM director_records WHERE kind='proposal_origin' AND key=? AND seq<?",(data['hypothesis'],seq)).fetchone()
        if origin is not None and json.loads(origin[0])['goal']==data['goal']:
            raise ValueError('discovery source cannot count as confirmation')
        v=assess(h,src)
        if v=='out_of_scope' or key!=data['hypothesis']+':'+str(data['goal']) or data['seal']!=src['source_state_sha256'] or data['verdict']!=v:
            raise ValueError('assessment replay mismatch')
    elif kind=='proposal_origin':
        exact_keys(data,'parent goal seal')
        child=get(store,'hypothesis',key,seq)
        parent=get(store,'hypothesis',data['parent'],seq)
        src=source_goal(store,data['goal'],before=seq)
        prior=get(store,'assessment',data['parent']+':'+str(data['goal']),seq)
        if (count(store,kind,seq)>=MAX_DISCOVERY_REVISIONS or prior['verdict']!='counterexample' or
            data['seal']!=src['source_state_sha256'] or revision_from_observation(parent,src)!=child):
            raise ValueError('invalid discovery revision provenance')
        if store.db.execute("SELECT 1 FROM director_records WHERE kind='assessment' AND key=? AND seq<?",(key+':'+str(data['goal']),seq)).fetchone():
            raise ValueError('discovery already counted as assessment')
    elif kind=='project':
        exact_keys(data,'adapter source version plan')
        integer(data['version'],1,1)
        if data['adapter'] not in ADAPTERS: raise ValueError('unknown project adapter')
        row=row_goal(store,data['source'])
        plan=project_plan(data['plan'],EXPANSION_FAMILIES)
        if (key!=str(row['id']) or row['family']!=ADAPTERS[data['adapter']][0] or
            plan!=make_plan(data['adapter'],json.loads(row['parameters_json']))):
            raise ValueError('project source mismatch')
        if store.db.execute("SELECT 1 FROM events WHERE type='goal_self_generated' AND goal_id=? AND seq<?",(row['id'],seq)).fetchone() is None:
            raise ValueError('future project source')
    elif kind=='link':
        exact_keys(data,'project source target source_seal adapter replicate parameters')
        p=get(store,'project',data['project'],seq)
        src=source_goal(store,data['source'],before=seq)
        if p['source']!=data['source'] or p['adapter']!=data['adapter'] or src['source_state_sha256']!=data['source_seal']:
            raise ValueError('project/source seal mismatch')
        f,q=adapt(data['adapter'],src,data['replicate'])
        target=row_goal(store,data['target'])
        if (key!=data['project'] or target['id']<=data['source'] or target['family']!=f
            or q!=data['parameters'] or q!=json.loads(target['parameters_json'])):
            raise ValueError('typed data-flow mismatch')
        task=store.scheduler.task_for(target['id'],'execute')
        pre=store.scheduler.task_for(src['goal_id'],'verify')
        if task is None or pre is None or pre['state']!='succeeded' or tuple(store.scheduler._deps(task['id']))!=(pre['id'],):
            raise ValueError('project dependency missing')
        if store.db.execute("SELECT 1 FROM events WHERE type='goal_self_generated' AND goal_id=? AND seq<?",(target['id'],seq)).fetchone() is None:
            raise ValueError('future project target')
    elif kind=='opportunity':
        exact_keys(data,'policy requested_mode candidates decision goal unavailable')
        if data['requested_mode'] not in MODES or type(data['unavailable']) is not list or len(data['unavailable'])>64:
            raise ValueError('invalid opportunity mode')
        for u in data['unavailable']:
            exact_keys(u,'family reason')
            if u['family'] not in REGISTRY or u['reason'] not in ('no_novel_candidate','disabled_or_budget','no_eligible_source'):
                raise ValueError('invalid opportunity exclusion')
        result=choose(data['candidates'],data['policy'])
        row=row_goal(store,data['goal'])
        if (key!=str(row['id']) or result!=data['decision'] or result['selected']!=row['fingerprint']):
            raise ValueError('opportunity replay mismatch')
        for c in data['candidates']:
            if c['mode'] not in (data['requested_mode'],'exploration'):
                raise ValueError('opportunity mode mismatch')
            # Recompute historical family visit/failure counts and age from
            # earlier admissions. A terminal failure must have been sealed
            # before this choice, not merely happen later.
            family=c['family']
            stats=historical_stats(store,family,row['id'],seq)
            if any(c[k]!=stats[k] for k in ('age','visits','failure_count')):
                raise ValueError('opportunity history mismatch')
            if store.db.execute('SELECT 1 FROM goals WHERE fingerprint=? AND id<?',(c['fingerprint'],row['id'])).fetchone():
                raise ValueError('opportunity novelty mismatch')
            if c['source'] is not None:
                source=source_goal(store,c['source'],before=seq)
                if c['source']>=row['id'] or source['family']!=family or c['parameters'] not in REGISTRY[family].followups(source['parameters']):
                    raise ValueError('opportunity followup provenance mismatch')
                if c['mode']=='replication' and REGISTRY[family].followup_key!='seed':
                    raise ValueError('replication requires an independent seed variant')
                if c['mode'] in ('exploitation','replication') and source['status']!='verified':
                    raise ValueError('nonverified positive followup')
                if c['mode']=='negative_followup' and source['status']=='verified':
                    if not store.db.execute("""SELECT 1 FROM director_records WHERE kind='assessment' AND seq<?
                        AND json_extract(payload,'$.goal')=? AND json_extract(payload,'$.verdict')='counterexample' LIMIT 1""",(seq,c['source'])).fetchone():
                        raise ValueError('no negative evidence')
    elif kind=='source':
        exact_keys(data,'metadata text sha256')
        if key!=digest(data) or data!=normalized(data['metadata'],data['text']) or count(store,kind,seq)>=MAX_SOURCES:
            raise ValueError('source content identity or cap')
    elif kind=='packet':
        if key!=digest(data): raise ValueError('packet identity mismatch')
        validate_packet(store,data,seq)


def append(store,kind,key,data):
    with store.atomic():
        initialize(store)
        previous=store.db.execute('SELECT payload FROM director_records WHERE kind=? AND key=?',(kind,key)).fetchone()
        if previous is not None:
            if previous[0]!=canon(data): raise ValueError('immutable record conflict')
            return key
        seq=store.db.execute('SELECT seq FROM integrity_head WHERE id=1').fetchone()[0]+1
        validate_record(store,kind,key,data,seq)
        store.event(store.latest_tick(),RECORD,{'kind':kind,'key':key,'payload':data})
        store.db.execute('INSERT INTO director_records VALUES(?,?,?,?)',(kind,key,seq,canon(data)))
        return key


def audit(store):
    try:
        if not available(store):
            if store.db.execute('SELECT 1 FROM events WHERE type=? LIMIT 1',(RECORD,)).fetchone(): raise ValueError('unanchored director history')
            return True,'director unused'
        base=store.db.execute("SELECT seq,data_json FROM events WHERE type='director_baseline_v1'").fetchone()
        if json.loads(base[1])!={'schema':1}: raise ValueError('director schema mismatch')
        n=0
        for row in store.db.execute('SELECT seq,data_json FROM events WHERE type=? ORDER BY seq',(RECORD,)):
            event=json.loads(row[1]);exact_keys(event,'kind key payload')
            if row[0]<=base[0]: raise ValueError('director record predates baseline')
            kind,key,data=event['kind'],event['key'],event['payload']
            projected=store.db.execute('SELECT seq,payload FROM director_records WHERE kind=? AND key=?',(kind,key)).fetchone()
            if projected is None or tuple(projected)!=(row[0],canon(data)):
                raise ValueError('director projection mismatch')
            validate_record(store,kind,key,data,row[0]);n+=1
        if n!=store.db.execute('SELECT COUNT(*) FROM director_records').fetchone()[0]:raise ValueError('orphan director projection')
        return True,f'{n} director records replayed'
    except (ValueError,TypeError,KeyError,IndexError,RuntimeError,ArithmeticError,sqlite3.Error) as exc:
        return False,'director audit failed: '+str(exc)


def propose(store,raw):
    h=hypothesis(raw)
    return append(store,'hypothesis',digest(h),h)


def observe(store,gid):
    if not available(store): return
    src=source_goal(store,gid)
    rows=store.db.execute("SELECT key,payload FROM director_records WHERE kind='hypothesis' ORDER BY seq").fetchall()
    for row in rows:
        h=json.loads(row[1]);v=assess(h,src)
        origin=store.db.execute("SELECT payload FROM director_records WHERE kind='proposal_origin' AND key=?",(row[0],)).fetchone()
        if origin is not None and json.loads(origin[0])['goal']==gid:continue
        if v!='out_of_scope':
            append(store,'assessment',row[0]+':'+str(gid),
                   {'hypothesis':row[0],'goal':gid,'seal':src['source_state_sha256'],'verdict':v,
                    'evidence_role':evidence_role(store,row[0],gid)})
        # The source is discovery only. A later goal may test the revision.
        if (getattr(store,'director_discovery',False) and v=='counterexample'
                and count(store,'proposal_origin')<MAX_DISCOVERY_REVISIONS
                and count(store,'hypothesis')<MAX_HYPOTHESES):
            child=revision_from_observation(h,src)
            if child is None:continue
            key=digest(child)
            if store.db.execute("SELECT 1 FROM director_records WHERE kind='hypothesis' AND key=?",(key,)).fetchone():continue
            propose(store,child)
            append(store,'proposal_origin',key,{'parent':row[0],'goal':gid,'seal':src['source_state_sha256']})


def ingest(store,document):
    return append(store,'source',digest(document),document)


def packet(store,claim,citations,hypotheses):
    initialize(store)
    with store.atomic():
        seq=store.db.execute('SELECT seq FROM integrity_head WHERE id=1').fetchone()[0]+1
        assessments=[]
        for h in hypotheses:
            get(store,'hypothesis',h,seq)
            rows=store.db.execute("""SELECT key FROM director_records WHERE kind='assessment'
                AND json_extract(payload,'$.hypothesis')=? AND seq<?
                ORDER BY CASE json_extract(payload,'$.verdict') WHEN 'counterexample' THEN 0
                WHEN 'unknown' THEN 1 ELSE 2 END,seq LIMIT 8""",(h,seq)).fetchall()
            counts=dict(store.db.execute("""SELECT json_extract(payload,'$.verdict'),COUNT(*)
                FROM director_records WHERE kind='assessment' AND json_extract(payload,'$.hypothesis')=? AND seq<? GROUP BY 1""",(h,seq)))
            assessments.append({'hypothesis':h,'counts':counts,'sample':[r[0] for r in rows]})
        data={'claim':claim,'citations':citations,'hypotheses':hypotheses,'assessments':assessments,
              'semantics':'structural_source_check_not_expert_validation'}
        return append(store,'packet',digest(data),data)


def historical_stats(store,family,before_goal,before_seq):
    visits,last=store.db.execute('SELECT COUNT(*),COALESCE(MAX(id),0) FROM goals WHERE family=? AND id<?',(family,before_goal)).fetchone()
    # The terminal failure event is an immutable historical observation, not a
    # later mutable status. Count distinct goals to avoid rewarding retries.
    failures=store.db.execute("""SELECT COUNT(DISTINCT e.goal_id) FROM events e JOIN goals g ON g.id=e.goal_id
        WHERE g.family=? AND g.id<? AND e.seq<? AND e.type IN ('experiment_rejected','experiment_error','experiment_blocked')""",
        (family,before_goal,before_seq)).fetchone()[0]
    return {'age':before_goal-1-last,'visits':visits,'failure_count':failures}


def opportunities(engine,allowed,mode):
    store=engine.store;next_goal=store.db.execute('SELECT COALESCE(MAX(id),0)+1 FROM goals').fetchone()[0]
    seq=store.db.execute('SELECT seq FROM integrity_head WHERE id=1').fetchone()[0]+1
    candidates=[];excluded=[]
    for family in EXPANSION_FAMILIES:
        if family not in allowed:
            excluded.append({'family':family,'reason':'disabled_or_budget'});continue
        lab=REGISTRY[family];source=None;q=None;actual=mode
        if mode!='exploration':
            if mode=='negative_followup':
                rows=store.db.execute("""SELECT DISTINCT g.id FROM goals g WHERE g.family=?
                    AND (g.status IN ('rejected','blocked') OR EXISTS (SELECT 1 FROM director_records d
                    WHERE d.kind='assessment' AND json_extract(d.payload,'$.goal')=g.id
                    AND json_extract(d.payload,'$.verdict')='counterexample')) ORDER BY g.id DESC LIMIT 8""",(family,))
            else:
                rows=store.db.execute("SELECT id FROM goals WHERE family=? AND status='verified' ORDER BY id DESC LIMIT 8",(family,))
            for r in rows:
                src=source_goal(store,r[0])
                # Replication varies the independent seed (when present);
                # deterministic refinements are exploitation, not replication.
                if mode=='replication' and lab.followup_key!='seed':continue
                q=next((x for x in lab.followups(src['parameters']) if not store.exists(family,x)),None)
                if q is not None: source=r[0];break
            if q is None:
                excluded.append({'family':family,'reason':'no_eligible_source'})
                actual='exploration'
        if q is None:
            for _ in range(8):
                p=lab.sample(engine.generator.rng)
                if not store.exists(family,p):q=p;break
        if q is None:
            excluded.append({'family':family,'reason':'no_novel_candidate'});continue
        candidates.append(dict(family=family,parameters=q,fingerprint=fingerprint(family,q),
                               **historical_stats(store,family,next_goal,seq),novelty=1,cost=lab.cost,
                               source=source,mode=actual))
    return candidates,excluded


def project_status(store,p):
    source=row_goal(store,p['source'])
    link=store.db.execute("SELECT payload FROM director_records WHERE kind='link' AND key=?",(str(p['source']),)).fetchone()
    if link:
        target=row_goal(store,json.loads(link[0])['target'])
        return 'completed' if target['status']=='verified' else 'failed' if target['status'] in TERMINAL else 'running'
    return 'failed' if source['status'] in ('rejected','blocked') else 'awaiting_target' if source['status']=='verified' else 'running'


def remaining(engine):
    cfg=engine.cfg;store=engine.store
    return min(cfg.daily_experiment_limit-store.budget_today_count(),
               cfg.max_experiments-store.budget_count() if cfg.max_experiments is not None else 2**31)


def admit(engine,tick,founder,allowed):
    """Admit one typed source/target or allocation step, atomically.

    A source is independently verified before the target parameters are
    derived and scheduled. No project bypasses normal daily/lifetime/pending
    limits. A paused or opted-out project remains visible and resumable.
    """
    store=engine.store
    with store.atomic():
        initialize(store)
        for h in DEFAULT_HYPOTHESES:
            candidate=dict(version=1,scope={},parent=None,**h)
            if count(store,'hypothesis')<MAX_HYPOTHESES:
                propose(store,candidate)
        projects=store.db.execute("SELECT payload FROM director_records WHERE kind='project' ORDER BY seq DESC LIMIT 16").fetchall()
        open_project=False
        for row in projects:
            p=json.loads(row[0]);state=project_status(store,p)
            if state not in ('completed','failed'):open_project=True
            if state!='awaiting_target':continue
            f=ADAPTERS[p['adapter']][1]
            if f not in allowed:continue
            src=source_goal(store,p['source'])
            for replicate in range(16):
                _,q=adapt(p['adapter'],src,replicate)
                if not store.exists(f,q):break
            else:continue
            pre=store.scheduler.task_for(p['source'],'verify')
            if pre is None or pre['state']!='succeeded':raise RuntimeError('project prerequisite not verified')
            gid=engine.schedule_candidate(tick,founder,assemble(f,q),dependencies=(pre['id'],))
            append(store,'link',str(p['source']),dict(project=str(p['source']),source=p['source'],target=gid,
                   source_seal=src['source_state_sha256'],adapter=p['adapter'],replicate=replicate,parameters=q))
            return (gid,)
        n=count(store,'opportunity')
        # Alternate available adapters. Project costs are still governed by the
        # inherited global pending cost; a project starts only with two slots.
        if not open_project and engine.cfg.cognitive_max_steps>=2 and remaining(engine)>=2 and (n+count(store,'project'))%4==0:
            names=tuple(ADAPTERS);start=count(store,'project')%len(names)
            for i in range(len(names)):
                name=names[(start+i)%len(names)]
                f,target,_=ADAPTERS[name]
                if f not in allowed or target not in allowed:continue
                if 2*(REGISTRY[f].cost+REGISTRY[target].cost)>EXPANSION_PENDING_COST_LIMIT:continue
                for _ in range(8):
                    p=REGISTRY[f].sample(engine.generator.rng)
                    if store.exists(f,p):continue
                    from .cognition import decode_project_plan
                    plan=decode_project_plan(canon(make_plan(name,p)),allowed=allowed,max_steps=engine.cfg.cognitive_max_steps)
                    gid=engine.schedule_candidate(tick,founder,assemble(f,p))
                    append(store,'project',str(gid),{'adapter':name,'source':gid,'version':1,'plan':plan})
                    return (gid,)
        mode=MODES[n%len(MODES)]
        if engine.cfg.portfolio is not None:
            # Respect weighted competition with ordinary labs. Cross-domain
            # targets above retain dependency priority, but new opportunities
            # only see the weighted eligible ordinary set.
            allowed=engine._first_families(allowed)
        candidates,excluded=opportunities(engine,allowed,mode)
        if not candidates:return ()
        decision=choose(candidates,engine.cfg.director_policy)
        chosen=next(c for c in candidates if c['fingerprint']==decision['selected'])
        gid=engine.schedule_candidate(tick,founder,assemble(chosen['family'],chosen['parameters']),decision['utility'])
        append(store,'opportunity',str(gid),dict(policy=engine.cfg.director_policy,requested_mode=mode,
               candidates=candidates,decision=decision,goal=gid,unavailable=excluded))
        return (gid,)
