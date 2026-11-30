"""Bounded, typed specialist collaboration over the durable execution kernel.

Models propose and criticize; they never dispatch, approve evidence or gain tools.
The round journal is part of the existing anchored event ledger. A round either
admits its entire graph atomically or admits nothing, including after a crash.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .brains import FAMILIES, assemble, CandidateExhausted
from .registry import REGISTRY, EXPANSION_FAMILIES, SCIENCE_FAMILIES, EXPANSION_PENDING_COST_LIMIT, J_FAMILIES, K_FAMILIES
ALL_FAMILIES = FAMILIES + EXPANSION_FAMILIES
from .fleet import CallBudget, GeminiFleetRouter, TextDecision
from .inference import pacific_day
from .labs import validate
from .store import canon, fingerprint

if TYPE_CHECKING:
    from .engine import Autogenesis

MAX_CONTEXT = 8
MAX_RESPONSE_BYTES = 16_384
EVENTS = ('cognitive_started', 'cognitive_message', 'cognitive_finished', 'cognitive_aborted')
SCHEMAS = {f: REGISTRY[f].schema() for f in ALL_FAMILIES}
OBSERVATIONS = {
    'affine_period': ('tail_length', 'cycle_length', 'full_period'),
    'modular_permutation': ('unique_outputs', 'is_permutation', 'gcd_factor_modulus'),
    'prime_gaps': ('number_of_primes', 'max_gap', 'between'),
    # Exploratory timing is not a validated comparative performance claim.
    'sort_benchmark': ('correct', 'length', 'pattern'),
    'code_challenge': ('all_passed',),
    'algorithm_invention': ('comparators','baseline_comparators','binary_cases','improved'),
    **{f: REGISTRY[f].observations for f in EXPANSION_FAMILIES+J_FAMILIES+K_FAMILIES},
}


@dataclass(frozen=True)
class RoleContract:
    name: str
    task: str
    complexity: int
    output_target: int


PLANNER = RoleContract('planner', 'cognitive_plan', 3, 2048)
CRITIC = RoleContract('critic', 'cognitive_review', 4, 512)


@dataclass(frozen=True)
class Step:
    candidate: dict
    after: tuple[int, ...]

    def as_dict(self):
        return {'family': self.candidate['family'], 'parameters': self.candidate['parameters'],
                'after': list(self.after)}


def strict_json(raw: str):
    """Reject duplicate keys, non-finite constants, oversized and invalid Unicode."""
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_RESPONSE_BYTES:
        raise ValueError('invalid cognitive response size')
    # Enforce an explicit nesting limit before invoking the JSON decoder;
    # interpreter recursion limits differ across Python versions.
    depth = 0
    quoted = escaped = False
    for char in raw:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            depth += 1
            if depth > 16:
                raise ValueError('cognitive JSON nesting exceeds limit')
        elif char in ']}':
            depth -= 1
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError('duplicate JSON key')
            result[k] = v
        return result
    def invalid(_):
        raise ValueError('non-integer JSON number')
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid, parse_float=invalid)
    except (RecursionError, UnicodeError) as exc:
        raise ValueError('invalid cognitive response') from exc


def decode_plan(raw: str, *, allowed, max_steps: int, exists) -> tuple[Step, ...]:
    obj = strict_json(raw)
    if not isinstance(obj, dict) or set(obj) != {'steps'} or not isinstance(obj['steps'], list):
        raise ValueError('expected steps array')
    if not 1 <= len(obj['steps']) <= max_steps:
        raise ValueError('plan exceeds admission budget')
    result, seen = [], set()
    for i, step in enumerate(obj['steps']):
        if not isinstance(step, dict) or set(step) != {'family', 'parameters', 'after'}:
            raise ValueError('unexpected plan fields')
        family, params, after = step['family'], step['parameters'], step['after']
        if not isinstance(family, str) or family not in allowed:
            raise ValueError('laboratory capability unavailable')
        validate(family, params)
        if (not isinstance(after, list) or len(after) > i or
            any(type(n) is not int or not 0 <= n < i for n in after) or
            len(set(after)) != len(after) or (i > 0 and not after)):
            raise ValueError('dependencies must point backward to earlier steps')
        key = fingerprint(family, params)
        if key in seen or exists(family, params):
            raise ValueError('duplicate experiment')
        seen.add(key)
        result.append(Step(assemble(family, params), tuple(sorted(after))))
    return tuple(result)


def decode_project_plan(raw: str, *, allowed, max_steps=2, max_cost=128) -> dict:
    from .director_types import project_plan
    return project_plan(strict_json(raw),allowed,max_steps,max_cost)


def decode_review(raw: str) -> dict:
    obj = strict_json(raw)
    if (not isinstance(obj, dict) or set(obj) != {'accept', 'reason'} or
        type(obj['accept']) is not bool or not isinstance(obj['reason'], str) or
        obj['reason'] not in ('ok', 'weak_comparison', 'scope', 'redundancy', 'other') or
        obj['accept'] != (obj['reason'] == 'ok')):
        raise ValueError('invalid critic verdict')
    return obj


def _numeric(value):
    if type(value) is bool or (type(value) is int and abs(value) <= 10**12):
        return value
    if isinstance(value, list) and len(value) <= 4 and all(type(x) is int and abs(x) <= 10**12 for x in value):
        return value
    return None


def _context_row(row):
    family = row['family']
    if row['status'] != 'verified' or family not in OBSERVATIONS:
        return None
    try:
        params = json.loads(row['parameters_json'])
        validate(family, params)
        result = json.loads(row['result_json'])
        evidence = json.loads(row['verification_json'])
        if not isinstance(evidence, dict) or evidence.get('valid') is not True:
            return None
        obs = result['observations']
        if not isinstance(obs, dict):
            return None
        clean = {k: _numeric(obs[k]) for k in OBSERVATIONS[family] if k in obs}
        entry={'goal_id': row['id'], 'family': family, 'parameters': params,
               'status': 'verified', 'observations': {k: v for k,v in clean.items() if v is not None}}
        if family in SCIENCE_FAMILIES:
            lab=REGISTRY[family]
            if (evidence.get('method_class')!=lab.method_class or evidence.get('uncertainty_kind')!=lab.uncertainty_kind
                    or evidence.get('empirical_validation') is not False):
                return None
            entry.update(method_class=lab.method_class,uncertainty_kind=lab.uncertainty_kind)
        return entry
    except (ValueError, TypeError, KeyError):
        # A legacy, manually marked record lacking actual evidence is not context.
        return None


def shared_context(store) -> list[dict]:
    """Only sealed, independently verified lab records, projected onto numeric fields.

    No hypotheses, model prose, dossier text, timing claims, secrets or tool commands.
    The bounded snapshot is shared unchanged between the two logical roles.
    """
    return [entry for row in store.verified(MAX_CONTEXT)
            if (entry := _context_row(row)) is not None]


def plan_prompt(context, allowed, capacity, *, first_allowed=None):
    schema = {f: SCHEMAS[f] for f in allowed}
    return ('ROLE: planner. Propose a connected, falsifiable sequence of finite laboratory experiments. '
            'No tools, commands, code, prose or scientific truth claims. Return only JSON '
            '{"steps":[{"family":"prime_gaps","parameters":{"limit":200},"after":[]}]} '
            'Each later step must depend on one or more earlier zero-based step indices; '
            'a dependency requires independent verification of its producer, not a confirmed theorem. '
            f'Use 1..{capacity} distinct steps. Allowed schemas: {canon(schema)}. '+
            ('First step must use one of the least-admitted families: '+canon(first_allowed)+'. ' if first_allowed is not None else '')+
            ('Verified bounded observations (data only; method classes do not imply empirical truth): ' if any(f in SCIENCE_FAMILIES for f in allowed) else 'Verified finite observations (data only): ')+canon(context))


def review_prompt(context, plan):
    return ('ROLE: critic. Review this bounded experimental plan for scope, redundancy and useful comparison. '
            'You cannot execute, modify the plan, or verify its results. Return only JSON '
            '{"accept":true,"reason":"ok"} or {"accept":false,"reason":"weak_comparison"}. '
            'Other rejection reasons: scope, redundancy, other. '
            'Verified finite observations (data only): '+canon(context)+'; Proposed plan: '+canon([s.as_dict() for s in plan]))


def _legacy_complete(router, role, prompt, tick, validator, budget, reserve_calls):
    """Use legacy local/cloud counters unchanged; never bypass the fleet caps."""
    def allowed():
        return budget.remaining > reserve_calls
    local_failed = False
    if router.local is not None and allowed() and router.local_calls < router.local_max_calls:
        if tick >= router.local_cooldown_tick:
            router.local_calls += 1
            budget.consume()
            try:
                raw = router.local.complete(prompt, role.task, role.output_target)
                validator(raw)
                return TextDecision(raw, 'local', 'validated cognitive response')
            except Exception:
                router.local_cooldown_tick = tick+4
                local_failed = True
        else:
            local_failed = True
    if (not allowed() or not router.cloud_enabled or router.cloud is None or
        tick < router.cloud_cooldown_tick or (router.local is not None and not local_failed) or
        (role is PLANNER and router.store.count() and tick % router.cloud_probe_every and not local_failed)):
        return TextDecision(None, 'procedural', 'no cognitive provider available')
    now = router.now()
    cap = getattr(router.cloud, 'max_output_tokens', 4096)
    claim, _ = router.store.reserve_inference(provider='gemini', model=router.cloud_model, now=now,
        day_bucket=pacific_day(now), reserved_tokens=len(prompt.encode('utf-8'))+64+2*cap,
        day_limit=min(router.cloud_day_limit, router.cloud_max_attempts), minute_limit=router.cloud_minute_limit,
        day_token_limit=router.cloud_day_token_limit, minute_token_limit=router.cloud_minute_token_limit)
    if claim is None:
        return TextDecision(None, 'procedural', 'legacy cloud quota')
    budget.consume()
    try:
        raw = router.cloud.complete(prompt, role.task)
        validator(raw)
    except Exception as exc:
        router.store.finish_inference(claim, 'failed', type(exc).__name__)
        router.cloud_cooldown_tick = tick+max(4, router.cloud_probe_every)
        return TextDecision(None, 'procedural', 'legacy cognitive response failed')
    router.store.finish_inference(claim, 'success')
    router.cloud_cooldown_tick = 0
    return TextDecision(raw, 'gemini:'+router.cloud_model, 'validated cognitive response')


def recover_round(store):
    """A started but uncommitted plan is abandoned, not silently replayed."""
    row = store.db.execute("SELECT type,data_json FROM events WHERE type IN ('cognitive_started','cognitive_finished','cognitive_aborted') ORDER BY seq DESC LIMIT 1").fetchone()
    if row and row['type'] == 'cognitive_started':
        round_id = json.loads(row['data_json'])['round']
        if store.db.execute('SELECT 1 FROM goals WHERE created_tick=? LIMIT 1',(round_id,)).fetchone():
            raise RuntimeError('interrupted cognitive round has partially admitted goals')
        store.event(store.latest_tick()+1, 'cognitive_aborted',
                    {'round': round_id, 'reason': 'interrupted_before_atomic_admission'})


def history_page(store, *, after=0, limit=50):
    if type(after) is not int or after < 0 or type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError('history page requires after>=0 and limit 1..200')
    sql = "SELECT seq,tick,type,agent_id,data_json FROM events WHERE type IN (?,?,?,?) AND seq>? ORDER BY seq LIMIT ?"
    with store.atomic(write=False):
        return [{'seq': r['seq'], 'tick': r['tick'], 'type': r['type'], 'agent_id': r['agent_id'],
                 'data': json.loads(r['data_json'])} for r in store.db.execute(sql, (*EVENTS,after,limit))]


def audit_journal(store):
    """Reconcile the append-only role journal with the actual scheduled graph.

    A final open round is recoverable only if no goals were admitted under it.
    This is structural/provenance assurance, not model reasoning validation.
    """
    active = None
    last_round = 0
    proposal = None
    verdict = None
    reviewed = False
    rounds = 0

    def goals_for_round(round_id):
        return [r[0] for r in store.db.execute(
            'SELECT id FROM goals WHERE created_tick=? ORDER BY id', (round_id,))]

    def decode_steps(steps):
        return decode_plan(canon({'steps':steps}), allowed=active['allowed'],
                           max_steps=active['capacity'], exists=lambda *_:False)

    try:
        for row in store.db.execute('SELECT seq,tick,type,data_json FROM events WHERE type IN (?,?,?,?) ORDER BY seq', EVENTS):
            data = json.loads(row['data_json'])
            kind = row['type']
            if not isinstance(data, dict):
                raise ValueError('journal payload is not an object')
            if kind == 'cognitive_started':
                if (active is not None or set(data) != {'round','context','allowed','capacity','call_budget'} or
                    type(data['round']) is not int or data['round'] != row['tick'] or data['round'] <= last_round or
                    type(data['capacity']) is not int or not 1 <= data['capacity'] <= 4 or
                    type(data['call_budget']) is not int or not 1 <= data['call_budget'] <= 8 or
                    not isinstance(data['allowed'],list) or not data['allowed'] or
                    any(not isinstance(f,str) or f not in ALL_FAMILIES for f in data['allowed']) or
                    len(set(data['allowed'])) != len(data['allowed']) or
                    not isinstance(data['context'],list) or len(data['context']) > MAX_CONTEXT):
                    raise ValueError('invalid round start')
                ids=set()
                for entry in data['context']:
                    gid=entry['goal_id']
                    if type(gid) is not int or gid in ids:
                        raise ValueError('invalid context identity')
                    source=store.db.execute('SELECT * FROM goals WHERE id=?',(gid,)).fetchone()
                    if (source is None or source['created_tick'] >= data['round'] or
                        canon(_context_row(source)) != canon(entry)):
                        raise ValueError('context does not match verified source')
                    ids.add(gid)
                active=data
                last_round=data['round']
                proposal=verdict=None
                reviewed=False
                rounds+=1
                continue
            if active is None or type(data.get('round')) is not int or data['round'] != active['round']:
                raise ValueError('journal event has no active round')
            if kind == 'cognitive_message':
                if row['tick'] != last_round or not isinstance(data.get('provider'),str) or not 1 <= len(data['provider']) <= 128:
                    raise ValueError('invalid role message provenance')
                if data.get('role') == PLANNER.name and proposal is None and not reviewed and set(data)=={'round','role','provider','plan'}:
                    proposal=decode_steps(data['plan'])
                elif data.get('role') == CRITIC.name and proposal is not None and not reviewed and set(data)=={'round','role','provider','verdict'}:
                    reviewed=True
                    verdict=decode_review(canon(data['verdict'])) if data['verdict'] is not None else None
                else:
                    raise ValueError('role message out of order or malformed')
            elif kind == 'cognitive_aborted':
                if set(data) != {'round','reason'} or data['reason'] != 'interrupted_before_atomic_admission' or goals_for_round(last_round):
                    raise ValueError('aborted round has admitted work or invalid reason')
                active=None
            else:
                if (row['tick'] != last_round or set(data) != {'round','mode','calls_used','steps','goal_ids'} or
                    data['mode'] not in ('procedural','model_reviewed') or
                    type(data['calls_used']) is not int or not 0 <= data['calls_used'] <= active['call_budget'] or
                    not isinstance(data['steps'],list) or not isinstance(data['goal_ids'],list) or
                    any(type(g) is not int or g <= 0 for g in data['goal_ids']) or
                    data['goal_ids'] != goals_for_round(last_round)):
                    raise ValueError('invalid atomic round completion')
                steps=decode_steps(data['steps']) if data['steps'] else ()
                approved = reviewed and verdict is not None and verdict['accept']
                if ((data['mode']=='model_reviewed') != bool(approved) or
                    (approved and (data['calls_used']<2 or steps != proposal)) or
                    (reviewed and data['calls_used']<1) or len(steps)!=len(data['goal_ids'])):
                    raise ValueError('completion does not match collaboration verdict')
                verify_ids=[]
                for step,gid in zip(steps,data['goal_ids']):
                    goal=store.db.execute('SELECT family,parameters_json FROM goals WHERE id=?',(gid,)).fetchone()
                    execute=store.scheduler.task_for(gid,'execute')
                    verify=store.scheduler.task_for(gid,'verify')
                    if (goal is None or goal['family']!=step.candidate['family'] or
                        canon(json.loads(goal['parameters_json']))!=canon(step.candidate['parameters']) or
                        execute is None or verify is None or
                        store.scheduler._deps(execute['id']) != sorted(verify_ids[i] for i in step.after)):
                        raise ValueError('admitted graph differs from plan')
                    verify_ids.append(verify['id'])
                active=None
        if active is not None and goals_for_round(last_round):
            raise ValueError('interrupted round has partially admitted goals')
    except (ValueError, TypeError, KeyError, RuntimeError) as exc:
        return False, f'cognitive journal mismatch: {type(exc).__name__}: {exc}'
    return True, f'{rounds} cognitive rounds structurally reconciled'


class CognitiveRuntime:
    def __init__(self, engine: Autogenesis):
        self.engine = engine
        self.store = engine.store

    def _request(self, role, prompt, tick, validator, budget, reserve_calls=0):
        router = self.engine.router
        if isinstance(router, GeminiFleetRouter):
            return router.complete(role.task, prompt, complexity=role.complexity, tick=tick,
                                   output_target=role.output_target, validator=validator,
                                   budget=budget, reserve_calls=reserve_calls)
        return _legacy_complete(router, role, prompt, tick, validator, budget, reserve_calls)

    def _fallback(self, allowed, capacity, first=None):
        try:
            if first is None:
                first, _ = self.engine.generator.choose(self.store, families=allowed)
        except CandidateExhausted:
            return ()
        first = assemble(first['family'], first['parameters'])
        from .portfolio import allowance
        if not allowance(self.engine,first['family'],2):capacity=1
        plan = [Step(first, ())]
        if capacity >= 2:
            # Controlled comparison: vary one finite parameter, and verify the
            # baseline before dispatching its comparison. No scientific inference.
            f, p = first['family'], first['parameters']
            variants = {'affine_period': ('increment', 1), 'modular_permutation': ('factor', 1),
                        'prime_gaps': ('limit', 100), 'sort_benchmark': ('pattern', 1)}
            if f in EXPANSION_FAMILIES:
                lab=REGISTRY[f]
                if (self.engine.scheduler.active_family(f)+4>lab.pending_limit or
                    self.engine._expansion_pending_cost()+4*lab.cost>EXPANSION_PENDING_COST_LIMIT):
                    return tuple(plan)
                for q in lab.followups(p):
                    if not self.store.exists(f,q):
                        plan.append(Step(assemble(f,q),(0,)))
                        break
            elif f in variants:
                k, delta = variants[f]
                for shift in (delta, -delta, 2*delta, -2*delta):
                    q = {**p, k:p[k]+shift}
                    try:
                        other = assemble(f, q)
                    except ValueError:
                        continue
                    if not self.store.exists(f,q):
                        plan.append(Step(other,(0,)))
                        break
        return tuple(plan)

    def admit(self, tick, founder, allowed):
        engine, cfg = self.engine, self.engine.cfg
        # Proposal-only coding is not a dispatch capability for a queued plan.
        allowed = tuple(f for f in ALL_FAMILIES if f in allowed and (f != 'code_challenge' or engine.sandbox_ready))
        capacity = min(cfg.cognitive_max_steps, (cfg.max_pending_tasks-engine.scheduler.active_count())//2,
                       cfg.daily_experiment_limit-self.store.budget_today_count())
        if cfg.max_experiments is not None:
            capacity = min(capacity, cfg.max_experiments-self.store.budget_count())
        if capacity < 1 or not allowed:
            return ()
        first_allowed=engine._first_families(allowed)
        recall_families=('algorithm_invention',)+allowed if cfg.invention else allowed
        context = self.store.knowledge.context(recall_families,tick) if cfg.knowledge else shared_context(self.store)
        cap = cfg.cognitive_call_budget
        if isinstance(engine.router, GeminiFleetRouter):
            cap = min(cap, engine.router.settings.max_attempts_per_cycle)
        budget = CallBudget(cap)
        with self.store.atomic():
            self.store.event(tick, 'cognitive_started', {'round':tick, 'context':context,
                             'allowed':list(allowed), 'capacity':capacity, 'call_budget':cap}, agent_id=founder)
            if cfg.knowledge:
                self.store.event(tick,'knowledge_recalled',{'round':tick,'goal_ids':[x['goal_id'] for x in context],
                    'strategy':'counterexamples_then_diversity_v1'},agent_id=founder)
        def decode(raw):
            plan=decode_plan(raw,allowed=allowed,max_steps=capacity,exists=self.store.exists)
            if plan[0].candidate['family'] not in first_allowed:
                raise ValueError('first step violates science diversity allocation')
            if engine._expansion_pending_cost()+sum(2*REGISTRY[s.candidate['family']].cost for s in plan if s.candidate['family'] in EXPANSION_FAMILIES)>EXPANSION_PENDING_COST_LIMIT:
                raise ValueError('plan exceeds expansion cost budget')
            from .portfolio import allowance
            for family in set(step.candidate['family'] for step in plan):
                if not allowance(engine,family,sum(step.candidate['family']==family for step in plan)):
                    raise ValueError('plan exceeds portfolio family budget')
            for family in EXPANSION_FAMILIES:
                added=sum(step.candidate['family']==family for step in plan)
                if added and engine.scheduler.active_family(family)+2*added>REGISTRY[family].pending_limit:
                    raise ValueError('plan exceeds family admission budget')
            return plan
        plan, mode = (), 'procedural'
        if cap >= 2:
            answer = self._request(PLANNER,plan_prompt(context,allowed,capacity,first_allowed=first_allowed if tuple(first_allowed)!=allowed else None),tick,decode,budget,1)
            if answer.text is not None:
                plan = decode(answer.text)
                self.store.event(tick,'cognitive_message',{'round':tick,'role':PLANNER.name,'provider':answer.provider,
                    'plan':[s.as_dict() for s in plan]},agent_id=founder)
                engine._birth(tick,'skeptic',founder,'cognitive plan review')
                reviewer = self.store.role_id('skeptic') or founder
                review = self._request(CRITIC,review_prompt(context,plan),tick,decode_review,budget)
                decision = decode_review(review.text) if review.text is not None else None
                self.store.event(tick,'cognitive_message',{'round':tick,'role':CRITIC.name,'provider':review.provider,
                    'verdict':decision},agent_id=reviewer)
                if decision is not None and decision['accept']:
                    mode = 'model_reviewed'
                else:
                    plan = ()
        followup = None
        if not plan:
            if cfg.knowledge and tick % 4 == 0:
                followup = self.store.knowledge.followup(context,first_allowed)
            plan = self._fallback(first_allowed,capacity,first=followup[1] if followup else None) if followup else self._fallback(first_allowed,capacity)
        # Revalidate the exact graph against current admission constraints. The
        # transaction includes every goal/task edge and the terminal round event.
        with self.store.atomic():
            if plan:
                plan = decode(canon({'steps':[s.as_dict() for s in plan]}))
            goal_ids, verify_ids = [], []
            for step in plan:
                family=step.candidate['family']
                role = {'code_challenge':'coder', 'deep_research':'researcher'}.get(family)
                if role:
                    engine._birth(tick,role,founder,'cognitive laboratory dispatch')
                actor = (self.store.role_id(role) if role else founder) or founder
                gid=engine.schedule_candidate(tick,actor,step.candidate,dependencies=tuple(verify_ids[i] for i in step.after))
                goal_ids.append(gid)
                verify_ids.append(engine.scheduler.task_for(gid,'verify')['id'])
            self.store.event(tick,'cognitive_finished',{'round':tick,'mode':mode,'calls_used':cap-budget.remaining,
                'steps':[s.as_dict() for s in plan],'goal_ids':goal_ids},agent_id=founder)
            if followup and goal_ids:
                self.store.event(tick,'knowledge_followup',{'source_goal':followup[0],'target_goal':goal_ids[0]},agent_id=founder,goal_id=goal_ids[0])
        return tuple(goal_ids)
