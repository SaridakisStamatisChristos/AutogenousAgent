"""Trusted, immutable laboratory metadata and bounded computational hooks.

Legacy schemas remain version 0 by convention; their historical fingerprints
must not change. New families carry a mandatory version integer in parameters.
No model-provided imports or executable hooks are accepted.
"""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Callable
from functools import partial
from . import graph_lab, structure_lab, optimization_lab


@dataclass(frozen=True)
class Lab:
    id: str
    domain: str
    bounds: tuple
    version: int = 0
    concepts: tuple = ()
    observations: tuple = ()
    capabilities: tuple = ()
    evidence: str = 'finite_observation'
    pending_limit: int = 8
    cost: int = 1
    execute_hook: Callable | None = None
    verify_hook: Callable | None = None
    input_hook: Callable | None = None

    def validate(self,p):
        if type(p) is not dict or set(p)!=set(k for k,_,_ in self.bounds):
            raise ValueError('unknown or unexpected parameters')
        for k,lo,hi in self.bounds:
            if type(p[k]) is not int or not lo<=p[k]<=hi:
                raise ValueError(f'{k} outside bounded integer range [{lo}, {hi}]')

    def schema(self):
        return ','.join(f'{k}:{lo}..{hi}' for k,lo,hi in self.bounds)

    def metadata(self):
        return dict(id=self.id,domain=self.domain,schema_version=self.version,
                    capabilities=list(self.capabilities),evidence=self.evidence,
                    pending_limit=self.pending_limit,cost_units=self.cost,
                    schema={'type':'object','additionalProperties':False,
                            'required':[k for k,_,_ in self.bounds],
                            'properties':{k:{'type':'integer','minimum':lo,'maximum':hi}
                                          for k,lo,hi in self.bounds}})

    def sample(self,r):
        return {k:r.randint(lo,hi) for k,lo,hi in self.bounds}

    def followups(self,p):
        if not self.version: return ()
        if 'seed' not in p: return ()
        return tuple({**p,'seed':p['seed']+d} for d in (1,-1,2,-2)
                     if 0<=p['seed']+d<=999999)

    def inputs(self,p):
        self.validate(p)
        if self.input_hook is None:
            raise ValueError('legacy input materialization uses existing adapter')
        return self.input_hook(p)

    def execute(self,p):
        self.validate(p)
        if not self.version:
            from .labs import run
            return run(self.id,p).observations
        return self.execute_hook(p)

    def verify(self,p,obs):
        self.validate(p)
        if not self.version:
            from .labs import independently_verify
            return independently_verify(self.id,p,obs)[0]
        return self.verify_hook(p,obs)


def graph_inputs(p):
    return graph_lab.edges(p['size'],p['seed'],p['shape'])


def weighted_inputs(p):
    return graph_lab.weighted_edges(p['size'],p['seed'],p['shape'])


def trace_inputs(p):
    return structure_lab.trace(p['seed'],p['length'],p['pattern'])


def graph_execute(p):
    return graph_lab.graph_result(p['size'],graph_inputs(p))


def graph_verify(p,obs):
    return graph_lab.verify_graph(p['size'],graph_inputs(p),obs)


def weighted_execute(p):
    return graph_lab.weighted_result(p['size'],weighted_inputs(p))


def weighted_verify(p,obs):
    return graph_lab.verify_weighted(p['size'],weighted_inputs(p),obs)


def build_registry(descriptors):
    out={}
    for lab in descriptors:
        if not isinstance(lab,Lab) or lab.id in out or not lab.id.isidentifier():
            raise ValueError('duplicate or invalid lab identifier')
        if type(lab.version) is not int or lab.version not in (0,1):
            raise ValueError('unknown schema version')
        if APPROVED.get(lab.id) != lab or any(c not in ('docker',) for c in lab.capabilities):
            raise ValueError('unapproved laboratory capability')
        keys=set()
        for key,lo,hi in lab.bounds:
            if key in keys or type(lo) is not int or type(hi) is not int or lo>hi:
                raise ValueError('invalid bounds')
            keys.add(key)
        if lab.version and ('version',lab.version,lab.version) not in lab.bounds:
            raise ValueError('version must be pinned in parameters')
        out[lab.id]=lab
    return MappingProxyType(out)


def legacy(id,domain,bounds,capabilities=(),evidence='finite_observation'):
    return Lab(id,domain,bounds,capabilities=capabilities,evidence=evidence)


def new(id,domain,bounds,observations,concepts,cost=1,*,execute,verify,inputs):
    return Lab(id,domain,(('version',1,1),)+bounds,1,concepts,observations,cost=cost,
               execute_hook=execute,verify_hook=verify,input_hook=inputs)


def structure(id,observations,concepts):
    return new(id,'data_structures',trace_bounds,observations,concepts,
               execute=partial(structure_lab.execute,id),verify=partial(structure_lab.verify,id),inputs=trace_inputs)


def optimization(id,bounds,concepts,cost):
    return new(id,'optimization',bounds,('objective','expansions','search_complete','reference_feasible','gap'),concepts,cost,
               execute=partial(optimization_lab.execute,id),verify=partial(optimization_lab.verify,id),inputs=partial(optimization_lab.instance,id))


seed=('seed',0,999999)
graph_bounds=(('size',0,16),seed,('shape',0,6))
trace_bounds=(('length',0,128),seed,('pattern',0,2))
opt_bounds=(seed,('size',0,8),('effort',1,4096))
_DESCRIPTORS=(
    legacy('affine_period','discrete_dynamics',(('modulus',2,250),('multiplier',0,249),('increment',0,249))),
    legacy('modular_permutation','number_theory',(('modulus',2,250),('factor',0,249))),
    legacy('prime_gaps','number_theory',(('limit',100,5000),)),
    legacy('sort_benchmark','algorithmics',(('length',16,512),seed,('pattern',0,3))),
    legacy('code_challenge','software_engineering',(('challenge',0,5),seed),('docker',),'finite_test'),
    legacy('deep_research','evidence_synthesis',(('topic',0,5),seed),evidence='structural_only'),
    legacy('algorithm_invention','algorithmics',(('width',3,6),seed,('effort',1,128),('stage',0,2))),
    new('graph_invariants','graph_theory',graph_bounds,('component_count','edge_count','degree_sum','bipartite','chromatic_number'),('graph','connectivity','coloring'),8,execute=graph_execute,verify=graph_verify,inputs=graph_inputs),
    new('weighted_paths','graph_theory',graph_bounds,('edge_count','unreachable_pairs'),('graph','distance','shortest_path'),3,execute=weighted_execute,verify=weighted_verify,inputs=weighted_inputs),
    structure('priority_queue',('operation_count','updates'),('heap','queue','trace')),
    structure('disjoint_set',('operation_count','updates'),('union','partition','trace')),
    structure('trie_prefix',('operation_count','updates'),('trie','prefix','trace')),
    structure('interval_query',('operation_count','updates'),('interval','range','trace')),
    optimization('knapsack',opt_bounds+(('capacity',0,32),),('knapsack','search','objective'),4),
    optimization('assignment',opt_bounds+(('constraints',0,3),),('assignment','search','objective'),8),
    optimization('subset_search',opt_bounds+(('capacity',0,8),),('subset','search','objective'),3),
)
APPROVED=MappingProxyType({lab.id:lab for lab in _DESCRIPTORS})
REGISTRY=build_registry(_DESCRIPTORS)
EXPANSION_PENDING_COST_LIMIT=128  # abstract cost units, not elapsed time
NEW_FAMILIES=tuple(k for k,v in REGISTRY.items() if v.version)
LEGACY_FAMILIES=tuple(k for k,v in REGISTRY.items() if not v.version and k!='algorithm_invention')
