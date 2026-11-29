"""Published / observed Gemini API output capacities as of 2026-11-09.

Gemini: official model specification pages (65,536 output tokens).
Gemma 4: reported models.list outputTokenLimit (32,768 output tokens).
For your account, prefer GET models/{id} via ``model-limits --sync``.
"""
from __future__ import annotations

PUBLISHED_OUTPUT_LIMITS = {'gemini-3.1-flash-lite': 65536, 'gemini-3.5-flash-lite': 65536, 'gemini-2.5-flash': 65536, 'gemini-2.5-flash-lite': 65536, 'gemini-3-flash-preview': 65536, 'gemini-3.6-flash': 65536, 'gemini-3.8-flash': 65536, 'gemma-4-26b-a4b-it': 32768, 'gemma-4-31b-it': 32768}


def output_ceiling(model: str) -> int:
    """Known model ceilings; unknown models require explicit metadata confirmation.

    Unknown IDs keep an upper validation bound of 65536 but this is NOT a
    provider claim. Users should run model-limits and sync before enabling.
    """
    return PUBLISHED_OUTPUT_LIMITS.get(model, 65536)


def assert_output_limit(model: str, count: int) -> None:
    if type(count) is not int or not 1 <= count <= output_ceiling(model):
        raise ValueError(f'{model}: max_output_tokens must be 1..{output_ceiling(model)}')
