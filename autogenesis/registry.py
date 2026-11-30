"""Immutable trusted laboratory catalog. No model-controlled imports or dynamic loaders."""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Callable
from . import graph_lab, structure_lab, optimization_lab


@dataclass(frozen=True)
class Lab:
    id: str
    domain: str
    bounds: tuple
    version: int
    evidence: str
    concepts: tuple
    observations: tuple=()
    execute: Callable|None=None
    verify: Callable|None=None
    capability: str='offline'
    default: bool=True
    pending_limit: int|None=None
    cost_units: int=1
    followup_key: str|None=None

    def validate(self,p):
        if not isinstance(p,dict) or set(p)!={k for k,_,_ in self.bounds}:
            raise ValueError('unknown family or unexpected parameters')
        for k,lo,hi in self.bounds:
            valid=(isinstance(p[k],int) and not isinstance(p[k],bool)) if self.default else type(p[k]) is int
            if not valid:
                raise ValueError('parameters must be integer values')
            if not lo<=p[k]<=hi:
                raise ValueError(f'{k} outside bounded range [{lo}, {hi}]')
        if self.id in ('graph_topology','graph_shortest_paths'):
            if p['pattern']==0 and p['n']<=6 and p['seed'] >= 1<<(p['n']*(p['n']-1)//2):
                raise ValueError('noncanonical graph mask')
            if self.id=='graph_shortest_paths' and p['source']>=p['n']:
                raise ValueError('source outside graph')

    def sample(self,rng):
        if self.id=='affine_period':
            m=rng.randint(2,125)
            return {'modulus':m,'multiplier':rng.randrange(m),'increment':rng.randrange(m)}
        if self.id=='modular_permutation':
            m=rng.randint(2,200)
            return {'modulus':m,'factor':rng.randrange(m)}
        if self.id=='prime_gaps':
            return {'limit':rng.randrange(100,5001,11)}
        if self.id=='sort_benchmark':
            return {'length':rng.randint(16,350),'seed':rng.randrange(1000000),'pattern':rng.randrange(4)}
        if self.id=='code_challenge':
            return {'challenge':rng.randrange(6),'seed':rng.randrange(1000000)}
        if self.id=='deep_research':
            return {'topic':rng.randrange(6),'seed':rng.randrange(1000000)}
        if self.id=='algorithm_invention':
            raise ValueError('invention requires the existing project admission protocol')
        p={k:rng.randint(lo,hi) for k,lo,hi in self.bounds}
        if self.id in ('graph_topology','graph_shortest_paths'):
            if p['pattern']==0 and p['n']<=6:
                p['seed']=rng.randrange(1<<(p['n']*(p['n']-1)//2))
            if self.id=='graph_shortest_paths':
                p['source']=rng.randrange(p['n'])
        if self.id=='data_structure_trace':
            p['phase']=0  # holdout and replication require predecessor verification
        return p

    def identity(self,p):
        self.validate(p)
        if self.id=='graph_topology':
            return {'version':1,'n':p['n'],'edges':graph_lab.graph(p['n'],p['pattern'],p['seed'])}
        if self.id=='graph_shortest_paths':
            return {'version':1,'n':p['n'],'source':p['source'],'edges':graph_lab.weighted_graph(p)}
        return p

    def followups(self,p):
        if self.followup_key is None:
            return
        key=self.followup_key
        for delta in ((1,) if self.id=='data_structure_trace' else (1,-1,2,-2)):
            q={**p,key:p[key]+delta}
            try:
                self.validate(q)
            except ValueError:
                continue
            yield q

    def schema(self):
        return {k:{'type':'integer','minimum':lo,'maximum':hi} for k,lo,hi in self.bounds}

    def describe(self):
        return {'id':self.id,'schema_version':self.version,'domain':self.domain,
                'capability':self.capability,'evidence_kind':self.evidence,
                'default':self.default and self.id!='algorithm_invention','pending_task_limit':self.pending_limit,
                'estimated_cost_units':self.cost_units,'concepts':list(self.concepts),
                'parameters':{'type':'object','additionalProperties':False,
                              'required':[k for k,_,_ in self.bounds],'properties':self.schema()},
                'cross_field_constraints':(['pattern=0 with n<=6 requires seed<2^(n*(n-1)/2)'] if
                    self.id in ('graph_topology','graph_shortest_paths') else [])+
                    (['source<n'] if self.id=='graph_shortest_paths' else [])+
                    (['phase 1 or 2 requires previous phase verification dependency'] if self.id=='data_structure_trace' else [])}


def B(**bounds):
    return tuple((k,*v) for k,v in bounds.items())


def legacy(id,domain,bounds,concepts,observations=(),capability='offline',evidence='finite_observation'):
    return Lab(id,domain,bounds,0,evidence,tuple(concepts.split()),observations,capability=capability)


# Legacy versions are implicit and must not change historical fingerprints.
_LEGACY=(
    legacy('affine_period','discrete_dynamics',B(modulus=(2,250),multiplier=(0,249),increment=(0,249)),
           'affine dynamics recurrence orbit cycle period modular',('tail_length','cycle_length','full_period')),
    legacy('modular_permutation','number_theory',B(modulus=(2,250),factor=(0,249)),
           'modular multiplication permutation bijection coprime gcd arithmetic number theory number_theory',
           ('unique_outputs','is_permutation','gcd_factor_modulus')),
    legacy('prime_gaps','number_theory',B(limit=(100,5000)),'prime primality gap number theory number_theory',
           ('number_of_primes','max_gap','between')),
    legacy('sort_benchmark','algorithmics',B(length=(16,512),seed=(0,999999),pattern=(0,3)),
           'sort algorithm correctness insertion merge',('correct','length','pattern')),
    legacy('code_challenge','software_engineering',B(challenge=(0,5),seed=(0,999999)),
           'code software algorithm correctness test',('all_passed',),'docker','finite_test'),
    legacy('deep_research','evidence_synthesis',B(topic=(0,5),seed=(0,999999)),
           'research dossier citation provenance',(),'offline_or_opt_in_metadata','structural_only'),
    legacy('algorithm_invention','algorithmics',B(width=(3,6),seed=(0,999999),effort=(1,128),stage=(0,2)),
           'algorithm invention sorting network comparator software replication',
           ('comparators','baseline_comparators','binary_cases','improved')),
)
_NEW=(
    Lab('graph_topology','graph_theory',B(version=(1,1),n=(0,12),pattern=(0,6),seed=(0,999999)),1,
        'finite_observation',('graph','connectivity','bipartite','coloring'),
        ('n','component_count','edge_count','connected','bipartite','chromatic','edge_threshold_refuted'),
        graph_lab.topology,graph_lab.verify_topology,default=False,pending_limit=8,cost_units=4,followup_key='pattern'),
    Lab('graph_shortest_paths','graph_theory',B(version=(1,1),n=(1,16),pattern=(0,6),seed=(0,999999),source=(0,15)),1,
        'finite_observation',('graph','distance','path','weighted','shortest'),
        ('reachable',),graph_lab.shortest,graph_lab.verify_shortest,default=False,pending_limit=8,cost_units=3,followup_key='source'),
    Lab('data_structure_trace','data_structures',B(version=(1,1),kind=(0,3),length=(1,64),seed=(0,999999),phase=(0,2)),1,
        'finite_observation',('data','structure','heap','union_find','trie','interval','trace'),
        ('all_passed','phase','operations'),structure_lab.experiment,structure_lab.verify,
        default=False,pending_limit=8,cost_units=3,followup_key='phase'),
    Lab('combinatorial_optimization','optimization',B(version=(1,1),kind=(0,2),n=(0,7),pattern=(0,3),
        seed=(0,999999),split=(0,1),effort=(1,128)),1,'finite_observation',
        ('optimization','knapsack','assignment','independent_set','search','objective'),
        ('minimize','budget','optimum_proven','reference_optimum','reference_infeasible'),optimization_lab.experiment,optimization_lab.verify,
        default=False,pending_limit=8,cost_units=5,followup_key='effort'),
)


def build_registry(descriptors):
    result={}
    for d in descriptors:
        if not isinstance(d,Lab) or type(d.id) is not str:
            raise ValueError('malformed laboratory descriptor')
        if d.id in result:
            raise ValueError('duplicate laboratory ID')
        if (not d.default and (d.version!=1 or not callable(d.execute) or not callable(d.verify) or
                              d.capability!='offline' or d.evidence!='finite_observation')):
            raise ValueError('unapproved laboratory capability or missing verifier')
        if (type(d.id) is not str or not d.id or any(not c.isascii() or not (c.isalnum() or c=='_') for c in d.id) or
            len({k for k,_,_ in d.bounds})!=len(d.bounds) or
            any(type(lo) is not int or type(hi) is not int or lo>hi for _,lo,hi in d.bounds) or
            (not d.default and (type(d.pending_limit) is not int or d.pending_limit<2 or type(d.cost_units) is not int or d.cost_units<1))):
            raise ValueError('malformed laboratory bounds')
        result[d.id]=d
    return MappingProxyType(result)


REGISTRY=build_registry(_LEGACY+_NEW)
LEGACY_FAMILIES=tuple(d.id for d in _LEGACY if d.id!='algorithm_invention')
NEW_FAMILIES=tuple(d.id for d in _NEW)
PROPOSAL_FAMILIES=LEGACY_FAMILIES+NEW_FAMILIES


def get(family):
    if type(family) is not str or family not in REGISTRY:
        raise ValueError('unknown family')
    return REGISTRY[family]


def phase_dependency(store,family,parameters,dependencies):
    """Check that holdout/replication depends on the same project's preceding phase."""
    if family!='data_structure_trace' or parameters['phase']==0:
        return True
    import json
    predecessor={**parameters,'phase':parameters['phase']-1}
    for tid in dependencies:
        if type(tid) is not int:
            return False
        row=store.db.execute('SELECT g.family,g.parameters_json,t.stage FROM tasks t JOIN goals g ON g.id=t.goal_id WHERE t.id=?',(tid,)).fetchone()
        if row is not None and row['family']==family and row['stage']=='verify' and json.loads(row['parameters_json'])==predecessor:
            return True
    return False


def schema_prompt(family):
    return ','.join(f'{k}:{lo}..{hi}' for k,lo,hi in get(family).bounds)
