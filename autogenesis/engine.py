"""Persistent autonomous research engine; generated code runs only in a hardened container."""
from __future__ import annotations
import json
import math
import random
import time
import shutil
from collections import deque
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
from pathlib import Path
from .config import Config
from . import invention, portfolio
from .store import Store
from .scheduler import Task
from .cognition import CognitiveRuntime, recover_round
from .brains import FAMILIES
from .registry import REGISTRY, EXPANSION_FAMILIES, SCIENCE_FAMILIES, EXPANSION_PENDING_COST_LIMIT, J_FAMILIES, K_FAMILIES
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
        from .resources import ResourceTracker
        self.resources=ResourceTracker() if config.portfolio is not None else None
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
        self.store.director_discovery = config.research_director
        self.rng = random.Random(config.seed + self.store.latest_tick()*7919)
        self.generator = CandidateGenerator(self.rng)
        self.sandbox = DockerSandbox(image=config.coding_image,
                                     workspace_root=config.home/'sandbox_workspaces')
        self.sandbox_ready = self.sandbox.available() if config.enable_coding else False
        self._sandbox_checked = time.monotonic()
        ok, reason = self.store.audit()
        if not ok:
            raise RuntimeError(reason)
        self.scheduler = self.store.scheduler
        self.scheduler.recover(self.store.latest_tick()+1,time.time(),safe_to_retry=self._safe_to_retry)
        self._recover_interrupted_goals()
        recover_round(self.store)
        from .lab_synthesis import reconcile
        reconcile(self.store,self.store.latest_tick()+1)
        from .lab_evolution import recover as recover_evolution
        recover_evolution(self.store)
        self.frontier = None
        self.distributed = None
        if config.open_ended:
            from .frontier import Frontier
            self.frontier=Frontier(self.store,config)
            self.frontier.recover(exclusive_owner=True)
            if config.distributed_workers > 1 or config.distributed_config is not None:
                from .distributed import Coordinator
                self.distributed = Coordinator(self.frontier)
        self.unified_startup = None
        if config.integrated_research:
            from .unified import startup
            self.unified_startup = startup(self)
        self.cognition = CognitiveRuntime(self)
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
            batch = self.store.db.execute("SELECT id,family FROM goals WHERE status IN ('proposed','running') AND NOT EXISTS (SELECT 1 FROM tasks WHERE goal_id=goals.id) ORDER BY id LIMIT 128").fetchall()
            if not batch:
                break
            with self.store.atomic():
                for goal in batch:
                    self.store.update_goal(goal['id'],'rejected',result={'error':'interrupted','details':'Process ended before result was committed'})
                    self.store.event(self.store.latest_tick()+1,'interrupted_goal_recovered',{'family':goal['family']},goal_id=goal['id'])

    def _safe_to_retry(self, row) -> bool:
        if row['stage']=='verify':
            return True
        goal=self.store.db.execute('SELECT family FROM goals WHERE id=?',(row['goal_id'],)).fetchone()
        gid=row['goal_id']
        if goal['family']=='code_challenge':
            # A sealed source checkpoint permits replay without another model call.
            # A partial/unsealed write is preserved but never accepted or overwritten.
            folder=self.cfg.artifacts_dir/'coding'/str(gid)
            if row['checkpoint_json'] is not None:
                return True
            return not folder.exists()
        if goal['family']=='deep_research':
            root=self.cfg.artifacts_dir/'research'
            return not any((root/f'{gid}.{ext}').exists() for ext in ('json','md'))
        return True

    def _expansion_pending_cost(self):
        return sum(self.scheduler.active_family(f)*REGISTRY[f].cost for f in EXPANSION_FAMILIES+J_FAMILIES+K_FAMILIES)

    def _first_families(self,allowed):
        allowed=tuple(allowed)
        if self.cfg.portfolio is not None:return portfolio.priority(self,allowed)
        if not allowed or not any(f in SCIENCE_FAMILIES for f in self.cfg.enabled_labs):
            return allowed
        counts=self.store.counts_by_family()
        minimum=min(counts.get(f,0) for f in allowed)
        return tuple(f for f in allowed if counts.get(f,0)==minimum)

    def _families(self, *, verification=False):
        allowed=[f for f in FAMILIES if f not in ('code_challenge','deep_research')]
        if verification or self.store.count('verified')>=2 or self.cfg.research_network:
            allowed.append('deep_research')
        if self.cfg.enable_coding and (self.sandbox_ready or (not verification and self.cfg.coding_proposals_without_sandbox)):
            allowed.append('code_challenge')
        if verification:
            allowed.append(invention.FAMILY)
            allowed.extend(EXPANSION_FAMILIES)  # admitted work must remain verifiable after opt-out
            allowed.append('general_invention')
            allowed.extend(K_FAMILIES)
            if self.cfg.enable_coding and self.sandbox_ready:allowed.append('software_invention')
        else:
            allowed.extend(f for f in self.cfg.enabled_labs if self.scheduler.active_family(f)+2<=REGISTRY[f].pending_limit
                           and self._expansion_pending_cost()+2*REGISTRY[f].cost<=EXPANSION_PENDING_COST_LIMIT)
        return allowed if verification else list(portfolio.available(self,allowed))

    def _complete(self, task: str, prompt: str, tick: int) -> tuple[str | None,str]:
        if hasattr(self.router,'complete'):
            if task=='lab_proposal':
                from .fleet import CallBudget
                from .composition import normalize
                from .cognition import strict_json
                decision=self.router.complete(task,prompt,complexity=3,tick=tick,output_target=2048,
                                              validator=lambda raw:normalize(strict_json(raw)),budget=CallBudget(1))
                return decision.text,decision.provider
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

    def _run_extended_lab(self, goal_id:int, candidate:dict, tick:int, task:Task|None=None) -> dict:
        family=candidate['family']; p=candidate['parameters']
        if family=='composed_lab':
            from .lab_synthesis import authorize
            from .composition import isolated
            if task is None:raise ValueError('composition requires scheduler dispatch')
            authorize(self.store,goal_id,p)
            return {'observations':isolated(p,'discovery'),'hypothesis_supported':None,
                    'details':'Trusted bounded subprocess; independent hidden checks pending'}
        if family=='software_invention':
            from .software_invention import execute
            return {'observations':execute(p,self.sandbox),'hypothesis_supported':None,
                    'details':'Isolated discovery and frozen-source holdout; independent replication pending'}
        if family==invention.FAMILY:
            return {'observations':invention.execute_project_stage(self.store,goal_id,p),'hypothesis_supported':None,
                    'details':'Typed comparator-network research; exact cost and independent finite verification'}
        if family=='code_challenge':
            row=self.scheduler.task_for(goal_id,'execute') if task else None
            checkpoint=json.loads(row['checkpoint_json']) if row is not None and row['checkpoint_json'] else None
            if checkpoint is not None:
                digest=checkpoint['sha256']; provenance=checkpoint['origin']
                source=verify_saved_source(self.cfg.artifacts_dir,goal_id,digest,expected_origin=provenance)
                path=self.cfg.artifacts_dir/'coding'/str(goal_id)/'candidate.py'
            else:
                text,provider=self._complete('coding',code_prompt(p['challenge']),tick)
                if text is None:
                    source=SEED_SOURCES[p['challenge']]; provenance='deterministic_seed_not_model_generated'
                else:
                    source,_=parse_source(text); provenance=provider
                path,digest=persist_source(self.cfg.artifacts_dir,goal_id,source,provenance)
                if task:
                    self.scheduler.checkpoint(task,tick,{'sha256':digest,'origin':provenance})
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
        # Legacy work must not starve behind an endless stream of managed goals.
        sql="SELECT * FROM goals WHERE status='needs_verification' AND NOT EXISTS (SELECT 1 FROM tasks WHERE goal_id=goals.id)"
        if not self.sandbox_ready or not self.cfg.enable_coding:
            sql+=" AND family!='code_challenge'"
        legacy=self.store._checked_row('goals',self.store.db.execute(sql+' ORDER BY id LIMIT 1').fetchone())
        task=self.scheduler.claim('verify',tick,time.time(),families=self._families(verification=True),
                                  before_goal_id=legacy['id'] if legacy is not None else None)
        item=self.store._checked_row('goals',self.store.db.execute('SELECT * FROM goals WHERE id=?',(task.goal_id,)).fetchone()) if task else legacy
        if item is None:
            return 'deferred' if self.store.pending() is not None else None
        p = json.loads(item['parameters_json'])
        result = json.loads(item['result_json'])
        extra_evidence={}
        started=self.resources.start() if self.resources is not None else None
        try:
            if item['family']=='composed_lab':
                from .lab_synthesis import authorize
                from .composition import isolated,verify,verify_hidden
                authorize(self.store,item['id'],p)
                hidden=isolated(p,'hidden');extra_evidence['composition_hidden']=hidden
                ok=verify(p,result['observations']) and verify_hidden(p,hidden)
                reason='Independent Floyd oracle, dedicated trusted worker and hidden partition'
            elif item['family']=='software_invention':
                from .software_invention import replicate,verified
                obs=result['observations'];replication=replicate(p,obs,self.sandbox)
                ok=verified(p,obs,replication)
                extra_evidence['generalized_replication']=replication
                reason='Independent isolated software replication; finite test evidence only'
            elif item['family']=='code_challenge':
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
            with self.store.atomic():
                self.store.event(tick,'verification_deferred',
                                 {'reason':'coding sandbox unavailable'},agent_id=actor,goal_id=item['id'])
                if task and not self.scheduler.retry(task,tick,time.time(),reason='coding sandbox unavailable'):
                    return 'rejected'
            return 'deferred'
        except Exception as exc:
            ok,reason = False, f'verification exception: {type(exc).__name__}: {str(exc)[:200]}'
        finally:
            if started is not None:self.resources.observe(item['family'],'verify',started)
        status = ('evidence_checked' if item['family']=='deep_research' and ok else
                  'verified' if ok else 'rejected')
        evidence = {'valid':ok,'method':reason,'verifier_agent_id':actor,
                    'separate_implementation':item['family'] not in ('sort_benchmark','deep_research'),
                    'scientific_fact_checked':False if item['family']=='deep_research' else None}
        if item['family']=='general_invention':
            import platform
            extra_evidence['generalized_environment']={'python_version':platform.python_version(),
                'implementation':platform.python_implementation(),'compiler':platform.python_compiler(),
                'machine':platform.machine(),'system':platform.system(),'libraries':'stdlib only'}
        evidence.update(extra_evidence)
        if item['family'] in SCIENCE_FAMILIES:
            lab=REGISTRY[item['family']]
            evidence.update(method_class=lab.method_class,uncertainty_kind=lab.uncertainty_kind,empirical_validation=False)
        with self.store.atomic():
            self.store.update_goal(item['id'],status,verification=evidence)
            event_type = ('dossier_evidence_checked' if status=='evidence_checked' else 'experiment_verified' if ok else 'experiment_rejected')
            self.store.event(tick,event_type,evidence,agent_id=actor,goal_id=item['id'])
            if task:
                self.scheduler.finish(task,tick,success=ok,reason=status)
            if item['family']=='composed_lab':
                from .lab_synthesis import reconcile
                reconcile(self.store,tick)
            if ok and item['family']==invention.FAMILY:
                invention.propose_extension(self.store,item['id'],tick)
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
            if goal['family'] in SCIENCE_FAMILIES:
                lab=REGISTRY[goal['family']]
                summary={k:observation[k] for k in lab.observations if k in observation}
                lines.append(f'- **{goal["title"]}** [{lab.method_class}; {lab.uncertainty_kind}; not empirical validation] — `{json.dumps(summary,sort_keys=True)}`')
            else:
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

    def schedule_candidate(self,tick,founder,candidate,score=0.0,*,dependencies=()):
        """Schedule a validated existing laboratory goal; dependencies are verify task IDs."""
        from .brains import assemble
        if type(score) not in (int,float) or not math.isfinite(score):
            raise ValueError('candidate score must be finite')
        candidate=assemble(candidate['family'],candidate['parameters'],candidate.get('hypothesis',''))
        with self.store.atomic():
            family=candidate['family']
            if not portfolio.allowance(self,family):raise ValueError('portfolio family disabled or budget exhausted')

            if family in K_FAMILIES:raise ValueError('controlled laboratory requires scoped approval dispatch')
            if family in J_FAMILIES:
                if not self.cfg.generalized_invention:raise ValueError('generalized invention is disabled')
                if family=='software_invention' and (not self.cfg.enable_coding or not self.sandbox_ready):
                    raise ValueError('software invention requires ready isolation')
                if self.scheduler.active_family(family)+2>REGISTRY[family].pending_limit:
                    raise RuntimeError('invention pending budget exhausted')
                if self._expansion_pending_cost()+2*REGISTRY[family].cost>EXPANSION_PENDING_COST_LIMIT:
                    raise RuntimeError('global expansion cost budget exhausted')
            if family in EXPANSION_FAMILIES:
                if family not in self.cfg.enabled_labs:
                    raise ValueError('expansion laboratory is disabled')
                if self.scheduler.active_family(family)+2>REGISTRY[family].pending_limit:
                    raise RuntimeError('laboratory pending task budget exhausted')
                if self._expansion_pending_cost()+2*REGISTRY[family].cost>EXPANSION_PENDING_COST_LIMIT:
                    raise RuntimeError('expansion pending cost budget exhausted')
            if self.scheduler.active_count()+2 > self.cfg.max_pending_tasks:
                raise RuntimeError('pending task capacity reached')
            if (self.cfg.max_experiments is not None and self.store.budget_count()>=self.cfg.max_experiments) or self.store.budget_today_count()>=self.cfg.daily_experiment_limit:
                raise RuntimeError('experiment admission budget exhausted')
            goal_id=self.store.add_goal(tick,founder,candidate)
            self.store.event(tick,'intrinsic_choice',{'score':score,'basis':'novelty, information gain, estimated value, bounded cost'},agent_id=founder,goal_id=goal_id)
            self.scheduler.enqueue(goal_id,tick,max_attempts=self.cfg.task_max_attempts,dependencies=dependencies)
            return goal_id

    def _execute_task(self,task,tick):
        # Reject stale or fabricated dispatch tokens before any lab/provider I/O.
        self.scheduler._running(task)
        if task.stage!='execute':
            raise ValueError('execution requires an execute task')
        row=self.store._checked_row('goals',self.store.db.execute('SELECT * FROM goals WHERE id=?',(task.goal_id,)).fetchone())
        goal_id=task.goal_id; founder=row['agent_id']
        candidate={'family':row['family'],'parameters':json.loads(row['parameters_json']),'title':row['title']}
        started=self.resources.start() if self.resources is not None else None
        try:
            outcome=self._run_extended_lab(goal_id,candidate,tick,task)
        except (SandboxUnavailable,EvidenceUnavailable) as exc:
            if isinstance(exc,SandboxUnavailable):
                self.sandbox_ready=False
                self._sandbox_checked=time.monotonic()
            failure={'error':type(exc).__name__,'details':str(exc)[:300]}
            with self.store.atomic():
                self.store.event(tick,'experiment_blocked',failure,agent_id=founder,goal_id=goal_id)
                if self._safe_to_retry(self.scheduler.task_for(goal_id,'execute')):
                    retry=self.scheduler.retry(task,tick,time.time(),reason=type(exc).__name__)
                else:
                    self.store.update_goal(goal_id,'blocked',result=failure)
                    self.scheduler.finish(task,tick,success=False,reason='uncommitted artifact preserved')
                    retry=False
            message='experiment blocked; retry scheduled' if retry else 'experiment blocked; no unverified result accepted'
        except Exception as exc:
            failure={'error':type(exc).__name__,'details':str(exc)[:300]}
            with self.store.atomic():
                self.store.update_goal(goal_id,'rejected',result=failure)
                self.store.event(tick,'experiment_error',failure,agent_id=founder,goal_id=goal_id)
                self.scheduler.finish(task,tick,success=False,reason=type(exc).__name__)
                if candidate['family']=='composed_lab':
                    from .lab_synthesis import reconcile
                    reconcile(self.store,tick)
            message='experiment failed, recorded for future research'
        else:
            # Database errors are deliberately outside the lab exception handler.
            # Recovery must see the still-running task, not a fabricated lab failure.
            with self.store.atomic():
                self.store.update_goal(goal_id,'needs_verification',result=outcome)
                self.store.event(tick,'experiment_finished',outcome,agent_id=founder,goal_id=goal_id)
                self.scheduler.finish(task,tick,success=True)
            message='experiment complete; verification pending'
        if started is not None:self.resources.observe(candidate['family'],'execute',started)
        archivist=self.store.role_id('archivist')
        if archivist is not None and tick%5==0:
            self._report(tick,archivist)
        return CycleResult(tick,candidate['title'],message)

    def cycle(self) -> CycleResult:
        run_cycle=self._open_cycle if self.frontier is not None else self._cycle
        if self.resources is None:return run_cycle()
        started=self.resources.start()
        before=self.scheduler.active_count()
        try:return run_cycle()
        finally:self.resources.cycle(started,max(before,self.scheduler.active_count()))

    def _open_cycle(self) -> CycleResult:
        # Preserve priority for previously admitted fixed-family execution and
        # verification. New frontier work never masquerades as a v2 goal.
        if self.scheduler.active_count() or self.store.count('needs_verification'):
            legacy=self._cycle(drain_only=True)
            if not legacy.activity.startswith(('idle:','halt:','pause:')):
                return legacy
        reason=self.frontier.blocked_reason()
        tick=self.store.latest_tick()+1
        if reason in ('halt: minimum free storage reserve reached','pause: operator admission paused'):
            return CycleResult(tick,None,reason)
        order = ('laboratory', 'literature')
        if self.cfg.integrated_research:
            from .unified import auxiliary_order
            order = auxiliary_order(self.store)
        for subsystem in order:
            activity = None
            if subsystem == 'laboratory' and self.cfg.laboratory_evolution:
                from .lab_evolution import step as lab_step
                activity = lab_step(self)
            elif subsystem == 'literature' and self.cfg.literature_research:
                from .literature import step as literature_step
                activity = literature_step(self)
            if activity is not None:return CycleResult(self.store.latest_tick(),None,activity)
        if self.distributed is not None:
            states = self.distributed.batch()
            if not states:
                return CycleResult(tick,None,self.frontier.blocked_reason())
            return CycleResult(self.store.latest_tick(),None,'distributed slices: '+','.join(states))
        state=self.frontier.step()
        if state is None:
            return CycleResult(tick,None,self.frontier.blocked_reason())
        return CycleResult(self.store.latest_tick(),None,'frontier slice: '+state)

    def _cycle(self, *, drain_only=False) -> CycleResult:
        if self.cfg.cognitive:
            recover_round(self.store)
        tick=self.store.latest_tick()+1
        self._refresh_sandbox()
        paths=(self.cfg.home,self.cfg.artifacts_dir,self.cfg.reports_dir)
        if any(shutil.disk_usage(path).free < self.cfg.min_free_bytes for path in paths if path.exists()):
            return CycleResult(tick,None,'halt: minimum free storage reserve reached')
        self.scheduler.cancel_failed_dependencies(tick)
        reached_lifetime=self.cfg.max_experiments is not None and self.store.budget_count()>=self.cfg.max_experiments
        reached_daily=self.store.budget_today_count()>=self.cfg.daily_experiment_limit
        boundary=reached_lifetime or reached_daily
        if not self.store.agents():
            founder=self.store.agent('origin','generalist',tick)
        else:
            founder=int(self.store.agents()[0]['id'])
        backlog=self.store.count('needs_verification')
        if backlog>=2:
            self._birth(tick,'skeptic',founder,'two or more discoveries await independent checking')
        if self.store.count('verified')>=5:
            self._birth(tick,'archivist',founder,'enough checked observations for a synthesis')
        verifier=self.store.role_id('skeptic')
        verdict=None
        # A portfolio can exhaust every admission route without advancing the ledger tick.
        # Verify admitted work independently of new admission progress in profile mode.
        if backlog and (self.cfg.portfolio is not None or boundary or verifier is not None or tick%3==0 or self.scheduler.active_count()+2>self.cfg.max_pending_tasks or self.scheduler.active_family('composed_lab')):
            verdict=self._verify_one(tick,verifier or founder)
        if self.cfg.invention and self.cfg.enable_coding and self.sandbox_ready:
            project=invention.pending_source(self.store)
            if project is not None:
                try:
                    invention.check_source(self.store,project,self.sandbox)
                except SandboxUnavailable:
                    self.sandbox_ready=False;self._sandbox_checked=time.monotonic()
                    return CycleResult(self.store.latest_tick(),None,'invention source check deferred: sandbox unavailable')
                except ValueError:
                    return CycleResult(self.store.latest_tick(),None,'invention source check rejected')
                return CycleResult(self.store.latest_tick(),None,'invention source independently checked in sandbox')
        allowed=self._families()
        # A proposal-only capability may admit a new code candidate, but cannot
        # retry a previously saved candidate until the actual sandbox recovers.
        dispatch=[f for f in allowed if f!='code_challenge' or self.sandbox_ready]
        # Profile caps restrict admission, not execution of previously sealed goals.
        if self.cfg.portfolio is not None:
            dispatch.extend(f for f in self._families(verification=True) if f not in dispatch)
        if self.store.count('verified') and 'deep_research' not in dispatch:
            dispatch.append('deep_research')
        dispatch.append(invention.FAMILY)
        # Opt-out stops new admissions; already admitted deterministic work drains.
        dispatch.extend(f for f in EXPANSION_FAMILIES if f not in dispatch)
        dispatch.append('general_invention')
        dispatch.extend(K_FAMILIES)
        if self.cfg.enable_coding and self.sandbox_ready:dispatch.append('software_invention')
        task=self.scheduler.claim('execute',tick,time.time(),families=dispatch)
        if task:
            return self._execute_task(task,tick)
        if drain_only and not boundary:
            if verdict not in (None,'deferred'):
                return CycleResult(tick,None,f'legacy verification-only ({verdict})')
            return CycleResult(tick,None,'idle: legacy drain awaits eligible task')
        if boundary:
            if verdict not in (None,'deferred'):
                return CycleResult(tick,None,f'budget boundary: verification-only ({verdict})')
            if self.scheduler.active_count() or backlog:
                if not self.cfg.enable_coding and (self.scheduler.active_count()==self.scheduler.active_family('code_challenge')+self.scheduler.active_family('software_invention')) and not self.store.db.execute("SELECT 1 FROM goals WHERE status='needs_verification' AND family NOT IN ('code_challenge','software_invention') LIMIT 1").fetchone():
                    return CycleResult(tick,None,'halt: '+('lifetime' if reached_lifetime else 'UTC daily')+' experiment budget exhausted')
                if backlog and not self.sandbox_ready:
                    return CycleResult(tick,None,'idle: pending coding verification awaits sandbox')
                return CycleResult(tick,None,'idle: admitted tasks await capability, prerequisite or retry deadline')
            reason='lifetime experiment budget exhausted' if reached_lifetime else 'UTC daily experiment budget exhausted'
            return CycleResult(tick,None,'halt: '+reason)
        if self.scheduler.active_count()+2>self.cfg.max_pending_tasks:
            return CycleResult(tick,None,'idle: pending task capacity reached')
        # At most one proposal-only coding goal is admitted while Docker is absent.
        # Otherwise a failed dependency could consume the entire pending queue.
        if not self.sandbox_ready and self.scheduler.active_family('code_challenge'):
            allowed=[f for f in allowed if f!='code_challenge']
        if portfolio.control(self.cfg.home)['paused']:
            return CycleResult(tick,None,'pause: operator admission paused')
        if self.cfg.lab_synthesis:
            # Do not spend the remaining experiment budget on unrelated work
            # while an authorized composition's verification is pending.
            if self.scheduler.active_family('composed_lab'):
                return CycleResult(tick,None,'idle: controlled laboratory verification pending')
            from .lab_synthesis import dispatch as dispatch_composition,propose_running
            gid=dispatch_composition(self,tick,founder)
            if gid is not None:return CycleResult(tick,None,'approved controlled laboratory run admitted')
            proposal=propose_running(self,tick)
            if proposal is not None:return CycleResult(self.store.latest_tick(),None,'inert controlled laboratory proposal awaiting operator')
        special=portfolio.special_eligible(self,allowed)
        if self.cfg.invention and 'algorithm_invention' in special and (self.cfg.portfolio is not None or self.store.count()==0 or tick%3==0):
            goals=invention.admit(self,tick,founder)
            if goals:
                return CycleResult(tick,None,f'invention project admitted: {len(goals)} goals')
        if self.cfg.generalized_invention and special.intersection(J_FAMILIES):
            from .generalized import admit
            gid=admit(self,tick,founder,eligible_families=special)
            if gid is not None:return CycleResult(tick,None,'generalized invention project admitted')
        if self.cfg.research_director and tick%5!=0:
            from .director import admit
            goals=admit(self,tick,founder,allowed)
            if goals:
                return CycleResult(tick,None,f'research director admitted: {len(goals)} goals')
        if not allowed and self.cfg.portfolio is not None:
            return CycleResult(tick,None,'idle: portfolio has no eligible research admission')
        if self.cfg.cognitive:
            goals = self.cognition.admit(tick,founder,allowed)
            if goals:
                return CycleResult(tick,None,f'cognitive plan admitted: {len(goals)} goals')
            return CycleResult(tick,None,'idle: no eligible cognitive plan')
        extra=self._model_suggestion(tick,founder)
        try:
            candidate,score=self.generator.choose(self.store,extra,families=self._first_families(allowed))
        except CandidateExhausted:
            self.store.event(tick,'candidate_search_deferred',{'families':allowed},agent_id=founder)
            return CycleResult(tick,None,'idle: no novel candidate in bounded search')
        if candidate['family'] not in allowed:
            return CycleResult(tick,None,'idle: candidate capability unavailable')
        role={'code_challenge':'coder','deep_research':'researcher'}.get(candidate['family'])
        if role:
            self._birth(tick,role,founder,'new independently selected laboratory challenge')
        gid=self.schedule_candidate(tick,founder,candidate,score)
        task=self.scheduler.claim('execute',tick,time.time(),families=allowed,goal_id=gid)
        if task is None:
            return CycleResult(tick,candidate['title'],'idle: admitted task awaits capability')
        return self._execute_task(task,tick)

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
            if outcome.activity=='pause: operator admission paused' and cycles is None:
                time.sleep(2.0)
                continue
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
