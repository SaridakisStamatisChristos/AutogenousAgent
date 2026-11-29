"""Provider-agnostic, tool-less structured ideation with persistent pre-call budgets.

Cloud inference is *opt-in*. It cannot prove an API account is unbilled; the
operator must confirm the project's free-tier billing state independently.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from zoneinfo import ZoneInfo

from .brains import FAMILIES, assemble
from .limits import assert_output_limit
from .labs import InvalidExperiment

MODEL_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')
GEMINI_ENDPOINT = 'https://generativelanguage.googleapis.com/v1beta/models/'

class ModelFailure(Exception):
    """A provider call or model response failed without leaking credentials."""

class ModelHTTPError(ModelFailure):
    def __init__(self, status_code: int):
        self.status_code = int(status_code)
        super().__init__(f'provider HTTP {self.status_code}')

class ModelQuotaExceeded(Exception):
    """A local cap disallows the next model call."""

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ModelFailure('provider redirect forbidden')


def safe_json_response(request: urllib.request.Request, timeout: float, max_bytes=2_000_000):
    """Bounded HTTP response; never follow redirects and avoid proxying localhost."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
                                        NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            if response.status != 200:
                raise ModelFailure('provider unsuccessful HTTP response')
            data = response.read(max_bytes+1)
            if len(data) > max_bytes:
                raise ModelFailure('provider response exceeded configured maximum size')
    except urllib.error.HTTPError as exc:
        # Do not print response bodies, request URLs, or the key. 429 is quota exhaustion.
        raise ModelHTTPError(exc.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ModelFailure(f'provider transport error: {type(exc).__name__}') from None
    try:
        return json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ModelFailure('provider returned invalid JSON') from None


def decode_goal(obj: dict) -> dict:
    if not isinstance(obj,dict):
        raise ModelFailure('structured response must be an object')
    if not isinstance(obj.get('hypothesis', ''),str):
        raise ModelFailure('hypothesis must be a string')
    family = obj.get('family')
    if family not in FAMILIES:
        raise ModelFailure('unknown laboratory family')
    params = obj.get('parameters')
    if not isinstance(params,dict):
        raise ModelFailure('parameters must be an object')
    try:
        return assemble(family,params,obj.get('hypothesis',''))
    except (InvalidExperiment, KeyError, ValueError, TypeError) as exc:
        raise ModelFailure(f'experiment was rejected by validator: {type(exc).__name__}') from None


def research_prompt(recent: list) -> str:
    history = [{'family':r['family'], 'title':r['title'], 'status':r['status']}
               for r in recent[:6]]
    return (
        'You are an independent computational research agent. No one has assigned a task. '
        'Suggest exactly ONE independently testable question, not a command, not code. '
        'Return ONLY a JSON object with fields family, parameters, hypothesis. '
        'Family schemas with inclusive constraints: '
        'affine_period={modulus:2..250,multiplier:0..249,increment:0..249}; '
        'modular_permutation={modulus:2..250,factor:0..249}; '
        'prime_gaps={limit:100..5000}; '
        'sort_benchmark={length:16..512,seed:0..999999,pattern:0..3}; '
        'code_challenge={challenge:0..5,seed:0..999999}; '
        'deep_research={topic:0..5,seed:0..999999}. '
        'Prioritize informational novelty, falsifiability, and cheap verification. '
        'Do not claim general theorems based on finite observations. '
        'Recent observations: '+json.dumps(history,ensure_ascii=False)
    )


class GeminiBrain:
    """Official Google generateContent API; fixed destination, no tools or execution."""
    def __init__(self, model: str, api_key: str, timeout: float | None = None,
                 max_output_tokens=4096,
                 transport: Callable | None = None):
        if not MODEL_RE.fullmatch(model):
            raise ValueError('invalid model identifier')
        if not api_key or '\n' in api_key or '\r' in api_key:
            raise ValueError('missing or malformed API key')
        assert_output_limit(model, max_output_tokens)
        if timeout is None:
            timeout = min(240.0, max(30.0, 25.0 + max_output_tokens / 256.0))
        if timeout <= 0:
            raise ValueError('invalid generation timeout')
        self.model, self.api_key = model, api_key
        self.timeout, self.max_output_tokens = timeout, max_output_tokens
        self.transport = transport or safe_json_response

    def propose(self, recent: list) -> dict:
        payload = {
            'contents': [{'role':'user','parts':[{'text':research_prompt(recent)}]}],
            'generationConfig': {'maxOutputTokens':self.max_output_tokens},
        }
        # Current Gemini 3.8 documentation instructs callers to omit deprecated
        # sampling controls. Keep the request portable across configured models.
        if self.model.startswith('gemini-'):
            payload['generationConfig']['responseMimeType'] = 'application/json'
        request = urllib.request.Request(
            GEMINI_ENDPOINT+self.model+':generateContent',
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type':'application/json','x-goog-api-key':self.api_key},
            method='POST')
        result = self.transport(request, self.timeout)
        try:
            candidates = result['candidates']
            raw = ''.join(part.get('text','') for part in candidates[0]['content']['parts']
                          if not part.get('thought'))
            raw = raw.strip()
            if raw.startswith('```'):
                raw = re.sub(r'^```(?:json)?\s*|\s*```$', '', raw, flags=re.IGNORECASE).strip()
            obj = json.loads(raw)
        except (TypeError,KeyError,IndexError,ValueError) as exc:
            raise ModelFailure(f'invalid model response: {type(exc).__name__}') from None
        return decode_goal(obj)


    def complete(self, prompt: str, task: str = 'coding') -> str:
        """Tool-less text/JSON completion; model has NO permission to execute its output."""
        if not isinstance(prompt,str) or len(prompt.encode('utf-8'))>40_000:
            raise ValueError('prompt exceeds size cap')
        payload={'contents':[{'role':'user','parts':[{'text':prompt}]}],
                 'generationConfig':{'maxOutputTokens':self.max_output_tokens}}
        if self.model.startswith('gemini-'):
            payload['generationConfig']['responseMimeType']='application/json'
        request=urllib.request.Request(
            GEMINI_ENDPOINT+self.model+':generateContent',
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type':'application/json','x-goog-api-key':self.api_key},
            method='POST')
        response=self.transport(request,self.timeout)
        try:
            parts=response['candidates'][0]['content']['parts']
            raw=''.join(p.get('text','') for p in parts if isinstance(p,dict) and not p.get('thought'))
            raw=raw.strip()
            if raw.startswith('```'):
                raw=re.sub(r'^```(?:json)?\s*|\s*```$', '', raw,flags=re.IGNORECASE).strip()
            if not raw or len(raw.encode('utf-8'))>1_500_000:
                raise ValueError('missing or oversized completion')
            return raw
        except (TypeError,KeyError,IndexError,ValueError) as exc:
            raise ModelFailure(f'invalid completion: {type(exc).__name__}') from None


def pacific_day(now: float) -> str:
    return datetime.fromtimestamp(now,timezone.utc).astimezone(ZoneInfo('America/Los_Angeles')).date().isoformat()


@dataclass(frozen=True)
class ModelDecision:
    goal: dict | None
    provider: str
    reason: str


class HybridRouter:
    """Local-first routing; cloud only when explicitly enabled and within hard caps."""
    def __init__(self, store, *, local=None, cloud=None, cloud_enabled=False,
                 cloud_model='', cloud_day_limit=40, cloud_minute_limit=5,
                 cloud_day_token_limit=50_000, cloud_minute_token_limit=10_000,
                 cloud_probe_every=8, cloud_max_attempts=40,
                 local_max_calls=20, now:Callable[[],float] | None=None):
        self.store, self.local, self.cloud = store,local,cloud
        self.cloud_enabled = cloud_enabled
        self.cloud_model = cloud_model
        self.cloud_day_limit = cloud_day_limit
        self.cloud_minute_limit = cloud_minute_limit
        self.cloud_day_token_limit = cloud_day_token_limit
        self.cloud_minute_token_limit = cloud_minute_token_limit
        self.cloud_probe_every = cloud_probe_every
        self.cloud_max_attempts = cloud_max_attempts
        self.local_max_calls = local_max_calls
        self.now = now or __import__('time').time
        self.local_calls = 0
        self.cloud_cooldown_tick = 0
        self.local_cooldown_tick = 0
        if any(v < 0 for v in (cloud_day_limit, cloud_minute_limit,
                                cloud_day_token_limit, cloud_minute_token_limit,
                                cloud_max_attempts, local_max_calls)) or cloud_probe_every < 1:
            raise ValueError('inference budgets must be nonnegative and probe interval positive')
        if cloud_enabled and cloud is None:
            raise ValueError('cloud enabled without a client')

    def propose(self, recent: list, tick: int) -> ModelDecision:
        local_failed = False
        if self.local is not None and tick < self.local_cooldown_tick:
            local_failed = True
            local_reason = 'local_cooldown'
        elif self.local is not None and self.local_calls < self.local_max_calls:
            self.local_calls += 1
            try:
                goal = self.local.propose(recent)
                if self.store.exists(goal['family'],goal['parameters']):
                    return ModelDecision(None,'local','duplicate')
                return ModelDecision(goal,'local','local model proposal accepted')
            except Exception as exc:
                local_failed = True
                local_reason = type(exc).__name__
                self.local_cooldown_tick = tick + 4
        elif self.local is not None:
            local_reason = 'local_call_cap'
        else:
            local_reason = 'local_not_configured'
        # Cloud is used when local is missing/unavailable or periodically as a
        # deeper exploratory probe after recent finite observations accumulate.
        # No cloud request is made if another source succeeded this tick.
        if not self.cloud_enabled or self.cloud is None:
            return ModelDecision(None,'procedural',local_reason if self.local else 'offline_default')
        if tick < self.cloud_cooldown_tick:
            return ModelDecision(None,'procedural','cloud_backoff')
        if not local_failed and self.local is not None:
            return ModelDecision(None,'procedural',local_reason)
        if len(recent) > 0 and tick % self.cloud_probe_every != 0 and not local_failed:
            return ModelDecision(None,'procedural','cloud_probe_not_due')
        # A conservative upper bound for reservation purposes; no claim that
        # these estimates equal Google tokenizer counts.
        estimate_prompt = (len(research_prompt(recent))+2)//3+100
        max_out = getattr(self.cloud,'max_output_tokens',320)
        reserve_tokens = estimate_prompt + max_out * 2
        now = self.now()
        attempt_id, why = self.store.reserve_inference(
            provider='gemini',model=self.cloud_model, now=now,
            day_bucket=pacific_day(now),reserved_tokens=reserve_tokens,
            day_limit=min(self.cloud_day_limit,self.cloud_max_attempts),
            minute_limit=self.cloud_minute_limit,
            day_token_limit=self.cloud_day_token_limit,
            minute_token_limit=self.cloud_minute_token_limit)
        if attempt_id is None:
            return ModelDecision(None,'procedural','cloud_quota_'+why)
        try:
            goal = self.cloud.propose(recent)
            self.store.finish_inference(attempt_id,'success')
            self.cloud_cooldown_tick = 0
            if self.store.exists(goal['family'],goal['parameters']):
                return ModelDecision(None,'gemini','duplicate')
            return ModelDecision(goal,'gemini','cloud model proposal accepted')
        except Exception as exc:
            self.store.finish_inference(attempt_id,'failed',type(exc).__name__)
            # Avoid hot-looping through network errors, quota exhaustion, etc.
            self.cloud_cooldown_tick = tick + max(4,self.cloud_probe_every)
            return ModelDecision(None,'procedural','cloud_failed_'+type(exc).__name__)


def build_cloud_client(*, enabled: bool, confirmed_free: bool, model: str):
    """Cloud has two separate opt-in gates; API billing status cannot be verified here."""
    if not enabled:
        return None
    if not confirmed_free:
        raise ValueError('Gemini requires explicit confirmation of a free-tier project')
    key = os.environ.get('GEMINI_API_KEY','')
    if not key:
        raise ValueError('GEMINI_API_KEY must be supplied in the environment')
    return GeminiBrain(model,key)
