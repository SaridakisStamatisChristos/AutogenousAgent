"""Content-addressed, deterministic local invention bundles and compatibility checks."""
import json
import os
import re
import tempfile
from pathlib import Path
from hashlib import sha256
from .store import canon
from . import invention_spaces as spaces,software_invention as software

FAMILIES=('general_invention','software_invention')
HEX=re.compile(r'[0-9a-f]{64}')
MAX_EXPORTS=1024
ABI='autogenesis.invention.v1'
EVENT='generalized_artifact_export_v1'


def h(text):return sha256(text.encode('utf-8')).hexdigest()


def row(store,gid):
    if type(gid) is not int or gid<1:raise ValueError('positive goal ID required')
    r=store._checked_row('goals',store.db.execute('SELECT * FROM goals WHERE id=?',(gid,)).fetchone())
    if r is None or r['family'] not in FAMILIES:raise ValueError('unknown generalized invention goal')
    return r


def project(store,gid):
    r=row(store,gid);p=json.loads(r['parameters_json']);obs=json.loads(r['result_json'] or '{}').get('observations')
    evidence=json.loads(r['verification_json'] or 'null')
    result={'goal_id':gid,'family':r['family'],'parameters':p,'status':r['status'],
            'observation':obs,'verification':evidence,'source_seal':h(canon(dict(r)))}
    task=store.scheduler.task_for(gid,'verify')
    if r['status']=='verified' and task is not None and task['state']=='succeeded' and isinstance(evidence,dict) and evidence.get('valid') is True:
        if r['family']=='general_invention':
            result['exportable']=spaces.verify(p,obs) and obs['acceptance']!='rejected'
        else:
            result['exportable']=software.verified(p,obs,evidence.get('generalized_replication'))
    else:result['exportable']=False
    result['acceptance']=(('replicated_software' if result['exportable'] else obs.get('acceptance','unknown'))
                          if r['family']=='software_invention' and type(obs) is dict else
                          obs.get('acceptance','unknown') if type(obs) is dict else 'pending_or_failed')
    return result


def catalog(store,*,after=0,limit=20,domain=None):
    if type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=50:
        raise ValueError('invalid bounded catalog page')
    if domain is not None and domain not in (*spaces.DOMAINS,'software_range_index'):
        raise ValueError('unknown invention domain')
    sql="SELECT id FROM goals WHERE family IN ('general_invention','software_invention') AND id>?"
    args=[after]
    if domain=='software_range_index':sql+=" AND family='software_invention'"
    elif domain is not None:
        sql+=" AND family='general_invention' AND json_extract(parameters_json,'$.domain')=?"
        args.append(spaces.DOMAINS.index(domain))
    args.append(limit)
    return [project(store,r[0]) for r in store.db.execute(sql+' ORDER BY id LIMIT ?',args)]


def library_tests(p):
    # The exported tests disclose already completed holdout and replication
    # inputs. They are never provided to a candidate during discovery.
    inputs=software.cases(p,'holdout')+software.cases(p,'replication')
    expected=[software.reference(x) for x in inputs]
    return ('"""Completed finite regression fixtures; not hidden after release."""\n'
            'import unittest\nfrom library import solve\n\n'
            'class LibraryTests(unittest.TestCase):\n'
            '    def test_verified_cases(self):\n'
            f'        cases = {inputs!r}\n'
            f'        expected = {expected!r}\n'
            '        for case, want in zip(cases, expected):\n'
            '            self.assertEqual(solve(case), want)\n\n'
            'if __name__ == "__main__":\n    unittest.main()\n')


def bundle(store,gid):
    pr=project(store,gid)
    if not pr['exportable']:raise ValueError('project lacks accepted replicated evidence')
    obs=pr['observation'];p=pr['parameters'];family=pr['family']
    # Environment of the original evidence is retained, not replaced by the
    # current export host. Runtime timing never participates in identity.
    env=obs.get('environment',pr['verification'].get('generalized_environment'))
    if type(env) is not dict:raise ValueError('missing original environment metadata')
    files={'report.json':canon(pr)+'\n',
           'README.md':'# Verified bounded invention artifact\n\nDomain: '+obs['domain']+'\n\n'+obs['objective']+
           '\n\nFinite evidence only. No novelty or universal correctness claim.\n'}
    if family=='software_invention':
        files['library.py']=software.SOURCES[obs['selected']]
        files['test_library.py']=library_tests(p)
        files['README.md']+='\nPublic interface: solve(data). Python 3.11+ standard library. Run tests only in an explicitly chosen isolated environment.\n'
    else:
        files['recipe.json']=canon({'protocol':1,'parameters':p,'selected':obs.get('selected'),
                                    'acceptance':obs['acceptance'],'domain':obs['domain']})+'\n'
        files['README.md']+='\nRecipe is declarative; replay with the matching trusted AUTOGENESIS v1.4 invention protocol.\n'
    manifest={'abi':ABI,'parent_goal':gid,'source_seal':pr['source_seal'],'family':family,
              'domain':obs['domain'],'environment':env,'seed':p['seed'],
              'evidence_label':'bounded_replicated_software' if family=='software_invention' else obs['acceptance'],
              'files':{name:h(text) for name,text in sorted(files.items())}}
    address=h(canon(manifest))
    return address,{**files,'manifest.json':canon(manifest)+'\n'}


def verified_bundle(store,folder):
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir() or not HEX.fullmatch(folder.name):raise ValueError('invalid bundle path')
    path=folder/'manifest.json'
    if path.is_symlink() or not path.is_file() or path.stat().st_size>16384:raise ValueError('invalid artifact manifest')
    manifest=json.loads(path.read_text(encoding='utf-8'))
    address,files=bundle(store,manifest['parent_goal'])
    if address!=folder.name or {p.name for p in folder.iterdir()}!=set(files):raise ValueError('artifact identity or contents mismatch')
    for name,value in files.items():
        path=folder/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size!=len(value.encode()) or path.read_bytes()!=value.encode():
            raise ValueError('artifact bytes mismatch: '+name)
    return manifest


def export_events(store):
    return store.db.execute('SELECT seq,goal_id,data_json FROM events WHERE type=? ORDER BY seq',(EVENT,))


def export_record(store,gid,address,files):
    data={'abi':ABI,'address':address,'parent_goal':gid,'manifest_sha256':h(files['manifest.json'])}
    matches=store.db.execute("SELECT goal_id,data_json FROM events WHERE type=? AND json_extract(data_json,'$.address')=?",(EVENT,address)).fetchall()
    if matches:
        if len(matches)!=1 or tuple(matches[0])!=(gid,canon(data)):raise ValueError('artifact export event mismatch')
        return
    if store.db.execute('SELECT COUNT(*) FROM events WHERE type=?',(EVENT,)).fetchone()[0]>=MAX_EXPORTS:
        raise ValueError('artifact export event cap')
    store.event(store.latest_tick(),EVENT,data,goal_id=gid)


def audit_exports(store):
    try:
        seen=set()
        for r in export_events(store):
            if len(seen)>=MAX_EXPORTS:raise ValueError('artifact event cap')
            data=json.loads(r['data_json']);gid=r['goal_id']
            address,files=bundle(store,gid)
            if not store.db.execute("SELECT 1 FROM events WHERE type='experiment_verified' AND goal_id=? AND seq<?",(gid,r['seq'])).fetchone():
                raise ValueError('artifact export predates verification')
            if address in seen or canon(data)!=canon({'abi':ABI,'address':address,'parent_goal':gid,'manifest_sha256':h(files['manifest.json'])}):
                raise ValueError('artifact export ledger mismatch')
            seen.add(address)
        return True,f'{len(seen)} generalized artifact export records'
    except (ValueError,TypeError,KeyError,RuntimeError,ArithmeticError) as exc:
        return False,'generalized artifact audit: '+str(exc)


def export(store,root,gid):
    address,files=bundle(store,gid)
    parent=Path(root)/'generalized_invention'
    if parent.is_symlink():raise ValueError('artifact parent symlink')
    parent.mkdir(parents=True,exist_ok=True)
    target=parent/address
    if target.exists() or target.is_symlink():
        verified_bundle(store,target)
        export_record(store,gid,address,files)
        return target
    if store.db.execute("SELECT 1 FROM events WHERE type=? AND json_extract(data_json,'$.address')=?",(EVENT,address)).fetchone():
        raise ValueError('previously exported artifact is missing; restore verified snapshot')
    if sum(1 for _ in parent.iterdir())>=MAX_EXPORTS:raise ValueError('artifact export limit reached')
    # Stage in the same parent filesystem; only a complete bundle becomes visible.
    with tempfile.TemporaryDirectory(prefix='.invention-',dir=parent) as tmp:
        stage=Path(tmp)/address;stage.mkdir()
        for name,value in files.items():
            (stage/name).write_bytes(value.encode())
        verified_bundle(store,stage)
        if target.exists() or target.is_symlink():raise FileExistsError('concurrent artifact export')
        stage.rename(target)
    export_record(store,gid,address,files)
    return target


def reuse(store,root,address,domain,abi=ABI,*,image_id=None):
    """Return a verified declarative manifest, never execute a file on host."""
    if type(address) is not str or not HEX.fullmatch(address) or abi!=ABI:
        raise ValueError('incompatible artifact address or ABI')
    parent=Path(root)/'generalized_invention'
    if parent.is_symlink():raise ValueError('artifact parent symlink')
    manifest=verified_bundle(store,parent/address)
    if manifest['domain']!=domain or manifest['abi']!=abi:raise ValueError('incompatible invention domain')
    if manifest['family']=='software_invention' and image_id!=manifest['environment']['image_id']:
        raise ValueError('software reuse requires the exact verified image ID')
    expected=store.db.execute("SELECT goal_id,data_json FROM events WHERE type=? AND json_extract(data_json,'$.address')=?",(EVENT,address)).fetchall()
    if len(expected)!=1 or tuple(expected[0])!=(manifest['parent_goal'],canon({'abi':ABI,'address':address,'parent_goal':manifest['parent_goal'],
        'manifest_sha256':h(canon(manifest)+'\n')})):
        raise ValueError('artifact export is not sealed')
    return manifest


def replay_artifact(store,root,address,domain,*,sandbox=None,image_id=None,seed=None):
    """Trusted declarative replay or fresh-seed isolated library regression."""
    manifest=reuse(store,root,address,domain,image_id=image_id)
    pr=project(store,manifest['parent_goal'])
    if manifest['family']=='general_invention':
        if seed is not None or sandbox is not None:raise ValueError('recipe replay uses its sealed seed')
        obs=spaces.discover(pr['parameters'])
        if canon(obs)!=canon(pr['observation']):raise ValueError('recipe replay differs')
        return {'artifact_id':address,'replayed':True,'acceptance':obs['acceptance'],'seed':pr['parameters']['seed']}
    if sandbox is None or type(seed) is not int or not 0<=seed<=999999 or seed==pr['parameters']['seed']:
        raise ValueError('software reuse requires isolated fresh-seed validation')
    p={**pr['parameters'],'seed':seed}
    pinned,env=software.pin(sandbox,image_id)
    if env!=manifest['environment']:raise ValueError('software reuse environment differs')
    inputs=software.cases(p,'replication')
    path=Path(root)/'generalized_invention'/address/'library.py'
    name=pr['observation']['selected']
    source=path.read_bytes()
    if sha256(source).hexdigest()!=software.source_hash(name):raise ValueError('source changed after artifact validation')
    observed=software.record(name,inputs,pinned.execute(source.decode('utf-8'),inputs))
    return {'artifact_id':address,'replayed':observed['all_passed'],'seed':seed,'record':observed,'scope':'fresh seed variant, not globally blinded'}


def verify_exports(store,root):
    parent=Path(root)/'generalized_invention'
    ok,reason=audit_exports(store)
    if not ok:raise ValueError(reason)
    expected={json.loads(r['data_json'])['address'] for r in export_events(store)}
    if not parent.exists() and not parent.is_symlink():
        if expected:raise ValueError('sealed artifact exports missing')
        return
    if parent.is_symlink() or not parent.is_dir():raise ValueError('invalid artifact parent')
    actual=set()
    for i,path in enumerate(parent.iterdir()):
        if i>=MAX_EXPORTS:raise ValueError('artifact cap exceeded')
        verified_bundle(store,path);actual.add(path.name)
    if actual!=expected:raise ValueError('artifact directory and sealed export journal differ')
