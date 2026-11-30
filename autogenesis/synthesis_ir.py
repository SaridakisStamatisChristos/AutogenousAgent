"""N1: closed, versioned pure program IR. No Python source is interpreted.

Types: integer i, rational q, boolean b, integer array a, integer pair p,
finite integer map m (canonical sorted pairs), adjacency matrix g.
Absolute lexical slots; fold/recur bind index then accumulator; let binds value.
All evaluation is bounded by an explicit contract, independent of candidates.
"""
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json

VERSION = 1
TYPES = frozenset(("i","q","b","a","p","m","g"))
DOMAINS = {
    "sort": (("a",), "a"),
    "range": (("a","i","i"), "i"),
    "graph": (("g","i","i"), "i"),
    "knapsack": (("a","a","i"), "i"),
}
# All arguments evaluated eagerly, except if, let and structural folds.
SIGNATURES = {
    "add": (("i","i"),"i"), "sub": (("i","i"),"i"),
    "mul": (("i","i"),"i"), "div": (("i","i"),"i"),
    "mod": (("i","i"),"i"), "min": (("i","i"),"i"), "max": (("i","i"),"i"),
    "lt": (("i","i"),"b"), "le": (("i","i"),"b"),
    "gt": (("i","i"),"b"), "ge": (("i","i"),"b"),
    "eq": (("i","i"),"b"), "ne": (("i","i"),"b"),
    "and": (("b","b"),"b"), "or": (("b","b"),"b"), "not": (("b",),"b"),
    "len": (("a",),"i"), "get": (("a","i"),"i"), "append": (("a","i"),"a"),
    "set": (("a","i","i"),"a"), "swap": (("a","i","i"),"a"),
    "pair": (("i","i"),"p"), "fst": (("p",),"i"), "snd": (("p",),"i"),
    "lookup": (("m","i","i"),"i"), "put": (("m","i","i"),"m"),
    "order": (("g",),"i"), "edge": (("g","i","i"),"b"),
    "graph": (("i","a"),"g"),
    "bit": (("i","i"),"b"), "pow2": (("i",),"i"),
    "qadd": (("q","q"),"q"), "qsub": (("q","q"),"q"),
    "qmul": (("q","q"),"q"), "qdiv": (("q","q"),"q"),
    "qlt": (("q","q"),"b"), "qeq": (("q","q"),"b"),
    "rat": (("i","i"),"q"),
}


class ResourceLimit(ArithmeticError):
    """Finite evaluation not completed; not a mathematical refutation."""


@dataclass(frozen=True)
class Limits:
    nodes: int = 1024
    bits: int = 60
    fuel: int = 500000
    items: int = 32
    loops: int = 4096
    depth: int = 96
    output_bytes: int = 32768

    def __post_init__(self):
        for name,lo,hi in (("nodes",1,4096),("bits",1,256),("fuel",1,2000000),
                           ("items",1,64),("loops",1,16384),("depth",1,128),
                           ("output_bytes",16,131072)):
            v=getattr(self,name)
            if type(v) is not int or not lo<=v<=hi:
                raise ValueError("invalid IR limit: "+name)


DEFAULT=Limits()


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(obj):
    return sha256(canonical(obj).encode("ascii")).hexdigest()


def strict_load(raw):
    if type(raw) is not str or len(raw)>262144:
        raise ValueError("IR document size")
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d:raise ValueError("duplicate key")
            d[k]=v
        return d
    def bad(_):raise ValueError("nonfinite JSON")
    try:
        return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
    except (RecursionError,ValueError) as e:
        raise ValueError("invalid IR JSON") from e


def integer(x,limits):
    if type(x) is not int:
        raise ValueError("integer type required")
    if abs(x).bit_length()>limits.bits:
        raise ResourceLimit("integer bit bound")
    return x


def rational(x,limits):
    if type(x) is not Fraction:
        raise ValueError("rational type required")
    integer(x.numerator,limits);integer(x.denominator,limits)
    return x


def index(a,i):
    if type(i) is not int or not 0<=i<len(a):
        raise ValueError("index outside domain")
    return i


def value(t,x,limits):
    """Validate and normalize public JSON values into immutable internal values."""
    if t=="i":return integer(x,limits)
    if t=="b":
        if type(x) is not bool:raise ValueError("boolean required")
        return x
    if t=="q":
        if type(x) is not list or len(x)!=2:raise ValueError("rational pair required")
        a,b=(integer(v,limits) for v in x)
        if b<=0:raise ValueError("positive rational denominator required")
        q=rational(Fraction(a,b),limits)
        if [q.numerator,q.denominator]!=x:raise ValueError("noncanonical rational")
        return q
    if type(x) is not list or len(x)>limits.items:
        raise ValueError("bounded collection required")
    if t=="a":return tuple(integer(v,limits) for v in x)
    if t=="p":
        if len(x)!=2:raise ValueError("pair required")
        return tuple(integer(v,limits) for v in x)
    if t=="m":
        out=tuple(value("p",v,limits) for v in x)
        if any(out[i-1][0]>=out[i][0] for i in range(1,len(out))):
            raise ValueError("map keys must be distinct and sorted")
        return out
    if t=="g":
        n=len(x)
        if any(type(r) is not list or len(r)!=n for r in x):
            raise ValueError("graph must be square")
        if any(type(v) is not int or v not in (0,1) for r in x for v in r):
            raise ValueError("graph adjacency must be binary integers")
        if any(x[i][i] for i in range(n)):raise ValueError("self edge not supported")
        return tuple(tuple(r) for r in x)
    raise ValueError("unknown value type")


def public(x):
    if type(x) is Fraction:return [x.numerator,x.denominator]
    if type(x) is tuple:return [public(v) for v in x]
    if type(x) in (int,bool):return x
    raise ValueError("invalid IR result")


def typecheck(node,env,limits=DEFAULT):
    """Returns type and exact AST node count; no algebraic normalization."""
    if type(env) is not tuple or any(t not in TYPES for t in env):
        raise ValueError("invalid lexical type environment")
    count=0
    def walk(e,scope,depth):
        nonlocal count
        count+=1
        if count>limits.nodes or depth>limits.depth:
            raise ResourceLimit("AST bound")
        if type(e) is not list or not e or type(e[0]) is not str:
            raise ValueError("AST node required")
        op=e[0];args=e[1:]
        if op=="v":
            if len(args)!=1 or type(args[0]) is not int or not 0<=args[0]<len(scope):
                raise ValueError("unbound lexical slot")
            return scope[args[0]]
        if op in ("i","b","q"):
            if len(args)!=1:raise ValueError("literal arity")
            value(op,args[0],limits);return op
        if op in ("array","map"):
            if op=="map":
                if args:raise ValueError("empty map constructor arity")
                return "m"
            if len(args)>limits.items or any(walk(a,scope,depth+1)!="i" for a in args):
                raise ValueError("array integer elements required")
            return "a"
        if op=="if":
            if len(args)!=3 or walk(args[0],scope,depth+1)!="b":
                raise ValueError("if condition required")
            t=walk(args[1],scope,depth+1)
            if walk(args[2],scope,depth+1)!=t:raise ValueError("branch type mismatch")
            return t
        if op=="let":
            if len(args)!=2:raise ValueError("let arity")
            t=walk(args[0],scope,depth+1)
            return walk(args[1],scope+(t,),depth+1)
        if op in ("fold","recur"):
            if len(args)!=3 or walk(args[0],scope,depth+1)!="i":
                raise ValueError("structural count required")
            t=walk(args[1],scope,depth+1)
            if walk(args[2],scope+("i",t),depth+1)!=t:
                raise ValueError("accumulator type mismatch")
            return t
        sig=SIGNATURES.get(op)
        if sig is None or len(args)!=len(sig[0]):
            raise ValueError("unknown operator or arity")
        if tuple(walk(a,scope,depth+1) for a in args)!=sig[0]:
            raise ValueError("operator type mismatch")
        return sig[1]
    return walk(node,env,1),count


def validate(program,limits=DEFAULT):
    if (type(program) is not dict or set(program)!={"version","domain","body"}
        or type(program["version"]) is not int or program["version"]!=VERSION
        or type(program["domain"]) is not str or program["domain"] not in DOMAINS):
        raise ValueError("invalid program contract")
    inputs,out=DOMAINS[program["domain"]]
    result,nodes=typecheck(program["body"],inputs,limits)
    if result!=out:raise ValueError("program result type mismatch")
    if len(canonical(program))>limits.output_bytes*4:raise ResourceLimit("encoding bound")
    return nodes


def case_values(domain,case,limits=DEFAULT):
    types,_=DOMAINS[domain]
    if type(case) is not list or len(case)!=len(types):
        raise ValueError("input arity mismatch")
    args=tuple(value(t,v,limits) for t,v in zip(types,case))
    if domain=="graph":
        g,s,t=args
        if not 0<=s<len(g) or not 0<=t<len(g):raise ValueError("bad vertex")
    elif domain=="range":
        if args[1]>args[2]:raise ValueError("reversed range")
    elif domain=="knapsack":
        w,v,c=args
        if len(w)!=len(v) or any(x<=0 for x in w) or any(x<0 for x in v) or c<0:
            raise ValueError("invalid knapsack input")
    return args


def interpret(node,types,inputs,limits=DEFAULT):
    """Reference interpreter. No eval/exec, source imports, or candidate hooks."""
    typecheck(node,types,limits)
    if len(inputs)!=len(types):raise ValueError("input arity mismatch")
    scope=tuple(value(t,x,limits) for t,x in zip(types,inputs))
    fuel=limits.fuel
    def charge(n=1):
        nonlocal fuel
        fuel-=n
        if fuel<0:raise ResourceLimit("fuel exhausted")
    def run(e,env):
        charge()
        op=e[0]
        if op=="v":return env[e[1]]
        if op in ("i","b","q"):return value(op,e[1],limits)
        if op=="if":return run(e[2] if run(e[1],env) else e[3],env)
        if op=="let":return run(e[2],env+(run(e[1],env),))
        if op in ("fold","recur"):
            n=run(e[1],env);acc=run(e[2],env)
            if not 0<=n<=limits.loops:raise ResourceLimit("structural iteration bound")
            # recur is the same increasing-index fold via decreasing remaining
            # count; trampoline avoids host recursion proportional to n.
            if op=="fold":
                for i in range(n):
                    charge();acc=run(e[3],env+(i,acc))
            else:
                remaining=n
                while remaining:
                    charge();acc=run(e[3],env+(n-remaining,acc));remaining-=1
            return acc
        a=[run(x,env) for x in e[1:]]
        if op=="array":return tuple(a)
        if op=="map":return ()
        if op in ("add","sub","mul","div","mod","min","max"):
            x,y=a
            if op in ("div","mod") and y<=0:raise ValueError("positive divisor required")
            v={"add":lambda:x+y,"sub":lambda:x-y,"mul":lambda:x*y,
               "div":lambda:x//y,"mod":lambda:x%y,"min":lambda:min(x,y),"max":lambda:max(x,y)}[op]()
            return integer(v,limits)
        if op in ("lt","le","gt","ge","eq","ne","qlt","qeq"):
            x,y=a
            return {"lt":lambda:x<y,"le":lambda:x<=y,"gt":lambda:x>y,"ge":lambda:x>=y,
                    "eq":lambda:x==y,"ne":lambda:x!=y,"qlt":lambda:x<y,"qeq":lambda:x==y}[op]()
        if op=="and":return a[0] and a[1]
        if op=="or":return a[0] or a[1]
        if op=="not":return not a[0]
        if op=="len" or op=="order":return integer(len(a[0]),limits)
        if op=="get":return a[0][index(a[0],a[1])]
        if op=="append":
            if len(a[0])>=limits.items:raise ResourceLimit("array bound")
            return a[0]+(a[1],)
        if op in ("set","swap"):
            z=list(a[0]);i=index(z,a[1])
            if op=="set":z[i]=a[2]
            else:
                j=index(z,a[2]);z[i],z[j]=z[j],z[i]
            return tuple(z)
        if op=="pair":return tuple(a)
        if op in ("fst","snd"):return a[0][int(op=="snd")]
        if op=="lookup":return dict(a[0]).get(a[1],a[2])
        if op=="put":
            d=dict(a[0]);d[a[1]]=a[2]
            if len(d)>limits.items:raise ResourceLimit("map bound")
            return tuple(sorted(d.items()))
        if op=="edge":
            g,i,j=a
            return bool(g[index(g,i)][index(g,j)])
        if op=="graph":
            n,flat=a
            if not 0<=n<=limits.items or len(flat)!=n*n:raise ValueError("bad graph size")
            return value("g",[list(flat[i*n:(i+1)*n]) for i in range(n)],limits)
        if op=="bit" or op=="pow2":
            i=a[-1]
            if not 0<=i<limits.bits:raise ResourceLimit("shift bound")
            if op=="pow2":return integer(1<<i,limits)
            if a[0]<0:raise ValueError("negative bitset")
            return bool((a[0]>>i)&1)
        if op=="rat":
            if a[1]<=0:raise ValueError("positive denominator required")
            return rational(Fraction(*a),limits)
        if op in ("qadd","qsub","qmul","qdiv"):
            x,y=a
            if op=="qdiv" and not y:raise ValueError("zero rational divisor")
            return rational({"qadd":lambda:x+y,"qsub":lambda:x-y,
                "qmul":lambda:x*y,"qdiv":lambda:x/y}[op](),limits)
        raise ValueError("unknown operation")
    out=public(run(node,scope))
    if len(canonical(out))>limits.output_bytes:raise ResourceLimit("output bound")
    return out,limits.fuel-fuel


def evaluate(program,case,limits=DEFAULT):
    validate(program,limits)
    case_values(program["domain"],case,limits)
    return interpret(program["body"],DOMAINS[program["domain"]][0],case,limits)


def validate_function(function,limits=DEFAULT):
    """Versioned generic pure function contract, including map/rational types."""
    if (type(function) is not dict or set(function)!={"version","inputs","output","body"}
        or type(function["version"]) is not int or function["version"]!=VERSION
        or type(function["inputs"]) is not list or len(function["inputs"])>16
        or any(type(t) is not str or t not in TYPES for t in function["inputs"])
        or type(function["output"]) is not str or function["output"] not in TYPES):
        raise ValueError("invalid pure function contract")
    t,n=typecheck(function["body"],tuple(function["inputs"]),limits)
    if t!=function["output"]:raise ValueError("function result type mismatch")
    if len(canonical(function))>limits.output_bytes*4:raise ResourceLimit("function encoding bound")
    return n


def evaluate_function(function,inputs,limits=DEFAULT):
    validate_function(function,limits)
    if type(inputs) is not list:raise ValueError("function input list required")
    return interpret(function["body"],tuple(function["inputs"]),inputs,limits)
