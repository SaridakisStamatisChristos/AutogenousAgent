"""P3/P4: small proof-producing algebra, independent certificate checker.

Trusted rules: polynomial identity over Q (hence Z and N), natural-number
sum induction, exact assumption, exhaustive finite domains, and equality
transitivity with a recursively checked earlier lemma. No external axioms.
The producer uses sparse convolution; the checker independently expands
distributive monomials. Both have explicit finite resource limits.
"""
from fractions import Fraction
from . import math_statements as m

VERSION=1
CHECKER="exact-polynomial-and-finite-v1"
RULES=("ring","induction","premise","finite","bridge")
MAX_TERMS=4096
MAX_STEPS=40000
MAX_DEPENDENCIES=8
MAX_CERT_BYTES=131072


def _q(q):
    return m._bound(q)


def _forms(poly):
    return [[list(e),v.numerator,v.denominator] for e,v in sorted(poly.items()) if v]


def _producer(expr,n):
    zero=(0,)*n;fuel=[MAX_STEPS]
    def debit(k=1):
        fuel[0]-=k
        if fuel[0]<0:raise m.ResourceLimit("polynomial work budget")
    def add(a,b,sign=1):
        out=dict(a)
        for e,v in b.items():
            debit();out[e]=_q(out.get(e,Fraction(0))+sign*v)
            if not out[e]:del out[e]
        if len(out)>MAX_TERMS:raise m.ResourceLimit("polynomial term budget")
        return out
    def mul(a,b):
        out={}
        for i,x in a.items():
            for j,y in b.items():
                debit();e=tuple(u+v for u,v in zip(i,j))
                if sum(e)>m.MAX_DEGREE:raise m.ResourceLimit("polynomial degree budget")
                out[e]=_q(out.get(e,Fraction(0))+_q(x*y))
                if not out[e]:del out[e]
                if len(out)>MAX_TERMS:raise m.ResourceLimit("polynomial term budget")
        return out
    def walk(e):
        debit();op=e["op"]
        if op=="const":
            q=Fraction(e["num"],e["den"]);return {zero:q} if q else {}
        if op=="var":
            if not 0<=e["index"]<n:raise ValueError("polynomial variable")
            exp=list(zero);exp[e["index"]]=1;return {tuple(exp):Fraction(1)}
        if op=="pow":
            a=walk(e["arg"]);out={zero:Fraction(1)}
            for _ in range(e["exponent"]):out=mul(out,a)
            return out
        if op not in m.ARITH:raise ValueError("not a polynomial")
        a,b=e["args"];p,q=walk(a),walk(b)
        if op=="add":return add(p,q)
        if op=="sub":return add(p,q,-1)
        if op=="mul":return mul(p,q)
        if b["op"]!="const" or not b["num"]:raise ValueError("nonconstant denominator")
        return {e:_q(v/Fraction(b["num"],b["den"])) for e,v in p.items()}
    return _forms(walk(expr))


def _checker(expr,n):
    """Independent distributive expansion, no call into producer normalization.

    Expand signed monomial lists, then aggregate exactly at the end. Reject
    bounds even if later cancellation could make the polynomial small.
    """
    zero=(0,)*n;fuel=MAX_STEPS
    def charge(k):
        nonlocal fuel
        fuel-=k
        if fuel<0 or k>MAX_TERMS:raise m.ResourceLimit("certificate expansion budget")
    def cross(a,b):
        charge(len(a)*len(b));out=[]
        for ex,c in a:
            for ey,d in b:
                e=tuple(ex[i]+ey[i] for i in range(n))
                if sum(e)>m.MAX_DEGREE:raise m.ResourceLimit("certificate degree budget")
                q=_q(c*d)
                if q:out.append((e,q))
        return out
    def walk(e):
        charge(1);op=e["op"]
        if op=="const":
            q=Fraction(e["num"],e["den"]);return [(zero,q)] if q else []
        if op=="var":
            i=e["index"]
            if not 0<=i<n:raise ValueError("invalid polynomial slot")
            return [(tuple(int(j==i) for j in range(n)),Fraction(1))]
        if op=="pow":
            b=walk(e["arg"]);a=[(zero,Fraction(1))]
            for _ in range(e["exponent"]):a=cross(a,b)
            return a
        if op not in m.ARITH:raise ValueError("non-polynomial term")
        x,y=e["args"];a=walk(x);b=walk(y)
        if op=="mul":return cross(a,b)
        if op=="div":
            if y["op"]!="const" or not y["num"]:raise ValueError("invalid denominator")
            q=Fraction(y["num"],y["den"]);charge(len(a))
            return [(e,_q(c/q)) for e,c in a]
        charge(len(a)+len(b))
        return a+[(e,c if op=="add" else -c) for e,c in b]
    expanded=walk(expr);out={}
    for e,c in expanded:
        charge(1);out[e]=_q(out.get(e,Fraction(0))+c)
    return _forms(out)


def _context(s):
    return s["binders"],s["assumptions"]


def _numeric(s):
    return all(m.dtype(d) in m.NUMERIC for d in s["binders"])


def _eq(s):
    if s["conclusion"]["op"]!="eq":raise ValueError("equality rule requires equality")
    return s["conclusion"]["args"]


def induction_goals(s):
    """Induction on n in N for sum_{i=1}^n f(i) = g(n).

    f must be a polynomial of i alone (no dependence on outer n). Both
    base and recurrence-step equalities are checked over Q. The conclusion
    follows by ordinary induction with no unproved hypotheses.
    """
    if s["binders"]!=[{"kind":"nat"}] or s["assumptions"]:raise ValueError("induction context")
    lhs,rhs=_eq(s)
    if lhs.get("op")!="sum" or lhs["upper"]!=m.V():raise ValueError("induction sum shape")
    def local(e):
        op=e["op"]
        if op=="var" and e["index"]!=0:raise ValueError("summand depends on outer index")
        if op=="sum":raise ValueError("nested induction unsupported")
        for a in e.get("args",[]):local(a)
        if "arg" in e:local(e["arg"])
    local(lhs["body"])
    successor=m.B("add",m.V(),m.C(1))
    base=m.substitute(rhs,0,m.C(0))
    step=m.B("sub",m.substitute(rhs,0,successor),rhs)
    summand=m.substitute(lhs["body"],0,successor)
    return [(base,m.C(0)),(step,summand)]


def _link(lemma):
    return {"statement":m.identity(lemma["statement"]),
            "certificate_sha256":m.digest(lemma["certificate"])}


def bridge_goals(s,lemma):
    old=m.normalize(lemma["statement"])
    if _context(s)!=_context(old):raise ValueError("lemma context mismatch")
    lhs,rhs=_eq(s);a,b=_eq(old)
    if lhs!=a:raise ValueError("lemma lhs mismatch")
    if not _numeric(s):raise ValueError("bridge polynomial scope")
    return [(b,rhs)]


def _goals(s,rule,lemma=None):
    if rule=="ring":
        if not _numeric(s):raise ValueError("ring scope")
        return [tuple(_eq(s))]
    if rule=="induction":return induction_goals(s)
    if rule=="bridge" and lemma is not None:return bridge_goals(s,lemma)
    raise ValueError("unknown algebraic rule")


def _make(s,rule,payload,dependencies=()):
    return {"version":VERSION,"checker":CHECKER,"statement":m.identity(s),
            "rule":rule,"dependencies":list(dependencies),"payload":payload}


def produce(statement,rule,lemma=None):
    """Generate an inert certificate, or return None for a failed tactic.

    Resource exhaustion is distinct from tactic non-applicability.
    """
    s=m.normalize(statement)
    if rule not in RULES:raise ValueError("unregistered tactic")
    total=m.finite_total(s)
    if rule=="finite":
        if total is None or total>m.MAX_CASES:return None
        rows=[[x,m.evaluate(s,x)] for x in m.cases(s,total)]
        if any(v not in ("true","vacuous") for _,v in rows):return None
        return _make(s,rule,{"count":total,"rows_sha256":m.digest(rows)})
    if total is not None:return None  # finite proof class is explicit exhaustion
    if rule=="premise":
        if s["conclusion"] not in s["assumptions"]:return None
        return _make(s,rule,{"premise":s["assumptions"].index(s["conclusion"])})
    try:goals=_goals(s,rule,lemma)
    except ValueError:return None
    forms=[]
    for a,b in goals:
        try:pa,pb=_producer(a,len(s["binders"])),_producer(b,len(s["binders"]))
        except ValueError:return None
        if pa!=pb:return None
        forms.append({"left":pa,"right":pb})
    return _make(s,rule,{"normal_forms":forms},[_link(lemma)] if rule=="bridge" else ())


def check(statement,certificate,lemmas=None):
    """Validate all proof obligations. A lemma is not trusted merely by hash.

    Dependency closure is recursively checked, acyclic, bounded, and must
    match exact canonical statements/certificate digests. The caller adds
    durable temporal provenance (only earlier committed records).
    """
    lemmas={} if lemmas is None else lemmas
    visited=set();active=set();remaining=[MAX_DEPENDENCIES+1]
    def visit(s,c):
        if type(c) is not dict or set(c)!={"version","checker","statement","rule","dependencies","payload"}:
            return False
        if len(m.canonical(c))>MAX_CERT_BYTES:return False
        sid=m.identity(s)
        if (type(c["version"]) is not int or c["version"]!=VERSION or c["checker"]!=CHECKER
            or c["statement"]!=sid or c["rule"] not in RULES or type(c["dependencies"]) is not list
            or len(c["dependencies"])>1 or type(c["payload"]) is not dict):return False
        key=(sid,m.digest(c))
        if sid in active:return False
        if key in visited:return True
        remaining[0]-=1
        if remaining[0]<0:return False
        active.add(sid)
        try:
            rule=c["rule"];p=c["payload"];deps=c["dependencies"];total=m.finite_total(s)
            if rule=="finite":
                if deps or total is None or total>m.MAX_CASES or set(p)!={"count","rows_sha256"} or type(p["count"]) is not int or p["count"]!=total:return False
                # Independently enumerate the complete domain using the
                # Cartesian product and compare the canonical diagonal order.
                from itertools import product
                all_rows={m.canonical(list(x)) for x in product(*(m._values(d,total) for d in s["binders"]))}
                xs=m.cases(s,total)
                if len(xs)!=total or {m.canonical(x) for x in xs}!=all_rows:return False
                rows=[[x,m.evaluate(s,x,reference=True)] for x in xs]
                ok=all(v in ("true","vacuous") for _,v in rows) and p["rows_sha256"]==m.digest(rows)
            elif total is not None:return False
            elif rule=="premise":
                ok=(not deps and set(p)=={"premise"} and type(p["premise"]) is int and
                    0<=p["premise"]<len(s["assumptions"]) and s["assumptions"][p["premise"]]==s["conclusion"])
            else:
                lemma=None
                if rule=="bridge":
                    if len(deps)!=1 or type(deps[0]) is not dict or set(deps[0])!={"statement","certificate_sha256"}:return False
                    dep=deps[0]["statement"]
                    if type(dep) is not str or dep==sid or dep not in lemmas:return False
                    lemma=lemmas[dep]
                    if type(lemma) is not dict or set(lemma)!={"statement","certificate"}:return False
                    if deps[0]!=_link(lemma) or not visit(m.normalize(lemma["statement"]),lemma["certificate"]):return False
                elif deps:return False
                goals=_goals(s,rule,lemma)
                if set(p)!={"normal_forms"} or type(p["normal_forms"]) is not list or len(p["normal_forms"])!=len(goals):return False
                ok=True
                for (a,b),provided in zip(goals,p["normal_forms"]):
                    pa,pb=_checker(a,len(s["binders"])),_checker(b,len(s["binders"]))
                    if pa!=pb or m.canonical(provided)!=m.canonical({"left":pa,"right":pb}):ok=False;break
            if ok:visited.add(key)
            return ok
        finally:active.remove(sid)
    try:return type(lemmas) is dict and visit(m.normalize(statement),certificate)
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RecursionError):return False


def verified_class(statement,certificate,lemmas=None):
    if not check(statement,certificate,lemmas):return None
    return "finite_verified" if certificate["rule"]=="finite" else "proved"
