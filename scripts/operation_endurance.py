"""Reproducible offline, multi-process operational endurance and recovery gate."""
from __future__ import annotations
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import read_status,restore_snapshot
from autogenesis.store import Store


def require(condition,reason):
    if not condition:raise RuntimeError(reason)


def prefix_digest(db,count):
    digest=hashlib.sha256()
    for row in db.execute('SELECT * FROM events ORDER BY seq LIMIT ?',(count,)):
        digest.update(json.dumps(tuple(row),ensure_ascii=False,separators=(',',':')).encode()+b'\n')
    return digest.hexdigest()


def exercise(root:Path,goals:int,rounds:int,*,expansion=False,science=False,director=False):
    if not 3<=goals<=10000 or not 1<=rounds<=min(goals,20):
        raise ValueError('goals 3..10000, rounds 1..min(goals,20)')
    root.mkdir(parents=True,exist_ok=False)
    home=root/'habitat';snap=root/'snapshot';restored=root/'restored'
    previous_count=0;previous_hash=hashlib.sha256().hexdigest();samples=[]
    for i in range(1,rounds+1):
        target=goals*i//rounds
        started=time.monotonic()
        subprocess.run([sys.executable,'-m','autogenesis','--home',str(home),'run','--managed',
                        '--no-coding','--cognitive','--knowledge','--invention','--interval','0',
                        '--max-experiments',str(target),'--daily-limit',str(goals),
                        '--cycles',str(5*target+20),*(['--all-expansion-labs'] if expansion else []),*(['--all-science-labs'] if science else []),*(['--research-director'] if director else [])],check=True,stdout=subprocess.DEVNULL,timeout=240)
        wall=time.monotonic()-started
        status=read_status(home)
        require(status['health']=='completed','managed run did not terminate at requested boundary')
        with closing(Store(home/'state.sqlite3')) as s:
            require(s.count()==target,'goal count mismatch')
            require(s.scheduler.counts()=={'succeeded':2*target},'not all tasks succeeded')
            require(prefix_digest(s.db,previous_count)==previous_hash,'historical ledger prefix changed')
            ok,reason=s.audit();require(ok,reason)
            previous_count=s.db.execute('SELECT COUNT(*) FROM events').fetchone()[0]
            previous_hash=prefix_digest(s.db,previous_count)
            require(s.db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite integrity failure')
            samples.append({'goals':target,'events':previous_count,'wall_seconds':round(wall,4),
                            'peak_rss_bytes':status['status']['peak_rss_bytes'],'cpu_seconds':status['status']['process_cpu_seconds']})
    archive_habitat(home,snap);require(verify_snapshot(snap)[0],'snapshot verification failure')
    restore_snapshot(snap,restored)
    with closing(Store(restored/'state.sqlite3')) as s:
        ok,reason=s.audit();require(ok,reason)
        require(s.count()==goals and prefix_digest(s.db,previous_count)==previous_hash,'restored ledger mismatch')
        families=s.counts_by_family()
        if expansion:
            from autogenesis.registry import NEW_FAMILIES
            require(set(NEW_FAMILIES)<=set(families),'missing expansion laboratory coverage')
            require({'affine_period','modular_permutation','prime_gaps','sort_benchmark'}<=set(families),'missing legacy coverage')
        methods={}
        if science:
            from autogenesis.registry import REGISTRY, SCIENCE_FAMILIES
            require(set(SCIENCE_FAMILIES)<=set(families),'missing science laboratory coverage')
            for f in SCIENCE_FAMILIES:
                rows=s.db.execute('SELECT status,verification_json FROM goals WHERE family=?',(f,)).fetchall()
                require(rows and all(r['status']=='verified' and json.loads(r['verification_json'])['method_class']==REGISTRY[f].method_class for r in rows),'science evidence method mismatch: '+f)
                methods[REGISTRY[f].method_class]=methods.get(REGISTRY[f].method_class,0)+len(rows)
        director_summary=None
        if director:
            from autogenesis import director as d,director_graph as g
            projects=g.projects(s,limit=50)
            complete=[p for p in projects if p['state']=='completed']
            require({p['data']['adapter'] for p in complete}==set(d.ADAPTERS),'director project coverage missing')
            modes=dict(s.db.execute("SELECT json_extract(payload,'$.requested_mode'),COUNT(*) FROM director_records WHERE kind='opportunity' GROUP BY 1"))
            require(set(modes)==set(d.MODES),'director opportunity mode coverage missing')
            director_summary={'completed_projects':len(complete),'project_adapters':sorted({p['data']['adapter'] for p in complete}),
                              'opportunity_modes':modes,'journal_records':s.db.execute('SELECT COUNT(*) FROM director_records').fetchone()[0]}
        states={k:s.count(k) for k in ('verified','evidence_checked','rejected','blocked','needs_verification')}
    result={'python':platform.python_version(),'platform':platform.platform(),'goals':goals,'tasks':2*goals,
            'process_runs':rounds,'restarts':rounds-1,'events':previous_count,'states':states,'samples':samples,'families':families,'expansion':expansion,'science':science,'science_methods':methods,
            'snapshot_restore':'verified','provider_calls':'offline mode; no cloud configured'}
    if director:result['director']=director_summary
    (root/'endurance.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2));return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--goals',type=int,default=250);parser.add_argument('--rounds',type=int,default=4)
    parser.add_argument('--expansion',action='store_true')
    parser.add_argument('--science',action='store_true')
    parser.add_argument('--director',action='store_true')
    args=parser.parse_args();exercise(args.root,args.goals,args.rounds,expansion=args.expansion,science=args.science,director=args.director)

if __name__=='__main__':main()
