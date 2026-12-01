"""R1: bounded inert source revisions and exact line attribution.

Identity is bibliographic, not content equality. A source may have multiple
aliases; an ambiguous bridge is rejected rather than silently merging histories.
License declarations are operator attestations, not legal determinations.
"""
from datetime import date
from hashlib import sha256
import re
import json
from urllib.parse import unquote
from pathlib import Path
from .director_corpus import LICENSES
from .store import canon

MAX_BYTES=65536
MAX_LINES=2048
MAX_SOURCES=128
MAX_REVISIONS=256
MAX_CITATIONS=8
MAX_QUERY=300
MAX_JSON=MAX_BYTES*4
KINDS=("metadata","abstract","full_text")
STATUS=("active","retracted")
FIELDS=set("version identifier aliases title authors published retrieved license edition kind status previous text".split())
DOI=re.compile(r"10\.[0-9]{4,9}/[a-z0-9._;()/:+%-]{1,180}",re.ASCII)
OA=re.compile(r"w[0-9]{1,20}",re.ASCII)
LOCAL=re.compile(r"local:[a-z0-9][a-z0-9_.-]{0,100}",re.ASCII)
HEX=re.compile(r"[0-9a-f]{64}",re.ASCII)
TOKEN=re.compile(r"[a-z0-9]+",re.ASCII)
# Fixed, reviewed lexical equivalences. These are navigation, not claims.
GROUPS=(("bfs","breadth","first","shortest","paths","distance","graph"),
        ("polynomial","algebra","ring","identity","symbolic","induction","proof"),
        ("sorting","sort","ordering","algorithm","benchmark","synthesis"),
        ("simulation","sampling","estimator","statistics","variance","uncertainty"),
        ("knapsack","subset","optimization","capacity"),
        ("reproducibility","replication","replay","verification"))
STOP=frozenset(("the","a","an","and","or","of","to","in","for","on","is","with","by","as","at","from"))

def digest(obj):return sha256(canon(obj).encode("utf-8")).hexdigest()

def exact(x,keys):
    if type(x) is not dict or set(x)!=set(keys):raise ValueError("unexpected source or evidence fields")

def integer(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:raise ValueError("integer outside bound")
    return x

def text(x,limit,*,empty=False,multiline=False):
    if type(x) is not str or (not empty and not x.strip()) or len(x.encode("utf-8"))>limit:
        raise ValueError("bounded text required")
    if any((ord(c)<32 and not (multiline and c in "\t\r\n")) or ord(c)==127 for c in x):
        raise ValueError("control character")
    return x

def iso(x):
    text(x,10)
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",x):raise ValueError("ISO date required")
    date.fromisoformat(x)
    return x

def hexid(x):
    if type(x) is not str or HEX.fullmatch(x) is None:raise ValueError("digest required")
    return x

def identifier(x):
    x=text(x,240).strip().lower()
    for prefix in ("https://doi.org/","http://doi.org/","doi:"):
        if x.startswith(prefix):
            x=x[len(prefix):]
            if prefix.startswith("http"):
                if re.search(r"%(?![0-9a-f]{2})",x):raise ValueError("malformed DOI URL encoding")
                x=unquote(x,encoding="utf-8",errors="strict").lower()
            break
    if DOI.fullmatch(x):return "doi:"+x
    for prefix in ("https://openalex.org/","oa:"):
        if x.startswith(prefix):
            x=x[len(prefix):]
            if prefix.startswith("https") and x.endswith("/"):x=x[:-1]
            break
    if OA.fullmatch(x):return "oa:"+x
    if LOCAL.fullmatch(x):return x
    raise ValueError("unsupported bibliographic identifier")

def normalize(raw):
    exact(raw,FIELDS)
    integer(raw["version"],1,1)
    main=identifier(raw["identifier"])
    if type(raw["aliases"]) is not list or len(raw["aliases"])>8:raise ValueError("alias bound")
    aliases=sorted(set(identifier(x) for x in raw["aliases"])-{main})
    ids=[main,*aliases]
    if sum(x.startswith("doi:") for x in ids)>1 or sum(x.startswith("oa:") for x in ids)>1:
        raise ValueError("conflicting identifier aliases")
    # Prefer DOI, then OpenAlex, then operator namespace, independent of input order.
    primary=min(ids,key=lambda x:(0 if x.startswith("doi:") else 1 if x.startswith("oa:") else 2,x))
    authors=raw["authors"]
    if type(authors) is not list or not 1<=len(authors)<=32:raise ValueError("bounded author list")
    authors=[text(x,200) for x in authors]
    if raw["license"] not in LICENSES or raw["kind"] not in KINDS or raw["status"] not in STATUS:
        raise ValueError("explicit license, source type and status required")
    published=None if raw["published"] is None else iso(raw["published"]);retrieved=iso(raw["retrieved"])
    if published is not None and published>retrieved:raise ValueError("publication after retrieval")
    body=text(raw["text"],MAX_BYTES,multiline=True)
    if len(body.splitlines())>MAX_LINES:raise ValueError("too many lines")
    previous=raw["previous"]
    if previous is not None:hexid(previous)
    return {"version":1,"identifier":primary,"aliases":sorted(set(ids)-{primary}),
            "title":text(raw["title"],512),"authors":authors,"published":published,"retrieved":retrieved,
            "license":raw["license"],"edition":text(raw["edition"],100),"kind":raw["kind"],
            "status":raw["status"],"previous":previous,"text":body}

def load(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file():raise ValueError("regular manifest file required")
    with path.open("rb") as f:raw=f.read(MAX_JSON+1)
    if len(raw)>MAX_JSON:raise ValueError("manifest too large")
    def pairs(xs):
        result={}
        for k,v in xs:
            if k in result:raise ValueError("duplicate JSON field")
            result[k]=v
        return result
    return json.loads(raw.decode("utf-8","strict"),object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))

def source(raw):
    x=normalize(raw)
    return {"id":digest(x),"metadata":{k:v for k,v in x.items() if k!="text"},
            "text":x["text"],"content_sha256":sha256(x["text"].encode("utf-8")).hexdigest()}

def citation(doc,first,last):
    lines=doc["text"].splitlines()
    integer(first,1,len(lines));integer(last,first,min(len(lines),first+7))
    quote=text("\n".join(lines[first-1:last]),1600,multiline=True)
    return {"source_id":doc["id"],"content_sha256":doc["content_sha256"],"first":first,"last":last,
            "quote":quote,"kind":doc["metadata"]["kind"],"semantic_validation":False}

def check_citation(doc,c):
    try:return canon(c)==canon(citation(doc,c["first"],c["last"]))
    except (ValueError,TypeError,KeyError,UnicodeError):return False

def tokens(x):return set(TOKEN.findall(x.lower()))-STOP

def query(x):
    x=text(x,MAX_QUERY)
    if not tokens(x):raise ValueError("empty lexical query")
    return x

def score(q,doc,policy):
    words=tokens(q);title=tokens(doc["metadata"]["title"])
    body=tokens(doc["text"])
    if policy=="title_v1":return len(words&title)
    if policy!="lexical_v1":raise ValueError("unknown retrieval policy")
    direct=5*len(words&title)+3*len(words&body)
    if not direct:
        # A reviewed equivalence can retrieve a candidate, but never a claim.
        return sum(1 for g in GROUPS if words.intersection(g) and (title|body).intersection(g))
    return direct+sum(1 for g in GROUPS if words.intersection(g) and (title|body).intersection(g))

def retrieve(q,docs,*,policy="lexical_v1",limit=8):
    q=query(q);integer(limit,1,16)
    if policy not in ("title_v1","lexical_v1"):raise ValueError("unknown retrieval policy")
    rows=[]
    for doc in docs:
        if doc["metadata"]["status"]!="active":continue
        n=score(q,doc,policy)
        if n>0:rows.append({"source_id":doc["id"],"score":n})
    return sorted(rows,key=lambda x:(-x["score"],x["source_id"]))[:limit]

def best_citation(q,doc):
    words=tokens(q);lines=doc["text"].splitlines()
    def relevance(line):
        body=tokens(line)
        return 3*len(words&body)+sum(1 for g in GROUPS if words.intersection(g) and body.intersection(g))
    order=sorted(range(len(lines)),key=lambda i:(-relevance(lines[i]),i))
    for i in order:
        if relevance(lines[i])>0 and lines[i].strip() and len(lines[i].encode("utf-8"))<=1600:
            return citation(doc,i+1,i+1)
    return None
