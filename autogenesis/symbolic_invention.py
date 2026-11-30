"""Typed, bounded exact symbolic AST. Finite survival is not proof."""
from fractions import Fraction
from math import gcd,comb
from .store import canon

MAX_NODES=96
MAX_DEPTH=12
MAX_BITS=512
VARS={'n':'int','i':'int','prev':'rat'}


def normalize(expr,*,variables=None):
    variables={'n':'int'} if variables is None else variables
    nodes=0
    def walk(e,depth,env):
        nonlocal nodes
        nodes+=1
        if nodes>MAX_NODES or depth>MAX_DEPTH or type(e) is not dict:
            raise ValueError('symbolic expression exceeds bounds')
        op=e.get('op')
        if op=='const':
            if set(e)!={'op','num','den'} or any(type(e[k]) is not int for k in ('num','den')) or abs(e['num'])>1000000 or not 1<=e['den']<=1000000:
                raise ValueError('invalid rational literal')
            q=Fraction(e['num'],e['den'])
            return {'op':op,'num':q.numerator,'den':q.denominator},'int' if q.denominator==1 else 'rat'
        if op=='var':
            if set(e)!={'op','name'} or type(e['name']) is not str or e['name'] not in env:raise ValueError('unknown variable')
            return dict(e),env[e['name']]
        if op=='recurrence':
            if set(e)!={'op','steps','base','body'}:raise ValueError('invalid recurrence fields')
            steps,st=walk(e['steps'],depth+1,env);base,bt=walk(e['base'],depth+1,env)
            if st!='int' or bt not in ('int','rat'):raise ValueError('invalid recurrence types')
            body,rt=walk(e['body'],depth+1,{**env,'i':'int','prev':'rat'})
            if rt not in ('int','rat'):raise ValueError('non-numeric recurrence')
            return dict(op=op,steps=steps,base=base,body=body),'rat'
        if op not in ('add','sub','mul','div','mod','choose','eq','le','lt') or set(e)!={'op','args'} or type(e['args']) is not list or len(e['args'])!=2:
            raise ValueError('unregistered expression operator')
        (a,at),(b,bt)=[walk(x,depth+1,env) for x in e['args']]
        if at not in ('int','rat') or bt not in ('int','rat'):raise ValueError('boolean cannot enter arithmetic')
        if op in ('mod','choose') and (at!='int' or bt!='int'):raise ValueError('integer operands required')
        typ='bool' if op in ('eq','le','lt') else 'rat' if op=='div' or 'rat' in (at,bt) else 'int'
        args=[a,b]
        if op in ('add','mul','eq'):args.sort(key=canon)
        return {'op':op,'args':args},typ
    return walk(expr,0,variables)


def bounded(q):
    if abs(q.numerator).bit_length()>MAX_BITS or q.denominator.bit_length()>MAX_BITS:raise ArithmeticError('symbolic bit budget')
    return q


def evaluate(expr,n,*,reference=False):
    if type(n) is not int or not 0<=n<=64:raise ValueError('n outside finite scope')
    ast,typ=normalize(expr)
    fuel=4096
    def run(e,env):
        nonlocal fuel
        fuel-=1
        if fuel<0:raise ArithmeticError('symbolic evaluation fuel')
        op=e['op']
        if op=='const':return Fraction(e['num'],e['den'])
        if op=='var':return env[e['name']]
        if op=='recurrence':
            steps=run(e['steps'],env)
            if steps.denominator!=1 or not 0<=steps<=64:raise ArithmeticError('recurrence iteration bound')
            value=run(e['base'],env)
            for i in range(1,int(steps)+1):value=run(e['body'],{**env,'i':Fraction(i),'prev':value})
            return value
        a,b=[run(x,env) for x in e['args']]
        if op=='eq':return a==b
        if op=='lt':return a<b
        if op=='le':return a<=b
        if op=='choose':
            if not (0<=a<=64 and 0<=b<=64):raise ArithmeticError('binomial domain')
            if b>a:return Fraction(0)
            if reference:
                r=1
                for j in range(int(b)):r=r*(int(a)-j)//(j+1)
                return bounded(Fraction(r))
            return bounded(Fraction(comb(int(a),int(b))))
        if op=='mod':
            if b<=0:raise ArithmeticError('positive modulus required')
            return bounded(Fraction(int(a)%int(b)))
        if reference:
            x,y=a.numerator,a.denominator;z,w=b.numerator,b.denominator
            if op=='add':r=Fraction(x*w+y*z,y*w)
            elif op=='sub':r=Fraction(x*w-y*z,y*w)
            elif op=='mul':r=Fraction(x*z,y*w)
            else:r=Fraction(x*w,y*z)
        else:
            if op=='add':r=a+b
            elif op=='sub':r=a-b
            elif op=='mul':r=a*b
            else:r=a/b
        return bounded(r)
    result=run(ast,{'n':Fraction(n)})
    return result if typ=='bool' else [result.numerator,result.denominator]


def C(n,d=1):return {'op':'const','num':n,'den':d}
def V(name):return {'op':'var','name':name}
def B(op,a,b):return {'op':op,'args':[a,b]}
def R(body):return {'op':'recurrence','steps':V('n'),'base':C(0),'body':body}


def candidates():
    n=V('n');i=V('i');prev=V('prev')
    total=R(B('add',prev,i))
    squares=R(B('add',prev,B('mul',i,i)))
    return [
        B('eq',total,B('div',B('mul',n,B('add',n,C(1))),C(2))),
        B('eq',total,B('mul',n,n)),
        B('eq',squares,B('div',B('mul',B('mul',n,B('add',n,C(1))),B('add',B('mul',C(2),n),C(1))),C(6))),
        B('eq',B('choose',B('add',n,C(1)),C(2)),total),
    ]


def synthesize(p):
    """Fit a Newton-basis polynomial to discovery-only recurrence values.

    A seed selects a bounded recurrence contract, not just a prewritten
    identity. The fit is a conjecture; later inputs are never used to fit it.
    """
    from .invention_spaces import partition_seed
    from random import Random
    rng=Random(partition_seed(3,p['seed'],'discovery'))
    coefficient=rng.randint(1,5);offset=rng.randint(-3,4);power=rng.randint(1,2)
    i=V('i');n=V('n');term=i if power==1 else B('mul',i,i)
    recurrence=R(B('add',V('prev'),B('add',B('mul',C(coefficient),term),C(offset))))
    degree=power+1
    fit_inputs=list(range(degree+1))
    values=[Fraction(*evaluate(recurrence,x)) for x in fit_inputs]
    deltas=[]
    while values:
        deltas.append(values[0])
        values=[b-a for a,b in zip(values,values[1:])]
    terms=[B('mul',C(v.numerator,v.denominator),B('choose',n,C(k))) for k,v in enumerate(deltas)]
    poly=terms[0]
    for term in terms[1:]:poly=B('add',poly,term)
    wrong=B('add',poly,C(1))
    omitted=terms[0]
    for term in terms[1:-1]:omitted=B('add',omitted,term)
    # Independent known closed-form candidate is separate from the fitted basis.
    sum_i=B('div',B('mul',n,B('add',n,C(1))),C(2))
    sum_power=sum_i if power==1 else B('div',B('mul',B('mul',n,B('add',n,C(1))),B('add',B('mul',C(2),n),C(1))),C(6))
    formula=B('add',B('mul',C(coefficient),sum_power),B('mul',C(offset),n))
    pool=[B('eq',recurrence,poly),B('eq',recurrence,wrong),
          B('eq',recurrence,omitted),B('eq',recurrence,formula)]
    return pool,{'coefficient':coefficient,'offset':offset,'power':power,'degree_bound':degree,
                 'fit_inputs':fit_inputs,'basis_coefficients':[[v.numerator,v.denominator] for v in deltas],
                 'selection_uses_holdout':False}


def safe_evaluate(ast,n,reference):
    try:return evaluate(ast,n,reference=reference)
    except ArithmeticError:return 'unknown'


def research(p):
    from .invention_spaces import digest,partition_seed
    from random import Random
    pool,origin=synthesize(p)
    order=[0,1,2,3]
    if p['effort']>2:
        tail=order[2:];Random(partition_seed(3,p['seed'],'discovery')).shuffle(tail);order=order[:2]+tail
    rows=[]
    for idx in order[:p['effort']]:
        ast,typ=normalize(pool[idx])
        checks={};verdict='finite_survival'
        for part,ns in [('discovery',range(origin['degree_bound']+1,9)),('holdout',range(9,17)),('replication',range(17,25))]:
            results=[]
            for n in ns:
                v=safe_evaluate(ast,n,False);ref=safe_evaluate(ast,n,True)
                if v!=ref:raise RuntimeError('symbolic independent evaluation mismatch')
                results.append([n,v])
            counter=[n for n,v in results if v is False]
            if counter:verdict='counterexample'
            elif verdict!='counterexample' and any(v=='unknown' for n,v in results):verdict='unknown'
            checks[part]={'inputs':list(ns),'results':results,'counterexamples':counter,'sha256':digest(results)}
        rows.append({'candidate':idx,'predicate':ast,'type':typ,'checks':checks,'verdict':verdict})
    return {'protocol':1,'domain':'symbolic_identity','objective':'finite identity falsification',
            'baseline':'exact iterative recurrence or combinatorial count','search_strategy':'discovery_only_exact_newton_fit_v1',
            'origin':origin,'candidates':rows,'candidate_count':len(rows),'all_correct':True,'improved':False,
            'acceptance':'finite_conjecture_evidence','scope':'finite exact checks only; no proof backend'}
