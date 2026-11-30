"""Durable N plans/projects in the existing append-only journal.

Plans seal the fair rank, policy and discovery-only prior before work.
All project evidence commits in the same transaction as the M receipt.
No new execution authority, provider calls, or legacy-family reinterpretation.
"""
import json
from . import synthesis_ir as ir, synthesis_search as search
from .frontier_spaces import N_SPACES, CandidateIdentity, MAX_INT

PLAN="synthesis_plan_v1"
RECORD="synthesis_record_v1"
EXPORT="synthesis_export_v1"
MAX_RECORD=2*1024*1024


def _events(store,kind,node):
    return store.db.execute(
        "SELECT seq,data_json FROM events WHERE type=? AND json_extract(data_json,'$.node')=? ORDER BY seq LIMIT 2",
        (kind,node)).fetchall()


def _one(store,kind,node):
    rows=_events(store,kind,node)
    if len(rows)!=1:raise ValueError("missing or duplicate synthesis record")
    return rows[0]["seq"],json.loads(rows[0]["data_json"])


def _prior(store,domain,before=MAX_INT):
    row=store.db.execute("""SELECT seq,data_json FROM events WHERE type=?
        AND json_extract(data_json,'$.domain')=? AND seq<? ORDER BY seq DESC LIMIT 1""",
        (RECORD,domain,before)).fetchone()
    if row is None:return None,None
    data=json.loads(row["data_json"])
    return row["seq"],data["project"]["learning"]


def _expected_plan(store,node,c,policy,before=MAX_INT):
    if c.space.name not in N_SPACES or policy not in search.POLICIES:
        raise ValueError("invalid N plan")
    domain=c.space.name[2:]
    seq,prior=_prior(store,domain,before) if policy=="adaptive_v1" else (None,None)
    return {"version":1,"node":node,"candidate":c.key,"domain":domain,
            "rank":c.rank,"policy":policy,"prior_seq":seq,"prior":prior,"budget":search.BUDGET}


def plan(store,node,c,policy):
    if _events(store,PLAN,node):raise ValueError("duplicate synthesis plan")
    # Index only on first N admission, leaving the historical default path intact.
    store.db.execute("""CREATE INDEX IF NOT EXISTS n_event_node ON events(type,json_extract(data_json,'$.node'),seq)
        WHERE type IN ('synthesis_plan_v1','synthesis_record_v1','synthesis_export_v1')""")
    store.db.execute("""CREATE INDEX IF NOT EXISTS n_event_domain ON events(type,json_extract(data_json,'$.domain'),seq)
        WHERE type='synthesis_record_v1'""")
    data=_expected_plan(store,node,c,policy)
    store.event(store.latest_tick()+1,PLAN,data)


def _archive(project):
    if project["state"]!="verified":return None
    r=search.selected_row(project)
    if r is None:raise ValueError("selected candidate missing")
    return {"id":r["id"],"descriptor":r["descriptor"]["descriptor"],"nodes":r["descriptor"]["nodes"],
            "cost":r["discovery"]["cost"]+r["validation"]["cost"],
            "regime_hypothesis":r["descriptor"]["regime_hypothesis"],
            "motifs":{"operators":sorted(r["descriptor"]["structure"]),
                      "predicate":r["genome"]["predicate"],"input_types":list(ir.DOMAINS[project["domain"]][0]),
                      "finite_invariant":"selected program agrees with independent oracle on sealed holdout and replication",
                      "claim_scope":"finite observations only"}}


def record(store,work):
    seq,p=_one(store,PLAN,work.node_id)
    if _events(store,RECORD,work.node_id):raise ValueError("duplicate synthesis completion")
    if p["candidate"]!=work.candidate.key:raise ValueError("synthesis plan identity mismatch")
    project=search.project(p["domain"],p["rank"],policy=p["policy"],prior=p["prior"],budget=p["budget"])
    data={"version":1,"node":work.node_id,"candidate":work.candidate.key,"domain":p["domain"],
          "plan_seq":seq,"fence":work.fence,"project":project,"archive":_archive(project)}
    if len(ir.canonical(data))>MAX_RECORD:
        raise ir.ResourceLimit("synthesis record exceeds finite bound")
    store.event(store.latest_tick()+1,RECORD,data)


def get(store,node):
    if type(node) is not int or node<1:raise ValueError("positive synthesis node required")
    seq,data=_one(store,RECORD,node)
    return {"seq":seq,**data}


def page(store,*,after=0,limit=20,domain=None,archive=False):
    if (type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=50
        or domain not in (None,*search.DOMAINS)):
        raise ValueError("invalid synthesis page")
    args=[RECORD,after];sql="SELECT e.seq,e.data_json FROM events e WHERE e.type=? AND e.seq>?"
    if domain is not None:
        sql+=" AND json_extract(e.data_json,'$.domain')=?";args.append(domain)
    if archive:
        # Exact global nondominance within compatible domain/structural
        # descriptor. Costs use the same fixed discovery and validation cases.
        # All dominated and negative rows remain in the journal.
        sql+=""" AND json_extract(e.data_json,'$.archive') IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM events a WHERE a.type='synthesis_record_v1'
              AND json_extract(a.data_json,'$.domain')=json_extract(e.data_json,'$.domain')
              AND json_extract(a.data_json,'$.archive.descriptor')=json_extract(e.data_json,'$.archive.descriptor')
              AND json_extract(a.data_json,'$.archive.nodes')<=json_extract(e.data_json,'$.archive.nodes')
              AND json_extract(a.data_json,'$.archive.cost')<=json_extract(e.data_json,'$.archive.cost')
              AND (json_extract(a.data_json,'$.archive.nodes')<json_extract(e.data_json,'$.archive.nodes')
                OR json_extract(a.data_json,'$.archive.cost')<json_extract(e.data_json,'$.archive.cost')
                OR (json_extract(a.data_json,'$.archive.id')=json_extract(e.data_json,'$.archive.id') AND a.seq<e.seq)))"""
    args.append(limit)
    rows=[]
    for r in store.db.execute(sql+" ORDER BY e.seq LIMIT ?",args):
        d=json.loads(r["data_json"]);pr=d["project"]
        rows.append({"seq":r["seq"],"node":d["node"],"domain":d["domain"],"candidate":d["candidate"],
                     "state":pr["state"],"policy":pr["policy"],"selected":pr["selected"],
                     "diversity":pr["diversity"],"archive":d["archive"],"freeze":pr["freeze"]})
    return {"version":1,"rows":rows,"next_after":rows[-1]["seq"] if rows else after}


def audit(store):
    try:
        # A v2.0/M habitat does not have any N journal state.
        from .frontier import exists
        n=store.db.execute("SELECT COUNT(*) FROM events WHERE type IN (?,?)",(PLAN,RECORD)).fetchone()[0]
        extra=store.db.execute("SELECT COUNT(*) FROM events WHERE type IN ('synthesis_backend_v1','synthesis_export_v1','synthesis_artifact_replay_v1')").fetchone()[0]
        if not exists(store):
            if n or extra:raise ValueError("N journal without frontier")
            return True,"synthesis unused"
        names=tuple(N_SPACES);marks=",".join("?" for _ in names)
        num=store.db.execute(f"SELECT COUNT(*) FROM m_nodes WHERE space IN ({marks})",names).fetchone()[0]
        if not num and not n:
            if extra:raise ValueError("orphan synthesis artifact history")
            return True,"synthesis unused"
        for row in store.db.execute(f"SELECT * FROM m_nodes WHERE space IN ({marks}) ORDER BY id",names):
            node=row["id"];c=CandidateIdentity.decode(row["encoding"])
            seq,p=_one(store,PLAN,node)
            if ir.canonical(p)!=ir.canonical(_expected_plan(store,node,c,p["policy"],seq)):
                raise ValueError("N plan replay mismatch")
            results=_events(store,RECORD,node)
            if row["state"]!="verified":
                if results:raise ValueError("N result without completed frontier work")
                continue
            if len(results)!=1:raise ValueError("N completed frontier lacks unique evidence")
            r=results[0];d=json.loads(r["data_json"])
            pr=d["project"]
            if (set(d)!={"version","node","candidate","domain","plan_seq","fence","project","archive"}
                or r["seq"]<=seq or type(d["version"]) is not int or d["version"]!=1 or d["node"]!=node or d["candidate"]!=c.key
                or d["domain"]!=p["domain"] or d["plan_seq"]!=seq or d["fence"]!=row["fence"]
                or pr["domain"]!=p["domain"] or pr["rank"]!=p["rank"] or pr["policy"]!=p["policy"]
                or pr["prior"]!=p["prior"] or pr["budget"]!=p["budget"] or d["archive"]!=_archive(pr)
                or len(ir.canonical(d))>MAX_RECORD or not search.replay(pr)):
                raise ValueError("N independent task evidence mismatch")
            receipt=store.db.execute("SELECT payload FROM m_receipts WHERE fence=? AND node_id=?",(row["fence"],node)).fetchone()
            if receipt is None or json.loads(receipt[0])["done"] is not True:
                raise ValueError("N receipt missing")
        # Reject detached plans and evidence, not merely malformed attached rows.
        for r in store.db.execute("SELECT data_json FROM events WHERE type IN (?,?)",(PLAN,RECORD)):
            d=json.loads(r[0]);row=store.db.execute("SELECT space FROM m_nodes WHERE id=?",(d["node"],)).fetchone()
            if row is None or row[0] not in names:raise ValueError("orphan N event")
        from .synthesis_artifacts import audit_exports
        ok,why=audit_exports(store)
        if not ok:raise ValueError(why)
        return True,f"{num} sealed synthesis plans and replayable outcomes; {why}"
    except (ValueError,TypeError,KeyError,ArithmeticError,RuntimeError,RecursionError) as exc:
        return False,"synthesis audit: "+str(exc)[:160]
