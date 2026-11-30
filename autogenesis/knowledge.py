"""Versioned finite-evidence knowledge index; no model prose or execution authority.

The index is derived atomically from sealed goals. Its rows are independently
reconciled against the authoritative goal ledger; a missing index is not silently
rebuilt after initialization. Hypotheses below are fixed, falsifiable universal
claims over the existing finite laboratory domains, not inferred theorems.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from math import gcd
import re
import sqlite3

from .store import canon
from .labs import validate

TERMINAL = ('verified', 'evidence_checked', 'rejected', 'blocked')
MAX_PAGE = 200
MAX_CONTEXT = 8
from .registry import REGISTRY as LAB_REGISTRY, EXPANSION_FAMILIES, SCIENCE_FAMILIES, J_FAMILIES, K_FAMILIES
from .science_common import RECALL_KINDS

FAMILY_CONCEPTS = {
    'affine_period': ('affine', 'dynamics', 'recurrence', 'orbit', 'cycle', 'period', 'modular'),
    'modular_permutation': ('modular', 'multiplication', 'permutation', 'bijection', 'coprime', 'gcd', 'arithmetic', 'number', 'theory', 'number_theory'),
    'prime_gaps': ('prime', 'primality', 'gap', 'number', 'theory', 'number_theory'),
    'sort_benchmark': ('sort', 'algorithm', 'correctness', 'insertion', 'merge'),
    'code_challenge': ('code', 'software', 'algorithm', 'correctness', 'test'),
    'deep_research': ('research', 'dossier', 'citation', 'provenance'),
    'algorithm_invention': ('algorithm','invention','sorting','network','comparator','software','replication'),
    **{f: LAB_REGISTRY[f].concepts for f in EXPANSION_FAMILIES+J_FAMILIES+K_FAMILIES},
}
ALIASES = {'bijective':'bijection', 'permutations':'permutation', 'primes':'prime',
           'gaps':'gap', 'sorting':'sort', 'cycles':'cycle', 'periodic':'period',
           'recurrences':'recurrence', 'divisor':'gcd', 'coprimality':'coprime',
           'counterexamples':'counterexample', 'failures':'failure', 'failed':'failure',
           'hypotheses':'hypothesis', 'citations':'citation', 'programming':'code', 'numbers':'number',
           'algorithms':'algorithm', 'orbits':'orbit', 'contradictions':'contradiction'}
FAIL_EVENTS = ('experiment_error', 'experiment_blocked', 'experiment_rejected', 'verification_deferred', 'interrupted_goal_recovered')


@dataclass(frozen=True)
class Hypothesis:
    id: str
    family: str
    statement: str
    parent: str | None = None


REGISTRY = (
    Hypothesis('affine.coprime_increment', 'affine_period',
               'Every affine recurrence with increment coprime to its modulus has full period from zero.'),
    Hypothesis('affine.translation_coprime', 'affine_period',
               'For multiplier congruent to one and increment coprime to the modulus, the recurrence has full period from zero.',
               'affine.coprime_increment'),
    Hypothesis('affine.unit_multiplier', 'affine_period',
               'Every affine recurrence with multiplier coprime to its modulus has full period from zero.'),
    Hypothesis('modular.all_bijective', 'modular_permutation',
               'Every modular multiplication is a bijection.'),
    Hypothesis('modular.coprime_bijective', 'modular_permutation',
               'Modular multiplication by a factor coprime to the modulus is a bijection.', 'modular.all_bijective'),
    Hypothesis('modular.nonunit_nonbijective', 'modular_permutation',
               'Modular multiplication by a non-coprime factor is not a bijection.'),
)
REGISTRY_ROWS = tuple((h.id, h.family, h.statement, h.parent) for h in REGISTRY)
REGISTRY_DIGEST = hashlib.sha256(canon(REGISTRY_ROWS).encode()).hexdigest()
TABLES = {'knowledge_records', 'knowledge_terms', 'knowledge_hypotheses', 'knowledge_assessments'}
MARKER = {'schema': 1, 'registry_sha256': REGISTRY_DIGEST}


def assess(family, p, obs):
    """Return applicable finite tests of named propositions, never a proof."""
    if family == 'affine_period' and type(obs.get('full_period')) is bool:
        full = obs['full_period']; m = p['modulus']; a = p['multiplier']; c = p['increment']
        tests = []
        if gcd(m,c) == 1:
            tests.append(('affine.coprime_increment',full))
            if a % m == 1:
                tests.append(('affine.translation_coprime',full))
        if gcd(m,a) == 1:
            tests.append(('affine.unit_multiplier',full))
    elif family == 'modular_permutation' and type(obs.get('is_permutation')) is bool:
        bij = obs['is_permutation']
        tests = [('modular.all_bijective',bij)]
        tests.append(('modular.coprime_bijective',bij) if gcd(p['modulus'],p['factor']) == 1
                     else ('modular.nonunit_nonbijective',not bij))
    else:
        tests = []
    return tuple(sorted((h,'supports' if v else 'counterexample') for h,v in tests))


def projection(row):
    """Canonical projection; preserve status even when a legacy record lacks evidence."""
    status, family = row['status'], row['family']
    if status not in TERMINAL:
        return None
    p = json.loads(row['parameters_json']); validate(family,p)
    payload = {'goal_id':row['id'], 'family':family, 'parameters':p, 'status':status,
               'evidence_kind':'none', 'observations':{}}
    tests = ()
    if status == 'verified':
        from .cognition import _context_row
        from .labs import independently_verify
        projected = _context_row(row)
        evidence=json.loads(row['verification_json'] or 'null')
        if (family in ('affine_period','modular_permutation','prime_gaps','sort_benchmark','algorithm_invention') + EXPANSION_FAMILIES+J_FAMILIES+K_FAMILIES and
                isinstance(evidence,dict) and evidence.get('valid') is True and projected is None):
            payload['evidence_kind']='conflicting_finite_evidence'
        # Replay numeric oracles on admission, including older imported evidence.
        # Code results are finite existing hidden-test evidence, never a proof.
        if projected is not None:
            obs = json.loads(row['result_json'])['observations']
            valid = (obs.get('all_passed') is True and
                     isinstance(obs.get('source_sha256'),str) and re.fullmatch(r'[0-9a-f]{64}',obs['source_sha256']) is not None and
                     isinstance(obs.get('source_origin'),str) and bool(obs['source_origin'])
                     if family == 'code_challenge' else independently_verify(family,p,obs)[0])
            if family=='composed_lab':
                from .composition import verify,verify_hidden
                valid=verify(p,obs) and verify_hidden(p,evidence.get('composition_hidden'))
            if family=='software_invention':
                from .software_invention import verified
                valid=verified(p,obs,evidence.get('generalized_replication'))
            if not valid and family != 'code_challenge':
                payload['evidence_kind'] = 'conflicting_finite_evidence'
            if valid:
                payload['evidence_kind'] = 'finite_test' if family in ('code_challenge','software_invention') else 'finite_observation'
                payload['observations'] = projected['observations']
                if family in SCIENCE_FAMILIES:
                    lab=LAB_REGISTRY[family]
                    payload.update(evidence_kind=lab.evidence,method_class=lab.method_class,
                                   uncertainty_kind=lab.uncertainty_kind)
                tests = assess(family,p,payload['observations'])
    elif status == 'evidence_checked' and family == 'deep_research':
        evidence = json.loads(row['verification_json'] or 'null')
        if isinstance(evidence,dict) and evidence.get('valid') is True:
            payload['evidence_kind'] = 'structural_only'
    elif status in ('rejected','blocked'):
        payload['evidence_kind'] = 'operational_failure'
    terms = set(FAMILY_CONCEPTS[family]) | {family,status,payload['evidence_kind']}
    terms.update(k for k in p)
    terms.update(payload['observations'])
    if family in SCIENCE_FAMILIES and 'method_class' in payload:
        terms.update((payload['method_class'],payload['uncertainty_kind']))
    terms.update(part for tag in tuple(terms) for part in tag.split('_'))
    if payload['evidence_kind']=='conflicting_finite_evidence':
        terms.add('contradiction')
    if tests:
        terms.add('hypothesis')
    if any(v == 'counterexample' for _,v in tests):
        terms.add('counterexample')
    if payload['evidence_kind'] == 'operational_failure':
        terms.add('failure')
    return payload, tuple(sorted(terms)), tests


def _digest(row):
    return hashlib.sha256(canon(dict(row)).encode()).hexdigest()


def _page(after,limit):
    if type(after) is not int or not 0 <= after <= 2**63-1 or type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError('knowledge page requires after>=0 and limit 1..200')


def _tokens(query):
    if not isinstance(query,str) or len(query)>256:
        raise ValueError('knowledge query must be at most 256 characters')
    tokens = {ALIASES.get(t,t) for t in re.findall(r'[a-z0-9_]+',query.casefold())}
    if len(tokens)>16:
        raise ValueError('knowledge query allows at most 16 distinct terms')
    return sorted(tokens)


class Knowledge:
    def __init__(self,store):
        self.store, self.db = store,store.db
        self._initialize()

    def _initialize(self):
        with self.store.atomic():
            tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'knowledge_%'")}
            marker = self.db.execute("SELECT data_json FROM events WHERE type='knowledge_baseline' ORDER BY seq LIMIT 1").fetchone()
            if marker or tables:
                if tables != TABLES or marker is None or json.loads(marker[0]) != MARKER:
                    raise RuntimeError('knowledge schema or baseline missing')
                return
            ok, reason = self.store.audit()
            if not ok:
                raise RuntimeError(reason)
            # Keep Campaign B scheduler schema version 2; separately version this projection.
            self.db.execute('''CREATE TABLE knowledge_records (
                goal_id INTEGER PRIMARY KEY, family TEXT NOT NULL, status TEXT NOT NULL,
                payload_json TEXT NOT NULL, source_sha256 TEXT NOT NULL)''')
            self.db.execute('''CREATE TABLE knowledge_terms (
                term TEXT NOT NULL, goal_id INTEGER NOT NULL REFERENCES knowledge_records(goal_id) ON DELETE CASCADE,
                PRIMARY KEY(term,goal_id))''')
            self.db.execute('''CREATE TABLE knowledge_hypotheses (
                id TEXT PRIMARY KEY, family TEXT NOT NULL, statement TEXT NOT NULL, parent TEXT)''')
            self.db.execute('''CREATE TABLE knowledge_assessments (
                hypothesis_id TEXT NOT NULL REFERENCES knowledge_hypotheses(id),
                goal_id INTEGER NOT NULL REFERENCES knowledge_records(goal_id) ON DELETE CASCADE,
                verdict TEXT NOT NULL CHECK(verdict IN ('supports','counterexample')),
                PRIMARY KEY(hypothesis_id,goal_id))''')
            self.db.execute('CREATE INDEX ix_knowledge_family ON knowledge_records(family,goal_id)')
            self.db.execute('CREATE INDEX ix_knowledge_terms_goal ON knowledge_terms(goal_id)')
            self.db.execute('CREATE INDEX ix_knowledge_assessments_goal ON knowledge_assessments(goal_id)')
            self.db.execute('CREATE INDEX ix_knowledge_counterexamples ON knowledge_assessments(verdict,hypothesis_id,goal_id)')
            self.db.executemany('INSERT INTO knowledge_hypotheses VALUES(?,?,?,?)',REGISTRY_ROWS)
            for row in self.db.execute("SELECT * FROM goals WHERE status IN ('verified','evidence_checked','rejected','blocked') ORDER BY id"):
                self._replace(row)
            self.store.event(self.store.latest_tick(),'knowledge_baseline',MARKER)

    def _replace(self,row):
        gid = row['id']
        self.db.execute('DELETE FROM knowledge_records WHERE goal_id=?',(gid,))
        result = projection(row)
        if result is None:
            return
        payload, terms, tests = result
        self.db.execute('INSERT INTO knowledge_records VALUES(?,?,?,?,?)',
                        (gid,row['family'],row['status'],canon(payload),_digest(row)))
        self.db.executemany('INSERT INTO knowledge_terms VALUES(?,?)',((t,gid) for t in terms))
        self.db.executemany('INSERT INTO knowledge_assessments VALUES(?,?,?)',((h,gid,v) for h,v in tests))

    def refresh(self,row):
        if not self.db.in_transaction:
            raise RuntimeError('knowledge projection requires goal transaction')
        # Detect a corrupted previous projection before overwriting it is the caller's duty.
        self._replace(row)

    def check_goal(self,row):
        """Check both the presence and contents of a projection and its index edges."""
        gid = row['id']
        result = projection(row)
        actual = self.db.execute('SELECT * FROM knowledge_records WHERE goal_id=?',(gid,)).fetchone()
        terms = tuple(r[0] for r in self.db.execute('SELECT term FROM knowledge_terms WHERE goal_id=? ORDER BY term',(gid,)))
        tests = tuple(tuple(r) for r in self.db.execute('SELECT hypothesis_id,verdict FROM knowledge_assessments WHERE goal_id=? ORDER BY hypothesis_id',(gid,)))
        if result is None:
            if actual is not None or terms or tests:
                raise RuntimeError(f'unexpected knowledge record {gid}')
        else:
            payload, expected_terms, expected_tests = result
            if actual is None or tuple(actual) != (gid,row['family'],row['status'],canon(payload),_digest(row)) or terms != expected_terms or tests != expected_tests:
                raise RuntimeError(f'knowledge projection mismatch at goal {gid}')
        return result[0] if result is not None else None

    def _checked(self,gid):
        row = self.store._checked_row('goals',self.db.execute('SELECT * FROM goals WHERE id=?',(gid,)).fetchone())
        if row is None:
            raise RuntimeError(f'knowledge source missing: {gid}')
        payload = self.check_goal(row)
        return {**payload,'source_state_sha256':_digest(row)} if payload is not None else None

    def _check_registry(self):
        if tuple(tuple(r) for r in self.db.execute('SELECT * FROM knowledge_hypotheses ORDER BY id')) != tuple(sorted(REGISTRY_ROWS)):
            raise RuntimeError('knowledge hypothesis registry mismatch')

    def search(self,query='',*,after=0,limit=50):
        """Controlled concept/alias retrieval. Ordered by ID for stable keyset pages.

        All distinct concepts must match (AND). Empty query enumerates all records.
        This is semantic-tag retrieval, not embedding similarity or free-text search.
        """
        _page(after,limit); terms = _tokens(query)
        if query.strip() and not terms:
            return []
        with self.store.atomic(write=False):
            if terms:
                sql = ('SELECT goal_id FROM knowledge_terms WHERE goal_id>? AND term IN ('+
                       ','.join('?' for _ in terms)+') GROUP BY goal_id HAVING COUNT(*)=? ORDER BY goal_id LIMIT ?')
                ids = self.db.execute(sql,(after,*terms,len(terms),limit))
            else:
                ids = self.db.execute('SELECT goal_id FROM knowledge_records WHERE goal_id>? ORDER BY goal_id LIMIT ?',(after,limit))
            return [self._checked(r[0]) for r in ids]

    def hypotheses(self):
        """Support and falsification counts, with linked narrower hypotheses."""
        with self.store.atomic(write=False):
            self._check_registry()
            output = []
            for h in REGISTRY:
                counts = dict(self.db.execute('SELECT verdict,COUNT(*) FROM knowledge_assessments WHERE hypothesis_id=? GROUP BY verdict',(h.id,)))
                yes,no = counts.get('supports',0),counts.get('counterexample',0)
                first = self.db.execute("SELECT goal_id FROM knowledge_assessments WHERE hypothesis_id=? AND verdict='counterexample' ORDER BY goal_id LIMIT 1",(h.id,)).fetchone()
                if first:
                    self._checked(first[0])
                output.append({'id':h.id,'statement':h.statement,'family':h.family,'revision_of':h.parent,
                               'support_count':yes,'counterexample_count':no,
                               'status':'refuted_in_scope' if no else 'consistent_observations' if yes else 'untested',
                               'first_counterexample_goal':first[0] if first else None})
            states={h['id']:h['status'] for h in output}
            for h in output:
                h['revision_candidate']=bool(h['revision_of'] and states[h['revision_of']]=='refuted_in_scope')
            return output

    def assessments(self,hypothesis_id,*,after=0,limit=50):
        _page(after,limit)
        if hypothesis_id not in {h.id for h in REGISTRY}:
            raise ValueError('unknown hypothesis')
        with self.store.atomic(write=False):
            self._check_registry()
            return [{'goal_id':r[0],'verdict':r[1],'evidence':self._checked(r[0])} for r in self.db.execute(
                'SELECT goal_id,verdict FROM knowledge_assessments WHERE hypothesis_id=? AND goal_id>? ORDER BY goal_id LIMIT ?',
                (hypothesis_id,after,limit))]

    def lineage(self,goal_id,*,after=0,limit=50):
        """Direct predecessor IDs and paginated successors; no invented causality."""
        _page(after,limit)
        if type(goal_id) is not int or not 1<=goal_id<=2**63-1:
            raise ValueError('goal ID must be positive')
        with self.store.atomic(write=False):
            goal = self.store._checked_row('goals',self.db.execute('SELECT * FROM goals WHERE id=?',(goal_id,)).fetchone())
            if goal is None:
                raise ValueError('unknown goal')
            exe = self.store.scheduler.task_for(goal_id,'execute')
            ver = self.store.scheduler.task_for(goal_id,'verify')
            parents = [] if exe is None else [self.store.scheduler._row(t)['goal_id'] for t in self.store.scheduler._deps(exe['id'])]
            children = [] if ver is None else [self.store.scheduler._row(r[0])['goal_id'] for r in self.db.execute('''
                SELECT t.id FROM task_dependencies d JOIN tasks t ON t.id=d.task_id
                WHERE d.prerequisite_id=? AND t.stage='execute' AND t.goal_id>? ORDER BY t.goal_id LIMIT ?''',(ver['id'],after,limit))]
            # Preserve the distinction between scheduler prerequisites and
            # historical inspiration. A recalled experiment is not a dependency.
            sources=[r[0] for r in self.db.execute("SELECT json_extract(data_json,'$.source_goal') FROM events WHERE type='knowledge_followup' AND goal_id=? ORDER BY seq",(goal_id,))]
            recalled=[r[0] for r in self.db.execute("SELECT goal_id FROM events WHERE type='knowledge_followup' AND json_extract(data_json,'$.source_goal')=? AND goal_id>? ORDER BY goal_id LIMIT ?",(goal_id,after,limit))]
            ids=sorted(set(children+recalled))[:limit]
            round_id=goal['created_tick']; context=[]
            round_finish=self.db.execute("SELECT data_json FROM events WHERE type='cognitive_finished' AND tick=?",(round_id,)).fetchone()
            recall=self.db.execute("SELECT data_json FROM events WHERE type='knowledge_recalled' AND tick=?",(round_id,)).fetchone()
            if round_finish and recall and goal_id in json.loads(round_finish[0])['goal_ids']:
                context=json.loads(recall[0])['goal_ids']
            return {'goal_id':goal_id,'predecessors':sorted(parents),'successors':[g for g in ids if g in children],
                    'knowledge_sources':sources,'knowledge_successors':[g for g in ids if g in recalled],
                    'recall_context':context,
                    'next_after':ids[-1] if ids else after}

    def failures(self,*,after=0,limit=50):
        """Operational failure history, including retries that later succeeded."""
        _page(after,limit)
        with self.store.atomic(write=False):
            rows=self.db.execute('''SELECT seq,tick,type,goal_id,hash,data_json FROM events WHERE seq>? AND
                (type IN (?,?,?,?,?) OR (type='task_transition' AND json_extract(data_json,'$.to') IN ('retry','failed','cancelled')))
                ORDER BY seq LIMIT ?''',(after,*FAIL_EVENTS,limit))
            result=[]
            for row in rows:
                item=dict(row); data=json.loads(item.pop('data_json'))
                if item['type']=='task_transition':
                    item['transition']=data['to'];item['stage']=data['stage'];item['attempt']=data['attempt']
                # Never surface arbitrary model or exception prose as reusable knowledge.
                reason=data.get('error',data.get('reason',''))
                categories={'SandboxUnavailable':'sandbox_unavailable','coding sandbox unavailable':'sandbox_unavailable',
                            'EvidenceUnavailable':'evidence_unavailable','CodeRejected':'code_rejected',
                            'dependency_failed':'dependency_failed','prerequisite did not succeed':'dependency_failed',
                            'interrupted':'interrupted','interrupted attempt':'interrupted',
                            'uncommitted artifact preserved':'uncommitted_artifact'}
                item['category']=categories.get(reason,'other') if isinstance(reason,str) else 'other'
                if item['type']=='interrupted_goal_recovered':item['category']='interrupted'
                if item['type']=='experiment_rejected':item['category']='verification_rejected'
                result.append(item)
            return result

    def context(self,allowed,tick):
        """Recall at most four historical counterexamples, then diverse recent evidence.

        Only existing C-compatible numerical context is returned. The original C
        journal verifies source identity; no failure/prose/structural-only claim is sent.
        """
        from .cognition import _context_row, shared_context
        selected=[]; seen=set()
        def add(gid):
            if gid in seen or len(selected)>=MAX_CONTEXT:
                return
            p=self._checked(gid)
            if p is None or p['status']!='verified' or p['family'] not in allowed or p['evidence_kind'] not in RECALL_KINDS:
                return
            row=self.store.db.execute('SELECT * FROM goals WHERE id=? AND created_tick<?',(gid,tick)).fetchone()
            if row is not None and (entry:=_context_row(row)) is not None:
                selected.append(entry);seen.add(gid)
        with self.store.atomic(write=False):
            self._check_registry()
            # When science is enabled, reserve one recent checked record per
            # distinct scientific domain before filling the remaining context.
            # This changes no historical record or hypothesis registry.
            science=tuple(f for f in allowed if f in SCIENCE_FAMILIES)
            if science:
                for domain in sorted({LAB_REGISTRY[f].domain for f in science}):
                    families=tuple(f for f in science if LAB_REGISTRY[f].domain==domain)
                    marks=','.join('?' for _ in families)
                    row=self.db.execute(f"SELECT goal_id FROM knowledge_records WHERE family IN ({marks}) AND status='verified' ORDER BY goal_id DESC LIMIT 1",families).fetchone()
                    if row:add(row[0])
            for h in REGISTRY:
                if (len(selected)>=4 and not science) or len(selected)>=MAX_CONTEXT:
                    break
                if science and len(selected)>=6:
                    break
                if h.family in allowed:
                    row=self.db.execute("SELECT goal_id FROM knowledge_assessments WHERE hypothesis_id=? AND verdict='counterexample' ORDER BY goal_id LIMIT 1",(h.id,)).fetchone()
                    if row:add(row[0])
            for family in allowed:
                row=self.db.execute("SELECT goal_id FROM knowledge_records WHERE family=? AND status='verified' AND json_extract(payload_json,'$.evidence_kind') IN ('finite_observation','finite_test','numerical_approximation','stochastic_estimate','simulation') ORDER BY goal_id DESC LIMIT 1",(family,)).fetchone()
                if row:add(row[0])
            for entry in shared_context(self.store):
                add(entry['goal_id'])
        return selected

    def followup(self,context,allowed):
        """Bounded one-parameter variation of recalled counterexamples, if novel."""
        from .brains import assemble
        for entry in context:
            family,p,obs=entry['family'],entry['parameters'],entry['observations']
            if family not in allowed or not any(v=='counterexample' for _,v in assess(family,p,obs)):
                continue
            key='multiplier' if family=='affine_period' else 'factor'
            for value in (1,p[key]+1,p[key]-1,p[key]+2,p[key]-2):
                if value==p[key]:continue
                q={**p,key:value}
                try:candidate=assemble(family,q)
                except ValueError:continue
                if not self.store.exists(family,q):return entry['goal_id'],candidate
        return None

    def audit(self):
        """Reconcile derived rows and indexes with sealed evidence in bounded memory."""
        try:
            self._check_registry()
            markers=self.db.execute("SELECT data_json FROM events WHERE type='knowledge_baseline'").fetchall()
            if len(markers)!=1 or json.loads(markers[0][0])!=MARKER:
                raise RuntimeError('knowledge baseline mismatch')
            for row in self.db.execute('SELECT * FROM goals ORDER BY id'):
                record=self.check_goal(row)
                if record and record['evidence_kind']=='conflicting_finite_evidence':
                    raise RuntimeError(f'verified numerical observation conflicts with independent replay at goal {row["id"]}')
            for table,source in (('knowledge_records','goals'),('knowledge_terms','knowledge_records'),('knowledge_assessments','knowledge_records')):
                col='id' if source=='goals' else 'goal_id'
                if self.db.execute(f'SELECT 1 FROM {table} k WHERE NOT EXISTS (SELECT 1 FROM {source} s WHERE s.{col}=k.goal_id) LIMIT 1').fetchone():
                    raise RuntimeError('orphan knowledge row')
            # Reconcile recall journal with the exact existing C context snapshot.
            # Cross-record mathematical consistency: exact prefix prime counts and
            # maximum gaps cannot decrease as the verified finite limit increases.
            prev=(0,0)
            for row in self.db.execute("SELECT payload_json FROM knowledge_records WHERE family='prime_gaps' AND status='verified' ORDER BY json_extract(payload_json,'$.parameters.limit')"):
                entry=json.loads(row[0])
                if entry['evidence_kind']!='finite_observation':continue
                obs=entry['observations']; pair=(obs['number_of_primes'],obs['max_gap'])
                if pair[0]<prev[0] or pair[1]<prev[1]:
                    raise RuntimeError('contradictory verified prime-prefix observations')
                prev=pair
            for row in self.db.execute("SELECT seq,tick,data_json FROM events WHERE type='knowledge_recalled' ORDER BY seq"):
                data=json.loads(row['data_json'])
                start=self.db.execute("SELECT data_json FROM events WHERE type='cognitive_started' AND tick=? AND seq<? ORDER BY seq DESC LIMIT 1",(row['tick'],row['seq'])).fetchone()
                if (start is None or set(data)!={'round','goal_ids','strategy'} or data['round']!=row['tick'] or data['strategy']!='counterexamples_then_diversity_v1' or
                    data['goal_ids']!=[e['goal_id'] for e in json.loads(start[0])['context']]):
                    raise RuntimeError('knowledge recall journal mismatch')
                for gid in data['goal_ids']:
                    source=self.db.execute('SELECT * FROM goals WHERE id=?',(gid,)).fetchone()
                    seal=self.db.execute("SELECT data_json FROM events WHERE type='state_snapshot' AND goal_id=? AND seq<? ORDER BY seq DESC LIMIT 1",(gid,row['seq'])).fetchone()
                    if (source is None or seal is None or json.loads(seal[0]) != {'table':'goals','sha256':_digest(source)} or
                        json.loads(self.db.execute('SELECT payload_json FROM knowledge_records WHERE goal_id=?',(gid,)).fetchone()[0])['evidence_kind'] not in RECALL_KINDS):
                        raise RuntimeError('knowledge was not sealed finite evidence at recall time')
            if self.db.execute("SELECT 1 FROM events WHERE type='knowledge_recalled' GROUP BY tick HAVING COUNT(*)>1 LIMIT 1").fetchone():
                raise RuntimeError('duplicate knowledge recall')
            for row in self.db.execute("SELECT tick,goal_id,data_json FROM events WHERE type='knowledge_followup'"):
                data=json.loads(row['data_json'])
                recall=self.db.execute("SELECT data_json FROM events WHERE type='knowledge_recalled' AND tick=?",(row['tick'],)).fetchone()
                finish=self.db.execute("SELECT data_json FROM events WHERE type='cognitive_finished' AND tick=?",(row['tick'],)).fetchone()
                if set(data)!={'source_goal','target_goal'} or row['goal_id']!=data['target_goal'] or not recall or not finish:
                    raise RuntimeError('missing followup provenance')
                done=json.loads(finish[0]); source_row=self.db.execute('SELECT payload_json FROM knowledge_records WHERE goal_id=?',(data['source_goal'],)).fetchone()
                source=json.loads(source_row[0]) if source_row else None
                target=self.store._checked_row('goals',self.db.execute('SELECT * FROM goals WHERE id=?',(data['target_goal'],)).fetchone())
                if (source is None or target is None or data['source_goal'] not in json.loads(recall[0])['goal_ids'] or
                    done['mode']!='procedural' or not done['goal_ids'] or done['goal_ids'][0]!=data['target_goal'] or
                    source['family']!=target['family'] or not any(v=='counterexample' for _,v in assess(source['family'],source['parameters'],source['observations']))):
                    raise RuntimeError('invalid knowledge followup')
                q=json.loads(target['parameters_json']); p=source['parameters']; key='multiplier' if source['family']=='affine_period' else 'factor'
                if set(p)!=set(q) or {k for k in p if p[k]!=q[k]}!={key}:
                    raise RuntimeError('followup is not a one-parameter variation')
            if self.db.execute("SELECT 1 FROM events WHERE type='knowledge_followup' GROUP BY tick HAVING COUNT(*)>1 LIMIT 1").fetchone():
                raise RuntimeError('duplicate knowledge followup')
        except (ValueError,TypeError,KeyError,IndexError,AttributeError,RuntimeError,sqlite3.Error) as exc:
            return False,f'knowledge audit failed: {exc}'
        n=self.db.execute('SELECT COUNT(*) FROM knowledge_records').fetchone()[0]
        return True,f'{n} knowledge records and hypothesis assessments reconciled'
