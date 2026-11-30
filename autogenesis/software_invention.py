"""Procedural software invention through the existing Docker trust boundary.

The trusted controller generates all tests and reference outputs. Candidate
source contains exactly one public solve(data) function. No candidate can
choose the oracle, modify the source after selection, or obtain other splits
from the isolated workspace. No host execution fallback.
"""
import json
import re
import subprocess
from hashlib import sha256
from random import Random
from types import MappingProxyType
from .coding import DockerSandbox, SandboxUnavailable, CodeRejected, validate_source, strict_json_equal
from .invention_spaces import digest,partition_seed,PARTITIONS
from .store import canon

SPEC='Closed integer interval count: solve({"values": list[int], "queries": list[[lo,hi]]}) -> list[int]; count duplicates; lo<=hi; arbitrary input order.'
SOURCES=MappingProxyType({
    'scan':'''def solve(data):
    return [sum(lo <= value <= hi for value in data["values"]) for lo, hi in data["queries"]]
''',
    'binary_index':'''def solve(data):
    values = sorted(data["values"])
    def bound(target, upper):
        lo, hi = 0, len(values)
        while lo < hi:
            mid = (lo + hi) // 2
            if values[mid] < target or (upper and values[mid] == target):
                lo = mid + 1
            else:
                hi = mid
        return lo
    return [bound(hi, True) - bound(lo, False) for lo, hi in data["queries"]]
''',
    'exclusive_upper':'''def solve(data):
    return [sum(lo <= value < hi for value in data["values"]) for lo, hi in data["queries"]]
''',
})
# The optimization preference is fixed before the discovery data. This is a
# functional synthesis experiment, not a measured runtime improvement claim.
ORDER=('scan','binary_index','exclusive_upper')
PREFERENCE=('binary_index','scan','exclusive_upper')
SPLIT_COUNT=12


def validate(p):
    if (type(p) is not dict or set(p)!={'version','seed','effort'} or
        any(type(v) is not int for v in p.values()) or p['version']!=1 or
        not 0<=p['seed']<=999999 or not 1<=p['effort']<=3):
        raise ValueError('invalid software invention contract')


def cases(p,part):
    validate(p)
    rng=Random(partition_seed('software_range_index',p['seed'],part))
    group=PARTITIONS.index(part)
    # Distinct value alphabets in each partition; repeated endpoint fixture.
    offset=group*100
    out=[{'values':[offset,offset,offset+1],'queries':[[offset,offset],[offset,offset+1],[offset-1,offset-1]]},
         {'values':[],'queries':[[offset,offset+1]]},
         {'values':[offset+2],'queries':[]}]
    for i in range(SPLIT_COUNT-len(out)):
        a=[offset+rng.randrange(-12,13) for _ in range(8+group*8+i)]
        q=[sorted([offset+rng.randrange(-15,16),offset+rng.randrange(-15,16)]) for _ in range(8)]
        out.append({'values':a,'queries':q})
    return out


def reference(case):
    from collections import Counter
    counts=Counter(case['values'])
    return [sum(count for value,count in counts.items() if lo<=value<=hi) for lo,hi in case['queries']]


def source_hash(name):
    return sha256(SOURCES[name].encode()).hexdigest()


def pin(sandbox,image=None):
    """Pin each isolated run to a local immutable image ID; never pull."""
    try:
        info=subprocess.run([sandbox.executable,'image','inspect',image or sandbox.image],
                            env=sandbox._env(),capture_output=True,timeout=4,check=False)
        if info.returncode:raise SandboxUnavailable('configured software image unavailable')
        if len(info.stdout)>200000:raise SandboxUnavailable('image metadata too large')
        data=json.loads(info.stdout)[0];identity=data['Id']
        if not re.fullmatch(r'sha256:[0-9a-f]{64}',identity):raise ValueError('invalid image identity')
        if image is not None and image!=identity:raise ValueError('replication image mismatch')
        env=data.get('Config',{}).get('Env',[])
        versions=[v.split('=',1)[1] for v in env if v.startswith('PYTHON_VERSION=')]
        version=versions[0] if versions else 'unreported'
        if len(version)>80:raise ValueError('invalid interpreter metadata')
    except (OSError,ValueError,TypeError,KeyError,IndexError,subprocess.TimeoutExpired) as exc:
        raise SandboxUnavailable('cannot pin local software image') from exc
    return DockerSandbox(image=identity,executable=sandbox.executable,timeout=sandbox.timeout,
                         workspace_root=sandbox.workspace_root),{'image_id':identity,'python_version':version,'libraries':'stdlib only'}


def record(name,inputs,actual):
    expected=[reference(x) for x in inputs]
    if type(actual) is not list or len(actual)!=len(inputs):raise CodeRejected('software output count mismatch')
    failures=[{'case':i,'expected':e,'actual':a} for i,(a,e) in enumerate(zip(actual,expected)) if not strict_json_equal(a,e)]
    # Bound recorded data independently of the sandbox output transport cap.
    if len(canon(actual).encode())>16000:raise CodeRejected('software result exceeds record budget')
    return {'candidate':name,'source_sha256':source_hash(name),'input_sha256':digest(inputs),
            'expected_sha256':digest(expected),'outputs':actual,'cases':len(inputs),
            'all_passed':not failures,'counterexamples':failures,'error':None}


def rejected(name,inputs):
    return {'candidate':name,'source_sha256':source_hash(name),'input_sha256':digest(inputs),
            'expected_sha256':digest([reference(x) for x in inputs]),'outputs':None,'cases':len(inputs),
            'all_passed':False,'counterexamples':[],'error':'candidate_rejected'}


def isolated(name,inputs,sandbox):
    try:return record(name,inputs,sandbox.execute(SOURCES[name],inputs))
    except CodeRejected:return rejected(name,inputs)


def check_record(name,inputs,obs):
    if type(obs) is not dict:return False
    if obs.get('error')=='candidate_rejected':
        return canon(obs)==canon(rejected(name,inputs))
    try:return canon(obs)==canon(record(name,inputs,obs['outputs']))
    except (ValueError,TypeError,KeyError,CodeRejected):return False


def choose(rows):
    by_name={r['candidate']:r for r in rows}
    return next((name for name in PREFERENCE if name in by_name and by_name[name]['all_passed']),None)


def execute(p,sandbox):
    validate(p);sandbox,environment=pin(sandbox)
    discovery=cases(p,'discovery')
    rows=[isolated(name,discovery,sandbox) for name in ORDER[:p['effort']]]
    name=choose(rows) if rows[0]['all_passed'] else None
    holdout=isolated(name,cases(p,'holdout'),sandbox) if name is not None else None
    return {'protocol':1,'domain':'software_range_index','objective':SPEC,'baseline':'scan',
            'search_strategy':'fixed_preference_after_discovery_v1','discovery':rows,'selected':name,
            'holdout':holdout,'environment':environment,'candidate_count':len(rows),
            'all_passed':holdout is not None and holdout['all_passed'],
            'acceptance':'holdout_passed_pending_replication' if holdout is not None and holdout['all_passed'] else 'rejected'}


def valid_env(env):
    return (type(env) is dict and set(env)=={'image_id','python_version','libraries'} and
            type(env['image_id']) is str and re.fullmatch(r'sha256:[0-9a-f]{64}',env['image_id']) is not None and
            type(env['python_version']) is str and 0<len(env['python_version'])<=80 and env['libraries']=='stdlib only')


def verify_observation(p,obs):
    """Structural replay of recorded outputs, not proof Docker was rerun."""
    try:
        validate(p)
        if type(obs) is not dict or set(obs)!={'protocol','domain','objective','baseline','search_strategy','discovery','selected','holdout','environment','candidate_count','all_passed','acceptance'}:
            return False
        if (type(obs['protocol']) is not int or obs['protocol']!=1 or obs['domain']!='software_range_index' or
            obs['objective']!=SPEC or obs['baseline']!='scan' or obs['search_strategy']!='fixed_preference_after_discovery_v1' or
            not valid_env(obs['environment']) or type(obs['discovery']) is not list or
            len(obs['discovery'])!=p['effort'] or type(obs['candidate_count']) is not int or obs['candidate_count']!=p['effort']):
            return False
        if not all(check_record(name,cases(p,'discovery'),row) for name,row in zip(ORDER,obs['discovery'])):return False
        name=choose(obs['discovery']) if obs['discovery'][0]['all_passed'] else None
        if name!=obs['selected']:return False
        if name is None:
            if obs['holdout'] is not None:return False
            passed=False
        else:
            if not check_record(name,cases(p,'holdout'),obs['holdout']):return False
            passed=obs['holdout']['all_passed']
        return obs['all_passed'] is passed and obs['acceptance']==('holdout_passed_pending_replication' if passed else 'rejected')
    except (ValueError,TypeError,KeyError,IndexError,CodeRejected):return False


def replicate(p,obs,sandbox):
    if not verify_observation(p,obs) or obs['all_passed'] is not True:
        return None
    sandbox,environment=pin(sandbox,obs['environment']['image_id'])
    if environment!=obs['environment']:raise SandboxUnavailable('software interpreter metadata changed')
    return {'environment':environment,'partition':'replication',
            'result':isolated(obs['selected'],cases(p,'replication'),sandbox)}


def verified(p,obs,replication):
    if not verify_observation(p,obs) or obs['all_passed'] is not True:return False
    if type(replication) is not dict or set(replication)!={'environment','partition','result'}:return False
    return (replication['environment']==obs['environment'] and replication['partition']=='replication' and
            check_record(obs['selected'],cases(p,'replication'),replication['result']) and replication['result']['all_passed'] is True)


def no_offline_execute(p):
    validate(p);raise ValueError('software invention requires the isolated engine')


def no_offline_verify(p,obs):
    validate(p)
    return False  # an isolated replication is required, not structural replay alone


def inputs(p):
    validate(p);return {'discovery_cases':SPLIT_COUNT,'holdout_cases':SPLIT_COUNT,'replication_cases':SPLIT_COUNT}
