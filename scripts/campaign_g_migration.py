"""Upgrade a genuine checked-out v1.0 habitat with preserved historical rows and quotas."""
from __future__ import annotations
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from autogenesis.habitat import digest_file, snapshot_files
from autogenesis.operations import restore_snapshot
from autogenesis.registry import NEW_FAMILIES
from autogenesis.store import Store


def require(condition,message):
    if not condition:
        raise RuntimeError(message)


def cmd(cwd,*args):
    subprocess.run([sys.executable,'-m','autogenesis',*map(str,args)],cwd=cwd,check=True,
                   stdout=subprocess.DEVNULL,timeout=240)


def tables(path):
    with closing(sqlite3.connect(path)) as db:
        names=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {name:set(db.execute('SELECT * FROM "'+name+'"')) for name in names}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--old-source',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    args=parser.parse_args()
    old=args.old_source.resolve();root=args.root.resolve();root.mkdir()
    new=Path.cwd()
    home=root/'v10';archive=root/'archive';restored=root/'v11'
    require(subprocess.check_output([sys.executable,'-c','import autogenesis;print(autogenesis.__version__)'],cwd=old,text=True).strip()=='1.0.0','not a genuine v1.0 checkout')
    cmd(old,'--home',home,'run','--managed','--no-coding','--cognitive','--knowledge','--invention',
        '--max-experiments',40,'--daily-limit',100,'--interval',0,'--cycles',220)
    reserve="""from pathlib import Path
import sys,time
from autogenesis.store import Store
from autogenesis.inference import pacific_day
from autogenesis.fleet import FleetSettings
s=Store(Path(sys.argv[1])/'state.sqlite3')
assert s.count()==40 and s.scheduler.counts()=={'succeeded':80}
now=time.time()
for i,state in enumerate(('success','failed','reserved')):
    rid,why=s.reserve_inference(provider='migration-fixture',model='offline',now=now+i,
        day_bucket=pacific_day(now),reserved_tokens=20,day_limit=10,minute_limit=10,
        day_token_limit=1000,minute_token_limit=1000)
    assert rid is not None,why
    if state!='reserved':s.finish_inference(rid,state)
s.fleet_initialize()
settings=FleetSettings.load(Path('config/models.example.json'))
m=settings.models[0]
rid,why=s.fleet_reserve(settings,m,now=now,input_tokens=20,output_tokens=30)
assert rid is not None,why
s.fleet_finish(rid,'failed','simulated')
assert s.audit()[0],s.audit()
s.close()
"""
    subprocess.run([sys.executable,'-c',reserve,str(home)],cwd=old,check=True,timeout=30)
    cmd(old,'--home',home,'archive','--destination',archive)
    before=tables(archive/'state.sqlite3')
    files={p.relative_to(archive):digest_file(p) for p in snapshot_files(archive)}
    restore_snapshot(archive,restored)
    after=tables(restored/'state.sqlite3')
    require(before==after,'restored prior-version database differs')
    for rel,digest in files.items():
        if rel.as_posix() not in ('manifest.json','state.sqlite3'):
            require(digest_file(restored/rel)==digest,'restored prior-version artifact differs')
    cmd(new,'--home',restored,'run','--managed','--no-coding','--cognitive','--knowledge','--invention',
        '--enable-new-labs','--max-experiments',80,'--daily-limit',100,'--interval',0,'--cycles',400)
    after=tables(restored/'state.sqlite3')
    for table in ('goals','tasks','task_dependencies','events','inference_attempts','fleet_requests',
                  'knowledge_records','knowledge_terms','knowledge_assessments'):
        require(before[table]<=after[table],f'historical {table} rows changed')
    require(before['inference_attempts']==after['inference_attempts'] and before['fleet_requests']==after['fleet_requests'],
            'unexpected provider reservation mutation')
    with closing(Store(restored/'state.sqlite3')) as s:
        require(s.count()==80 and s.scheduler.counts()=={'succeeded':160},'new goal/task count mismatch')
        require(s.audit()[0],s.audit())
        families=s.counts_by_family()
        require(all(families.get(f,0)>0 for f in NEW_FAMILIES),'migration continuation missed expansion coverage')
    require(files=={p.relative_to(archive):digest_file(p) for p in snapshot_files(archive)},'old archive changed')
    for rel,digest in files.items():
        if rel.parts[0]=='artifacts':
            require(digest_file(restored/rel)==digest,'old artifact changed after continuation')
    result={'old_version':'1.0.0','new_version':'1.1.0','old_goals':40,'new_goals':80,
            'historical_rows':{k:len(v) for k,v in before.items()},'families':families,
            'archive_unchanged':True,'provider_io':'none; four simulated reservations'}
    (root/'migration.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
