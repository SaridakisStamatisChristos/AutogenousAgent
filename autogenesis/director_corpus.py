"""Explicit operator ingestion of bounded local, licensed UTF-8 documents."""
from datetime import date
from hashlib import sha256
from pathlib import Path
import re
from .director_types import exact_keys, integer, digest
from .store import canon

MAX_BYTES=16384
LICENSES=('CC0-1.0','CC-BY-4.0','CC-BY-SA-4.0','MIT','Apache-2.0','public-domain','operator-owned')
MAX_SOURCES=128


def normalized(meta,text):
    exact_keys(meta,'title author license version retrieved kind')
    for k in ('title','author','version'):
        if type(meta[k]) is not str or not 1<=len(meta[k])<=200 or any(ord(c)<32 for c in meta[k]):
            raise ValueError('invalid source metadata')
    if meta['license'] not in LICENSES or meta['kind'] not in ('full_text','bibliographic_metadata'):
        raise ValueError('explicit supported license and source kind required')
    if type(meta['retrieved']) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',meta['retrieved']):
        raise ValueError('retrieval date requires ISO date')
    date.fromisoformat(meta['retrieved'])
    if type(text) is not str or not 1<=len(text.encode('utf-8'))<=MAX_BYTES or '\x00' in text or len(text.splitlines())>512:
        raise ValueError('bounded UTF-8 source required')
    return {'metadata':meta,'text':text,'sha256':sha256(text.encode('utf-8')).hexdigest()}


def load_local(path,meta):
    path=Path(path)
    if path.is_symlink() or not path.is_file(): raise ValueError('regular local source file required')
    with path.open('rb') as f: raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES: raise ValueError('source too large')
    return normalized(meta,raw.decode('utf-8','strict'))


def cite(source,first,last):
    lines=source['text'].splitlines()
    integer(first,1,len(lines));integer(last,first,min(len(lines),first+7))
    quote='\n'.join(lines[first-1:last])
    if len(quote)>1200: raise ValueError('citation excerpt too long')
    return {'source_id':digest(source),'sha256':source['sha256'],'first':first,'last':last,'quote':quote,
            'kind':source['metadata']['kind'],'semantic_validation':False}


def check_citation(source,citation):
    return canon(citation)==canon(cite(source,citation['first'],citation['last']))
