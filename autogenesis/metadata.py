"""Optional read-only provider metadata probe and explicitly requested JSON synchronization.

GET models/{id} does not create content. No keys are written to files or logs.
The user must still confirm the exact account/project availability and billing tier.
"""
from __future__ import annotations

import json
import os
import tempfile
import urllib.request
from pathlib import Path
from typing import Callable

from .fleet import FleetSettings, ModelProfile
from .limits import output_ceiling
from .inference import GEMINI_ENDPOINT, ModelFailure, safe_json_response


def check_model_limits(settings: FleetSettings, *, api_key: str | None = None,
                       transport: Callable | None = None) -> list[dict]:
    """Return metadata per model. Never send a generateContent request."""
    key = os.environ.get(settings.api_key_env) if api_key is None else api_key
    if not key or any(c in key for c in ('\r','\n')):
        raise ValueError(f'{settings.api_key_env} is required for model metadata lookup')
    send = transport or safe_json_response
    result = []
    for profile in settings.models:
        entry = dict(model=profile.id, configured_output_limit=profile.max_output_tokens,
                     provider_output_limit=None, status='unavailable')
        req = urllib.request.Request(
            GEMINI_ENDPOINT + profile.id,
            headers={'x-goog-api-key': key}, method='GET')
        try:
            payload = send(req, 12.0)
            if not isinstance(payload, dict) or payload.get('name') != 'models/' + profile.id:
                raise ModelFailure('provider model metadata did not match requested model')
            ceiling = payload.get('outputTokenLimit')
            if type(ceiling) is not int or not 1 <= ceiling <= 1_000_000:
                raise ModelFailure('provider output token limit unavailable')
            methods = payload.get('supportedGenerationMethods', [])
            if not isinstance(methods, list) or 'generateContent' not in methods:
                raise ModelFailure('model does not support generateContent')
            entry['provider_output_limit'] = ceiling
            entry['status']='ok'
        except (ModelFailure, ValueError, OSError) as exc:
            # Avoid error strings that might accidentally contain request URLs or credentials.
            entry['status']=type(exc).__name__
        result.append(entry)
    return result


def sync_model_limits(path: Path, checked: list[dict]) -> Path:
    """Update only model ceilings when the whole metadata snapshot is valid.

    Uses a separate backup, validates the result before atomic replacement.
    """
    path=Path(path)
    before=path.read_bytes()
    raw=json.loads(before)
    by_id={entry['model']:entry for entry in checked}
    models=raw['models']
    if len(models)!=len(checked) or {m['id'] for m in models}!=set(by_id):
        raise ValueError('the model list changed since the metadata check')
    for m in models:
        item=by_id[m['id']]
        if item['status']!='ok' or type(item['provider_output_limit']) is not int:
            raise ValueError('incomplete model metadata: refusing to update the JSON')
        # The current runtime supports these upper bounds, so do not write an
        # unparseable configuration if the provider raises its ceiling later.
        runtime_ceiling=output_ceiling(m['id'])
        m['max_output_tokens']=min(item['provider_output_limit'],runtime_ceiling)
    new=json.dumps(raw,indent=2,ensure_ascii=False)+'\n'
    temp=None
    try:
        with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,
                                         prefix='.models-',suffix='.json',delete=False) as out:
            temp=Path(out.name)
            out.write(new)
        FleetSettings.load(temp)
        backup=path.with_name(path.name+'.bak')
        if backup.exists():
            raise FileExistsError(f'backup already exists: {backup}')
        with backup.open('xb') as backup_handle:
            backup_handle.write(before)
        temp.replace(path)
        return backup
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
