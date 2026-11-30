"""Trusted, immutable laboratory metadata and bounded computational hooks.

Legacy schemas remain version 0 by convention; their historical fingerprints
must not change. New families carry a mandatory version integer in parameters.
No model-provided imports or executable hooks are accepted.
"""
from dataclasses import dataclass
from types import MappingProxyType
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

    def execute(self,p):
        self.validate(p)
        if not self.version:
            from .labs import run
            return run(self.id,p).observations
        if self.id=='graph_invariants':
            return graph_lab.graph_result(p['size'],graph_lab.edges(p['size'],p['seed'],p['shape']))
        if self.id=='weighted_paths':
            return graph_lab.weighted_result(p['size'],graph_lab.weighted_edges(p['size'],p['seed'],p['shape']))
        if self.domain=='data_structures':
            return structure_lab.execute(self.id,p)
        if self.domain=='optimization':
            return optimization_lab.execute(self.id,p)
        raise ValueError('unapproved execution capability')

    def verify(self,p,obs):
        self.validate(p)
        if not self.version:
            from .labs import independently_verify
            return independently_verify(self.id,p,obs)[0]
        if self.id=='graph_invariants':
            return graph_lab.verify_graph(p['size'],graph_lab.edges(p['size'],p['seed'],p['shape']),obs)
        if self.id=='weighted_paths':
            return graph_lab.verify_weighted(p['size'],graph_lab.weighted_edges(p['size'],p['seed'],p['shape']),obs)
        if self.domain=='data_structures':
            return structure_lab.verify(self.id,p,obs)
        if self.domain=='optimization':
            return optimization_lab.verify(self.id,p,obs)
        return False


APPROVED_V1 = frozenset(('graph_invariants','weighted_paths','priority_queue','disjoint_set','trie_prefix','interval_query','knapsack','assignment','subset_search'))
APPROVED_V0 = frozenset(('affine_period','modular_permutation','prime_gaps','sort_benchmark','code_challenge','deep_research','algorithm_invention'))


def build_registry(descriptors):
    out={}
    for lab in descriptors:
        if not isinstance(lab,Lab) or lab.id in out or not lab.id.isidentifier():
            raise ValueError('duplicate or invalid lab identifier')
        if type(lab.version) is not int or lab.version not in (0,1):
            raise ValueError('unknown schema version')
        if lab.id not in (APPROVED_V1 if lab.version else APPROVED_V0) or any(c not in ('docker',) for c in lab.capabilities):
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


def new(id,domain,bounds,observations,concepts,cost=1):
    return Lab(id,domain,(('version',1,1),)+bounds,1,concepts,observations,cost=cost)


seed=('seed',0,999999)
graph_bounds=(('size',0,16),seed,('shape',0,6))
trace_bounds=(('length',0,128),seed,('pattern',0,2))
opt_bounds=(seed,('size',0,8),('effort',1,4096))
REGISTRY=build_registry((
    legacy('affine_period','discrete_dynamics',(('modulus',2,250),('multiplier',0,249),('increment',0,249))),
    legacy('modular_permutation','number_theory',(('modulus',2,250),('factor',0,249))),
    legacy('prime_gaps','number_theory',(('limit',100,5000),)),
    legacy('sort_benchmark','algorithmics',(('length',16,512),seed,('pattern',0,3))),
    legacy('code_challenge','software_engineering',(('challenge',0,5),seed),('docker',),'finite_test'),
    legacy('deep_research','evidence_synthesis',(('topic',0,5),seed),evidence='structural_only'),
    legacy('algorithm_invention','algorithmics',(('width',3,6),seed,('effort',1,128),('stage',0,2))),
    new('graph_invariants','graph_theory',graph_bounds,('component_count','edge_count','degree_sum','bipartite','chromatic_number'),('graph','connectivity','coloring'),8),
    new('weighted_paths','graph_theory',graph_bounds,('edge_count','unreachable_pairs'),('graph','distance','shortest_path'),3),
    new('priority_queue','data_structures',trace_bounds,('operation_count','updates'),('heap','queue','trace')),
    new('disjoint_set','data_structures',trace_bounds,('operation_count','updates'),('union','partition','trace')),
    new('trie_prefix','data_structures',trace_bounds,('operation_count','updates'),('trie','prefix','trace')),
    new('interval_query','data_structures',trace_bounds,('operation_count','updates'),('interval','range','trace')),
    new('knapsack','optimization',opt_bounds+(('capacity',0,32),),('objective','expansions','search_complete','reference_feasible','gap'),('knapsack','search','objective'),4),
    new('assignment','optimization',opt_bounds+(('constraints',0,3),),('objective','expansions','search_complete','reference_feasible','gap'),('assignment','search','objective'),8),
    new('subset_search','optimization',opt_bounds+(('capacity',0,8),),('objective','expansions','search_complete','reference_feasible','gap'),('subset','search','objective'),3),
))
EXPANSION_PENDING_COST_LIMIT=128  # abstract cost units, not elapsed time
NEW_FAMILIES=tuple(k for k,v in REGISTRY.items() if v.version)
LEGACY_FAMILIES=tuple(k for k,v in REGISTRY.items() if not v.version and k!='algorithm_invention')
