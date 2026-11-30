"""K v1: closed, typed composition of reviewed G graph primitives.

No user-controlled imports, paths, code, network or credentials. The proposal
is data; the interpreter dispatches only through this immutable operator set.
"""
import hashlib
import json
import re
from random import Random
from types import MappingProxyType
from . import graph_lab
from .store import canon

VERSION=1
FAMILY='composed_lab'
CAPABILITY='trusted_graph_v1'
MAX_CASES=8
MAX_SIZE=8
MAX_RUNS=8
MAX_COST=24000
IDENT=re.compile(r'[a-z][a-z0-9_]{0,47}',re.ASCII)
METRICS=('reachable_pairs','finite_diameter')
QUESTIONS=('How many ordered distinct vertex pairs are mutually reachable?',
           'What is the maximum finite shortest path length?')
OUTPUTS=({'type':'integer','unit':'vertex_pairs'}, {'type':'integer','unit':'edges'})
SIGNATURES=(
    ('graph_generate_v1','graph_parameters','vertices','simple_graph','vertices'),
    ('graph_bfs_v1','simple_graph','vertices','distance_matrix','edges'),
    ('graph_pair_count_v1','distance_matrix','edges','integer','vertex_pairs'),
    ('graph_diameter_v1','distance_matrix','edges','integer','edges'),
)
TRUSTED=MappingProxyType({x[0]:x[1:] for x in SIGNATURES})
ORACLES=('floyd_pair_count_v1','floyd_diameter_v1')
VERIFIERS=('strict_exact_v1',)
KEYS={'version','question','domain','input','output','evidence','parameters','objective',
      'termination','operators','verifier','oracle','dataset','cost','risks','approval','tests','metric'}


def digest(obj):return hashlib.sha256(canon(obj).encode('utf-8')).hexdigest()


def integer(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:raise ValueError('integer outside approved bound')
    return v


def identifier(v):
    if type(v) is not str or IDENT.fullmatch(v) is None:raise ValueError('invalid inert operator identifier')
    return v


def typed(typ,unit):return {'type':typ,'unit':unit}


def node(op,it,iu,ot,ou):return {'id':op,'input':typed(it,iu),'output':typed(ot,ou)}


def estimate(hi,cases):
    # Conservative abstract bound for BFS plus Floyd and reduction in one run.
    return 2*cases*(hi**3+hi**3+4*hi**2+1)


def proposal(metric=0,lo=1,hi=6,shape=7,cases=4):
    integer(metric,0,1);integer(lo,1,MAX_SIZE);integer(hi,lo,MAX_SIZE)
    integer(shape,0,7);integer(cases,2,MAX_CASES)
    return {'version':1,'question':QUESTIONS[metric],'domain':'graph_theory',
            'input':typed('graph_parameters','vertices'),'output':dict(OUTPUTS[metric]),
            'evidence':'exact_finite','metric':metric,
            'parameters':{'size_min':lo,'size_max':hi,'shape':shape,'seed_min':0,'seed_max':999999},
            'objective':'measure_finite_graph_metric','termination':{'cases':cases,'timeout_seconds':5},
            'operators':[node(*SIGNATURES[i]) for i in (0,1,2+metric)],
            'verifier':'strict_exact_v1','oracle':ORACLES[metric],
            'dataset':{'kind':'synthetic_seeded_graph','external_sources':False},
            'cost':{'unit':'abstract_operations_upper_bound','per_run':estimate(hi,cases)},
            'risks':['finite_scope','resource_exhaustion','incorrect_verifier'],
            'approval':{'capabilities':[CAPABILITY],'operator_required':True,'activation_required':True},
            'tests':{'fixture_suite':'graph_exhaustive_v1','partitions':['discovery','hidden'],
                     'mutations':['wrong_value','boolean_value','missing_case','wrong_input_digest']}}


def normalize(p):
    """Only finite enums, bounded integers and inert identifier fields accepted."""
    if type(p) is not dict or set(p)!=KEYS:raise ValueError('invalid proposal fields')
    integer(p['version'],1,1);metric=integer(p['metric'],0,1)
    q=p['parameters'];t=p['termination']
    if type(q) is not dict or set(q)!={'size_min','size_max','shape','seed_min','seed_max'}:raise ValueError('invalid parameter schema')
    if type(t) is not dict or set(t)!={'cases','timeout_seconds'}:raise ValueError('invalid termination schema')
    expected=proposal(metric,q['size_min'],q['size_max'],q['shape'],t['cases'])
    if expected['cost']['per_run']>MAX_COST:raise ValueError('resource estimate exceeds cap')
    if type(p['operators']) is not list or len(p['operators'])!=3:raise ValueError('exactly three typed stages required')
    normalized=[]
    for actual,want in zip(p['operators'],expected['operators']):
        if type(actual) is not dict or set(actual)!=set(want):raise ValueError('invalid operator fields')
        identifier(actual['id'])
        if not graph_lab.same(actual['input'],want['input']) or not graph_lab.same(actual['output'],want['output']):
            raise ValueError('operator units/type mismatch')
        normalized.append({**want,'id':actual['id']})
    expected['operators']=normalized
    for key in ('verifier','oracle'):expected[key]=identifier(p[key])
    if not graph_lab.same(p,expected):raise ValueError('inconsistent or unapproved proposal contract')
    return expected


def compile_plan(p,capabilities):
    p=normalize(p);metric=p['metric']
    wanted=[SIGNATURES[i][0] for i in (0,1,2+metric)]
    missing=[]
    for actual,want in zip(p['operators'],wanted):
        if actual['id'] not in TRUSTED:missing.append('operator:'+actual['id'])
        elif actual['id']!=want:raise ValueError('registered operator in incompatible position')
    if p['verifier'] not in VERIFIERS:missing.append('verifier:'+p['verifier'])
    if p['oracle'] not in ORACLES:missing.append('oracle:'+p['oracle'])
    elif p['oracle']!=ORACLES[metric]:raise ValueError('oracle output contract mismatch')
    if p['oracle'] in [n['id'] for n in p['operators']] or p['oracle']==p['verifier']:
        raise ValueError('circular oracle')
    if CAPABILITY not in capabilities:missing.append('capability:'+CAPABILITY)
    if missing:return None,sorted(set(missing))
    return {'version':1,'proposal_sha256':digest(p),'metric':metric,
            'operators':wanted,'oracle':ORACLES[metric],'verifier':VERIFIERS[0],
            'parameters':p['parameters'],'cases':p['termination']['cases'],
            'cost':p['cost']['per_run'],'capabilities':[CAPABILITY]},[]


def reduce_metric(metric,dist):
    if metric==0:return sum(i!=j and x>=0 for i,row in enumerate(dist) for j,x in enumerate(row))
    return max((x for row in dist for x in row),default=0)


def produce(metric,n,edges):
    adj=graph_lab.adjacency(n,edges)
    matrix=[graph_lab.distances(adj,i) for i in range(n)]
    return reduce_metric(metric,matrix)


def oracle(metric,n,edges):
    # Separate Floyd-Warshall implementation and reduction; no BFS or
    # producer aggregation. Shared canonical input contract only.
    inf=n+1
    d=[[0 if i==j else inf for j in range(n)] for i in range(n)]
    for a,b in edges:d[a][b]=d[b][a]=1
    for k in range(n):
        for i in range(n):
            for j in range(n):
                if d[i][k]+d[k][j]<d[i][j]:d[i][j]=d[i][k]+d[k][j]
    if metric==0:return sum(2 for i in range(n) for j in range(i+1,n) if d[i][j]!=inf)
    return max((d[i][j] for i in range(n) for j in range(i+1,n) if d[i][j]!=inf),default=0)


def validate_params(p):
    keys={'version','proposal','run','seed','metric','size_min','size_max','shape','cases'}
    if type(p) is not dict or set(p)!=keys:raise ValueError('invalid composed run parameters')
    integer(p['version'],1,1);integer(p['proposal'],1,2**31-1);integer(p['run'],0,MAX_RUNS-1)
    integer(p['seed'],0,999999);integer(p['metric'],0,1)
    integer(p['size_min'],1,MAX_SIZE);integer(p['size_max'],p['size_min'],MAX_SIZE)
    integer(p['shape'],0,7);integer(p['cases'],2,MAX_CASES)
    if estimate(p['size_max'],p['cases'])>MAX_COST:raise ValueError('run resource cap')


def inputs(p,partition):
    validate_params(p)
    if partition not in ('discovery','hidden'):raise ValueError('invalid partition')
    # Distinct seed streams, and hidden graph shape/seed namespace. No secret
    # blinding against an operator with repository access is claimed.
    r=Random(int(digest({'protocol':1,'run':p,'partition':partition}),16))
    result=[]
    for i in range(p['cases']):
        n=r.randint(p['size_min'],p['size_max'])
        seed=r.randrange(500000)+(500000 if partition=='hidden' else 0)
        shape=(i%4 if partition=='discovery' else 4+i%3) if p['shape']==7 else p['shape']
        edges=graph_lab.edges(n,seed,shape)
        result.append({'n':n,'seed':seed,'shape':shape,'edges':[list(e) for e in edges]})
    return result


def records(p,partition,fn):
    result=[]
    for c in inputs(p,partition):
        result.append({'input_sha256':digest(c),'value':fn(p['metric'],c['n'],c['edges'])})
    return result


def no_offline_execute(p):
    validate_params(p)
    raise ValueError('controlled composition requires scoped operator dispatch')


def execute(p):
    validate_params(p)
    data=records(p,'discovery',produce)
    return {'protocol':1,'cases':len(data),'values':data,'metric':p['metric'],
            'total':sum(x['value'] for x in data)}


def verify(p,obs):
    try:
        validate_params(p)
        data=records(p,'discovery',oracle)
        return graph_lab.same(obs,{'protocol':1,'cases':len(data),'values':data,
                                  'metric':p['metric'],'total':sum(x['value'] for x in data)})
    except (ValueError,TypeError,KeyError):return False


def hidden(p):
    return {'partition':'hidden','observed':records(p,'hidden',produce)}


def verify_hidden(p,evidence):
    return graph_lab.same(evidence,{'partition':'hidden','observed':records(p,'hidden',oracle)})


def review(p,capabilities):
    """Falsify verifier on exhaustive small independent fixtures and mutations."""
    p=normalize(p)
    try:plan,missing=compile_plan(p,capabilities)
    except ValueError as exc:return {'state':'rejected','missing':[],'reason':str(exc),'fixtures':0,'mutations':0}
    if missing:return {'state':'missing','missing':missing,'reason':'requires reviewed development or capability','fixtures':0,'mutations':0}
    from itertools import combinations
    metric=p['metric'];fixtures=0
    for n in range(1,5):
        pairs=list(combinations(range(n),2))
        for mask in range(1<<len(pairs)):
            edges=[list(x) for i,x in enumerate(pairs) if mask>>i&1]
            want=oracle(metric,n,edges)
            # Independent path enumeration for fixture oracle, not producer.
            def paths(a,b,seen):
                if a==b:return 0
                lengths=[1+v for x,y in edges for z in ([y] if x==a else [x] if y==a else [])
                         if z not in seen for v in [paths(z,b,seen|{z})] if v is not None]
                return min(lengths,default=None)
            values=[paths(a,b,{a}) for a in range(n) for b in range(n) if a!=b]
            independent=sum(x is not None for x in values) if metric==0 else max((x for x in values if x is not None),default=0)
            if want!=independent or produce(metric,n,edges)!=want:
                return {'state':'rejected','missing':[],'reason':'fixture counterexample','fixtures':fixtures,'mutations':0,
                        'counterexample':{'n':n,'edges':edges,'expected':independent}}
            fixtures+=1
    params={'version':1,'proposal':1,'run':0,'seed':0,'metric':metric,'size_min':p['parameters']['size_min'],
            'size_max':p['parameters']['size_max'],'shape':p['parameters']['shape'],'cases':plan['cases']}
    obs=execute(params)
    import copy
    mutants=[]
    m=copy.deepcopy(obs);m['values'][0]['value']+=1;mutants.append(m)
    m=copy.deepcopy(obs);m['values'][0]['value']=True;mutants.append(m)
    m=copy.deepcopy(obs);m['values'].pop();mutants.append(m)
    m=copy.deepcopy(obs);m['values'][0]['input_sha256']='0'*64;mutants.append(m)
    if not verify(params,obs) or any(verify(params,m) for m in mutants):
        return {'state':'rejected','missing':[],'reason':'verifier mutation survived','fixtures':fixtures,'mutations':0}
    return {'state':'passed','missing':[],'reason':'independent finite fixtures and verifier mutations passed',
            'fixtures':fixtures,'mutations':len(mutants),'plan_sha256':digest(plan),'capabilities':list(capabilities)}


def isolated(p,partition):
    """Dedicated bounded worker for trusted composition only; never model code."""
    import os,subprocess,sys
    from pathlib import Path
    validate_params(p)
    if partition not in ('discovery','hidden'):raise ValueError('invalid partition')
    # -I ignores PYTHONPATH/user site; import only from the installed trusted
    # package directory. The worker receives only validated typed parameters.
    root=str(Path(__file__).resolve().parent.parent)
    program="import sys,json;sys.path.insert(0,"+repr(root)+");from autogenesis.composition import worker;worker()"
    r=subprocess.run([sys.executable,'-I','-c',program],input=canon({'parameters':p,'partition':partition}),
                     text=True,capture_output=True,timeout=5,env={'PATH':os.defpath,'PYTHONHASHSEED':'0','LANG':'C'})
    if r.returncode or len(r.stdout)>16000:raise RuntimeError('bounded trusted worker failed')
    return json.loads(r.stdout)


def worker():
    import sys
    raw=sys.stdin.read(16001)
    if len(raw)>16000:raise ValueError('worker input cap')
    req=json.loads(raw)
    if type(req) is not dict or set(req)!={'parameters','partition'}:raise ValueError('worker contract')
    p=req['parameters'];validate_params(p)
    if req['partition']=='discovery':result=execute(p)
    elif req['partition']=='hidden':result=hidden(p)
    else:raise ValueError('unknown worker partition')
    print(canon(result))
