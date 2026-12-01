"""R5 actual offline research follow-up, paired retrieval and historical migration."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from autogenesis import literature as l,literature_corpus as c,lab_evolution as q,lab_evolution_dsl as d
from autogenesis import director,math_store as math,synthesis_store as synthesis,hardware_evidence as hardware
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.store import Store
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from scripts.campaign_l_migration import capture,artifact_hashes,cli,snapshot_hashes
from scripts.campaign_n_acceptance import m_rows
from scripts.operation_endurance import require,prefix_digest

Q_BASE="4f69331ec0c54de719ea7d3d4a80e06fed2ae35a"
FIXTURES=Path(__file__).resolve().parents[1]/"examples"/"literature"

def write(path,result):
    path.write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k not in ("records","opportunity","restored_rows")},indent=2),flush=True)

def engine(home,**kw):
    return Autogenesis(Config(home=home,open_ended=True,enable_coding=False,interval_seconds=0,max_experiments=None,
        daily_experiment_limit=5000,**kw))

def op(home,action,*args):
    return cli(None,home,"literature",action,*args,read=True)

def corpus():
    return json.loads((FIXTURES/"cc0-corpus.json").read_text())["documents"]

def benchmark(root):
    root.mkdir(parents=True,exist_ok=False);home=root/"habitat"
    originals=corpus();docs=[c.source(x) for x in originals]
    byid={doc["id"]:doc["metadata"]["identifier"].removeprefix("local:fixture-") for doc in docs}
    labels=json.loads((FIXTURES/"heldout-labels.json").read_text())["queries"]
    arms={}
    for policy in ("title_v1","lexical_v1"):
        rows=[];tp=0;returned=0;relevant=0;attribution=0
        for label in labels:
            hits=c.retrieve(label["query"],docs,policy=policy,limit=3)
            actual=[byid[x["source_id"]] for x in hits];want=set(label["relevant"])
            count=len(want.intersection(actual));tp+=count;returned+=len(actual);relevant+=len(want)
            citations=[]
            for hit in hits:
                doc=next(x for x in docs if x["id"]==hit["source_id"])
                cit=c.best_citation(label["query"],doc)
                require(cit is not None,"missing attribution")
                original=next(x for x in originals if x["identifier"]==doc["metadata"]["identifier"])
                require(cit["quote"]=="\n".join(original["text"].splitlines()[cit["first"]-1:cit["last"]]),"false quote")
                require(cit["content_sha256"]==hashlib.sha256(original["text"].encode()).hexdigest(),"attribution digest")
                attribution+=1;citations.append(cit)
            rows.append({"query":label["query"],"relevant":sorted(want),"returned":actual,
                         "true_positives":count,"citations":citations})
        arms[policy]={"retrieved":returned,"relevant":relevant,"true_positives":tp,
            "precision":tp/returned if returned else 0,"recall":tp/relevant,
            "attributions_checked":attribution,"rows":rows}
    write(root/"retrieval.json",{"version":1,"corpus":"CC0 original synthetic fixture, not real literature",
         "query_count":len(labels),"document_count":len(docs),"top_k":3,
         "arms":arms,"external_novelty_claim":False})
    e=engine(home,laboratory_evolution=True,literature_research=True)
    try:
        for raw in originals:l.ingest(e.store,raw)
        key=q.submit(e.store,d.proposal("symbolic_proof",scale=3))
        require(q.review(e.store,key)["state"]=="reviewed","Q review")
        q.approve(e.store,key,2)
        require(q.step(e)=="laboratory run: verified","Q canary")
        seq=q.lookup(e.store,key)["runs"][0]["result_seq"]
        require(seq is not None,"verified result absent")
        require(e.store.audit()[0],e.store.audit()[1])
    finally:e.close()
    cli(None,home,"run","--open-ended","--literature-research","--managed","--no-coding","--cycles","1","--interval","0","--daily-limit","5000")
    result=op(home,"list","--kind","opportunities")
    require(len(result["rows"])==1,"running engine did not propose")
    item=result["rows"][0]
    require(item["source"]["seq"]==seq and item["novelty"]=="unchecked" and item["citations"],"grounded lineage absent")
    require(item["authority"]=="inert_proposal_only","authority broadened")
    plan=item["followup_plan"]
    require(plan["source_contract_sha256"]==c.digest(item["source"]["contract"]) and plan["baseline"] and plan["independent_test"],"missing scoped replication plan")
    snap=archive_habitat(home,root/"snapshot");require(verify_snapshot(snap)[0],"R snapshot")
    restored=restore_snapshot(snap,root/"restored")
    require(op(restored,"list","--kind","opportunities")==result,"restored opportunity changed")
    with closing(Store(restored/"state.sqlite3")) as s:require(s.audit()[0],s.audit()[1])
    write(root/"followup.json",{"version":1,"actual_checked_Q_result":seq,"opportunity":item,
          "source_count":len(docs),"citations":len(item["citations"]),"offline":True,
          "operator_approval_of_Q":True,"novelty":"unchecked","restore":"verified"})

OLD_I="""from autogenesis.store import Store
from autogenesis import director,director_corpus
from pathlib import Path
import sys
s=Store(Path(sys.argv[1])/'state.sqlite3')
try:
    d=director_corpus.normalized({'title':'Old licensed symbolic fixture','author':'Synthetic fixture author','license':'CC0-1.0','version':'1','retrieved':'2026-01-01','kind':'full_text'},'Polynomial identity proof and independent counterexample.')
    print(director.ingest(s,d))
    assert s.audit()[0],s.audit()
finally:s.close()
"""

def migrate(root,python_image,cpp_image):
    root.mkdir(parents=True,exist_ok=False);checkout=root/"q-checkout"
    subprocess.run(["git","worktree","add","--detach",str(checkout),Q_BASE],check=True)
    try:
        fixture=root/"old-fixture"
        subprocess.run([sys.executable,"-m","scripts.campaign_q_acceptance","--mode","migration","--root",str(fixture),
            "--python-image",python_image,"--cpp-image",cpp_image],cwd=checkout,check=True,timeout=900)
        old=fixture/"upgraded"
        old_id=subprocess.check_output([sys.executable,"-c",OLD_I,str(old)],cwd=checkout,text=True,timeout=180).strip().splitlines()[-1]
        q_old=cli(checkout,old,"lab-evolution","list",read=True)
        require(q_old["rows"],"old Q records absent")
        key=q_old["rows"][0]["digest"]
        q_replays=[cli(checkout,old,"lab-evolution","replay","--id",key,"--run",str(i),read=True) for i in range(2)]
        old_p=cli(checkout,old,"math","records","--limit","50",read=True)["rows"]
        old_n=cli(checkout,old,"synthesis","records","--limit","50",read=True)["rows"]
        old_o=cli(checkout,old,"hardware","records","--limit","50",read=True)["rows"]
        historical,quotas,n,prefix=capture(old);m_old=m_rows(old);old_artifacts=artifact_hashes(old)
        cli(checkout,old,"archive","--destination",str(root/"before"));before=root/"before"
        hashes=snapshot_hashes(before);old_hash=hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()
        upgraded=restore_snapshot(before,root/"upgraded")
        imported=op(upgraded,"import-i","--id",old_id)
        with closing(Store(upgraded/"state.sqlite3")) as s:
            require(s.audit()[0],s.audit()[1])
            # Q approvals bind store.py bytes. R intentionally changes that
            # file; the old immutable approval and retired evidence must stay,
            # while live readiness MUST become false, never inherited authority.
            expected=json.loads(json.dumps(q_old))
            for row in expected["rows"]:
                if row["environment_current"] is not None:
                    require(row["environment_current"] is True,"old Q environment not current at source")
                    row["environment_current"]=False
            current=q.catalog(s)
            require(current==expected,"old Q catalog changed beyond required environment requalification: "+str(current))
            require(prefix_digest(s.db,n)==prefix,"old journal prefix changed")
            require([q.replay(s,key,i) for i in range(2)]==q_replays,"Q replay changed")
            require(math.page(s,limit=50)["rows"]==old_p and synthesis.page(s,limit=50)["rows"]==old_n and hardware.page(s,limit=50)["rows"]==old_o,"old P/N/O evidence changed")
            require(director.get(s,"source",old_id)["text"]==l.history(s)["sources"][imported["id"]]["document"]["text"],"I import differs")
            seq=q.lookup(s,key)["runs"][-1]["result_seq"]
            item=l.propose(s,seq)
            require(item["citations"][0]["source_id"]==imported["id"],"old I source not used")
        after,new_quotas,_,_=capture(upgraded);m_after=m_rows(upgraded)
        for t,rs in historical.items():require(set(rs)<=set(after[t]),"historical row changed: "+t)
        for t,rs in m_old.items():require(set(rs)<=set(m_after[t]),"old frontier row changed: "+t)
        require(quotas==new_quotas,"provider quota rows changed")
        require(old_artifacts.items()<=artifact_hashes(upgraded).items(),"historical artifact changed")
        snap=archive_habitat(upgraded,root/"after");restored=restore_snapshot(snap,root/"restored")
        with closing(Store(restored/"state.sqlite3")) as s:
            require(s.audit()[0] and prefix_digest(s.db,n)==prefix,"restored R history invalid")
            require([q.replay(s,key,i) for i in range(2)]==q_replays,"restored Q changed")
            require(l.catalog(s,"opportunities")["rows"][0]["source"]==item["source"],"R lineage changed")
        cli(checkout,root/"rollback","restore","--source",str(before));cli(checkout,root/"rollback","audit")
        require(capture(root/"rollback")== (historical,quotas,n,prefix),"old Q rollback changed")
        require(m_rows(root/"rollback")==m_old,"frontier rollback changed")
        require(artifact_hashes(root/"rollback")==old_artifacts,"old artifact rollback changed")
        require(snapshot_hashes(before)==hashes,"original snapshot mutated")
        require(hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()==old_hash,"original database mutated")
        write(root/"migration.json",{"version":1,"baseline":Q_BASE,"historical_events":n,"prefix_sha256":prefix,
             "preserved_rows":{k:len(v) for k,v in historical.items()},"preserved_frontier":{k:len(v) for k,v in m_old.items()},
             "quota_rows":sum(len(x) for x in quotas.values()),"artifacts":len(old_artifacts),
             "old_Q_replays":2,"Q_environment_requalification":"required; old readiness invalidated; history unchanged",
             "old_I_source":old_id,"R_import":imported,
             "R_followup":item["source"],"upgrade":"verified","restore":"verified","separate_path_rollback":"verified"})
    finally:subprocess.run(["git","worktree","remove","--force",str(checkout)],check=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--mode",choices=("benchmark","migration"),required=True)
    p.add_argument("--python-image");p.add_argument("--cpp-image")
    a=p.parse_args()
    if a.mode=="benchmark":benchmark(a.root.resolve())
    else:migrate(a.root.resolve(),a.python_image,a.cpp_image)
