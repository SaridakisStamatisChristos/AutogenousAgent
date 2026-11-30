"""Acceptance-only failure observation; never retries or grants execution.

Only used around reviewed local Docker acceptance commands. No environment,
credentials, source, full command line or candidate stdout is logged.
"""
from functools import wraps
import json
import sys
from unittest.mock import patch


def diagnostic(module):
    original=module.bounded_run
    @wraps(original)
    def observed(cmd,*args,**kwargs):
        phase=" ".join(cmd[1:3])
        if "--entrypoint" in cmd:phase="run "+cmd[cmd.index("--entrypoint")+1]
        try:
            result=original(cmd,*args,**kwargs)
        except Exception as exc:
            print("DOCKER_GATE_DIAGNOSTIC "+json.dumps({"phase":phase,"exception":type(exc).__name__}),file=sys.stderr,flush=True)
            raise
        if result.returncode:
            # stderr comes from fixed reviewed compiler or local Docker.
            err=result.stderr.decode("utf-8","replace")[:2000]
            print("DOCKER_GATE_DIAGNOSTIC "+json.dumps({"phase":phase,"returncode":result.returncode,"stderr":err}),file=sys.stderr,flush=True)
        return result
    return patch.object(module,"bounded_run",side_effect=observed)
