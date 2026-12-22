"""Do two implementations fail together? The ``diversity`` study (ADR-0023).

Comparing a method with a second implementation finds an error only on an input where the
two are not wrong together. Independent development does not make failures independent:
Knight and Leveson (IEEE Trans. Software Eng. SE-12(1), 1986) had 27 versions of one
program written apart, ran a million random inputs, and rejected the independence of their
failures at the 99 % level. The rate of coincident failures is measured, not assumed.

A study runs ``trials`` inputs through two or more versions, each judged against the truth
(an exact solution, a higher precision), and gives the inputs each version failed on::

    trials          number of inputs run
    failures        {"method": [3, 17], "scipy": [17]}: indices of the failing inputs
    max_coincident  declared: the largest rate at which two or more may fail together
    confidence      of the bound below
    inputs          "independent": drawn independently from the inputs the method is used on

With ``K`` inputs on which at least two versions fail, the study is verified when the
one-sided Clopper-Pearson upper bound of the coincidence rate is at most
``max_coincident``. The bound counts every coincidence, also one where the two wrong
answers differ and a comparison would notice, so it errs to the safe side. It needs
independent inputs, which the numbers cannot show: without the statement the verdict is
``conditional``.

The report also gives what independence would predict (Knight and Leveson, 1986): with
failure rates ``p_i``, ``P0 = prod(1 - p_i)`` and ``P1 = P0 sum(p_i / (1 - p_i))`` the
expected number is ``n (1 - P0 - P1)`` and ``z`` is the distance of ``K`` from it in
standard deviations. The verdict does not use it: the source notes that its result holds
for its own application.

Pure and standard-library only.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Any, Final

from ykn.evidence.studybase import (
    ASSUMPTIONS,
    MAX_TRIALS,
    Invalid,
    binomial_upper,
    count,
    fraction,
)

__all__ = ["expected_coincidences", "judge_diversity"]

_MAX_VERSIONS: Final = 64
_MAX_INPUTS: Final = 10**9


def expected_coincidences(failures: Sequence[int], trials: int) -> tuple[float, float]:
    """``(mean, standard deviation)`` of the inputs two or more would fail on, if independent.

    ``failures`` holds the number of failing inputs of each version. The probability is
    exact: ``1 - P0 - P1`` cancels nearly everything for the small rates of real programs.
    """
    rates = [Fraction(f, trials) for f in failures]
    none = Fraction(1)
    for rate in rates:
        none *= 1 - rate
    one = Fraction(0)
    for index, rate in enumerate(rates):
        alone = rate
        for other, rest in enumerate(rates):
            if other != index:
                alone *= 1 - rest
        one += alone
    more = 1 - none - one
    return float(trials * more), math.sqrt(trials * more * (1 - more))


def judge_diversity(study: Mapping[str, Any]) -> tuple[list[str], dict[str, Any]]:
    trials = count(study.get("trials"), "trials", least=1)
    if trials > _MAX_INPUTS:
        raise Invalid(f"trials must be at most {_MAX_INPUTS}")
    bound = fraction(study.get("max_coincident"), "max_coincident")
    confidence = fraction(study.get("confidence"), "confidence")
    given = study.get("failures")
    if not isinstance(given, Mapping) or not 2 <= len(given) <= _MAX_VERSIONS:
        raise Invalid(f"failures must name 2 to {_MAX_VERSIONS} versions and their failing inputs")
    hits: Counter[int] = Counter()
    failed: dict[str, int] = {}
    for name, inputs in given.items():
        if not isinstance(name, str) or not name.strip():
            raise Invalid("a version needs a name")
        if not isinstance(inputs, list) or len(inputs) > MAX_TRIALS:
            raise Invalid(f"failures[{name!r}] must be a list of at most {MAX_TRIALS} indices")
        own = {count(i, f"failures[{name!r}]", least=0) for i in inputs}
        if len(own) != len(inputs):
            raise Invalid(f"failures[{name!r}] repeats an input")
        if own and max(own) >= trials:
            raise Invalid(f"failures[{name!r}] names an input beyond the {trials} trials")
        failed[name] = len(own)
        hits.update(own)
    stated = study.get("inputs")
    if stated is not None and stated != "independent":
        raise Invalid("inputs, when given, is 'independent'")
    together = sum(n >= 2 for n in hits.values())
    upper = binomial_upper(together, trials, confidence)
    mean, spread = expected_coincidences(list(failed.values()), trials)
    reasons = []
    if upper > bound:
        reasons.append(
            f"two or more versions fail together on {together} of {trials} inputs: the rate may "
            f"be {upper:.4g} at confidence {confidence:g}, more than max_coincident {bound:g}"
        )
    assumed = []
    if stated is None:
        assumed.append(
            "the inputs are not stated to be drawn independently from the inputs of use: the "
            "bound on the coincidence rate holds only then; state inputs: 'independent'"
        )
    values: dict[str, Any] = {
        "trials": trials,
        "failures": failed,
        "coincident": together,
        "coincident_upper": upper,
        "expected_if_independent": mean,
        "z": (together - mean) / spread if spread > 0.0 else None,
        "max_coincident": bound,
        "confidence": confidence,
    }
    if assumed:
        values[ASSUMPTIONS] = assumed
    return reasons, values
