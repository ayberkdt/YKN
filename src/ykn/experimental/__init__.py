"""Experimental namespace (ROADMAP P6 and P7). No stability promise.

Everything under ``ykn.experimental`` may change or disappear in any release;
the 0.1 and 0.2 scopes of ROADMAP.md do not cover it. The modules are:

``ykn.experimental.bounds``
    Exact worst-case error propagation on a DAG and a certificate producer
    (provenance/06_quantitative.md; ported from ``prototypes/bounds.py``).
``ykn.experimental.certificate``
    The bound certificate format and its independent checker (P6.2). It does
    not import ``bounds``: it re-verifies a certificate from its own content.

This package module imports neither submodule, so importing the checker never
loads the producer. No core layer imports this namespace.

No formal proof exists yet: the Lean proof of the recurrence (P6.1) is
pending, so the checker reports a fully re-checked bound as ``heuristic``,
never ``certified``, unless the certificate cites passing ``formal_proof``
evidence for both the recurrence and the checker.
"""

from __future__ import annotations

__all__: list[str] = []
