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
from . import physics_lab, statistics_lab, ecology_lab, economics_lab, language_lab
from .science_common import METHODS
from . import invention_spaces, software_invention, composition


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
    followup_key: str = 'seed'

    @property
    def method_class(self):
        return {'finite_observation':'exact_finite','finite_test':'exact_finite',
                'structural_only':'structural_source_check'}.get(self.evidence,self.evidence)

    @property
    def uncertainty_kind(self):
        return {'exact_finite':'finite_scope','numerical_approximation':'reference_error_or_rounding',
                'stochastic_estimate':'sampling_interval','simulation':'scenario_sensitivity',
                'structural_source_check':'provenance_only'}[self.method_class]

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
                    method_class=self.method_class,uncertainty_kind=self.uncertainty_kind,
                    pending_limit=self.pending_limit,cost_units=self.cost,
                    schema={'type':'object','additionalProperties':False,
                            'required':[k for k,_,_ in self.bounds],
                            'properties':{k:{'type':'integer','minimum':lo,'maximum':hi}
                                          for k,lo,hi in self.bounds}})

    def sample(self,r):
        return {k:r.randint(lo,hi) for k,lo,hi in self.bounds}

    def followups(self,p):
        if not self.version: return ()
        key=self.followup_key
        if key not in p: return ()
        lo,hi=next((lo,hi) for k,lo,hi in self.bounds if k==key)
        return tuple({**p,key:p[key]+d} for d in (1,-1,2,-2)
                     if lo<=p[key]+d<=hi)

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
        if lab.method_class not in METHODS:
            raise ValueError('unknown evidence method')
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


def new(id,domain,bounds,observations,concepts,cost=1,*,execute,verify,inputs,evidence='finite_observation',followup_key='seed'):
    return Lab(id,domain,(('version',1,1),)+bounds,1,concepts,observations,evidence=evidence,cost=cost,
               execute_hook=execute,verify_hook=verify,input_hook=inputs,followup_key=followup_key)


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
G_FAMILIES=tuple(lab.id for lab in _DESCRIPTORS if lab.version)


def science(id,domain,module,bounds,observations,concepts,method,cost=4,followup='seed'):
    return new(id,domain,bounds,observations,concepts,cost,execute=partial(module.execute,id),
               verify=partial(module.verify,id),inputs=partial(module.inputs,id),
               evidence='finite_observation' if method=='exact_finite' else method,followup_key=followup)


physics_bounds=(('position',-3,3),('velocity',-3,3),('coefficient',1,4),('steps',8,32))
physics_obs=('euler_error_nano','verlet_error_nano','verlet_drift_nano')
prob_bounds=(seed,('samples',16,128))
prob_obs=('sample_size','exact_event_ppm','exact_interval_coverage_ppm','holdout_effect_ppm','holdout_coverage_successes','coverage_replicates','simultaneous_alpha_ppm')
pop_bounds=(('prey',0,100),('growth',0,4),('steps',2,16))
pop_obs=('prey_final_milli','predator_final_milli','endpoint_sensitivity_milli','nonnegative','capacity_respected')
lang_bounds=(seed,('length',0,20))
_SCIENCE=(
    science('harmonic_oscillator','numerical_physics',physics_lab,physics_bounds,physics_obs,('oscillator','integrator','convergence','energy'),'numerical_approximation',8,'steps'),
    science('conservative_fall','numerical_physics',physics_lab,physics_bounds,physics_obs,('gravity','conservative','integrator','energy'),'numerical_approximation',5,'steps'),
    science('random_walk','probability_statistics',statistics_lab,prob_bounds+(('steps',1,8),),prob_obs,('random','walk','probability','confidence','coverage'),'stochastic_estimate',4),
    science('occupancy','probability_statistics',statistics_lab,prob_bounds+(('steps',1,8),('bins',2,8)),prob_obs,('occupancy','distribution','confidence','coverage'),'stochastic_estimate',4),
    science('sampling_estimator','probability_statistics',statistics_lab,prob_bounds+(('steps',1,1),('success_eighths',0,8)),prob_obs,('estimator','bernoulli','confidence','coverage'),'stochastic_estimate',4),
    science('predator_prey','ecology_complex_systems',ecology_lab,pop_bounds+(('predator',0,100),('interaction',0,4),('mortality',0,4)),pop_obs,('ecology','predation','population','sensitivity'),'simulation',3,'steps'),
    science('population_growth','ecology_complex_systems',ecology_lab,pop_bounds,pop_obs,('ecology','logistic','growth','population'),'simulation',2,'steps'),
    science('cellular_automaton','ecology_complex_systems',ecology_lab,(seed,('width',1,16),('rule',0,255),('steps',0,32)),('active_cells','final_hamming','steps'),('automaton','complexity','sensitivity'),'simulation',2),
    science('resource_allocation','economics_social_systems',economics_lab,(seed,('size',1,8),('steps',0,16),('shock',0,4)),('total_resources','unmet_baseline','unmet_scenario','unmet_delta'),('resource','allocation','conservation','scenario'),'simulation',2),
    science('market_clearing','economics_social_systems',economics_lab,(seed,('size',1,8),('shock',-4,4)),('quantity_baseline','quantity_scenario','surplus_delta'),('market','auction','clearing','accounting'),'simulation',4),
    science('network_diffusion','economics_social_systems',economics_lab,(seed,('size',1,8),('steps',0,16),('threshold',0,8)),('active_baseline','active_scenario','active_delta'),('network','diffusion','threshold','scenario'),'simulation',2),
    science('finite_automata','linguistics_information',language_lab,lang_bounds+(('language',0,2),),('accepted_count','case_count'),('automaton','language','recognition'),'exact_finite',1),
    science('grammar_acceptance','linguistics_information',language_lab,lang_bounds+(('language',0,2),),('accepted_count','case_count'),('grammar','language','acceptance'),'exact_finite',2),
    science('edit_distance','linguistics_information',language_lab,lang_bounds+(('other_length',0,20),),('distance','reverse_distance','left_length','right_length'),('edit','distance','language'),'exact_finite',2),
    science('corpus_information','linguistics_information',language_lab,(seed,('length',0,128),('alphabet',1,8)),('token_count','vocabulary_size','entropy_microbits'),('corpus','entropy','frequency','information'),'numerical_approximation',2),
)
SCIENCE_FAMILIES=tuple(lab.id for lab in _SCIENCE)
_DESCRIPTORS+=_SCIENCE
_J=(
    new('general_invention','generalized_invention',(seed,('domain',0,3),('effort',1,4)),
        ('all_correct','improved','candidate_count','holdout_cost','baseline_cost','replication_cost'),
        ('invention','algorithm','symbolic','replication','counterexample'),8,
        execute=invention_spaces.discover,verify=invention_spaces.verify,
        inputs=lambda p:{'domain':invention_spaces.DOMAINS[p['domain']],'effort':p['effort']}),
    Lab('software_invention','software_engineering',
        (('version',1,1),seed,('effort',1,3)),1,
        ('invention','software','library','isolation','replication'),('all_passed','candidate_count'),
        capabilities=('docker',),evidence='finite_test',pending_limit=2,cost=8,
        execute_hook=software_invention.no_offline_execute,verify_hook=software_invention.no_offline_verify,
        input_hook=software_invention.inputs),
)
J_FAMILIES=tuple(lab.id for lab in _J)
_DESCRIPTORS+=_J
_K=(new(composition.FAMILY,'controlled_composition',
        (('proposal',1,2**31-1),('run',0,composition.MAX_RUNS-1),seed,('metric',0,1),
         ('size_min',1,composition.MAX_SIZE),('size_max',1,composition.MAX_SIZE),('shape',0,7),('cases',2,composition.MAX_CASES)),
        ('cases','metric','total'),('composition','laboratory','canary','graph','verification'),8,
        execute=composition.no_offline_execute,verify=composition.verify,inputs=partial(composition.inputs,partition='discovery')),)
K_FAMILIES=tuple(lab.id for lab in _K)
_DESCRIPTORS+=_K
APPROVED=MappingProxyType({lab.id:lab for lab in _DESCRIPTORS})
REGISTRY=build_registry(_DESCRIPTORS)
EXPANSION_PENDING_COST_LIMIT=128  # abstract cost units, not elapsed time
NEW_FAMILIES=G_FAMILIES  # retained Campaign G public portfolio
EXPANSION_FAMILIES=G_FAMILIES+SCIENCE_FAMILIES
LEGACY_FAMILIES=tuple(k for k,v in REGISTRY.items() if not v.version and k!='algorithm_invention')
