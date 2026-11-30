"""Repeat timing/heap probes for every science family; not comparative speed claims."""
import argparse
import json
import platform
import random
from pathlib import Path
from autogenesis.registry import REGISTRY,SCIENCE_FAMILIES
from scripts.campaign_g_benchmark import measure


def exercise():
    rows=[]
    for f in SCIENCE_FAMILIES:
        lab=REGISTRY[f]
        p={k:hi for k,lo,hi in lab.bounds}
        p.update(seed=902611) if 'seed' in p else None
        obs=lab.execute(p)
        if not lab.verify(p,obs): raise RuntimeError('invalid science benchmark: '+f)
        rows.append({'family':f,'method_class':lab.method_class,'parameters':p,
                     'execute':measure(lambda:lab.execute(p)),
                     'verify':measure(lambda:lab.verify(p,obs))})
    return {'python':platform.python_version(),'platform':platform.platform(),
            'timing':'five repeats; no speedup claim','memory':'separate tracemalloc heap probe',
            'laboratories':rows}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=exercise();a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
