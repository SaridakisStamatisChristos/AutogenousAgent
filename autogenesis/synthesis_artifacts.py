"""N4: sealed, reusable source bundles; no native execution or implicit approval."""
from pathlib import Path
import json
import re
import shutil
import tempfile
from . import synthesis_ir as ir, synthesis_search as search, synthesis_verify as verify
from . import synthesis_lower as lower, synthesis_backend as backend
from .coding import SandboxUnavailable, CodeRejected

BACKEND_EVENT="synthesis_backend_v1"
EXPORT_EVENT="synthesis_export_v1"
REPLAY_EVENT="synthesis_artifact_replay_v1"
ADDRESS=re.compile(r"[0-9a-f]{64}")
MAX_EXPORTS=1024
MAX_BUNDLE_BYTES=2*1024*1024


def _events(store,kind):
    return store.db.execute("SELECT seq,data_json FROM events WHERE type=? ORDER BY seq",(kind,))


def _event(store,seq,kind):
    if type(seq) is not int or seq<1:raise ValueError("invalid evidence sequence")
    row=store.db.execute("SELECT data_json FROM events WHERE seq=? AND type=?",(seq,kind)).fetchone()
    if row is None:raise ValueError("missing artifact evidence")
    return json.loads(row[0])


def _project(store,node):
    from .synthesis_store import get
    r=get(store,node);p=r["project"]
    row=search.selected_row(p)
    if p["state"]!="verified" or row is None or not search.replay(p):
        raise ValueError("artifact requires verified finite synthesis selection")
    return r,p,row["program"]


def _inputs(project,seed=None):
    domain=project["domain"];rank=project["rank"]
    discovery=verify.cases(domain,0,"discovery")
    validation=verify.cases(domain,0,"validation",previous=discovery)
    holdout=verify.cases(domain,rank,"holdout",previous=discovery+validation)
    replication=verify.cases(domain,rank,"replication",previous=discovery+validation+holdout)
    if seed is None:return holdout+replication
    if type(seed) is not int or not 0<=seed<2**63 or seed==rank:
        raise ValueError("fresh replication seed required")
    return verify.cases(domain,seed,"replication",previous=discovery+validation+holdout+replication)


def _identity(record,project,program,images,seed):
    inputs=_inputs(project,seed)
    return {"version":1,"node":record["node"],"project_seq":record["seq"],
            "candidate":ir.digest(program),"domain":project["domain"],"seed":seed,
            "images":{"python":backend.validate_image(images[0]),"cpp":backend.validate_image(images[1])},
            "input_sha256":ir.digest(inputs),"abi":lower.ABI}


def _run(store,node,images,*,seed=None,adapters=None):
    r,p,program=_project(store,node)
    identity=_identity(r,p,program,images,seed);inputs=_inputs(p,seed)
    results={}
    for lang in backend.BACKENDS:
        image=identity["images"][lang]
        try:
            # Only the trusted coordinator supplies adapters; the public CLI
            # never accepts a class, command, executable, source or factory.
            runner=backend.Backend(image) if adapters is None else adapters[lang]
            obs=runner.run(program,inputs,lang)
            if not backend.verify_observation(program,inputs,obs) or obs["image_id"]!=image:
                raise CodeRejected("backend observation fails independent checking")
            results[lang]={"state":"verified" if obs["all_passed"] else "refuted","observation":obs,"reason":""}
        except SandboxUnavailable:
            results[lang]={"state":"capability-unavailable","observation":None,"reason":"local pinned backend unavailable"}
        except (CodeRejected,ValueError,ArithmeticError,UnicodeError):
            results[lang]={"state":"unknown","observation":None,"reason":"isolated lowering/compile/runtime failed"}
    status=("verified" if all(x["state"]=="verified" for x in results.values()) else
            "refuted" if any(x["state"]=="refuted" for x in results.values()) else "unknown")
    data={**identity,"results":results,"state":status}
    store.event(store.latest_tick()+1,BACKEND_EVENT if seed is None else REPLAY_EVENT,data)
    seq=store.db.execute("SELECT MAX(seq) FROM events").fetchone()[0]
    return seq,data


def _validate_run(store,data,seq,*,replay=False):
    r,p,program=_project(store,data["node"])
    images=data["images"];seed=data["seed"]
    if (replay!=(seed is not None) or r["seq"]>=seq
        or set(data)!=set(_identity(r,p,program,(images["python"],images["cpp"]),seed))|{"results","state"}):
        raise ValueError("backend evidence lineage mismatch")
    expected=_identity(r,p,program,(images["python"],images["cpp"]),seed)
    if ir.canonical({k:data[k] for k in expected})!=ir.canonical(expected):
        raise ValueError("backend identity mismatch")
    inputs=_inputs(p,seed)
    if type(data["results"]) is not dict or set(data["results"])!=set(backend.BACKENDS):
        raise ValueError("backend set mismatch")
    states=[]
    for lang,x in data["results"].items():
        if type(x) is not dict or set(x)!={"state","observation","reason"}:
            raise ValueError("malformed backend result")
        state=x["state"];obs=x["observation"];states.append(state)
        if state in ("verified","refuted"):
            if (not backend.verify_observation(program,inputs,obs) or obs["backend"]!=lang
                or obs["image_id"]!=images[lang] or obs["all_passed"]!=(state=="verified") or x["reason"]!=""):
                raise ValueError("backend oracle evidence mismatch")
        elif state in ("capability-unavailable","unknown"):
            if obs is not None or x["reason"]!=("local pinned backend unavailable" if state=="capability-unavailable" else "isolated lowering/compile/runtime failed"):
                raise ValueError("invalid incomplete backend evidence")
        else:raise ValueError("unsupported backend state")
    state=("verified" if all(s=="verified" for s in states) else "refuted" if "refuted" in states else "unknown")
    if data["state"]!=state:raise ValueError("backend status mismatch")
    return r,p,program


def _bundle(store,seq):
    data=_event(store,seq,BACKEND_EVENT)
    r,p,program=_validate_run(store,data,seq)
    if data["state"]!="verified":raise ValueError("both isolated backends must pass")
    inputs=_inputs(p);expected=[verify.reference(p["domain"],c) for c in inputs]
    files={
        "candidate.py":lower.lower(program,"python"),
        "candidate.cpp":lower.lower(program,"cpp"),
        "program.json":ir.canonical(program)+"\n",
        "cases.json":ir.canonical(inputs)+"\n",
        "cases.txt":lower.encode_inputs(p["domain"],inputs),
        "expected.json":ir.canonical(expected)+"\n",
        "evidence.json":ir.canonical(data)+"\n",
        "README.md":"# Finite verified synthesis artifact\n\n"
            "Source and completed regression inputs only. Never run candidate source on the host.\n"
            "The sealed backend images and exact flags are recorded in evidence.json.\n"
            "This is finite independent oracle agreement, not a proof of universal correctness, "
            "novelty, performance superiority or deployment authorization.\n"
    }
    manifest={"version":1,"abi":lower.ABI,"domain":p["domain"],"node":r["node"],
              "project_seq":r["seq"],"backend_seq":seq,"candidate":ir.digest(program),
              "images":data["images"],"evidence_label":"finite_replicated_isolated",
              "files":{k:backend.text_hash(v) for k,v in sorted(files.items())}}
    address=ir.digest(manifest)
    files["manifest.json"]=ir.canonical(manifest)+"\n"
    if sum(len(v.encode("utf-8")) for v in files.values())>MAX_BUNDLE_BYTES:
        raise ValueError("artifact exceeds bounded bundle size")
    return address,files,manifest


def _verify_folder(store,folder):
    if folder.is_symlink() or not folder.is_dir() or not ADDRESS.fullmatch(folder.name):
        raise ValueError("invalid synthesis artifact path")
    path=folder/"manifest.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_size>32768:
        raise ValueError("invalid synthesis manifest")
    manifest=ir.strict_load(path.read_text(encoding="utf-8"))
    address,files,expected=_bundle(store,manifest["backend_seq"])
    if folder.name!=address or ir.canonical(manifest)!=ir.canonical(expected) or set(files)!={p.name for p in folder.iterdir()}:
        raise ValueError("artifact manifest or identity mismatch")
    for name,value in files.items():
        dest=folder/name;raw=value.encode("utf-8")
        if dest.is_symlink() or not dest.is_file() or dest.stat().st_size!=len(raw) or dest.read_bytes()!=raw:
            raise ValueError("synthesis artifact bytes mismatch: "+name)
    return manifest


def _export_data(seq,address,manifest):
    return {"version":1,"node":manifest["node"],"domain":manifest["domain"],
            "backend_seq":seq,"address":address,"manifest_sha256":backend.text_hash(ir.canonical(manifest)+"\n")}


def _find_pass(store,node,images):
    for row in store.db.execute("""SELECT seq,data_json FROM events WHERE type=?
        AND json_extract(data_json,'$.node')=? AND json_extract(data_json,'$.state')='verified'
        AND json_extract(data_json,'$.images.python')=? AND json_extract(data_json,'$.images.cpp')=?
        ORDER BY seq DESC LIMIT 1""",(BACKEND_EVENT,node,*images)):
        d=json.loads(row["data_json"]);_validate_run(store,d,row["seq"])
        return row["seq"],d
    return None


def export(store,root,node,python_image,cpp_image,*,adapters=None,min_free_bytes=128*1024*1024):
    """Explicit local validation, then atomic publish of a content-addressed bundle.

    A successful backend event is committed before the filesystem transaction.
    Repeating the operation after interruption uses that exact sealed evidence,
    so an orphan complete bundle can be adopted only by byte-for-byte replay.
    """
    if store.db.in_transaction:raise RuntimeError("export must own its transaction")
    images=(backend.validate_image(python_image),backend.validate_image(cpp_image))
    root=Path(root)
    if root.is_symlink():raise ValueError("artifact root symlink")
    root.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(root).free<min_free_bytes+MAX_BUNDLE_BYTES:
        raise ValueError("artifact storage reserve")
    if store.db.execute("SELECT COUNT(*) FROM events WHERE type=?",(EXPORT_EVENT,)).fetchone()[0]>=MAX_EXPORTS:
        raise ValueError("artifact export cap")
    with store.atomic():
        evidence=_find_pass(store,node,images)
        if evidence is None:evidence=_run(store,node,images,adapters=adapters)
    seq,data=evidence
    if data["state"]!="verified":
        return {"state":data["state"],"backend_seq":seq,"results":data["results"],"exported":False}
    address,files,manifest=_bundle(store,seq)
    parent=root/"synthesis"
    if parent.is_symlink():raise ValueError("artifact parent symlink")
    parent.mkdir(exist_ok=True)
    target=parent/address
    record=_export_data(seq,address,manifest)
    rows=store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.address')=? LIMIT 2",
                          (EXPORT_EVENT,address)).fetchall()
    if rows:
        if len(rows)!=1 or ir.canonical(json.loads(rows[0][0]))!=ir.canonical(record):
            raise ValueError("conflicting artifact export")
        _verify_folder(store,target)
        return {"state":"verified","exported":True,"address":address,"backend_seq":seq,"path":str(target)}
    if target.exists() or target.is_symlink():
        _verify_folder(store,target)
    else:
        # Temporary staging is outside the archived artifact directory, on
        # the same habitat filesystem. An interrupted write is never exported.
        with tempfile.TemporaryDirectory(prefix=".n-stage-",dir=root.parent) as tmp:
            stage=Path(tmp)/address;stage.mkdir()
            for name,text in files.items():(stage/name).write_bytes(text.encode("utf-8"))
            _verify_folder(store,stage)
            stage.rename(target)
    with store.atomic():
        store.event(store.latest_tick()+1,EXPORT_EVENT,record)
    return {"state":"verified","exported":True,"address":address,"backend_seq":seq,"path":str(target)}


def artifact(store,root,address):
    if type(address) is not str or ADDRESS.fullmatch(address) is None:
        raise ValueError("invalid artifact address")
    parent=Path(root)/"synthesis"
    if parent.is_symlink():raise ValueError("artifact parent symlink")
    manifest=_verify_folder(store,parent/address)
    expected=_export_data(manifest["backend_seq"],address,manifest)
    rows=store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.address')=? LIMIT 2",
                          (EXPORT_EVENT,address)).fetchall()
    if len(rows)!=1 or ir.canonical(json.loads(rows[0][0]))!=ir.canonical(expected):
        raise ValueError("unsealed synthesis artifact")
    return manifest


def replay_artifact(store,root,address,seed,*,adapters=None):
    manifest=artifact(store,root,address)
    with store.atomic():
        seq,data=_run(store,manifest["node"],(manifest["images"]["python"],manifest["images"]["cpp"]),
                      seed=seed,adapters=adapters)
    return {"address":address,"replay_seq":seq,"state":data["state"],"results":data["results"]}


def audit_exports(store):
    try:
        for kind in (BACKEND_EVENT,REPLAY_EVENT):
            for r in _events(store,kind):
                _validate_run(store,json.loads(r["data_json"]),r["seq"],replay=kind==REPLAY_EVENT)
        seen=set()
        for r in _events(store,EXPORT_EVENT):
            d=json.loads(r["data_json"]);seq=d["backend_seq"]
            address,files,m=_bundle(store,seq)
            if seq>=r["seq"] or address in seen or len(seen)>=MAX_EXPORTS or ir.canonical(d)!=ir.canonical(_export_data(seq,address,m)):
                raise ValueError("synthesis export journal mismatch")
            seen.add(address)
        return True,f"{len(seen)} sealed synthesis artifact exports"
    except (ValueError,TypeError,KeyError,ArithmeticError,RuntimeError,CodeRejected) as exc:
        return False,"synthesis artifact audit: "+str(exc)[:160]


def verify_exports(store,root):
    ok,why=audit_exports(store)
    if not ok:raise ValueError(why)
    expected={json.loads(r["data_json"])["address"] for r in _events(store,EXPORT_EVENT)}
    parent=Path(root)/"synthesis"
    if not parent.exists() and not parent.is_symlink():
        if expected:raise ValueError("sealed synthesis artifacts missing")
        return
    if parent.is_symlink() or not parent.is_dir():raise ValueError("invalid synthesis artifact directory")
    actual=set()
    for i,path in enumerate(parent.iterdir()):
        if i>=MAX_EXPORTS:raise ValueError("artifact directory cap")
        artifact(store,root,path.name);actual.add(path.name)
    if actual!=expected:raise ValueError("artifact directory differs from sealed journal")
