"""P1: exact typed, versioned universal statements, extending J's AST syntax.

Binding uses de Bruijn indices (0 = most recently introduced binder).
All terms are inert data. No implicit coercions from bool/set/graph to number,
no partial division by a variable, no user-defined operators or axioms.
"""
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from math import comb
from .symbolic_invention import C as _legacy_const

VERSION=1
MAX_NODES=160
MAX_DEPTH=24
MAX_BITS=4096
MAX_BINDERS=3
MAX_DEGREE=64
MAX_CASES=64
MAX_RANK=2**63-3
DOMAINS=("int","rat","nat","finite_int","finite_rat","set","graph")
NUMERIC=("int","rat")
RELATIONS=("eq","le","lt")
ARITH=("add","sub","mul","div")


class ResourceLimit(ArithmeticError):pass


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(obj):return sha256(canonical(obj).encode("ascii")).hexdigest()


def strict_load(raw):
    if type(raw) is not str or len(raw)>262144:raise ValueError("statement encoding bound")
    def pairs(xs):
        d={}
        for key,v in xs:
            if key in d:raise ValueError("duplicate key")
            d[key]=v
        return d
    def bad(_):raise ValueError("nonfinite JSON")
    try:return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
    except RecursionError as exc:raise ValueError("JSON depth") from exc


def integer(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:raise ValueError("integer field outside bounds")
    return x


def domain(d):
    if type(d) is not dict or d.get("kind") not in DOMAINS:raise ValueError("unsupported domain")
    kind=d["kind"]
    if kind in ("int","rat","nat"):
        if set(d)!={"kind"}:raise ValueError("unbounded domain fields")
    elif kind in ("finite_int","finite_rat"):
        keys={"kind","lo","hi"}|({"den"} if kind=="finite_rat" else set())
        if set(d)!=keys:raise ValueError("finite domain fields")
        integer(d["lo"],-4096,4096);integer(d["hi"],d["lo"],4096)
        if kind=="finite_rat":integer(d["den"],1,64)
    else:
        if set(d)!={"kind","width"}:raise ValueError("combinatorial domain fields")
        integer(d["width"],0,12 if kind=="set" else 5)
    return dict(d)


def dtype(d):
    return ("rat" if d["kind"] in ("rat","finite_rat") else
            (d["kind"],d["width"]) if d["kind"] in ("set","graph") else "int")


def C(n,d=1):return _legacy_const(n,d)
def V(i=0):return {"op":"var","index":i}
def B(op,a,b):return {"op":op,"args":[a,b]}
def U(op,a):return {"op":op,"arg":a}
def P(a,e):return {"op":"pow","arg":a,"exponent":e}
def S(n,body):return {"op":"sum","upper":n,"body":body}


def _term(expr,env,budget,depth=0):
    budget[0]-=1
    if budget[0]<0 or depth>MAX_DEPTH or type(expr) is not dict:raise ValueError("AST bound")
    op=expr.get("op")
    def child(x):return _term(x,env,budget,depth+1)
    if op=="const":
        if set(expr)!={"op","num","den"}:raise ValueError("literal fields")
        n=integer(expr["num"],-(2**128-1),2**128-1);d=integer(expr["den"],1,2**128-1)
        q=Fraction(n,d);return C(q.numerator,q.denominator),"int" if q.denominator==1 else "rat"
    if op=="var":
        if set(expr)!={"op","index"}:raise ValueError("bound variable fields")
        i=integer(expr["index"],0,len(env)-1);return V(i),env[i]
    if op in ARITH+RELATIONS:
        if set(expr)!={"op","args"} or type(expr["args"]) is not list or len(expr["args"])!=2:
            raise ValueError("binary fields")
        (a,at),(b,bt)=map(child,expr["args"])
        if at not in NUMERIC or bt not in NUMERIC:raise ValueError("numeric operands required")
        if op=="div" and (b["op"]!="const" or b["num"]==0):
            raise ValueError("division requires nonzero rational literal")
        # Preserve operand order. Only rational-literal reduction is canonicalized;
        # algebraic equivalence is a proof obligation, not identity deduplication.
        return B(op,a,b),("bool" if op in RELATIONS else "rat" if op=="div" or "rat" in (at,bt) else "int")
    if op=="pow":
        if set(expr)!={"op","arg","exponent"}:raise ValueError("power fields")
        a,t=child(expr["arg"]);e=integer(expr["exponent"],0,MAX_DEGREE)
        if t not in NUMERIC:raise ValueError("numeric base required")
        return P(a,e),t
    if op=="sum":
        if set(expr)!={"op","upper","body"}:raise ValueError("sum fields")
        upper,ut=child(expr["upper"])
        # Semantics sum_{i=1}^{max(0,n)}; upper must be integer.
        if ut!="int":raise ValueError("integer sum bound required")
        body,bt=_term(expr["body"],("int",*env),budget,depth+1)
        if bt not in NUMERIC:raise ValueError("numeric summand")
        return S(upper,body),bt
    if op in ("card","complement","edges","degree_sum"):
        if set(expr)!={"op","arg"}:raise ValueError("metric fields")
        a,t=child(expr["arg"])
        if type(t) is not tuple or t[0]!=("set" if op in ("card","complement") else "graph"):
            raise ValueError("metric domain mismatch")
        return U(op,a),t if op=="complement" else "int"
    raise ValueError("unsupported operator")


def normalize(statement):
    if type(statement) is not dict or set(statement)!={"version","quantifier","binders","assumptions","conclusion"}:
        raise ValueError("statement fields")
    if type(statement["version"]) is not int or statement["version"]!=VERSION or statement["quantifier"]!="forall":
        raise ValueError("unsupported quantified contract")
    bs=statement["binders"];premises=statement["assumptions"]
    if type(bs) is not list or not 1<=len(bs)<=MAX_BINDERS or type(premises) is not list or len(premises)>4:
        raise ValueError("binder/premise bounds")
    ds=[domain(d) for d in bs];env=tuple(dtype(d) for d in ds);budget=[MAX_NODES]
    def predicate(e):
        term,t=_term(e,env,budget)
        if t!="bool":raise ValueError("predicate required")
        return term
    ps=[predicate(e) for e in premises];ps.sort(key=canonical)
    if len({canonical(x) for x in ps})!=len(ps):raise ValueError("duplicate premise")
    return {"version":VERSION,"quantifier":"forall","binders":ds,"assumptions":ps,
            "conclusion":predicate(statement["conclusion"])}


def statement(ds,conclusion,premises=()):
    return normalize({"version":VERSION,"quantifier":"forall","binders":ds,
                      "assumptions":list(premises),"conclusion":conclusion})


def identity(s):return digest(normalize(s))


def obligation(s):
    s=normalize(s)
    return {"statement":identity(s),"binders":s["binders"],"premises":s["assumptions"],
            "goal":s["conclusion"],"semantics":"forall implication; exact rational arithmetic; simple labeled undirected graphs; finite subsets"}


def complexity(s):
    s=normalize(s)
    def cost(e):
        return 1+sum(cost(x) for x in e.get("args",[]))+sum(cost(e[k]) for k in ("arg","upper","body") if k in e)+(abs(e["num"]).bit_length()+e["den"].bit_length() if e["op"]=="const" else e.get("exponent",0))
    return sum(cost(x) for x in [*s["assumptions"],s["conclusion"]])


def substitute(expr,index,replacement):
    """Capture-avoiding substitution for a free outer slot; binder count unchanged.

    Replacement is expressed in the outer environment; under each local
    summation binder shift free slots. Revalidate resulting statement.
    """
    integer(index,0,MAX_BINDERS-1)
    def shift(e,amount,cut=0):
        op=e["op"]
        if op=="var":return V(e["index"]+amount if e["index"]>=cut else e["index"])
        if op=="sum":return S(shift(e["upper"],amount,cut),shift(e["body"],amount,cut+1))
        if "args" in e:return {"op":op,"args":[shift(x,amount,cut) for x in e["args"]]}
        if "arg" in e:return {**e,"arg":shift(e["arg"],amount,cut)}
        return dict(e)
    def visit(e,depth):
        op=e["op"]
        if op=="var":return shift(replacement,depth) if e["index"]==index+depth else dict(e)
        if op=="sum":return S(visit(e["upper"],depth),visit(e["body"],depth+1))
        if "args" in e:return {"op":op,"args":[visit(x,depth) for x in e["args"]]}
        if "arg" in e:return {**e,"arg":visit(e["arg"],depth)}
        return dict(e)
    return visit(expr,0)


def finite_size(d):
    kind=d["kind"]
    if kind in ("int","rat","nat"):return None
    if kind in ("finite_int","finite_rat"):return d["hi"]-d["lo"]+1
    w=d["width"];return 1<<(w if kind=="set" else w*(w-1)//2)


def contains(d,x):
    kind=d["kind"]
    if kind=="rat" or kind=="finite_rat":
        if type(x) is not list or len(x)!=2 or any(type(a) is not int for a in x) or not (x[1]>0 and x[1].bit_length()<=MAX_BITS) or abs(x[0]).bit_length()>MAX_BITS:return False
        q=Fraction(*x)
        if [q.numerator,q.denominator]!=x:return False
        return kind=="rat" or (q*d["den"]).denominator==1 and d["lo"]<=q*d["den"]<=d["hi"]
    if type(x) is not int or abs(x).bit_length()>MAX_BITS:return False
    if kind=="int":return True
    if kind=="nat":return x>=0
    if kind=="finite_int":return d["lo"]<=x<=d["hi"]
    return 0<=x<finite_size(d)


def _values(d,limit):
    kind=d["kind"]
    if kind=="nat":return list(range(limit))
    if kind=="int":return [0]+[v for i in range(1,limit) for v in (i,-i)][:limit-1]
    if kind=="rat":
        out=[];seen=set()
        # Canonical reduced rationals, increasing height.
        for h in range(1,limit+1):
            for den in range(1,h+1):
                for num in range(-h,h+1):
                    if max(abs(num),den)!=h:continue
                    q=Fraction(num,den)
                    if q not in seen:
                        seen.add(q);out.append([q.numerator,q.denominator])
                        if len(out)==limit:return out
        return out
    if kind in ("finite_int","finite_rat"):
        # Increasing absolute numerator, nonnegative first on ties.
        xs=sorted(range(d["lo"],d["hi"]+1),key=lambda x:(abs(x),x<0))[:limit]
        return xs if kind=="finite_int" else [[q.numerator,q.denominator] for q in (Fraction(x,d["den"]) for x in xs)]
    # Numeric bitmask order, including empty graph/set.
    return list(range(min(finite_size(d),limit)))


def cases(s,limit=MAX_CASES):
    """Deterministic bounded diagonal product, exact finite coverage if it fits."""
    integer(limit,1,MAX_CASES);s=normalize(s)
    ds=s["binders"];pools=[_values(d,limit) for d in ds]
    # At most 64^3 tuples in naive Cartesian product; enumerate diagonal
    # index shells lazily instead, stopping after the declared budget.
    out=[]
    def shell(pos,left,idx):
        if pos==len(pools):
            if left==0:yield [pools[j][v] for j,v in enumerate(idx)]
            return
        for i in range(min(left,len(pools[pos])-1)+1):
            yield from shell(pos+1,left-i,idx+[i])
    for total in range(sum(len(p)-1 for p in pools)+1):
        for row in shell(0,total,[]):
            out.append(row)
            if len(out)==limit:return out
    return out


def finite_total(s):
    sizes=[finite_size(d) for d in normalize(s)["binders"]]
    if any(n is None for n in sizes):return None
    n=1
    for m in sizes:n*=m
    return n


def _bound(q):
    if abs(q.numerator).bit_length()>MAX_BITS or q.denominator.bit_length()>MAX_BITS:
        raise ResourceLimit("exact arithmetic bit budget")
    return q


def evaluate(s,values,*,reference=False):
    """Exact implication evaluator; independent reference arithmetic/graph walk.

    Evaluation failure is unknown, never false or vacuous truth.
    """
    s=normalize(s);ds=s["binders"]
    if type(values) is not list or len(values)!=len(ds) or not all(contains(d,x) for d,x in zip(ds,values)):
        raise ValueError("assignment outside quantified domain")
    env=tuple((Fraction(*x) if type(x) is list else Fraction(x),dtype(d)) for d,x in zip(ds,values))
    fuel=[32768]
    def run(e,env):
        fuel[0]-=1
        if fuel[0]<0:raise ResourceLimit("evaluation fuel")
        op=e["op"]
        if op=="const":return Fraction(e["num"],e["den"]),"rat" if e["den"]!=1 else "int"
        if op=="var":return env[e["index"]]
        if op=="sum":
            n,_=run(e["upper"],env)
            if n>256:raise ResourceLimit("sum iteration budget")
            n=max(0,int(n));v=Fraction(0)
            for i in range(1,n+1):v=_bound(v+run(e["body"],((Fraction(i),"int"),*env))[0])
            return v,"rat"
        if op=="pow":
            a,t=run(e["arg"],env);n=e["exponent"]
            if max(abs(a.numerator).bit_length(),a.denominator.bit_length())*n>MAX_BITS+MAX_DEGREE:
                raise ResourceLimit("power bit budget")
            if reference:
                v=Fraction(1)
                for _ in range(n):v=_bound(v*a)
            else:v=_bound(a**n)
            return v,t
        if op in ("card","complement","edges","degree_sum"):
            x,t=run(e["arg"],env);mask=int(x);kind,width=t
            if op=="complement":return Fraction(((1<<width)-1)^mask),t
            if op=="card":v=sum((mask>>i)&1 for i in range(width)) if reference else mask.bit_count()
            elif op=="edges":v=sum((mask>>i)&1 for i in range(width*(width-1)//2)) if reference else mask.bit_count()
            elif reference:
                v=0
                for a in range(width):
                    for b in range(width):
                        if a==b:continue
                        lo,hi=sorted((a,b));index=lo*(2*width-lo-1)//2+hi-lo-1
                        v+=(mask>>index)&1
            else:
                degree=[0]*width
                for i,(a,b) in enumerate((a,b) for a in range(width) for b in range(a+1,width)):
                    if mask&(1<<i):degree[a]+=1;degree[b]+=1
                v=sum(degree)
            return Fraction(v),"int"
        a,at=run(e["args"][0],env);b,bt=run(e["args"][1],env)
        if op in RELATIONS:
            if reference:
                x,y=a.numerator*b.denominator,b.numerator*a.denominator
            else:x,y=a,b
            return (x==y if op=="eq" else x<=y if op=="le" else x<y),"bool"
        if reference:
            x,y,z,w=a.numerator,a.denominator,b.numerator,b.denominator
            v=Fraction(x*w+y*z,y*w) if op=="add" else Fraction(x*w-y*z,y*w) if op=="sub" else Fraction(x*z,y*w) if op=="mul" else Fraction(x*w,y*z)
        else:v=a+b if op=="add" else a-b if op=="sub" else a*b if op=="mul" else a/b
        return _bound(v),"rat" if op=="div" or "rat" in (at,bt) else "int"
    try:
        # Conjunction with exact short-circuit semantics; false premise makes
        # implication true. Undefined evaluated terms cannot establish truth.
        for p in s["assumptions"]:
            if not run(p,env)[0]:return "vacuous"
        return "true" if run(s["conclusion"],env)[0] else "false"
    except ResourceLimit:return "unknown"


def generated(rank):
    """Lazy rank family; increasing coefficient bit length and polynomial degree.

    All 12 templates have distinct contracts/AST shapes; rank parameters
    are semantic, not comments or random IDs. No fixed terminal stratum.
    """
    integer(rank,0,MAX_RANK);k,mode=divmod(rank,12);k+=1
    x=V();a=C(k);z=C(0);one=C(1);two=C(2)
    add=lambda a,b:B("add",a,b);mul=lambda a,b:B("mul",a,b)
    sub=lambda a,b:B("sub",a,b);eq=lambda a,b:B("eq",a,b)
    degree=2+min(62,k.bit_length()-1)
    sq=P(add(x,a),degree);expanded=add(add(P(x,2),mul(C(2*k),x)),C(k*k))
    if degree>2:expanded=mul(P(add(x,a),degree-2),expanded)
    if mode==0:return statement([{"kind":"int"}],eq(sq,expanded))
    if mode==1:return statement([{"kind":"int"}],eq(sq,add(expanded,z)))
    if mode==2:return statement([{"kind":"int"}],eq(P(x,2),add(P(x,2),mul(a,x))))
    if mode==3:return statement([{"kind":"rat"}],eq(add(B("div",add(x,a),two),B("div",sub(x,a),two)),x))
    if mode==4:return statement([{"kind":"nat"}],eq(S(x,mul(a,V())),B("div",mul(mul(a,x),add(x,one)),two)))
    if mode==5:return statement([{"kind":"graph","width":3+k%2}],eq(mul(a,U("degree_sum",x)),mul(C(2*k),U("edges",x))))
    if mode==6:return statement([{"kind":"set","width":4}],eq(mul(a,add(U("card",x),U("card",U("complement",x)))),C(4*k)))
    if mode==7:return statement([{"kind":"int"}],B("le",z,add(P(x,2),a)))
    if mode==8:return statement([{"kind":"graph","width":3}],eq(mul(a,U("degree_sum",x)),mul(a,U("edges",x))))
    if mode==9:return statement([{"kind":"finite_int","lo":-128,"hi":128}],B("le",z,add(P(x,2),a)))
    if mode==10:
        # Explicit premise; implication may be proved directly, not by testing.
        premise=eq(x,a);return statement([{"kind":"int"}],premise,[premise])
    # Deliberately resource-limited identity; never upgraded by survival.
    term=add(P(P(x,64),64),a)
    return statement([{"kind":"int"}],eq(term,term))
