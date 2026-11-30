# Campaign K — controlled laboratory synthesis (candidate)
Baseline v1.4 d161fa19795d0f71b6f329f5c6c62b281b78b639.
K1 strict declarative content-addressed proposals; K2 independent fixtures and verifier mutation review; K3 explicit digest/scope approval; K4 isolated bounded canary and explicit activation, quarantine, retirement; K5 integration, adversarial lifecycle, migration and restoration. All gates open until executed.

Design: closed typed graph composition of existing G graph generation and BFS primitives plus finite reductions. Independent Floyd reference and independently enumerated fixture paths. No arbitrary code or novel operator installation. Proposal records are immutable content-addressed JSON in the sealed journal; export is inert JSON. Approval and activation are local operator CLI actions, never model actions. All experiments use the existing scheduler and quotas. Dedicated subprocess runs trusted code only; this is not an OS sandbox for untrusted source.
