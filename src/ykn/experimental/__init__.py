"""Experimental namespace (ROADMAP P6 and P7). No stability promise.

Everything under ``ykn.experimental`` may change or disappear in any release;
the 0.1 and 0.2 scopes of ROADMAP.md do not cover it. The modules are:

``ykn.experimental.bounds``
    Exact worst-case error propagation on a DAG and a certificate producer
    (provenance/06_quantitative.md; ported from ``prototypes/bounds.py``).
``ykn.experimental.certificate``
    The bound certificate format and its independent checker (P6.2). It does
    not import ``bounds``: it re-verifies a certificate from its own content.
``ykn.experimental.events``, ``graph``, ``impact``
    Change events, the dependency graph (built from the catalog, evidence
    records, recorded runs and notes) and the conservative impact algorithm
    (P7.1, provenance/07_revalidation.md).
``ykn.experimental.plan``
    The revalidation plan builder: greedy, exact below a size limit, and the
    mandatory full suite as fallback; the post-execution verdict (P7.2).
``ykn.experimental.faults``
    A synthetic injected-fault set and its evaluation against baselines.
``ykn.experimental.cli`` (``python -m ykn.experimental revalidate ...``)
    The experimental commands; the stable ``ykn`` CLI does not import them.

This package module imports no submodule, so importing the checker never
loads the producer. No other layer imports this namespace. ``bounds`` and
``certificate`` rest on ``_core`` alone; the P7 modules also use the public
functions of ``evidence``, ``tracing`` and ``memory``.

No formal proof exists yet: the Lean proof of the recurrence (P6.1) is
pending, so the checker reports a fully re-checked bound as ``heuristic``,
never ``certified``, unless the certificate cites passing ``formal_proof``
evidence for both the recurrence and the checker.
"""

from __future__ import annotations

__all__: list[str] = []
