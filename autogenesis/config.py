"""Configuration for a deliberately bounded autonomous research habitat."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from math import isfinite


@dataclass(frozen=True)
class Config:
    home: Path
    seed: int = 20261109
    max_experiments: int | None = 500
    max_agents: int = 6
    daily_experiment_limit: int = 100
    llm_model: str | None = None
    llm_url: str = 'http://127.0.0.1:11434'
    max_llm_calls: int = 20
    interval_seconds: float = 5.0
    enable_coding: bool = True
    coding_proposals_without_sandbox: bool = False
    coding_image: str = "python:3.11-alpine"
    research_network: bool = False
    research_daily_lookups: int = 20
    fleet_config_path: Path | None = None
    gemini_model: str | None = None
    gemini_confirmed_free_tier: bool = False
    gemini_day_limit: int = 40
    gemini_minute_limit: int = 5
    gemini_day_token_limit: int = 50_000
    gemini_minute_token_limit: int = 10_000
    gemini_probe_every: int = 8
    min_free_bytes: int = 128 * 1024 * 1024
    max_pending_tasks: int = 64
    task_max_attempts: int = 3
    invention: bool = False
    generalized_invention: bool = False
    lab_synthesis: bool = False
    lab_synthesis_model: bool = False
    research_director: bool = False
    director_policy: str = 'adaptive_v1'
    knowledge: bool = False
    cognitive: bool = False
    cognitive_max_steps: int = 3
    cognitive_call_budget: int = 2
    enabled_labs: tuple[str,...] = ()
    portfolio: object | None = None
    open_ended: bool = False
    program_synthesis: bool = False
    synthesis_policy: str = "adaptive_v1"
    hardware_adaptive: bool = False
    backend_policy: str = "auto"
    allow_cuda: bool = False
    cuda_device: str | None = None
    cuda_image: str | None = None
    cpp_image: str | None = None
    cpu_fallback: bool = False
    hardware_workers: int = 4
    mathematical_discovery: bool = False
    proof_policy: str = "adaptive_v1"
    laboratory_evolution: bool = False
    literature_research: bool = False
    distributed_workers: int = 1
    distributed_config: Path | None = None
    integrated_research: bool = False
    frontier_policy: str = 'hybrid_v1'

    def __post_init__(self) -> None:
        if type(self.open_ended) is not bool:
            raise ValueError('open_ended must be boolean')
        from .unified import FRONTIER_POLICIES
        if (type(self.integrated_research) is not bool or self.frontier_policy not in FRONTIER_POLICIES
                or (not self.open_ended and (self.integrated_research or self.frontier_policy != 'hybrid_v1'))):
            raise ValueError('unified research and frontier policy require open-ended mode')
        if self.integrated_research and (self.research_network or self.llm_model or self.fleet_config_path or self.gemini_model or self.lab_synthesis_model):
            raise ValueError('integrated research requires offline/model-free execution')
        if (type(self.distributed_workers) is not int or not 1 <= self.distributed_workers <= 8
                or (not self.open_ended and (self.distributed_workers != 1 or self.distributed_config is not None))):
            raise ValueError('distributed workers require open-ended mode and a 1..8 batch cap')
        if self.distributed_config is not None and Path(self.distributed_config).resolve().is_relative_to(Path(self.home).resolve()):
            raise ValueError('worker configuration must remain outside the research habitat')
        from .synthesis_search import POLICIES
        if (type(self.program_synthesis) is not bool or (self.program_synthesis and not self.open_ended)
            or self.synthesis_policy not in POLICIES):
            raise ValueError('program synthesis requires --open-ended and a reviewed policy')
        from .math_search import POLICIES as PROOF_POLICIES
        if (type(self.mathematical_discovery) is not bool
            or (self.mathematical_discovery and not self.open_ended)
            or self.proof_policy not in PROOF_POLICIES
            or (not self.mathematical_discovery and self.proof_policy!="adaptive_v1")):
            raise ValueError("mathematical discovery requires --open-ended and reviewed proof policy")
        if type(self.laboratory_evolution) is not bool or (self.laboratory_evolution and not self.open_ended):
            raise ValueError("laboratory evolution requires --open-ended")
        if type(self.literature_research) is not bool or (self.literature_research and not self.open_ended):
            raise ValueError('literature research requires --open-ended')
        from .hardware_backend import Policy
        if type(self.hardware_adaptive) is not bool or (self.hardware_adaptive and not self.open_ended):
            raise ValueError('hardware adaptive frontier requires --open-ended')
        if not self.hardware_adaptive and (self.backend_policy!='auto' or self.allow_cuda or self.cuda_device is not None or self.cuda_image is not None or self.cpp_image is not None or self.cpu_fallback or self.hardware_workers!=4):
            raise ValueError('backend policy requires --hardware-adaptive')
        Policy(self.backend_policy,self.allow_cuda,self.cuda_device,self.cuda_image,self.cpp_image,
               self.cpu_fallback,self.hardware_workers,self.min_free_bytes)
        from .registry import EXPANSION_FAMILIES
        if self.portfolio is not None:
            from .portfolio import Portfolio
            if type(self.portfolio) is not Portfolio:raise ValueError('validated portfolio required')
        if (type(self.enabled_labs) is not tuple or any(type(f) is not str or f not in EXPANSION_FAMILIES for f in self.enabled_labs)
                or len(set(self.enabled_labs))!=len(self.enabled_labs)):
            raise ValueError('enabled_labs must be distinct registered expansion family IDs')
        if self.max_experiments is not None and (type(self.max_experiments) is not int or self.max_experiments < 1):
            raise ValueError('lifetime limit must be positive or None')
        if type(self.max_pending_tasks) is not int or not 2 <= self.max_pending_tasks <= 4096:
            raise ValueError('pending task limit must be 2..4096')
        if type(self.task_max_attempts) is not int or not 1 <= self.task_max_attempts <= 10:
            raise ValueError('task attempts must be 1..10')
        from .opportunity import POLICIES
        if type(self.research_director) is not bool or (self.research_director and not self.knowledge):
            raise ValueError('research director requires knowledge and cognitive mode')
        if self.director_policy not in POLICIES:
            raise ValueError('unknown director policy')
        if type(self.lab_synthesis) is not bool or type(self.lab_synthesis_model) is not bool or (self.lab_synthesis and not self.knowledge) or (self.lab_synthesis_model and not self.lab_synthesis):
            raise ValueError('lab synthesis requires knowledge/cognitive; model proposal flag requires synthesis')
        if type(self.generalized_invention) is not bool or (self.generalized_invention and not self.knowledge):
            raise ValueError('generalized invention requires knowledge and cognitive mode')
        if type(self.invention) is not bool or (self.invention and not self.knowledge):
            raise ValueError('invention requires knowledge and cognitive mode')
        if type(self.knowledge) is not bool or (self.knowledge and not self.cognitive):
            raise ValueError('knowledge reuse requires cognitive mode')
        if type(self.cognitive) is not bool:
            raise ValueError('cognitive flag must be boolean')
        if type(self.cognitive_max_steps) is not int or not 1 <= self.cognitive_max_steps <= 4:
            raise ValueError('cognitive plan steps must be 1..4')
        if type(self.cognitive_call_budget) is not int or not 2 <= self.cognitive_call_budget <= 8:
            raise ValueError('cognitive call budget must be 2..8')
        if type(self.min_free_bytes) is not int or self.min_free_bytes < 1:
            raise ValueError('storage reserve must be positive')
        if any(type(n) is not int or n<1 for n in (self.max_agents,self.daily_experiment_limit)):
            raise ValueError('resource limits must be strictly positive')
        if not all(type(v) is bool for v in (self.enable_coding,self.coding_proposals_without_sandbox,self.research_network)):
            raise ValueError('lab flags must be boolean')
        if type(self.research_daily_lookups) is not int or self.research_daily_lookups < 1:
            raise ValueError('research_daily_lookups must be >= 1')
        if type(self.max_llm_calls) is not int or self.max_llm_calls < 0 or type(self.interval_seconds) not in (int,float) or not isfinite(self.interval_seconds) or self.interval_seconds < 0:
            raise ValueError('model limit and cycle interval must be nonnegative')
        if min(self.gemini_day_limit,self.gemini_minute_limit,
               self.gemini_day_token_limit,self.gemini_minute_token_limit) < 0 or self.gemini_probe_every < 1:
            raise ValueError('Gemini limits must be nonnegative and interval positive')

    @property
    def db_path(self) -> Path:
        return self.home / 'state.sqlite3'

    @property
    def reports_dir(self) -> Path:
        return self.home / 'reports'

    @property
    def artifacts_dir(self) -> Path:
        return self.home / 'artifacts'
