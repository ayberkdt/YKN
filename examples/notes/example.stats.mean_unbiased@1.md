---
{
  "id": "example.stats.mean_unbiased",
  "kind": "result",
  "rev": 1,
  "statement": "E[m] = mu.",
  "uses": ["example.stats.iid_sample@1", "example.stats.sample_mean@1"]
}
---

Derivation: linearity of expectation gives E[m] = (1/n) * sum E[X_i] = mu.
