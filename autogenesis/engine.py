"""Persistent autonomous research engine; generated code runs only in a hardened container."""
from __future__ import annotations
import json
import random
import time
import shutil
from collections import deque
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
from pathlib import Path
from .config import Config
from .store import Store
from .habitat import exclusive_habitat
from .brains import CandidateGenerator, OllamaBrain, CandidateExhausted
from .inference import HybridRouter, build_cloud_client
from .fleet import GeminiFleetRouter, FleetSettings
from .labs import run as run_lab, independently_verify
from .coding import (DockerSandbox, SandboxUnavailable, CodeRejected, SEED_SOURCES,
                     code_prompt, parse_source, evaluate, persist_source, verify_saved_source)
from .research import (EvidenceUnavailable, local_sources, openalex_sources, prompt as research_prompt,
                       create_dossier, save_dossier, verify_dossier)


@dataclass(frozen=True)
class CycleResult:
    tick: int
    goal: str | None
    activity: str


class Autogenesis:
    def __init__(self, config: Config):
        self.cfg = config
        # The separate SQLite lock is released by the OS even after a crash.
        self._owner = exclusive_habitat(config.home)
        self._owner.__enter__()
        try:
            self._initialize(config)
        except BaseException:
            if hasattr(self,'store'):
                self.store.close()
            self._owner.__exit__(None,None,None)
            raise

    def _initialize(self, config: Config):
        self.store = Store(config.db_path)
        self.rng = random.Random(config.seed + self.store.latest_tick()*7919)
        self.generator = CandidateGenerator(self.rng)
        self.sandbox = DockerSandbox(image=config.coding_image,
                                     workspace_root=config.home/'sandbox_workspaces')
        self.sandbox_ready = self.sandbox.available() if config.enable_coding else False
        self._sandbox_checked = time.monotonic()
        ok, reason = self.store.audit()
        if not ok:
            raise RuntimeError(reason)
        self._recover_interrupted_goals()
        local = OllamaBrain(config.llm_model,config.llm_url) if config.llm_model else None
        if config.fleet_config_path is not None:
            settings=FleetSettings.load(config.fleet_config_path)
            self.router=GeminiFleetRouter(self.store,settings,local=local,
                                          local_max_calls=config.max_llm_calls)
        else:
            cloud = build_cloud_client(enabled=bool(config.gemini_model),
                                       confirmed_free=config.gemini_confirmed_free_tier,
                                       model=config.gemini_model or '')
            self.router = HybridRouter(self.store,local=local,cloud=cloud,
                                       cloud_enabled=bool(cloud),cloud_model=config.gemini_model or '',
                                       cloud_day_limit=config.gemini_day_limit,
                                       cloud_minute_limit=config.gemini_minute_limit,
                                       cloud_day_token_limit=config.gemini_day_token_limit,
                                       cloud_minute_token_limit=config.gemini_minute_token_limit,
                                       cloud_probe_every=config.gemini_probe_every,
                                       local_max_calls=config.max_llm_calls)

    def close(self) -> None:
        try:
            self.store.close()
        finally:
            self._owner.__exit__(None,None,None)

    def _refresh_sandbox(self):
        if self.cfg.enable_coding and time.monotonic()-self._sandbox_checked >= 30:
            self.sandbox_ready = self.sandbox.available()
            self._sandbox_checked = time.monotonic()

    def _recover_interrupted_goals(self) -> None:
        # An interrupted execution cannot silently become verified on restart.
        while True:
            batch = self.store.db.execute("SELECT id,family FROM goals WHERE status IN ('proposed','running') ORDER BY id LIMIT 128").fetchall()
            if not batch:
                break
            with self.store.atomic():
                for goal in batch:
                    self.store.update_goal(goal['id'],'rejected',result={'error':'interrupted','details':'Process ended before result was committed'})
                    self.store.event(self.store.latest_tick()+1,'interrupted_goal_recovered',{'family':goal['family']},goal_id=goal['id'])

    def _complete(self, task: str, prompt: str, tick: int) -> tuple[str | None,str]:
        if hasattr(self.router,'complete'):
            target=6144 if task=='coding' else 8192
            decision=self.router.complete(task,prompt,complexity=4 if task=='coding' else 5,
                                          tick=tick,output_target=target)
            return decision.text,decision.provider
        # Legacy single-model router can be used for goal ideation; task-specific
        # generation requires the fleet or an explicitly configured local model.
        if self.router.local is not None and self.router.local_calls < self.router.local_max_calls and tick >= self.router.local_cooldown_tick:
            self.router.local_calls += 1
            try:
                return self.router.local.complete(prompt,task), 'local'
            except Exception:
                self.router.local_cooldown_tick = tick+4
        return None,'seed_or_offline'

    def _run_extended_lab(self, goal_id:int, candidate:dict, tick:int) -> dict:
        family=candidate['family']; p=candidate['parameters']
        if family=='code_challenge':
            text,provider=self._complete('coding',code_prompt(p['challenge']),tick)
            if text is None:
                source=SEED_SOURCES[p['challenge']]; provenance='deterministic_seed_not_model_generated'
            else:
                source,_=parse_source(text); provenance=provider
            path,digest=persist_source(self.cfg.artifacts_dir,goal_id,source,provenance)
            if not self.sandbox_ready:
                raise SandboxUnavailable('code preserved but Docker sandbox image unavailable')
            first=evaluate(source,p['challenge'],p['seed'],self.sandbox)
            return {'observations':{**first,'source_sha256':digest,
                          'artifact_path':str(path.relative_to(self.cfg.home)),
                          'source_origin':provenance},
                    'hypothesis_supported':first['all_passed'],
                    'details':'Hidden oracle cases in hardened, network-disabled Docker; second batch pending'}
        if family=='deep_research':
            sources=local_sources(self.store)
            if self.cfg.research_network:
                permitted,reason=self.store.reserve_external_lookup('openalex',time.time(),
                                 day_limit=self.cfg.research_daily_lookups)
                try:
                    if permitted:
                        sources.extend(openalex_sources(p['topic']))
                    else:
                        raise EvidenceUnavailable('external research quota '+reason)
                except EvidenceUnavailable as exc:
                    self.store.event(tick,'external_reference_unavailable',
                                     {'reason':str(exc)[:150]},goal_id=goal_id)
            if not sources:
                raise EvidenceUnavailable('not enough independently checked evidence yet')
            text,provider=self._complete('deep_research',research_prompt(p['topic'],sources),tick)
            dossier=create_dossier(p['topic'],sources,text)
            path,digest=save_dossier(self.cfg.artifacts_dir,goal_id,dossier)
            return {'observations':{'source_count':len(sources),
                      'citation_count':sum(len(c['source_ids']) for c in dossier['synthesis']['claims']),
                      'artifact_sha256':digest,
                      'artifact_path':str(path.relative_to(self.cfg.home)),
                      'generator':dossier['generator'], 'model_provider':provider,
                      'scientific_fact_checked':False},
                    'hypothesis_supported':None,
                    'details':'Evidence catalogue and claim IDs; only structural checks, NOT scientific fact verification'}
        return run_lab(family,p).as_dict()


    def _birth(self, tick: int, role: str, parent: int, reason: str) -> int | None:
        if self.store.has_role(role) or len(self.store.agents()) >= self.cfg.max_agents:
            return None
        with self.store.atomic():
            aid = self.store.agent(f'{role}-{tick}',role,tick,parent)
            self.store.event(tick,'specialization_emerged',{'role':role,'why':reason},agent_id=aid)
            return aid

    def _verify_one(self, tick: int, actor: int) -> str | None:
        item = self.store.pending(skip_coding=not self.sandbox_ready)
        if item is None:
            return 'deferred' if self.store.pending() is not None else None
        p = json.loads(item['parameters_json'])
        result = json.loads(item['result_json'])
        try:
            if item['family']=='code_challenge':
                source=verify_saved_source(self.cfg.artifacts_dir,item['id'],
                                           result['observations']['source_sha256'],
                                           expected_origin=result['observations']['source_origin'])
                evidence=evaluate(source,p['challenge'],p['seed'],self.sandbox,independent=True)
                ok=(evidence['all_passed'] is True and result['observations']['all_passed'] is True)
                reason='Second independently generated hidden test batch in Docker: '+str(evidence)
            elif item['family']=='deep_research':
                ok,reason=verify_dossier(self.cfg.artifacts_dir,item['id'],
                                  result['observations']['artifact_sha256'],self.store)
            else:
                ok,reason = independently_verify(item['family'],p,result['observations'])
        except SandboxUnavailable as exc:
            self.sandbox_ready = False
            self._sandbox_checked = time.monotonic()
            self.store.event(tick,'verification_deferred',
                             {'reason':'coding sandbox unavailable'},agent_id=actor,goal_id=item['id'])
            return 'deferred'
        except Exception as exc:
            ok,reason = False, f'verification exception: {type(exc).__name__}: {str(exc)[:200]}'
        status = ('evidence_checked' if item['family']=='deep_research' and ok else
                  'verified' if ok else 'rejected')
        evidence = {'valid':ok,'method':reason,'verifier_agent_id':actor,
                    'separate_implementation':item['family'] not in ('sort_benchmark','deep_research'),
                    'scientific_fact_checked':False if item['family']=='deep_research' else None}
        with self.store.atomic():
            self.store.update_goal(item['id'],status,verification=evidence)
            event_type = ('dossier_evidence_checked' if status=='evidence_checked' else 'experiment_verified' if ok else 'experiment_rejected')
            self.store.event(tick,event_type,evidence,agent_id=actor,goal_id=item['id'])
        return status

    def _report(self, tick: int, actor: int) -> None:
        self.cfg.reports_dir.mkdir(parents=True,exist_ok=True)
        verified = self.store.verified(30)
        lines = ['# AUTOGENESIS — autonomous research digest','',
                 f'Report generated at internal cycle {tick}.',
                 f'Independently checked computational experiments: {self.store.count("verified")}.',
                 f'Evidence-catalogue-checked research dossiers (NOT fact-checked): {self.store.count("evidence_checked")}.',
                 '', 'These are bounded computational observations, **not novel mathematical discoveries**. ',
                 '']
        for goal in verified:
            observation = json.loads(goal['result_json'])['observations']
            lines.extend([f'- **{goal["title"]}** — `{json.dumps(observation, sort_keys=True)}`'])
        dest = self.cfg.reports_dir/'latest.md'
        tmp = dest.with_suffix('.tmp')
        tmp.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        tmp.replace(dest)
        self.store.event(tick,'archive_written',{'relative_path':'reports/latest.md',
                     'number_of_findings':len(verified)},agent_id=actor)

    def _model_suggestion(self, tick: int, creator: int) -> dict | None:
        decision = self.router.propose(self.store.latest(6),tick)
        if decision.goal is None:
            # Log relevant fallbacks only; an offline default produces no calls.
            if decision.reason not in ('offline_default','local_call_cap','cloud_probe_not_due'):
                self.store.event(tick,'model_idea_unavailable',{
                    'provider':decision.provider,'reason':decision.reason},agent_id=creator)
            return None
        idea = decision.goal
        self.store.event(tick,'model_proposal_validated',{
            'provider':decision.provider,'family':idea['family'],
            'parameters':idea['parameters']},agent_id=creator)
        return idea

    def cycle(self) -> CycleResult:
        tick = self.store.latest_tick()+1
        self._refresh_sandbox()
        paths = (self.cfg.home,self.cfg.artifacts_dir,self.cfg.reports_dir)
        if any(shutil.disk_usage(path).free < self.cfg.min_free_bytes for path in paths if path.exists()):
            return CycleResult(tick,None,'halt: minimum free storage reserve reached')
        reached_lifetime = self.cfg.max_experiments is not None and self.store.count() >= self.cfg.max_experiments
        reached_daily = self.store.today_count() >= self.cfg.daily_experiment_limit
        if reached_lifetime or reached_daily:
            # Spending more experiment budget is forbidden, but previously completed
            # experiments still deserve verification before the process halts.
            backlog = self.store.count('needs_verification')
            if backlog:
                founder = int(self.store.agents()[0]['id'])
                if backlog >= 2:
                    self._birth(tick,'skeptic',founder,'drain unverified findings at budget boundary')
                actor = self.store.role_id('skeptic') or founder
                verdict = self._verify_one(tick,actor)
                if verdict=='deferred':
                    if reached_lifetime:
                        return CycleResult(tick,None,'halt: coding sandbox unavailable for verification')
                    if self.cfg.enable_coding:
                        return CycleResult(tick,None,'idle: pending coding verification awaits sandbox')
                    return CycleResult(tick,None,'halt: UTC daily experiment budget exhausted')
                return CycleResult(tick,None,f'budget boundary: verification-only ({verdict})')
            reason = ('lifetime experiment budget exhausted' if reached_lifetime
                      else 'UTC daily experiment budget exhausted')
            return CycleResult(tick,None,'halt: '+reason)
        if not self.store.agents():
            founder = self.store.agent('origin','generalist',tick)
        else:
            founder = int(self.store.agents()[0]['id'])

        # Specialization emerges from accumulated work, not a fixed tick schedule.
        backlog = self.store.count('needs_verification')
        if backlog >= 2:
            self._birth(tick,'skeptic',founder,'two or more discoveries await independent checking')
        if self.store.count('verified') >= 5:
            self._birth(tick,'archivist',founder,'enough checked observations for a synthesis')

        verifier = self.store.role_id('skeptic')
        if verifier is not None:
            self._verify_one(tick,verifier)
        elif backlog and tick%3==0:
            self._verify_one(tick,founder)

        extra = self._model_suggestion(tick,founder)
        allowed=['affine_period','modular_permutation','prime_gaps','sort_benchmark']
        if self.cfg.enable_coding and (self.sandbox_ready or self.cfg.coding_proposals_without_sandbox):
            allowed.append('code_challenge')
        if self.store.count('verified')>=2 or self.cfg.research_network:
            allowed.append('deep_research')
        try:
            candidate,score = self.generator.choose(self.store,extra,families=allowed)
        except CandidateExhausted:
            self.store.event(tick,'candidate_search_deferred',{'families':allowed},agent_id=founder)
            return CycleResult(tick,None,'idle: no novel candidate in bounded search')
        role={'code_challenge':'coder','deep_research':'researcher'}.get(candidate['family'])
        if role:self._birth(tick,role,founder,'new independently selected laboratory challenge')
        with self.store.atomic():
            goal_id = self.store.add_goal(tick,founder,candidate)
            self.store.event(tick,'intrinsic_choice',{'score':score,'basis':'novelty, information gain, estimated value, bounded cost'},agent_id=founder,goal_id=goal_id)
            self.store.update_goal(goal_id,'running')
        try:
            outcome = self._run_extended_lab(goal_id,candidate,tick)
            with self.store.atomic():
                self.store.update_goal(goal_id,'needs_verification',result=outcome)
                self.store.event(tick,'experiment_finished',outcome,agent_id=founder,goal_id=goal_id)
            message = 'experiment complete; verification pending'
        except (SandboxUnavailable,EvidenceUnavailable) as exc:
            if isinstance(exc,SandboxUnavailable):
                self.sandbox_ready = False
                self._sandbox_checked = time.monotonic()
            failure={'error':type(exc).__name__,'details':str(exc)[:300]}
            with self.store.atomic():
                self.store.update_goal(goal_id,'blocked',result=failure)
                self.store.event(tick,'experiment_blocked',failure,agent_id=founder,goal_id=goal_id)
            message='experiment blocked; no unverified result accepted'
        except Exception as exc:
            failure = {'error':type(exc).__name__,'details':str(exc)[:300]}
            with self.store.atomic():
                self.store.update_goal(goal_id,'rejected',result=failure)
                self.store.event(tick,'experiment_error',failure,agent_id=founder,goal_id=goal_id)
            message = 'experiment failed, recorded for future research'

        archivist = self.store.role_id('archivist')
        if archivist is not None and tick%5==0:
            self._report(tick,archivist)
        return CycleResult(tick,candidate['title'],message)

    def run(self, cycles: int | None = 10) -> list[CycleResult]:
        if cycles is not None and cycles < 1:
            raise ValueError('cycles must be >= 1')
        history = deque(maxlen=256) if cycles is None else []
        while cycles is None or len(history) < cycles:
            outcome = self.cycle()
            history.append(outcome)
            print(f'[cycle {outcome.tick}] {outcome.activity}: {outcome.goal or ""}',flush=True)
            if outcome.activity == 'halt: UTC daily experiment budget exhausted' and cycles is None:
                # In always-on mode, a daily quota is a pause until the next UTC day,
                # not a request to abandon self-directed work permanently.
                now = datetime.now(timezone.utc)
                tomorrow = datetime.combine(now.date()+timedelta(days=1),
                                             datetime.min.time(),tzinfo=timezone.utc)
                time.sleep(max(1.0,(tomorrow-now).total_seconds()))
                continue
            if outcome.activity == 'halt: coding sandbox unavailable for verification' and cycles is None and self.cfg.enable_coding:
                time.sleep(max(30.0,self.cfg.interval_seconds))
                continue
            if outcome.activity.startswith('halt:'):
                break
            if outcome.activity.startswith('idle:') and cycles is None:
                time.sleep(max(30.0 if 'sandbox' in outcome.activity else 1.0,self.cfg.interval_seconds))
            elif (cycles is None or len(history)<cycles) and self.cfg.interval_seconds:
                time.sleep(self.cfg.interval_seconds)
        return list(history)

    def write_report(self) -> Path:
        archivist = self.store.role_id('archivist')
        actor = archivist or (int(self.store.agents()[0]['id']) if self.store.agents() else None)
        if actor is None:
            self.store.agent('origin','generalist',self.store.latest_tick()+1)
            actor = self.store.role_id('generalist')
        self._report(self.store.latest_tick()+1,actor)
        return self.cfg.reports_dir/'latest.md'
