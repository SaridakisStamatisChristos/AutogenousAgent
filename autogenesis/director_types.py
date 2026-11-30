"""Versioned declarative hypothesis and data-flow contracts; no executable input."""
from hashlib import sha256
from operator import eq, ne, lt, le, gt, ge
from types import MappingProxyType
from .registry import REGISTRY
from .store import canon

OPS=MappingProxyType({'eq':eq,'ne':ne,'lt':lt,'le':le,'gt':gt,'ge':ge})
# Only explicitly reviewed scalar observations with known units are eligible.
UNITS=MappingProxyType({
    'graph_invariants':{'edge_count':'edges','component_count':'components','degree_sum':'degree','chromatic_number':'colors','bipartite':'boolean'},
    'weighted_paths':{'edge_count':'edges','unreachable_pairs':'pairs'},
    'priority_queue':{'operation_count':'operations','updates':'operations'},
    'disjoint_set':{'operation_count':'operations','updates':'operations'},
    'trie_prefix':{'operation_count':'operations','updates':'operations'},
    'interval_query':{'operation_count':'operations','updates':'operations'},
    'harmonic_oscillator':{'verlet_drift_nano':'nanojoules','euler_error_nano':'normalized_nano','verlet_error_nano':'normalized_nano'},
    'conservative_fall':{'verlet_drift_nano':'nanojoules','euler_error_nano':'normalized_nano','verlet_error_nano':'normalized_nano'},
    'random_walk':{'exact_event_ppm':'probability_ppm','holdout_effect_ppm':'signed_probability_ppm','sample_size':'trials'},
    'occupancy':{'exact_event_ppm':'probability_ppm','holdout_effect_ppm':'signed_probability_ppm','sample_size':'trials'},
    'sampling_estimator':{'exact_event_ppm':'probability_ppm','holdout_effect_ppm':'signed_probability_ppm','sample_size':'trials'},
    'population_growth':{'prey_final_milli':'population_milli','predator_final_milli':'population_milli','nonnegative':'boolean'},
    'predator_prey':{'prey_final_milli':'population_milli','predator_final_milli':'population_milli','nonnegative':'boolean'},
    'cellular_automaton':{'active_cells':'cells','final_hamming':'cells','steps':'generations'},
    'resource_allocation':{'total_resources':'resource_tokens','unmet_baseline':'resource_tokens','unmet_scenario':'resource_tokens','unmet_delta':'resource_tokens'},
    'market_clearing':{'quantity_baseline':'goods','quantity_scenario':'goods','surplus_delta':'market_tokens'},
    'network_diffusion':{'active_baseline':'nodes','active_scenario':'nodes','active_delta':'nodes'},
    'finite_automata':{'accepted_count':'strings','case_count':'strings'},
    'grammar_acceptance':{'accepted_count':'strings','case_count':'strings'},
    'edit_distance':{'distance':'edits','reverse_distance':'edits','left_length':'symbols','right_length':'symbols'},
    'corpus_information':{'entropy_microbits':'microbits_per_token','token_count':'tokens','vocabulary_size':'types'},
    'knapsack':{'expansions':'search_expansions','search_complete':'boolean','reference_feasible':'boolean'},
    'assignment':{'expansions':'search_expansions','search_complete':'boolean','reference_feasible':'boolean'},
    'subset_search':{'expansions':'search_expansions','search_complete':'boolean','reference_feasible':'boolean'},
})


def digest(value):
    return sha256(canon(value).encode('utf-8')).hexdigest()


def exact_keys(obj,keys):
    if type(obj) is not dict or set(obj)!=set(keys.split()):
        raise ValueError('unexpected typed record fields')


def integer(x,lo=0,hi=2**63-1):
    if type(x) is not int or not lo<=x<=hi:
        raise ValueError('integer outside bounded range')
    return x


def hypothesis(raw):
    exact_keys(raw,'version family field unit op value scope parent')
    integer(raw['version'],1,1)
    f=raw['family'];field=raw['field'];unit=raw['unit'];op=raw['op']
    if (type(f) is not str or f not in UNITS or type(field) is not str or field not in UNITS[f]
            or unit!=UNITS[f][field] or type(op) is not str or op not in OPS):
        raise ValueError('unregistered observation, unit or operation')
    value=raw['value']
    if unit=='boolean':
        if type(value) is not bool or op not in ('eq','ne'): raise ValueError('invalid boolean predicate')
    else: integer(value,-10**12,10**12)
    scope=raw['scope'];bounds={k:(lo,hi) for k,lo,hi in REGISTRY[f].bounds}
    if type(scope) is not dict or len(scope)>len(bounds): raise ValueError('invalid scope')
    for key,span in scope.items():
        if key not in bounds or type(span) is not list or len(span)!=2:
            raise ValueError('invalid scope variable')
        lo,hi=bounds[key];integer(span[0],lo,hi);integer(span[1],span[0],hi)
    parent=raw['parent']
    if parent is not None and (type(parent) is not str or len(parent)!=64 or any(c not in '0123456789abcdef' for c in parent)):
        raise ValueError('invalid parent')
    return {**raw,'scope':{k:scope[k] for k in sorted(scope)}}


def assess(h,source):
    h=hypothesis(h)
    if source['family']!=h['family'] or any(not lo<=source['parameters'][k]<=hi for k,(lo,hi) in h['scope'].items()):
        return 'out_of_scope'
    value=source['observations'].get(h['field'])
    if source['status']!='verified' or (type(value) is not (bool if h['unit']=='boolean' else int)):
        return 'unknown'
    return 'supports' if OPS[h['op']](value,h['value']) else 'counterexample'


# Adapter version is part of the immutable data-flow identity. These are
# synthetic transformations, not logical implications between disciplines.
ADAPTERS=MappingProxyType({
    'graph_knapsack_v1':('graph_invariants','knapsack','edge count -> synthetic token capacity; graph identity -> deterministic instance seed'),
    'automaton_sampling_v1':('cellular_automaton','sampling_estimator','terminal active fraction -> nearest eighth Bernoulli parameter'),
})


def adapt(name,source,replicate=0):
    integer(replicate,0,15)
    if type(name) is not str or name not in ADAPTERS: raise ValueError('unregistered adapter')
    f,target,_=ADAPTERS[name]
    if source['family']!=f or source['status']!='verified':
        raise ValueError('adapter requires independently verified source family')
    p=source['parameters'];obs=source['observations']
    REGISTRY[f].validate(p)
    seed=int(digest({'adapter':name,'parameters':p,'observations':obs,'replicate':replicate})[:16],16)%1000000
    if name=='graph_knapsack_v1':
        edges=integer(obs.get('edge_count'),0,p['size']*(p['size']-1)//2)
        q={'version':1,'seed':seed,'size':min(8,p['size']),'capacity':min(32,edges),'effort':4096}
    else:
        active=integer(obs.get('active_cells'),0,p['width'])
        q={'version':1,'seed':seed,'steps':1,'samples':128,
           'success_eighths':(16*active+p['width'])//(2*p['width'])}
    REGISTRY[target].validate(q)
    return target,q


def concepts(family):
    lab=REGISTRY[family]
    from .knowledge import FAMILY_CONCEPTS
    return tuple(f'{lab.domain}:v{lab.version}:{term}' for term in sorted(set(FAMILY_CONCEPTS[family])))


def page(after,limit):
    integer(after);integer(limit,1,50)


def project_plan(raw,allowed,max_steps=2,max_cost=128):
    """Typed two-stage DAG: target parameters are exclusively adapter-derived."""
    exact_keys(raw,'version steps')
    integer(raw['version'],1,1);integer(max_steps,1,4);integer(max_cost,1,128)
    steps=raw['steps']
    if type(steps) is not list or len(steps)!=2 or len(steps)>max_steps:
        raise ValueError('registered project requires two stages')
    source,target=steps
    exact_keys(source,'family parameters after')
    exact_keys(target,'family adapter after')
    if type(source['after']) is not list or source['after'] or type(target['after']) is not list or len(target['after'])!=1 or type(target['after'][0]) is not int or target['after'][0]!=0:
        raise ValueError('project dependencies must point backward exactly once')
    name=target['adapter']
    if type(name) is not str or name not in ADAPTERS:
        raise ValueError('unregistered project adapter')
    f,t,_=ADAPTERS[name]
    if source['family']!=f or target['family']!=t or f not in allowed or t not in allowed:
        raise ValueError('project capability or adapter type mismatch')
    REGISTRY[f].validate(source['parameters'])
    if 2*(REGISTRY[f].cost+REGISTRY[t].cost)>max_cost:
        raise ValueError('project exceeds registered cost bound')
    return {'version':1,'steps':[{'family':f,'parameters':source['parameters'],'after':[]},
                                {'family':t,'adapter':name,'after':[0]}]}


def make_plan(name,parameters):
    f,t,_=ADAPTERS[name]
    return project_plan({'version':1,'steps':[{'family':f,'parameters':parameters,'after':[]},
                       {'family':t,'adapter':name,'after':[0]}]},(f,t))


def revision_from_observation(parent,source):
    """A discovery-derived candidate, never confirmation by its originating data."""
    if parent['op']!='le' or parent['unit']=='boolean' or parent['parent'] is not None:
        return None
    if assess(parent,source)!='counterexample':
        return None
    value=source['observations'][parent['field']]
    if type(value) is not int or not -10**12<=value<=10**12:
        return None
    return hypothesis({**parent,'parent':digest(parent),'value':value})
