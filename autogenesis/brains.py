"""Intrinsic opportunity generation and optional local-model ideation."""
from __future__ import annotations
import json
import math
import random
import urllib.error
import urllib.request
from urllib.parse import urlparse
from .labs import validate, InvalidExperiment
from .registry import REGISTRY, EXPANSION_FAMILIES, LEGACY_FAMILIES, J_FAMILIES, K_FAMILIES

FAMILIES = LEGACY_FAMILIES
DOMAIN = {f:lab.domain for f,lab in REGISTRY.items()}


def assemble(family: str, params: dict, hypothesis: str = '') -> dict:
    validate(family, params)
    if family in K_FAMILIES:
        return {'family':family,'domain':DOMAIN[family],'parameters':params,
                'title':f'Controlled composition {params["proposal"]} run {params["run"]}',
                'hypothesis':'Does the approved composition agree with the independent oracle?'}
    if family in J_FAMILIES:
        from .invention_spaces import DOMAINS
        domain=DOMAINS[params['domain']] if family=='general_invention' else 'software_range_index'
        title=f'Invent {domain} (seed {params["seed"]}, effort {params["effort"]})'
        return {'family':family,'domain':DOMAIN[family],'parameters':params,'title':title,
                'hypothesis':(hypothesis or 'Which bounded candidate survives independent replication?')[:350]}
    if family in EXPANSION_FAMILIES:
        suffix=f' (seed {params["seed"]})' if 'seed' in params else f' ({params["steps"]} coarse steps)'
        title = f'Explore {family.replace(chr(95),chr(32))}'+suffix
        return {'family':family,'domain':DOMAIN[family],'parameters':params,'title':title,
                'hypothesis':(hypothesis or 'What independently checkable finite observations result?')[:350]}
    if family == 'affine_period':
        title = f'Explore affine dynamics modulo {params["modulus"]}: a={params["multiplier"]}, c={params["increment"]}'
    elif family == 'modular_permutation':
        title = f'Characterize multiplication by {params["factor"]} modulo {params["modulus"]}'
    elif family == 'prime_gaps':
        title = f'Map maximal observed prime gap through {params["limit"]}'
    elif family == 'sort_benchmark':
        title = f'Compare two sorting procedures on pattern {params["pattern"]}, n={params["length"]}'
    elif family == 'algorithm_invention':
        title = f'Comparator-network research: width {params["width"]}, stage {params["stage"]}, seed {params["seed"]}'
    elif family == 'code_challenge':
        from .coding import CHALLENGES
        title = f'Invent and test code for {CHALLENGES[params["challenge"]].name} (seed {params["seed"]})'
    else:
        from .research import TOPICS
        title = f'Investigate {TOPICS[params["topic"]].name} (seed {params["seed"]})'
    if not hypothesis:
        hypothesis = {
            'affine_period':'Does this recurrence visit all residue classes before repeating?',
            'modular_permutation':'Is multiplication by the selected factor a bijection?',
            'prime_gaps':'What largest consecutive prime gap appears within this finite search range?',
            'sort_benchmark':'Do the algorithms both sort correctly, and what exploratory runtimes occur?',
            'code_challenge':'Can a self-generated implementation satisfy independent hidden test cases?',
            'algorithm_invention':'Can bounded search improve the exact comparator count and replicate the result?',
            'deep_research':'What does the available evidence support, and what remains uncertain?',
        }[family]
    return {'family': family, 'domain':DOMAIN[family], 'parameters':params,
            'title':title, 'hypothesis':hypothesis[:350]}


class CandidateExhausted(RuntimeError):
    pass


class CandidateGenerator:
    def __init__(self, rng: random.Random):
        self.rng = rng

    def sample(self, family: str) -> dict:
        r = self.rng
        if family in EXPANSION_FAMILIES:
            return assemble(family,REGISTRY[family].sample(r))
        if family == 'affine_period':
            m = r.randint(2,125)
            p = {'modulus':m,'multiplier':r.randrange(m),'increment':r.randrange(m)}
        elif family == 'modular_permutation':
            m = r.randint(2,200)
            p = {'modulus':m,'factor':r.randrange(m)}
        elif family == 'prime_gaps':
            p = {'limit':r.randrange(100,5001,11)}
        elif family == 'sort_benchmark':
            p = {'length':r.randint(16,350),'seed':r.randrange(1000000),
                 'pattern':r.randrange(4)}
        elif family == 'code_challenge':
            p = {'challenge':r.randrange(6),'seed':r.randrange(1000000)}
        else:
            p = {'topic':r.randrange(6),'seed':r.randrange(1000000)}
        return assemble(family,p)

    def choose(self, store, extra: dict | None = None, *, families=None) -> tuple[dict, float]:
        """An information-gain/value/cost heuristic; no externally supplied tasks."""
        counts = store.counts_by_family()
        allowed = tuple(families) if families is not None else FAMILIES
        proposals = [self.sample(f) for f in allowed for _ in range(4)]
        if extra and extra['family'] in allowed:
            proposals.append(extra)
        scored = []
        for candidate in proposals:
            family = candidate['family']
            if store.exists(family,candidate['parameters']):
                continue
            visits = counts.get(family,0)
            uncertainty = 1.0 / math.sqrt(1 + visits)
            if family in EXPANSION_FAMILIES:
                scored.append((round(uncertainty,5),candidate))
                continue
            value = {'affine_period':0.9, 'modular_permutation':0.9,
                     'prime_gaps':0.8,'sort_benchmark':0.9,
                     'code_challenge':1.0,'deep_research':1.0}[family]
            cost = {'affine_period':0.12,'modular_permutation':0.12,
                    'prime_gaps':0.25,'sort_benchmark':0.3,
                    'code_challenge':0.42,'deep_research':0.38}[family]
            # Score mixes intrinsic novelty with opportunity value and bounded cost.
            score = (0.45*uncertainty + 0.35*value + 0.2*self.rng.random())/(1+cost)
            if extra is candidate:
                score += 0.16 # use scarce, validated model proposals when reasonably valuable
            scored.append((score,candidate))
        if not scored:
            # Expand a bounded search rather than treating a collision batch as fatal.
            for _ in range(64):
                candidate = self.sample(self.rng.choice(allowed)) if allowed else None
                if candidate is not None and not store.exists(candidate['family'],candidate['parameters']):
                    return candidate,0.0
            raise CandidateExhausted('bounded candidate search exhausted')
        if any(f in EXPANSION_FAMILIES for f in allowed):
            # Equal admission coverage takes precedence over heuristic scores
            # in an explicitly expanded portfolio; legacy-only selection is unchanged.
            score,candidate = max(scored,key=lambda x:(-counts.get(x[1]['family'],0),x[0]))
        else:
            score,candidate = max(scored,key=lambda x:x[0])
        return candidate,round(score,5)


class OllamaBrain:
    """Local-only, tool-less JSON ideation. Output is strictly parsed into typed lab goals."""
    def __init__(self, model: str, base_url: str, timeout: float = 15):
        parsed = urlparse(base_url)
        if parsed.scheme != 'http' or parsed.hostname not in {'localhost','127.0.0.1','::1'} or \
                parsed.username or parsed.password or parsed.path not in {'','/'} or parsed.query or parsed.fragment:
            raise ValueError('Ollama URL must be an HTTP loopback origin only')
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.timeout = timeout

    def propose(self, recent: list) -> dict:
        """The model chooses a research question; tool validation owns execution."""
        history = [{'family':r['family'],'title':r['title'],'status':r['status']}
                   for r in recent[:6]]
        question = (
            'You are a curious research agent with NO task supplied by a person. '
            'Invent exactly ONE safe, independently testable investigation. '
            'Choose one family: affine_period, modular_permutation, prime_gaps, sort_benchmark, code_challenge, deep_research. '
            'Return ONLY JSON with keys family, parameters, hypothesis. '
            'Parameter schemas and valid ranges: '
            'affine_period={modulus:2..250,multiplier:0..249,increment:0..249}; '
            'modular_permutation={modulus:2..250,factor:0..249}; '
            'prime_gaps={limit:100..5000}; '
            'sort_benchmark={length:16..512,seed:0..999999,pattern:0..3}; '
            'code_challenge={challenge:0..5,seed:0..999999}; '
            'deep_research={topic:0..5,seed:0..999999}. '
            'Aim for informational diversity, not a duplicate of recent experiments. '
            f'Recent experiments: {json.dumps(history)}'
        )
        request = urllib.request.Request(
            self.base_url+'/api/chat',
            data=json.dumps({'model':self.model,'messages':[{'role':'user','content':question}],
                             'format':'json','stream':False,'options':{'temperature':0.8}}).encode('utf-8'),
            headers={'Content-Type':'application/json'},method='POST')
        # Do not follow a local server's HTTP redirect to an external host,
        # and bypass environment proxy settings for loopback inference.
        class DenyRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                raise urllib.error.URLError('redirects are forbidden for model inference')
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), DenyRedirect())
        with opener.open(request, timeout=self.timeout) as response:
            if response.status != 200:
                raise RuntimeError(f'Ollama returned status {response.status}')
            data = response.read(120_000)
            if len(data)>=120_000:
                raise ValueError('Ollama response exceeds size limit')
            outer = json.loads(data)
        proposal = json.loads(outer['message']['content'])
        if not isinstance(proposal,dict) or not isinstance(proposal.get('hypothesis',''),str):
            raise ValueError('invalid structured output')
        family = proposal['family']
        params = proposal['parameters']
        if family not in FAMILIES:
            raise InvalidExperiment('unknown experiment from model')
        return assemble(family,params,proposal.get('hypothesis',''))

    def complete(self, prompt: str, task: str = 'coding', max_output_tokens: int = 8192) -> str:
        if not isinstance(prompt,str) or len(prompt.encode('utf-8'))>40000:
            raise ValueError('invalid prompt')
        payload={'model':self.model,'messages':[{'role':'user','content':prompt}],
                 'format':'json','stream':False,
                 'options':{'temperature':0.5,'num_predict':min(32768,max(256,max_output_tokens))}}
        req=urllib.request.Request(self.base_url+'/api/chat',
             data=json.dumps(payload).encode('utf-8'),headers={'Content-Type':'application/json'},method='POST')
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,req,fp,code,msg,headers,newurl):
                raise urllib.error.URLError('redirect forbidden')
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(req,timeout=max(self.timeout,60)) as res:
            if res.status!=200:raise RuntimeError('local inference HTTP error')
            data=res.read(1_500_001)
            if len(data)>1_500_000:raise RuntimeError('local inference response too large')
        output=json.loads(data)['message']['content']
        if not isinstance(output,str):raise ValueError('missing local response text')
        return output
