"""Budgeted autonomous invention admission; original E protocol remains separate."""
from .registry import REGISTRY,J_FAMILIES,EXPANSION_PENDING_COST_LIMIT
from .brains import assemble


def eligible(engine):
    from .portfolio import allowance
    store=engine.store;cfg=engine.cfg
    if not cfg.generalized_invention or any(store.scheduler.active_family(f) for f in J_FAMILIES):return ()
    last=store.db.execute("SELECT COALESCE(MAX(id),0) FROM goals WHERE family IN ('general_invention','software_invention')").fetchone()[0]
    latest=store.db.execute('SELECT COALESCE(MAX(id),0) FROM goals').fetchone()[0]
    if last and latest-last<2 and (cfg.portfolio is None or engine._families()):return ()
    if store.scheduler.active_count()+2>cfg.max_pending_tasks:return ()
    if cfg.max_experiments is not None and store.budget_count()>=cfg.max_experiments:return ()
    if store.budget_today_count()>=cfg.daily_experiment_limit:return ()
    return tuple(f for f in J_FAMILIES if allowance(engine,f) and
        (f!='software_invention' or (cfg.enable_coding and engine.sandbox_ready)) and
        engine._expansion_pending_cost()+2*REGISTRY[f].cost<=EXPANSION_PENDING_COST_LIMIT)


def admit(engine,tick,founder,eligible_families=None):
    store=engine.store
    with store.atomic():
        families=set(eligible(engine))
        if eligible_families is not None:families.intersection_update(eligible_families)
        if not families:return None
        visits=dict(store.db.execute("""SELECT json_extract(parameters_json,'$.domain'),COUNT(*)
            FROM goals WHERE family='general_invention' GROUP BY 1"""))
        choices=[(visits.get(i,0),i,'general_invention') for i in range(4) if 'general_invention' in families]
        if 'software_invention' in families:
            choices.append((store.counts_by_family().get('software_invention',0),4,'software_invention'))
        for _,domain,family in sorted(choices):
            for _ in range(8):
                p={'version':1,'seed':engine.rng.randrange(1000000),'effort':4 if domain<4 else 3}
                if domain<4:p['domain']=domain
                if store.exists(family,p):continue
                return engine.schedule_candidate(tick,founder,assemble(family,p))
        return None
