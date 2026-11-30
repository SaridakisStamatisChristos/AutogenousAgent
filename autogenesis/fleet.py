"""Gemini fleet: automatic, evidence-informed model selection + persistent caps.

No unsandboxed tool calls, no financial instruments, no automatic paid-tier access.
Quota management is a conservative local guard, not Google's authoritative billing data.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from dataclasses import dataclass
from collections import OrderedDict
from pathlib import Path
from typing import Callable, Any

from .inference import GeminiBrain, ModelFailure, ModelHTTPError, ModelDecision, pacific_day, research_prompt
from .limits import assert_output_limit

VALID_MODEL = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}$')
VALID_ID = re.compile(r'^[a-zA-Z0-9._-]{1,80}$')


@dataclass(frozen=True)
class ModelProfile:
    id: str
    rpm: int
    tpm: int
    rpd: int
    quality: int
    enabled: bool = True
    max_output_tokens: int = 8192
    priority: float = 0.0

    @classmethod
    def from_dict(cls, data: dict) -> 'ModelProfile':
        if not isinstance(data, dict) or not isinstance(data.get('enabled',True), bool):
            raise ValueError('invalid model profile')
        if not isinstance(data.get('id'),str) or not VALID_MODEL.fullmatch(data['id']):
            raise ValueError('invalid model id')
        for key in ('rpm','tpm','rpd','quality','max_output_tokens'):
            val = data.get(key,8192 if key == 'max_output_tokens' else None)
            if type(val) is not int or val < 1:
                raise ValueError(f'{data["id"]}: {key} must be a positive integer')
        if not 1 <= data['quality'] <= 5:
            raise ValueError('quality must be 1 through 5')
        assert_output_limit(data['id'], data.get('max_output_tokens',8192))
        priority = data.get('priority',0.0)
        if not isinstance(priority, (float, int)) or isinstance(priority,bool) or not math.isfinite(priority) or not -2 <= priority <= 2:
            raise ValueError('priority must be between -2 and 2')
        return cls(id=data['id'],rpm=data['rpm'],tpm=data['tpm'],rpd=data['rpd'],
                   quality=data['quality'],enabled=data.get('enabled',True),
                   max_output_tokens=data.get('max_output_tokens',8192),priority=float(priority))


@dataclass(frozen=True)
class FleetSettings:
    project: str
    enabled: bool
    free_tier_confirmed: bool
    routing: str
    policy: str
    safety_fraction: float
    project_rpm: int
    project_tpm: int
    project_output_tpm: int
    project_rpd: int
    max_attempts_per_cycle: int
    api_key_env: str
    models: tuple[ModelProfile,...]
    task_output_tokens: dict[str,int]

    @classmethod
    def load(cls,path:Path) -> 'FleetSettings':
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data,dict) or data.get('schema_version') != 1:
            raise ValueError('unsupported model config schema_version')
        if not isinstance(data.get('enabled'),bool) or not isinstance(data.get('free_tier_confirmed'),bool):
            raise ValueError('enabled and free_tier_confirmed must be booleans')
        project=data.get('project','default')
        if not isinstance(project,str) or not VALID_ID.fullmatch(project):
            raise ValueError('project must be a stable alphanumeric identifier')
        routing=data.get('routing','gemini_first')
        policy=data.get('policy','balanced')
        if routing not in ('gemini_first','local_first') or policy not in ('balanced','quality','conserve'):
            raise ValueError('invalid routing or policy')
        fraction=data.get('safety_fraction',0.9)
        if not isinstance(fraction,(int,float)) or isinstance(fraction,bool) or not 0.05 <= fraction <= 1:
            raise ValueError('safety_fraction must be within 0.05..1.0')
        for key in ('project_rpm','project_tpm','project_rpd','max_attempts_per_cycle'):
            if type(data.get(key)) is not int or data[key] < 1:
                raise ValueError(f'{key} must be a positive integer')
        if type(data.get('project_output_tpm',262144)) is not int or data.get('project_output_tpm',262144) < 1:
            raise ValueError('project_output_tpm must be a positive integer')
        if data['max_attempts_per_cycle'] > 4:
            raise ValueError('max_attempts_per_cycle may not exceed 4')
        env=data.get('api_key_env','GEMINI_API_KEY')
        if not isinstance(env,str) or not re.fullmatch('[A-Z][A-Z0-9_]{0,79}',env):
            raise ValueError('api_key_env must name a valid environment variable')
        task_budgets = data.get('task_output_tokens', {'ideation':4096,'complex_ideation':8192,'coding':16384,'deep_research':32768})
        if (not isinstance(task_budgets,dict) or
            set(task_budgets)!={'ideation','complex_ideation','coding','deep_research'} or
            any(type(v) is not int or not 1 <= v <= 65536 for v in task_budgets.values())):
            raise ValueError('invalid task_output_tokens budgets')
        model_data = data.get('models')
        if not isinstance(model_data,list) or not model_data:
            raise ValueError('at least one model profile is required')
        models=tuple(ModelProfile.from_dict(d) for d in model_data)
        if len(models)>40 or len({m.id for m in models})!=len(models):
            raise ValueError('model count or uniqueness invalid')
        return cls(project=project,enabled=data['enabled'],free_tier_confirmed=data['free_tier_confirmed'],
                   routing=routing,policy=policy,safety_fraction=float(fraction),
                   project_rpm=data['project_rpm'],project_tpm=data['project_tpm'],
                   project_rpd=data['project_rpd'],project_output_tpm=data.get('project_output_tpm',262144),max_attempts_per_cycle=data['max_attempts_per_cycle'],
                   api_key_env=env,models=models,task_output_tokens=task_budgets)

    def check_launch(self) -> str | None:
        if not self.enabled: return None
        if not self.free_tier_confirmed:
            raise ValueError('Gemini enabled but free_tier_confirmed is false: verify project billing before enabling')
        key=os.environ.get(self.api_key_env,'')
        if not key or '\n' in key or '\r' in key:
            raise ValueError(f'{self.api_key_env} missing or malformed (never put the key into config)')
        return key


def effective(limit:int,fraction:float) -> int:
    return max(1,math.floor(limit*fraction))


def research_complexity(recent:list,tick:int) -> int:
    """Self-directed, deterministic difficulty estimate for the goal-ideation task."""
    if not recent: return 2
    statuses = [str(r['status']) for r in recent[:6]]
    families = [str(r['family']) for r in recent[:6]]
    level = 2 + int(len(set(families)) <= 2 and len(families)>=4)
    level += int(any(s in ('rejected','failed') for s in statuses))
    level += int(tick>0 and tick%13==0)
    return min(5,level)


def estimated_input_tokens(prompt: str) -> int:
    """Conservative heuristic for text-only prompts (NOT Google countTokens).

    Unicode UTF-8 length plus overhead approximates/overbounds normal BPE
    tokenization. Precise provider accounting requires countTokens/usageMetadata.
    """
    return len(prompt.encode('utf-8')) + 64


def reserved_token_upper(prompt: str, max_output_tokens: int) -> int:
    """Compatibility estimate: local total-token reservation (not provider TPM)."""
    return estimated_input_tokens(prompt) + max_output_tokens


@dataclass(frozen=True)
class TextDecision:
    text: str | None
    provider: str
    reason: str


class CallBudget:
    """Shared, in-process attempt budget for one bounded cognitive round."""
    def __init__(self, limit: int):
        if type(limit) is not int or not 0 <= limit <= 8:
            raise ValueError('call budget must be 0..8')
        self.remaining = limit

    def consume(self):
        if self.remaining <= 0:
            raise RuntimeError('cognitive call budget exhausted')
        self.remaining -= 1


class GeminiFleetRouter:
    """Route each autonomous goal to the best eligible model under hard local caps."""
    def __init__(self,store,settings:FleetSettings,*,local=None,local_max_calls=10000,
                 now:Callable[[],float] | None=None,client_factory:Callable|None=None):
        self.store=store
        self.settings=settings
        self.local=local
        self.local_max_calls=local_max_calls
        self.local_calls=0
        self.now=now or time.time
        self.key=settings.check_launch()
        self.clients=OrderedDict()
        self.client_factory=client_factory or (lambda m: GeminiBrain(m.id,self.key,max_output_tokens=m.max_output_tokens))
        self.store.fleet_initialize()

    def _client(self, model, requested):
        from dataclasses import replace
        key=(model.id,requested)
        if key not in self.clients:
            self.clients[key]=self.client_factory(replace(model,max_output_tokens=requested))
            if len(self.clients)>64:
                self.clients.popitem(last=False)
        self.clients.move_to_end(key)
        return self.clients[key]

    def _local(self,recent):
        if self.local is None or self.local_calls>=self.local_max_calls: return None
        self.local_calls+=1
        try:
            goal=self.local.propose(recent)
            if not self.store.exists(goal['family'],goal['parameters']):
                return ModelDecision(goal,'local','local idea accepted')
        except Exception: pass
        return None

    def _score(self,model:ModelProfile,complexity:int,used_day:int,day_cap:int,tick:int) -> float:
        quality=model.quality
        if self.settings.policy=='quality':
            match=quality*1.8 - max(0,complexity-quality)*2.0
        elif self.settings.policy=='conserve':
            match=-abs(complexity-quality)*1.5 - max(0,quality-complexity)*0.6
        else:
            match=-abs(complexity-quality)*2.0 - max(0,quality-complexity)*0.35
        slack=max(0,1 - used_day/max(1,day_cap))
        capacity=math.log10(max(1,day_cap))*.38
        # Tiny deterministic rotation avoids model monopolies on ties.
        rotation=((sum(model.id.encode('utf-8'))+tick*31)%13)/100
        return match + capacity + slack*0.9 + model.priority + rotation

    def plan(self, task: str, prompt: str = '', now: float | None = None) -> list[dict]:
        """Show actionable, quota-aware per-model output sizes without calling Google.

        Provider TPM is INPUT-only. Output has its own local conservative
        throttle (project_output_tpm) and the model's real output ceiling.
        """
        if task not in self.settings.task_output_tokens:
            raise ValueError('unknown task category')
        now = self.now() if now is None else now
        day = pacific_day(now)
        input_est = estimated_input_tokens(prompt)
        shared = self.store.fleet_usage(self.settings.project,None,now,day)
        project_input_headroom = effective(self.settings.project_tpm,self.settings.safety_fraction) - shared['minute_input_tokens']
        project_output_headroom = effective(self.settings.project_output_tpm,self.settings.safety_fraction) - shared['minute_output_tokens']
        request_cap = effective(self.settings.project_rpm,self.settings.safety_fraction)
        day_cap = effective(self.settings.project_rpd,self.settings.safety_fraction)
        plans=[]
        for model in self.settings.models:
            own = self.store.fleet_usage(self.settings.project,model.id,now,day)
            provider_input_headroom = effective(model.tpm,self.settings.safety_fraction) - own['minute_input_tokens']
            quota_ok = (model.enabled and self.store.fleet_cooldown(self.settings.project,model.id) <= now
                        and own['day_requests'] < effective(model.rpd,self.settings.safety_fraction)
                        and own['minute_requests'] < effective(model.rpm,self.settings.safety_fraction)
                        and shared['day_requests'] < day_cap and shared['minute_requests'] < request_cap
                        and input_est <= min(provider_input_headroom,project_input_headroom))
            task_cap=self.settings.task_output_tokens[task]
            # The model can emit up to its own documented ceiling, but requesting
            # fewer tokens for a short structured task protects quota and latency.
            request=min(task_cap,model.max_output_tokens,max(0,project_output_headroom)) if quota_ok else 0
            if request < 256:
                request=0
            reason='ready' if request else ('input_quota_or_request_cap' if not quota_ok else 'output_budget_exhausted')
            plans.append({'model':model.id,'model_ceiling':model.max_output_tokens,
                          'task':task,'task_budget':task_cap,'requested_output_tokens':request,
                          'estimated_input_tokens':input_est,'model_input_tpm':model.tpm,
                          'reason':reason,'quality':model.quality,
                          'used_daily_requests':own['day_requests']})
        return plans

    def _candidate_order(self, complexity:int,tick:int,now:float,prompt:str) -> list[tuple[ModelProfile,int,int]]:
        day=pacific_day(now)
        candidates=[]
        task='complex_ideation' if complexity>=4 else 'ideation'
        planning={row['model']:row for row in self.plan(task,prompt,now)}
        for model in self.settings.models:
            proposed=planning[model.id]['requested_output_tokens']
            if not proposed: continue
            counts=self.store.fleet_usage(self.settings.project,model.id,now,day)
            model_rpd=effective(model.rpd,self.settings.safety_fraction)
            input_est=planning[model.id]['estimated_input_tokens']
            # Existing callers historically expect reserve=total estimate.
            reserve=input_est+proposed
            candidates.append((self._score(model,complexity,counts['day_requests'],model_rpd,tick),model,reserve,proposed))
        candidates.sort(key=lambda x:(x[0],x[1].id),reverse=True)
        return [(m,reserve,requested) for _,m,reserve,requested in candidates]

    def propose(self,recent:list,tick:int) -> ModelDecision:
        if self.settings.routing=='local_first':
            local=self._local(recent)
            if local: return local
        if not self.settings.enabled:
            return self._local(recent) or ModelDecision(None,'procedural','fleet_disabled')
        prompt=research_prompt(recent)
        complexity=research_complexity(recent,tick)
        now=self.now()
        last_reason='no_model_available'
        attempts=0
        for model,reserve,requested in self._candidate_order(complexity,tick,now,prompt):
            if attempts>=self.settings.max_attempts_per_cycle: break
            claim,why=self.store.fleet_reserve(self.settings,model,now=self.now(),
                                              input_tokens=estimated_input_tokens(prompt),
                                              output_tokens=requested)
            if claim is None:
                last_reason='quota_'+why
                continue
            attempts+=1
            try:
                goal=self._client(model,requested).propose(recent)
                self.store.fleet_finish(claim,'success')
                if self.store.exists(goal['family'],goal['parameters']):
                    last_reason='duplicate_'+model.id
                    continue
                return ModelDecision(goal,'gemini:'+model.id,'selected_by_'+self.settings.policy+'_complexity_'+str(complexity))
            except Exception as exc:
                code=exc.status_code if isinstance(exc,ModelHTTPError) else 0
                self.store.fleet_finish(claim,'failed',type(exc).__name__,code)
                if code==429:
                    cooldown=90
                elif code in (400,403,404):
                    cooldown=3600
                else:
                    cooldown=45
                self.store.fleet_set_cooldown(self.settings.project,model.id,self.now()+cooldown,
                                               f'HTTP_{code}' if code else type(exc).__name__)
                last_reason='model_failed_'+model.id+'_'+str(code or type(exc).__name__)
        # Even if all models fail, procedural research continues; no hidden billing retries.
        local=self._local(recent)
        return local or ModelDecision(None,'procedural',last_reason)


    def complete(self,task:str,prompt:str,*,complexity:int=4,tick:int=0,
                 output_target:int|None=None, validator:Callable|None=None,
                 budget:CallBudget|None=None, reserve_calls:int=0) -> TextDecision:
        """Model-selected code/research generation, with atomic per-call reservations.

        Unlike propose(), output is untrusted text. Only a separate trusted lab
        may interpret it, and generated code may run ONLY inside Docker.
        """
        role_tasks={'cognitive_plan':'complex_ideation','cognitive_review':'ideation','invention_seed':'complex_ideation','lab_proposal':'complex_ideation'}
        if task not in ('coding','deep_research',*role_tasks) or not isinstance(prompt,str):
            raise ValueError('unsupported task or prompt')
        cognitive=task in role_tasks
        if cognitive and (validator is None or budget is None):
            raise ValueError('cognitive completion requires a validator and shared budget')
        if type(reserve_calls) is not int or reserve_calls<0 or (budget is None and reserve_calls):
            raise ValueError('invalid reserved call count')
        category=role_tasks.get(task,task)
        def can_call():
            return budget is None or budget.remaining>reserve_calls
        def charge():
            if budget is not None: budget.consume()
        if len(prompt.encode('utf-8'))>40000:
            raise ValueError('prompt too large')
        if output_target is not None and (type(output_target) is not int or output_target < 256):
            raise ValueError('output_target must be >= 256')
        local_tried=False
        def local_result():
            nonlocal local_tried
            if local_tried or self.local is None or self.local_calls>=self.local_max_calls or not can_call():
                return None
            local_tried=True
            self.local_calls+=1
            charge()
            try:
                cap=min(self.settings.task_output_tokens[category],output_target or self.settings.task_output_tokens[category])
                generated=self.local.complete(prompt,task,cap)
                if not isinstance(generated,str): raise ModelFailure('completion is not text')
                if validator is not None: validator(generated)
                return TextDecision(generated,'local','local completion')
            except Exception:
                return None
        if self.settings.routing=='local_first':
            result=local_result()
            if result:return result
        if not self.settings.enabled:
            return local_result() or TextDecision(None,'procedural','fleet_disabled')
        now=self.now()
        plan={p['model']:p for p in self.plan(category,prompt,now)}
        choices=[]
        day=pacific_day(now)
        for model in self.settings.models:
            requested=plan[model.id]['requested_output_tokens']
            if output_target is not None: requested=min(requested,output_target)
            if not requested:continue
            usage=self.store.fleet_usage(self.settings.project,model.id,now,day)
            rank=self._score(model,complexity,usage['day_requests'],
                             effective(model.rpd,self.settings.safety_fraction),tick)
            # Complex code and scientific synthesis benefit from higher capability.
            rank += 0.5*model.quality if complexity>=4 else 0
            if cognitive:
                # Small bounded adjustment; eligibility and reservations remain authoritative.
                rank += 2.0*(self.store.fleet_task_reliability(self.settings.project,model.id,task)-0.5)
            choices.append((rank,model,requested))
        choices.sort(key=lambda x:(x[0],x[1].id),reverse=True)
        attempts=0
        for _,model,requested in choices:
            if attempts>=self.settings.max_attempts_per_cycle or not can_call():break
            claim,why=self.store.fleet_reserve(self.settings,model,now=self.now(),
                   input_tokens=estimated_input_tokens(prompt),output_tokens=requested,
                   task_label=task if cognitive else 'legacy')
            if claim is None:continue
            attempts+=1
            charge()
            try:
                generated=self._client(model,requested).complete(prompt,task)
                if not isinstance(generated,str):raise ModelFailure('completion is not text')
                if validator is not None:validator(generated)
                self.store.fleet_finish(claim,'success')
                return TextDecision(generated,'gemini:'+model.id,
                                    f'model_selected_for_{task}')
            except Exception as exc:
                code=exc.status_code if isinstance(exc,ModelHTTPError) else 0
                self.store.fleet_finish(claim,'failed',type(exc).__name__,code)
                cooldown=90 if code==429 else 3600 if code in (400,403,404) else 45
                self.store.fleet_set_cooldown(self.settings.project,model.id,
                        self.now()+cooldown,f'HTTP_{code}' if code else type(exc).__name__)
        return local_result() or TextDecision(None,'procedural','no_completion_model_available')

    def status(self,now:float|None=None) -> list[dict]:
        now=self.now() if now is None else now
        result=[]
        for m in self.settings.models:
            usage=self.store.fleet_usage(self.settings.project,m.id,now,pacific_day(now))
            result.append({'model':m.id,'enabled':m.enabled,'quality':m.quality,
                           'used_day':usage['day_requests'],'limit_day':effective(m.rpd,self.settings.safety_fraction),
                           'used_minute':usage['minute_requests'],'limit_minute':effective(m.rpm,self.settings.safety_fraction),
                           'reserved_tokens_minute':usage['minute_input_tokens'],
                           'reserved_output_tokens_minute':usage['minute_output_tokens'],
                           'limit_tpm':effective(m.tpm,self.settings.safety_fraction),
                           'max_output_tokens_cap':m.max_output_tokens,
                           'cooldown_until':self.store.fleet_cooldown(self.settings.project,m.id)})
        return result
