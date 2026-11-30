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


def exercise(root:Path,goals:int,rounds:int,expanded=False):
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
                        '--cycles',str(5*target+20)]+(['--enable-new-labs'] if expanded else []),
                        check=True,stdout=subprocess.DEVNULL,timeout=600 if expanded else 240)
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
        states={k:s.count(k) for k in ('verified','evidence_checked','rejected','blocked','needs_verification')}
        families=s.counts_by_family()
        if expanded:
            from autogenesis.registry import NEW_FAMILIES
            require(all(families.get(f,0)>0 for f in NEW_FAMILIES),'missing expansion family coverage')
            require(all(families.get(f,0)>0 for f in ('affine_period','modular_permutation','prime_gaps','sort_benchmark','deep_research','algorithm_invention')),'missing offline legacy coverage')
            require(states['verified']+states['evidence_checked']==goals,'nonterminal or failed goal in endurance')
    result={'python':platform.python_version(),'platform':platform.platform(),'goals':goals,'tasks':2*goals,
            'process_runs':rounds,'restarts':rounds-1,'events':previous_count,'states':states,'families':families,'expanded':expanded,'samples':samples,
            'snapshot_restore':'verified','provider_calls':'offline mode; no cloud configured'}
    (root/'endurance.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2));return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--goals',type=int,default=250);parser.add_argument('--rounds',type=int,default=4)
    parser.add_argument('--expanded',action='store_true',help='Opt in to and require coverage of all Campaign G families')
    args=parser.parse_args();exercise(args.root,args.goals,args.rounds,args.expanded)

if __name__=='__main__':main()
