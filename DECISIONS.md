# Decisions

## Assumptions

- Recommendations require `stock > 0`. A requested size, colour, category, material, or other supported attribute is a firm constraint. Unknown facts cannot satisfy either an inclusion or an exclusion.
- “Under ₹1,500” means less than ₹1,500; “up to ₹1,500” includes ₹1,500. Relative budgets and references to an earlier item require clarification.
- Price and stock are taken from the imported variant snapshot. The importer excludes all records for three duplicated SKUs with conflicting price and stock: it cannot determine which record is authoritative.
- Results are ordered by SKU unless the shopper asks for cheapest; the default display limit is three. Empty results are reported without silently relaxing constraints.
- Only current help articles can support an answer. Where an article has no section heading, its article URL is cited as “Article body.” Individual order status is unavailable.

## How it works

- The importer normalizes known facts and replaces the PostgreSQL snapshot in a transaction. It stores source fields and provenance alongside normalized facts.
- Common order-status requests receive an immediate abstention. Otherwise, Gemini returns a validated route and constraints.
- Product queries apply constraints in SQL to individual variants. Help queries retrieve current sections; Gemini selects an excerpt, and code checks it verbatim before adding a citation. The renderer applies presentation settings.

```mermaid
flowchart LR
    subgraph Import time
        C[Catalog JSON] --> I[Importer and normalizer]
        H[Help Markdown] --> I
        I --> DB[(PostgreSQL)]
    end

    subgraph Query time
        U[Shopper message] --> M[Gemini interprets message]
        M --> R{Route}
        R -->|Product| P[SQL variant filters]
        R -->|Help| F[Full-text section search]
        P --> DB
        F --> DB
        DB --> O[Verified product results]
        DB --> E[Help evidence]
        E --> Q[Gemini selects a source excerpt]
        Q --> V[Code verifies excerpt and adds citation]
    end
```

## Why these components

- **Gemini for interpretation:** natural-language requests vary in wording. A validated structured response gives SQL a bounded set of fields; validation alone cannot prove that the model understood the request correctly.
- **SQL for product filtering:** price, stock, and options belong to a specific variant. Deterministic comparisons avoid asking a model to calculate or invent those facts.
- **PostgreSQL for both routes:** relational filters, transactions, and full-text search work in one service. SQLite would be simpler to set up; a separate vector database would add a service for a small corpus.
- **Retrieval and exact excerpts for help:** current sections supply the evidence and citations. Verifying an exact quote reduces invented wording, although the model may still select an irrelevant or incomplete passage.
- **Templates for presentation:** persona, language, and verbosity change surrounding text after retrieval. Hindi and Hinglish retain English source excerpts and model-authored clarification questions.

## Trade-offs

- Conservative normalization misses description-only facts and unfamiliar synonyms; exact matching can miss a cotton blend for a cotton request. This loss of recall is an unsatisfactory trade-off for avoiding unsupported matches, particularly for 53 products with empty structured attributes.
- Full-text help search can miss paraphrases. Articles without headings cannot provide an exact section anchor, so they use article-body citations.
- `max_results` changes the displayed prefix of the same ordered matches. This follows the suggested configuration but is an exception to the brief's literal same-SKU requirement across every configuration.

## Where it breaks and what to monitor

- Gemini can omit or misroute a constraint; a verbatim quote can lack necessary context. Monitor constraint violations, unsupported answers, retrieval misses, model errors, and latency.
- Generated heading anchors have not been verified against live pages. Stock becomes stale until the files are re-imported; monitor inventory age.
- The evaluation covers limited cases, not all natural language or sparse records. The latest small run stopped during help checks after HTTP 429; completed domain-routing checks passed 7/7. Earlier results are in the README.

## Next two weeks

- **First:** Expand interpretation, sparse-record, negative-filter, and help-answer evaluations; investigate constraint violations.
- **Second:** Add an authoritative inventory feed and freshness checks, then incremental imports to replace full snapshot reloads.
- **Third:** Measure help retrieval recall and test hybrid full-text and vector retrieval if paraphrases remain a problem. Consider multi-turn state after single-turn accuracy is measured.

## AI tool use

- OpenAI Codex helped design and implement the assistant, evaluation, and documentation.
- At the user’s direction, we revised Codex’s initial in-memory architecture to use PostgreSQL for both routes and considered vector search for growth. The implementation uses SQL and PostgreSQL full-text search; embedding-based vector search remains a future option.
- After the user found that the interpretation prompt could route an unrelated grocery request to clarification, we revised the Codex-written prompt to distinguish out-of-scope requests from ambiguous clothing requests and added routing cases. The change does not guarantee deterministic model behavior.
