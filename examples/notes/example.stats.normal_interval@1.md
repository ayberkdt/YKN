---
{
  "id": "example.stats.normal_interval",
  "kind": "result",
  "rev": 1,
  "statement": "m +/- 1.96 * sigma / sqrt(n) is an approximate 95% interval for mu.",
  "uses": ["example.stats.mean_unbiased@1", "example.stats.mean_variance@1"],
  "gaps": ["Normality of m is assumed for the n in use; no convergence rate is shown."]
}
---

The gap is recorded in the header, so `ykn why` reports this note as
`incomplete`, and so is every note built on it.
