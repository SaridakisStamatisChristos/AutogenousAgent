import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from autogenesis.coding import (CHALLENGES,SEED_SOURCES,CodeRejected,DockerSandbox,
                                SandboxUnavailable,reference,cases,evaluate,
                                persist_source,verify_saved_source,validate_source,parse_source)


class FakeSandbox:
    """Test double for deterministic host oracle. NOT security-isolation evidence."""
    def __init__(self,challenge,wrong=False):self.challenge=challenge;self.wrong=wrong
    def execute(self,source,inputs):
        results=[reference(self.challenge,i) for i in inputs]
        if self.wrong:results[0]='wrong-result'
        return results


class CodingLabTests(unittest.TestCase):
    def test_seed_sources_parse_for_all_challenges(self):
        for i,source in enumerate(SEED_SOURCES):
            with self.subTest(challenge=i):
                validate_source(source)
                result=evaluate(source,i,42,FakeSandbox(i))
                self.assertTrue(result['all_passed'])
                self.assertGreaterEqual(result['total'],30)
                proof=evaluate(source,i,42,FakeSandbox(i),independent=True)
                self.assertTrue(proof['independent_batch'])

    def test_hidden_oracle_rejects_bad_outputs(self):
        result=evaluate(SEED_SOURCES[0],0,99,FakeSandbox(0,wrong=True))
        self.assertFalse(result['all_passed'])

    def test_source_immutability_and_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            path,digest=persist_source(root,1,SEED_SOURCES[0],'model-test')
            self.assertEqual(verify_saved_source(root,1,digest),SEED_SOURCES[0])
            with self.assertRaises(FileExistsError):persist_source(root,1,SEED_SOURCES[0],'test')
            path.write_text('def solve(data):\n    return []\n')
            with self.assertRaises(CodeRejected):verify_saved_source(root,1,digest)

    def test_generation_schema_requires_source(self):
        text=json.dumps({'source':SEED_SOURCES[0],'rationale':'demo'})
        self.assertEqual(parse_source(text)[1],'demo')
        for bad in ('[]','not-json','{"source": 9}','{"source":"import os"}'):
            with self.subTest(bad=bad),self.assertRaises(CodeRejected):parse_source(bad)

    def test_reject_hostile_source_structures(self):
        unsafe=[
            'import os\ndef solve(data): return data',
            'def solve(data):\n    return open("/etc/passwd").read()',
            'def solve(data):\n    return __import__("os")',
            'def solve(data):\n    return data.__class__',
            'def solve(data):\n    exec("print(1)")',
            'def solve(data):\n    global x\n    return 1',
            'def solve(data, other):\n    return other',
            'def solve(data=print(1)):\n    return data',
            'def solve(data) -> print(1):\n    return data',
            'def solve(data): return data\nsolve([1])',
        ]
        for source in unsafe:
            with self.subTest(source=source),self.assertRaises(CodeRejected):validate_source(source)

    def test_docker_unavailable_refuses_execution(self):
        sb=DockerSandbox(executable='__not-installed-autogenesis-docker__')
        self.assertFalse(sb.available())
        with self.assertRaises(SandboxUnavailable):sb.execute(SEED_SOURCES[0],[[1,2,1]])

    def test_docker_command_has_isolation_options(self):
        sb=DockerSandbox()
        called=[]
        def fake_run(cmd,**kwargs):
            called.append((cmd,kwargs))
            class R:
                returncode=0
                stdout=b'[[1,2]]'
            return R()
        with patch.object(sb,'available',return_value=True),patch('autogenesis.coding.subprocess.run',side_effect=fake_run):
            self.assertEqual(sb.execute(SEED_SOURCES[0],[[1,2,1]]),[[1,2]])
        cmd,kw=called[0]
        for needed in ('--network=none','--read-only','--cap-drop=ALL','--pull=never',
                       '--security-opt=no-new-privileges','--user=65534:65534',
                       '--pids-limit=32','--memory=128m','--memory-swap=128m'):
            self.assertIn(needed,cmd)
        self.assertNotIn('GEMINI_API_KEY',kw['env'])
        self.assertFalse(kw.get('shell',False))

    def test_invalid_challenge_case_rejected(self):
        with self.assertRaises(ValueError):cases(99,0)
        self.assertEqual(len(CHALLENGES),6)

if __name__=='__main__':unittest.main()
