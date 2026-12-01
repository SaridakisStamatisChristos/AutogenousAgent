"""R2: explicit operator-only, bounded use of the existing OpenAlex adapter.

R uses the inherited shared OpenAlex reservation ledger, plus its own sealed
request/result records. No model or retrieved document can trigger a lookup.
Metadata is not licensed full text. Failed/interrupted requests consume quota.
"""
from datetime import datetime,timezone
import time
from . import literature_corpus as c,research

MAX_REQUESTS=128
DAY_LIMIT=10
MINUTE_LIMIT=2
STATES=("success","unavailable","rate_limited","invalid_response","interrupted")
VERSION="inherited_openalex_metadata_v1"

def normalize_rows(rows):
    if type(rows) is not list or len(rows)>5:raise ValueError("provider row cap")
    out=[];seen=set()
    for r in rows:
        c.exact(r,("id","kind","title","abstract_excerpt","year","url","doi","scope"))
        key=c.identifier(r["id"])
        if not key.startswith("oa:") or c.identifier(r["url"])!=key or key in seen:
            raise ValueError("provider identity mismatch")
        seen.add(key)
        doi=None if r["doi"] is None else c.identifier(r["doi"])
        if doi is not None and not doi.startswith("doi:"):raise ValueError("invalid DOI")
        year=r["year"]
        if year is not None:c.integer(year,1000,2200)
        if r["kind"] not in ("openalex_abstract","openalex_metadata"):raise ValueError("unknown provider source kind")
        # No copying abstract text into the licensed corpus. No author/license
        # information is present in the inherited endpoint projection.
        out.append({"identifier":key,"doi":doi,"title":c.text(r["title"],1024),
                    "year":year,"kind":"bibliographic_metadata","license":"not_attested",
                    "semantic_validation":False})
    return out

def reservation(store,reservation_id):
    c.integer(reservation_id,1,2**63-1)
    if not store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='external_lookups'").fetchone():
        raise ValueError('provider reservation ledger absent')
    row=store.db.execute('SELECT id,provider,created_epoch,utc_day FROM external_lookups WHERE id=?',(reservation_id,)).fetchone()
    if row is None or row['provider']!='openalex':raise ValueError('missing shared provider reservation')
    return dict(row)


def reserve_data(store,topic,reservation_id):
    c.integer(topic,0,len(research.TOPICS)-1)
    row=reservation(store,reservation_id)
    return {'provider':'openalex','adapter':VERSION,'topic':topic,'query':research.TOPICS[topic].query,
            'date':row['utc_day'],'authority':'local_operator','reservation_id':reservation_id,
            'reservation_sha256':c.digest(row)}


def replay_event(store,state,kind,x,seq):
    network=state["network"]
    if kind=="network_reserve":
        c.exact(x,("provider","adapter","topic","query","date","authority","reservation_id","reservation_sha256"))
        if c.digest(x)!=c.digest(reserve_data(store,x["topic"],x["reservation_id"])):
            raise ValueError("invalid network authority, endpoint or reservation scope")
        if any(r["request"]["reservation_id"]==x["reservation_id"] for r in network.values()):
            raise ValueError("provider reservation already consumed")
        c.iso(x["date"])
        if len(network)>=MAX_REQUESTS or sum(r["request"]["date"]==x["date"] for r in network.values())>=DAY_LIMIT:
            raise ValueError("R network quota")
        network[seq]={"request":x,"result":None}
    elif kind=="network_result":
        c.exact(x,("request_seq","state","rows","response_sha256"))
        c.integer(x["request_seq"],1,seq-1)
        r=network.get(x["request_seq"])
        if r is None or r["result"] is not None or x["state"] not in STATES:raise ValueError("detached or duplicate network result")
        rows=x["rows"]
        if type(rows) is not list or len(rows)>5 or (x["state"]!="success" and rows):raise ValueError("invalid network result")
        seen=set()
        for row in rows:
            c.exact(row,("identifier","doi","title","year","kind","license","semantic_validation"))
            key=row["identifier"]
            if c.identifier(key)!=key or not key.startswith("oa:") or key in seen:raise ValueError("invalid provider identifier")
            seen.add(key);doi=row["doi"]
            if doi is not None and (c.identifier(doi)!=doi or not doi.startswith("doi:")):raise ValueError("invalid provider DOI")
            c.text(row["title"],1024)
            if row["year"] is not None:c.integer(row["year"],1000,2200)
            if row["kind"]!="bibliographic_metadata" or row["license"]!="not_attested" or row["semantic_validation"] is not False:
                raise ValueError("metadata cannot become licensed or verified text")
        if x["response_sha256"]!=c.digest(rows):raise ValueError("response digest mismatch")
        r["result"]={"seq":seq,**x}
    else:raise ValueError("unknown network event")

def recover(store):
    from . import literature as l
    for seq,row in l.history(store)["network"].items():
        if row["result"] is None:
            l.event(store,"network_result",{"request_seq":seq,"state":"interrupted","rows":[],"response_sha256":c.digest([])})

def lookup(store,topic,*,enabled=False,transport=None,clock=time.time):
    from . import literature as l
    if enabled is not True:raise ValueError("explicit operator network opt-in required")
    c.integer(topic,0,len(research.TOPICS)-1)
    if store.db.in_transaction:raise RuntimeError("network lookup requires independent quota transaction")
    recover(store)
    now=clock();day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
    state=l.history(store)
    if len(state["network"])>=MAX_REQUESTS or sum(r["request"]["date"]==day for r in state["network"].values())>=DAY_LIMIT:
        return {"state":"rate_limited","rows":[]}
    # Reuse the same provider-wide reservations as legacy I/G research.
    reservation_id,reason=store.reserve_external_lookup("openalex",now,day_limit=DAY_LIMIT,minute_limit=MINUTE_LIMIT,with_id=True)
    if reservation_id is None:return {"state":"rate_limited","reason":reason,"rows":[]}
    seq=l.event(store,"network_reserve",reserve_data(store,topic,reservation_id))
    rows=[];status="unavailable"
    try:
        # Existing adapter enforces endpoint, TLS, no redirects/proxy and
        # response limits. One attempt only; retries need a new reservation.
        raw=research.openalex_sources(topic,transport=transport)
        rows=normalize_rows(raw);status="success"
    except research.ReferenceRateLimited:
        status="rate_limited"
    except research.EvidenceUnavailable:
        status="unavailable"
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):
        status="invalid_response"
    except OSError:
        status="unavailable"
    x={"request_seq":seq,"state":status,"rows":rows,"response_sha256":c.digest(rows)}
    return {"seq":l.event(store,"network_result",x),**x}
