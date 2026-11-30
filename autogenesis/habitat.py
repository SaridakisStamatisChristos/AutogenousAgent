"""Exclusive engine ownership and non-destructive, offline habitat snapshots."""
from __future__ import annotations
import hashlib
import json
import shutil
import sqlite3
import tempfile
from contextlib import contextmanager, closing
from pathlib import Path


@contextmanager
def exclusive_habitat(home: Path):
    home.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(home/'engine-owner.sqlite3', timeout=0)
    try:
        try:
            conn.execute('BEGIN EXCLUSIVE')
        except sqlite3.OperationalError as exc:
            raise RuntimeError('another engine owns this habitat') from exc
        yield
    finally:
        conn.close()


def digest_file(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def snapshot_files(root: Path):
    """Reject symlinks and special files rather than copying outside the habitat."""
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f'unsupported snapshot path: {path}')
        if path.is_file():
            yield path


def verify_snapshot(root: Path) -> tuple[bool,str]:
    from .store import Store
    try:
        if (root/'manifest.json').is_symlink():
            return False,'snapshot manifest cannot be a symlink'
        expected = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
        if expected.get('format') != 1 or not isinstance(expected.get('files'),dict):
            return False,'invalid snapshot manifest'
        actual = {p.relative_to(root).as_posix():digest_file(p)
                  for p in snapshot_files(root) if p != root/'manifest.json'}
        if actual != expected['files'] or 'state.sqlite3' not in actual:
            return False,'snapshot files differ from manifest'
        from .portfolio import CONTROL,control
        if CONTROL in actual and not control(root)['valid']:
            return False,'invalid archived admission control'
        # Never mutate the archived database during verification. A separate
        # copy permits the normal SQLite audit implementation to run safely.
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'state.sqlite3'
            shutil.copyfile(root/'state.sqlite3',path)
            with closing(sqlite3.connect(path)) as db:
                if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    return False,'SQLite integrity check failed'
            store = Store(path)
            try:
                ok,reason = store.audit()
                if not ok:
                    return ok,reason
                from .coding import verify_saved_source
                from .research import verify_dossier
                for row in store.db.execute("SELECT id,family,result_json FROM goals WHERE status IN ('verified','evidence_checked','needs_verification') AND family IN ('code_challenge','deep_research')"):
                    observation = json.loads(row['result_json'])['observations']
                    if row['family']=='code_challenge':
                        verify_saved_source(root/'artifacts',row['id'],observation['source_sha256'],expected_origin=observation['source_origin'])
                    else:
                        ok,reason = verify_dossier(root/'artifacts',row['id'],observation['artifact_sha256'],store)
                        if not ok:
                            return False,reason
                # Retried code may have a sealed source checkpoint before a result.
                for row in store.db.execute("SELECT goal_id,checkpoint_json FROM tasks WHERE stage='execute' AND checkpoint_json IS NOT NULL"):
                    checkpoint=json.loads(row['checkpoint_json'])
                    verify_saved_source(root/'artifacts',row['goal_id'],checkpoint['sha256'],expected_origin=checkpoint['origin'])
                from .invention_artifacts import verify_exports
                verify_exports(store,root/'artifacts')
                from .synthesis_artifacts import verify_exports as verify_n_exports
                verify_n_exports(store,root/'artifacts')
                return True,reason
            finally:
                store.close()
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError,sqlite3.Error):
        return False,'snapshot integrity or schema check failed'


def archive_habitat(home: Path, destination: Path) -> Path:
    """Create an independently audited copy; never delete or rotate live state."""
    from .store import Store
    home,destination = home.resolve(),destination.resolve()
    if home == destination or home in destination.parents:
        raise ValueError('snapshot destination must be outside the habitat')
    if destination.exists():
        raise FileExistsError('snapshot destination already exists')
    if not (home/'state.sqlite3').is_file():
        raise FileNotFoundError('no habitat database to archive')
    destination.parent.mkdir(parents=True,exist_ok=True)
    with exclusive_habitat(home), tempfile.TemporaryDirectory(prefix='.autogenesis-',dir=destination.parent) as temp:
        stage = Path(temp)/'snapshot'
        stage.mkdir()
        # The source database is opened read-only; any legacy migration takes
        # place on the copy, never on the operator's original habitat.
        with closing(sqlite3.connect((home/'state.sqlite3').as_uri()+'?mode=ro',uri=True)) as source:
            with closing(sqlite3.connect(stage/'state.sqlite3')) as backup:
                source.backup(backup)
                backup.execute('PRAGMA journal_mode=DELETE')
        store = Store(stage/'state.sqlite3')
        try:
            ok, reason = store.audit()
            if not ok:
                raise RuntimeError(reason)
        finally:
            store.close()
        for name in ('artifacts','reports'):
            src = home/name
            if src.is_symlink():
                raise ValueError('snapshot input must not be a symlink')
            if src.exists():
                for path in snapshot_files(src):
                    target = stage/name/path.relative_to(src)
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(path,target)
        from .portfolio import CONTROL,control
        src=home/CONTROL
        if src.exists() or src.is_symlink():
            if src.is_symlink() or not src.is_file() or not control(home)['valid']:raise ValueError('invalid admission control file')
            shutil.copyfile(src,stage/CONTROL)
            if not control(stage)['valid']:raise ValueError('invalid admission control file')
        manifest = {'format':1,'files':{p.relative_to(stage).as_posix():digest_file(p) for p in snapshot_files(stage)}}
        (stage/'manifest.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n',encoding='utf-8')
        ok, reason = verify_snapshot(stage)
        if not ok:
            raise RuntimeError(reason)
        # Destination is required to be new; never overwrite existing archives.
        if destination.exists():
            raise FileExistsError('snapshot destination already exists')
        stage.rename(destination)
    return destination
