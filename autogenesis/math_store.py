"""P4: fenced conjecture plans, checked proof artifacts, earlier lemma DAG.

The append-only journal owns evidence, not the discovery worker. No new
schema tables or changes to historical J/N/O artifacts are needed.
"""
from . import math_statements as m,math_search as search,math_proof as proof
from .frontier_spaces import P_SPACES,CandidateIdentity,MAX_INT
import json

PLAN="math_plan_v1"
RECORD="math_record_v1"
MAX_RECORD=262144


def _events(store,kind,node):
    return store.db.execute("SELECT seq,data_json FROM events WHERE type=? AND json_extract(data_json,'$.node')=? ORDER BY seq LIMIT 2",(kind,node)).fetchall()


def _one(store,kind,node):
    rows=_events(store,kind,node)
    if len(rows)!=1:raise ValueError("missing or duplicate math journal row")
    return rows[0]["seq"],json.loads(rows[0]["data_json"])


def lemma_key(s):
    if s["conclusion"]["op"]!="eq":return None
    return m.digest({"binders":s["binders"],"assumptions":s["assumptions"],"lhs":s["conclusion"]["args"][0]})


def _prior_refs(store,s,before):
    key=lemma_key(s)
    if key is None:return []
    refs=[]
    # Only root checked theorems are reusable in v1. This keeps closure
    # bounded; the checker itself can validate a bounded multilevel DAG.
    for row in store.db.execute("""SELECT seq,data_json FROM events WHERE type=? AND
        json_extract(data_json,'$.lemma_key')=? AND seq<? AND
        json_extract(data_json,'$.root_lemma')=1 ORDER BY seq DESC LIMIT ?""",(RECORD,key,before,search.MAX_PRIORS)):
        d=json.loads(row["data_json"]);r=d["research"]
        if r["statement_id"]==m.identity(s):continue
        refs.append({"seq":row["seq"],"statement":r["statement_id"],"certificate_sha256":r["certificate_sha256"]})
    return refs


def expected_plan(store,node,c,policy,before=MAX_INT):
    if c.space.name not in P_SPACES or policy not in search.POLICIES:raise ValueError("invalid P plan")
    s=m.generated(c.rank)
    return {"version":1,"node":node,"candidate":c.key,"rank":c.rank,"statement":s,
            "statement_id":m.identity(s),"obligation":m.obligation(s),"policy":policy,
            "assignment_budget":m.MAX_CASES,"proof_budget":search.PROOF_BUDGET,
            "prior_refs":_prior_refs(store,s,before) if policy=="adaptive_v1" else []}


def _priors(store,p,plan_seq):
    refs=p["prior_refs"]
    if type(refs) is not list or len(refs)>search.MAX_PRIORS:raise ValueError("invalid lemma references")
    out=[];seen=set()
    for ref in refs:
        if type(ref) is not dict or set(ref)!={"seq","statement","certificate_sha256"} or type(ref["seq"]) is not int or not 1<=ref["seq"]<plan_seq:
            raise ValueError("future or malformed lemma reference")
        if ref["statement"] in seen or ref["statement"]==p["statement_id"]:raise ValueError("cyclic or duplicate lemma")
        row=store.db.execute("SELECT data_json FROM events WHERE type=? AND seq=?",(RECORD,ref["seq"])).fetchone()
        if row is None:raise ValueError("missing dependency record")
        d=json.loads(row[0]);r=d["research"];c=r["certificate"]
        if (d["root_lemma"] is not True or r["state"]!="proved" or c is None or c["dependencies"]
            or r["statement_id"]!=ref["statement"] or m.identity(r["statement"])!=ref["statement"]
            or m.digest(c)!=ref["certificate_sha256"] or r["certificate_sha256"]!=ref["certificate_sha256"]
            or lemma_key(r["statement"])!=lemma_key(p["statement"]) or not proof.check(r["statement"],c)):
            raise ValueError("invalid earlier lemma")
        # A detached journal entry is not a reusable theorem.
        n=store.db.execute("SELECT state,fence,encoding FROM m_nodes WHERE id=? AND space IN ('p_conjecture')",(d["node"],)).fetchone()
        if n is None or n["state"]!="verified" or n["fence"]!=d["fence"]:
            raise ValueError("uncommitted lemma")
        seen.add(ref["statement"]);out.append({"statement":r["statement"],"certificate":c})
    return out


def plan(store,node,c,policy):
    if _events(store,PLAN,node):raise ValueError("duplicate math plan")
    store.db.execute("""CREATE INDEX IF NOT EXISTS p_event_node ON events(type,json_extract(data_json,'$.node'),seq)
        WHERE type IN ('math_plan_v1','math_record_v1')""")
    store.db.execute("""CREATE INDEX IF NOT EXISTS p_lemma_key ON events(type,json_extract(data_json,'$.lemma_key'),seq)
        WHERE type='math_record_v1'""")
    store.db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS p_statement_unique ON events(json_extract(data_json,'$.statement_id'))
        WHERE type='math_plan_v1'""")
    p=expected_plan(store,node,c,policy)
    store.event(store.latest_tick()+1,PLAN,p)


def _root(r):
    return r["state"]=="proved" and r["certificate"] is not None and not r["certificate"]["dependencies"]


def record(store,work):
    seq,p=_one(store,PLAN,work.node_id)
    if _events(store,RECORD,work.node_id):raise ValueError("duplicate math result")
    if m.canonical(p)!=m.canonical(expected_plan(store,work.node_id,work.candidate,p["policy"],seq)):
        raise ValueError("math plan identity mismatch")
    priors=_priors(store,p,seq)
    r=search.research(p["statement"],policy=p["policy"],priors=priors,limit=p["assignment_budget"])
    if not search.verify_record(r,priors=priors,expected_statement=p["statement"],
                                expected_policy=p["policy"],expected_limit=p["assignment_budget"]):
        raise RuntimeError("math evidence failed independent validation")
    d={"version":1,"node":work.node_id,"candidate":work.candidate.key,"plan_seq":seq,
       "fence":work.fence,"lemma_key":lemma_key(p["statement"]),"root_lemma":_root(r),"research":r}
    if len(m.canonical(d))>MAX_RECORD:raise m.ResourceLimit("math journal record bound")
    store.event(store.latest_tick()+1,RECORD,d)


def get(store,node):
    m.integer(node,1,MAX_INT)
    seq,d=_one(store,RECORD,node);return {"seq":seq,**d}


def page(store,*,after=0,limit=20,state=None):
    m.integer(after,0,MAX_INT);m.integer(limit,1,50)
    if state is not None and state not in search.STATES:raise ValueError("invalid math state")
    args=[RECORD,after];sql="SELECT seq,data_json FROM events WHERE type=? AND seq>?"
    if state is not None:sql+=" AND json_extract(data_json,'$.research.state')=?";args.append(state)
    args.append(limit)
    rows=[{"seq":r["seq"],**json.loads(r["data_json"])} for r in store.db.execute(sql+" ORDER BY seq LIMIT ?",args)]
    return {"version":1,"rows":rows,"next_after":rows[-1]["seq"] if rows else after}


def bundle(store,node):
    seq,p=_one(store,PLAN,node);row=get(store,node);r=row["research"]
    if r["certificate"] is None:raise ValueError("no checked certificate for this statement")
    priors=_priors(store,p,seq)
    used={d["statement"] for d in r["certificate"]["dependencies"]}
    dependencies=[x for x in priors if m.identity(x["statement"]) in used]
    data={"version":1,"statement":r["statement"],"certificate":r["certificate"],
          "certificate_sha256":r["certificate_sha256"],"dependencies":dependencies,
          "checker":proof.CHECKER,"claim":r["state"]}
    if not verify_bundle(data):raise RuntimeError("certificate export failed verification")
    return data


def verify_bundle(data):
    try:
        if type(data) is not dict or set(data)!={"version","statement","certificate","certificate_sha256","dependencies","checker","claim"}:
            return False
        if type(data["version"]) is not int or data["version"]!=1 or data["checker"]!=proof.CHECKER or len(m.canonical(data))>MAX_RECORD:
            return False
        s=m.normalize(data["statement"]);c=data["certificate"]
        if m.canonical(s)!=m.canonical(data["statement"]) or m.digest(c)!=data["certificate_sha256"]:return False
        priors=search._prior_map(data["dependencies"])
        # v1 exports contain only the exact root dependencies used by proof.
        if set(priors)!={d["statement"] for d in c["dependencies"]}:return False
        return proof.verified_class(s,c,priors)==data["claim"] and data["claim"] in ("proved","finite_verified")
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RecursionError):return False


def audit(store):
    try:
        from .frontier import exists
        counts={kind:store.db.execute("SELECT COUNT(*) FROM events WHERE type=?",(kind,)).fetchone()[0] for kind in (PLAN,RECORD)}
        if not exists(store):
            if any(counts.values()):raise ValueError("math journal without frontier")
            return True,"math unused"
        plans=records=0
        for row in store.db.execute("SELECT * FROM m_nodes WHERE space='p_conjecture' ORDER BY id"):
            plans+=1;node=row["id"];c=CandidateIdentity.decode(row["encoding"])
            seq,p=_one(store,PLAN,node)
            if m.canonical(p)!=m.canonical(expected_plan(store,node,c,p["policy"],seq)):
                raise ValueError("math plan replay mismatch")
            priors=_priors(store,p,seq)
            rs=_events(store,RECORD,node)
            if row["state"]!="verified":
                if rs:raise ValueError("math result without completed frontier work")
                continue
            records+=1
            if len(rs)!=1:raise ValueError("completed math node lacks unique evidence")
            r=rs[0];d=json.loads(r["data_json"]);research=d["research"]
            if (set(d)!={"version","node","candidate","plan_seq","fence","lemma_key","root_lemma","research"}
                or r["seq"]<=seq or type(d["version"]) is not int or d["version"]!=1
                or type(d["node"]) is not int or d["node"]!=node or d["candidate"]!=c.key
                or type(d["plan_seq"]) is not int or d["plan_seq"]!=seq or type(d["fence"]) is not int or d["fence"]!=row["fence"]
                or d["lemma_key"]!=lemma_key(p["statement"]) or d["root_lemma"] is not _root(research)
                or len(m.canonical(d))>MAX_RECORD or not search.verify_record(research,priors=priors,
                    expected_statement=p["statement"],expected_policy=p["policy"],expected_limit=p["assignment_budget"])):
                raise ValueError("math record verification mismatch")
            receipt=store.db.execute("SELECT payload FROM m_receipts WHERE fence=? AND node_id=?",(row["fence"],node)).fetchone()
            if receipt is None:raise ValueError("missing math receipt")
            payload=json.loads(receipt[0])
            if payload["failure"] is not None or payload["done"] is not True or payload["checkpoint"]!={"version":1,"position":1,"value":1}:
                raise ValueError("math receipt mismatch")
        if plans!=counts[PLAN] or records!=counts[RECORD]:raise ValueError("detached math journal")
        return True,"math unused" if not plans else f"{plans} sealed conjecture plans; {records} independently checked outcomes"
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RuntimeError,RecursionError) as exc:
        return False,"math audit: "+str(exc)[:160]
