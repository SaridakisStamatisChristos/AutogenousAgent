"""P2/P4: bounded exact refutation, modular filtering and tactic search."""
from . import math_statements as m,math_proof as proof

VERSION=1
POLICIES=("fixed_v1","adaptive_v1")
PROOF_BUDGET=3
PRIMES=(101,103,107)
STATES=("refuted","finite_surviving","finite_verified","proved","unknown")
MAX_PRIORS=8


def modular_filter(s,values):
    """Sound rejection filter for integer polynomial equalities only.

    A differing residue implies unequal integers. Matching residues never
    imply equality. Every witness still needs independent exact evaluation.
    """
    if s["assumptions"] or s["conclusion"]["op"]!="eq" or any(type(x) is not int for x in values):
        return None
    if any(m.dtype(d)!="int" for d in s["binders"]):return None
    def run(e,p):
        op=e["op"]
        if op=="var":return values[e["index"]]%p
        if op=="const":
            if e["den"]!=1:raise ValueError("noninteger literal")
            return e["num"]%p
        if op=="pow":return pow(run(e["arg"],p),e["exponent"],p)
        if op not in ("add","sub","mul"):raise ValueError("unsupported modular term")
        a,b=(run(x,p) for x in e["args"])
        return (a+b if op=="add" else a-b if op=="sub" else a*b)%p
    try:
        a,b=s["conclusion"]["args"]
        return [p for p in PRIMES if run(a,p)!=run(b,p)]
    except ValueError:return None


def _prior_map(priors):
    if type(priors) is not list or len(priors)>MAX_PRIORS:raise ValueError("bounded lemma registry")
    out={}
    for p in priors:
        if type(p) is not dict or set(p)!={"statement","certificate"}:raise ValueError("invalid prior lemma")
        s=m.normalize(p["statement"]);sid=m.identity(s)
        if sid in out or m.canonical(s)!=m.canonical(p["statement"]):raise ValueError("duplicate or noncanonical lemma")
        out[sid]=p
    # Caller supplies a bounded closed registry. Each candidate is checked
    # against the entire map, not trusted as an asserted proof.
    if any(not proof.check(p["statement"],p["certificate"],out) for p in priors):
        raise ValueError("unverified prior lemma")
    return out


def _tactics(s,policy,priors,limit):
    if policy not in POLICIES:raise ValueError("unregistered proof policy")
    total=m.finite_total(s)
    if total is not None and total>limit:return []
    if policy=="fixed_v1":
        return [("finite",None)] if total is not None else [("ring",None)]
    if total is not None:return [("finite",None)]
    out=[]
    if s["conclusion"] in s["assumptions"]:out.append(("premise",None))
    if s["conclusion"]["op"]=="eq":
        for sid,p in priors.items():
            if sid==m.identity(s):continue
            try:proof.bridge_goals(s,p)
            except ValueError:continue
            out.append(("bridge",sid));break
        if s["conclusion"]["args"][0]["op"]=="sum":out.append(("induction",None))
    out.append(("ring",None))
    return out[:PROOF_BUDGET]


def _scope(s,limit):
    total=m.finite_total(s)
    return {"assignment_budget":limit,"finite_domain_size":total,
            "order":"diagonal canonical domain order v1","seed":"deterministic-rank-no-rng",
            "tested_domain":s["binders"],"proof_attempt_budget":PROOF_BUDGET,
            "modular_primes":list(PRIMES)}


def _search(s,limit,reference=False):
    rows=[];witness=None;unknown=False;screened=0;mismatches=0
    for index,x in enumerate(m.cases(s,limit)):
        residue=modular_filter(s,x)
        if residue is not None:
            screened+=1;mismatches+=bool(residue)
        # A nonzero modular residue selects the independent exact witness
        # path immediately; equal residues alone never skip exact evaluation.
        v=m.evaluate(s,x,reference=reference or bool(residue))
        if residue and v in ("true","vacuous"):raise RuntimeError("unsound modular rejection")
        rows.append({"assignment":x,"result":v,"modular_mismatches":residue})
        if v=="false":
            witness={"assignment":x,"ordinal":index,"minimized":not unknown,
                     "order":"first false in canonical tested prefix; not globally minimal outside this order"}
            break
        unknown|=v=="unknown"
    return {"rows":rows,"witness":witness,"screened":screened,"modular_rejections":mismatches,
            "unknown_evaluations":sum(x["result"]=="unknown" for x in rows)}


def research(statement,*,policy="adaptive_v1",priors=None,limit=m.MAX_CASES):
    s=m.normalize(statement);m.integer(limit,1,m.MAX_CASES)
    if policy not in POLICIES:raise ValueError("invalid policy")
    registry=_prior_map([] if priors is None else priors)
    observations=_search(s,limit)
    attempts=[];certificate=None;state="unknown"
    if observations["witness"] is not None:
        state="refuted"
    else:
        for rule,sid in _tactics(s,policy,registry,limit):
            try:c=proof.produce(s,rule,registry.get(sid))
            except m.ResourceLimit:
                attempts.append({"rule":rule,"lemma":sid,"state":"resource-limited"});continue
            if c is None:
                attempts.append({"rule":rule,"lemma":sid,"state":"not-proved"});continue
            # A producer result is only evidence after independent checking.
            cls=proof.verified_class(s,c,registry)
            if cls is None:
                attempts.append({"rule":rule,"lemma":sid,"state":"checker-rejected"});continue
            attempts.append({"rule":rule,"lemma":sid,"state":"checked"})
            certificate=c;state=cls;break
        if certificate is None:
            state="unknown" if observations["unknown_evaluations"] or any(x["state"] in ("resource-limited","checker-rejected") for x in attempts) else "finite_surviving"
    return {"version":VERSION,"statement":s,"statement_id":m.identity(s),"obligation":m.obligation(s),
            "policy":policy,"scope":_scope(s,limit),"observations":observations,
            "attempts":attempts,"certificate":certificate,
            "certificate_sha256":m.digest(certificate) if certificate is not None else None,
            "checker":proof.CHECKER,"state":state,
            "claim_scope":"checked fragment only; finite survival is not proof; no novelty claim"}


def verify_record(record,*,priors=None,expected_statement=None,expected_policy=None,expected_limit=None):
    """Independently replay evidence. Tactic failure labels are reproducible,
    not authority; a proof is accepted only through the certificate checker."""
    try:
        fields={"version","statement","statement_id","obligation","policy","scope","observations",
                "attempts","certificate","certificate_sha256","checker","state","claim_scope"}
        if type(record) is not dict or set(record)!=fields or len(m.canonical(record))>262144:return False
        s=m.normalize(record["statement"]);policy=record["policy"];limit=record["scope"]["assignment_budget"]
        m.integer(limit,1,m.MAX_CASES)
        if (type(record["version"]) is not int or record["version"]!=VERSION or policy not in POLICIES
            or m.canonical(s)!=m.canonical(record["statement"]) or record["statement_id"]!=m.identity(s)
            or m.canonical(record["obligation"])!=m.canonical(m.obligation(s))
            or m.canonical(record["scope"])!=m.canonical(_scope(s,limit))
            or (expected_statement is not None and m.canonical(s)!=m.canonical(m.normalize(expected_statement)))
            or (expected_policy is not None and policy!=expected_policy)
            or (expected_limit is not None and limit!=expected_limit)
            or record["checker"]!=proof.CHECKER or record["state"] not in STATES
            or record["claim_scope"]!="checked fragment only; finite survival is not proof; no novelty claim"):return False
        registry=_prior_map([] if priors is None else priors)
        observations=_search(s,limit,reference=True)
        if m.canonical(observations)!=m.canonical(record["observations"]):return False
        c=record["certificate"];attempts=record["attempts"]
        if type(attempts) is not list or len(attempts)>PROOF_BUDGET:return False
        if observations["witness"] is not None:
            return record["state"]=="refuted" and c is None and not attempts and record["certificate_sha256"] is None
        tactics=_tactics(s,policy,registry,limit);expected=[];checked=None
        for rule,sid in tactics:
            try:made=proof.produce(s,rule,registry.get(sid))
            except m.ResourceLimit:
                expected.append({"rule":rule,"lemma":sid,"state":"resource-limited"});continue
            if made is None:
                expected.append({"rule":rule,"lemma":sid,"state":"not-proved"});continue
            if not proof.check(s,made,registry):
                expected.append({"rule":rule,"lemma":sid,"state":"checker-rejected"});continue
            expected.append({"rule":rule,"lemma":sid,"state":"checked"});checked=made;break
        if m.canonical(attempts)!=m.canonical(expected):return False
        if checked is not None:
            return (c is not None and m.canonical(c)==m.canonical(checked) and proof.check(s,c,registry)
                    and record["certificate_sha256"]==m.digest(c) and record["state"]==proof.verified_class(s,c,registry))
        state="unknown" if observations["unknown_evaluations"] or any(x["state"] in ("resource-limited","checker-rejected") for x in expected) else "finite_surviving"
        return c is None and record["certificate_sha256"] is None and record["state"]==state
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RuntimeError,RecursionError):return False
