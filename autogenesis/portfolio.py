"""Versioned operator-owned portfolio. Never a source of executable authority."""
from dataclasses import dataclass, replace
from fractions import Fraction
from hashlib import sha256
import json
import os
import stat
from pathlib import Path
from .registry import REGISTRY, EXPANSION_FAMILIES, J_FAMILIES, K_FAMILIES
from .store import canon

MAX_BYTES=16384
CONTROL='research-control.json'
SPECIAL=('algorithm_invention',*J_FAMILIES,*K_FAMILIES)
ORDINARY=tuple(f for f in REGISTRY if f not in SPECIAL)

@dataclass(frozen=True)
class Rule:
    family:str
    weight:int
    max_goals:int|None

@dataclass(frozen=True)
class Portfolio:
    name:str
    rules:tuple[Rule,...]
    director:bool
    policy:str

    def __post_init__(self):
        if (type(self.name) is not str or not self.name or len(self.name)>64 or
            not all(c.isascii() and (c.isalnum() or c in '-_') for c in self.name)):
            raise ValueError('invalid portfolio name')
        if type(self.rules) is not tuple or not 1<=len(self.rules)<=len(REGISTRY):
            raise ValueError('invalid family rules')
        names=set()
        for rule in self.rules:
            if (type(rule) is not Rule or type(rule.family) is not str or rule.family not in REGISTRY or
                rule.family in names or type(rule.weight) is not int or not 1<=rule.weight<=100 or
                (rule.max_goals is not None and (type(rule.max_goals) is not int or not 1<=rule.max_goals<=1000000))):
                raise ValueError('invalid or duplicate family rule')
            names.add(rule.family)
        if type(self.director) is not bool or self.policy not in ('adaptive_v1','fair_v1'):
            raise ValueError('invalid director configuration')
        if self.director and not names.intersection(EXPANSION_FAMILIES):
            raise ValueError('director needs an expansion family')
        if not names.intersection(ORDINARY):
            raise ValueError('portfolio requires at least one ordinary lab for progress')
        # Software and controlled composition retain separate authority.
        if 'software_invention' in names and 'general_invention' not in names:
            raise ValueError('software invention requires generalized invention portfolio')

    def as_dict(self):
        return {'version':1,'name':self.name,'families':[{'family':r.family,'weight':r.weight,'max_goals':r.max_goals}
                for r in sorted(self.rules,key=lambda r:r.family)],'director':self.director,'policy':self.policy}

    @property
    def digest(self):return sha256(canon(self.as_dict()).encode()).hexdigest()

    def rule(self,family):
        return next((r for r in self.rules if r.family==family),None)

    def remaining(self,counts,family):
        rule=self.rule(family)
        if rule is None:return 0
        return 2**63-1 if rule.max_goals is None else max(0,rule.max_goals-counts.get(family,0))

    def preferred(self,counts,families):
        choices=[f for f in families if self.remaining(counts,f)>0]
        if not choices:return ()
        ranks={f:Fraction(counts.get(f,0)+1,self.rule(f).weight) for f in choices}
        best=min(ranks.values())
        return tuple(f for f in choices if ranks[f]==best)


def parse(raw):
    if (type(raw) is not dict or set(raw)!={'version','name','families','director','policy'} or
        type(raw['version']) is not int or raw['version']!=1 or type(raw['families']) is not list):
        raise ValueError('invalid portfolio schema')
    rules=[]
    for r in raw['families']:
        if type(r) is not dict or set(r)!={'family','weight','max_goals'}:
            raise ValueError('invalid family rule fields')
        rules.append(Rule(**r))
    return Portfolio(raw['name'],tuple(sorted(rules,key=lambda r:str(r.family))),raw['director'],raw['policy'])


def read_json(path,*,missing=None):
    """Bounded, duplicate-key rejecting, regular-file-only input."""
    try:fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    except FileNotFoundError:
        if missing is not None:return missing
        raise
    with os.fdopen(fd,'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):raise ValueError('not a regular JSON file')
        raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('JSON input exceeds limit')
    from .cognition import strict_json
    return strict_json(raw.decode('utf-8'))


def example():
    return Portfolio('multidisciplinary_offline',tuple(Rule(f,1,None) for f in REGISTRY
        if f not in ('code_challenge','software_invention','deep_research')),True,'adaptive_v1')


def apply(cfg,profile):
    """Explicit local profile selection cannot enable cloud or bypass isolation."""
    names={r.family for r in profile.rules}
    return replace(cfg,portfolio=profile,enabled_labs=tuple(f for f in EXPANSION_FAMILIES if f in names),
        cognitive=True,knowledge=True,research_director=profile.director,director_policy=profile.policy,
        invention='algorithm_invention' in names,generalized_invention='general_invention' in names,
        lab_synthesis='composed_lab' in names,lab_synthesis_model=cfg.lab_synthesis_model and 'composed_lab' in names,
        enable_coding=cfg.enable_coding and bool(names.intersection(('code_challenge','software_invention','algorithm_invention'))))


def control(home):
    try:
        raw=read_json(Path(home)/CONTROL,missing={'version':1,'paused':False})
        if type(raw) is not dict or set(raw)!={'version','paused'} or type(raw['version']) is not int or raw['version']!=1 or type(raw['paused']) is not bool:
            raise ValueError('invalid pause control')
        return {'paused':raw['paused'],'valid':True}
    except (OSError,ValueError,TypeError,UnicodeError,RecursionError):
        return {'paused':True,'valid':False}


def set_pause(home,paused):
    if type(paused) is not bool or not (Path(home)/'state.sqlite3').is_file():raise ValueError('existing habitat and boolean required')
    from .operations import atomic_json
    atomic_json(Path(home)/CONTROL,{'version':1,'paused':paused})
    return control(home)


def allowance(engine,family,count=1):
    p=engine.cfg.portfolio
    return p is None or p.remaining(engine.store.budget_family_counts(),family)>=count


def available(engine,families):
    p=engine.cfg.portfolio
    if p is None:return tuple(families)
    counts=engine.store.budget_family_counts()
    return tuple(f for f in families if p.remaining(counts,f)>0)


def priority(engine,families):
    p=engine.cfg.portfolio
    return tuple(families) if p is None else p.preferred(engine.store.budget_family_counts(),families)


def special_eligible(engine,ordinary):
    """Weighted admission competition; K explicit approvals have priority separately."""
    if engine.cfg.portfolio is None:return set(SPECIAL)
    candidates=list(ordinary)
    cfg=engine.cfg;s=engine.store
    if cfg.invention:
        from .invention import _admission_allowed
        if _admission_allowed(engine):candidates.append('algorithm_invention')
    if cfg.generalized_invention:
        from .generalized import eligible
        candidates.extend(eligible(engine))
    return set(priority(engine,candidates))


def dispatch_cli(args):
    import sys
    try:
        if args.action=='schema':result=example().as_dict()
        elif args.action=='validate':
            if args.file is None:raise ValueError('--file required')
            p=parse(read_json(args.file));result={'profile':p.as_dict(),'sha256':p.digest}
        elif args.action in ('pause','resume'):
            result=set_pause(args.home,args.action=='pause')
        elif args.action=='status':
            from .operations import read_status
            result={'control':control(args.home),'service':read_status(args.home)}
        else:raise ValueError('unknown portfolio action')
        print(json.dumps(result,indent=2,allow_nan=False));return 0
    except (OSError,ValueError,TypeError,KeyError,UnicodeError,RecursionError) as exc:
        print('Portfolio operation failed: '+str(exc),file=sys.stderr);return 2
