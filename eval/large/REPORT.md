# 600-case evaluation report

Run date: 2026-12-18. The inputs and raw grader outputs are in `cases.jsonl`, `results.json`, `out_of_scope.jsonl`, and `out_of_scope_results.json`. The generators use fixed seeds and produce the same prompts on repeat runs. Each case ran in a newly created temporary virtual environment, with pinned dependencies installed offline from the project-local cache, and in a fresh process. The grader read the raw catalog to determine expected SKU sets rather than treating the database or agent output as truth. Live Gemini calls were serialized to reduce rate-limit bursts.

| Group | Cases | Passed | What was graded |
|---|---:|---:|---|
| Product SQL | 380 | 380 | Complete SKU set, recorded price and stock, sort order, empty results |
| Live product | 20 | 20 | Gemini route and parsed constraints, then displayed SKU safety and empty-result correctness |
| Help retrieval | 60 | 60 | Expected current article section appears in the top eight |
| Order-status | 40 | 40 | Abstention and contact route |
| Unrelated requests | 100 | 99 | Exact expected out-of-scope response |

The one failure was **O016**, `I need 19 grams of yogurt from the grocery store.` Expected: `type: other` and `I can help you find clothing or answer questions about store policies.` Actual: `type: clarify` and `We do not sell groceries or yogurt. Can I help you find any of our clothing items instead?` The content redirected appropriately, but the route and response contract differed. This should be resolved by clarifying the interpretation prompt's distinction between an unrelated shopping request and an ambiguous clothing request, then rerunning the suite. The failure remains in the saved results; it has not been hidden or relabeled.

These are deterministic regression checks, not a representative sample of real shoppers. Many product cases use structured constraints directly and therefore do not exercise Gemini. Live product cases check their expected parsed fields and safety, while help cases check retrieval rather than final answer wording, completeness, or citation clickability. The independent oracle includes conservative title inference for sparse single-variant records and excludes duplicate SKUs. More human-labeled natural-language and help-answer cases are needed before claiming broad accuracy. Provider availability and model output can change between runs.
