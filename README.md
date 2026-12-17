# NuShop shopping assistant

A single-message CLI using PostgreSQL for catalog and help retrieval, and Gemini for language interpretation and evidence selection. The original files in `data/` remain unchanged. See [DECISIONS.md](DECISIONS.md) for design choices and known limitations.

## Setup

Requires Python 3.11+, Docker with Compose (or an existing PostgreSQL 17 server), a Gemini API key, and network access to install dependencies and call Gemini.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set GEMINI_API_KEY.
docker compose up -d --wait
python -m src.ingest
```

For an existing PostgreSQL server, create an empty database and set `DATABASE_URL` in `.env` instead of starting Compose. The database user needs permission to create and modify tables and indexes. `python -m src.ingest` applies versioned migrations and transactionally replaces imported data; run it after data changes. Re-importing removes database records no longer present in the source files. The local Compose password is for development only. Do not commit real credentials.

## Assignment phases

Run these commands from the project root with the virtual environment activated. Phases 2–4 require the imported database; model-dependent commands also require a working Gemini key.

### Phase 0 — Inspect and import the data

Inspect catalog counts and example messages, then create the database snapshot:

```sh
python -c 'import json; d=json.load(open("data/catalog.json")); print("Products:", len(d), "Variants:", sum(len(p["variants"]) for p in d))'
cat data/dev_queries.txt
python -m src.ingest
```

The importer applies migrations, normalizes known facts, and transactionally replaces the snapshot. It excludes all records for three duplicate SKUs with conflicting prices or stock. The source files remain unchanged.

### Phase 1 — Understand a message

Inspect Gemini's validated interpretation without querying PostgreSQL:

```sh
python -c 'import json; from src.model import interpret; print(json.dumps(interpret("navy shirt in L under 1500"), indent=2))'
```

The result identifies a route and, for product requests, the parsed constraints. Unsupported or ambiguous clothing constraints may lead to a clarification.

### Phase 2 — Search product variants

```sh
python -m src "navy shirt in L under 1500"
python -m src --json "off white kurta in XXL under 1200"
```

SQL applies the parsed constraints to each variant, including its price and stock. The assistant reports an empty result when no available variant matches; it does not currently offer relaxed alternatives. `--json` returns structured output.

### Phase 3 — Answer help questions

```sh
python -m src "how long do I have to return something"
python -m src "where is my order"
```

Help answers use current article sections and include a citation; unsupported order-status questions receive an abstention and a contact route. Sectionless articles are cited by their article URL. The CLI handles one message at a time. Help questions may require a second Gemini request. Missing credentials, provider failures, and database failures return a nonzero exit status.

### Phase 4 — Evaluate

Run `make test` for offline unit tests and `make eval` for the database and Gemini evaluation. The expanded suites and their prerequisites are described below.

```sh
make test
make eval
```

### Phase 5 — Review decisions

```sh
cat DECISIONS.md
```

The document records assumptions, architecture, trade-offs, known failures, next steps, and AI tool use. There is no build command for this documentation phase.


## Bonus — Response configuration

Edit `assistant_config.yaml` before running the CLI. The file is read for each invocation; invalid settings stop the command with a clear error. Omitted keys use the defaults below.

| Setting | Values | Default |
| --- | --- | --- |
| `persona` | `warm_helpful`, `brisk_minimal` | `warm_helpful` |
| `language` | `en`, `hi`, `hinglish` | `en` |
| `verbosity` | `detailed`, `normal`, `terse` | `detailed` |
| `max_results` | Positive integer | `3` |
| `currency` | `INR` | `INR` |
| `show_reasoning` | `true`, `false` | `true` |

The language setting changes fixed assistant-authored text, not shopper input, product titles, parsed constraints, model-generated clarification questions, or source excerpts. Help excerpts remain in their verified original English with their citation. Persona, language, and verbosity do not alter product matching or source evidence. Changing `max_results` changes how many results are displayed, while preserving their order and facts. `show_reasoning` hides the parsed constraints in human-readable output; `--json` retains `understood` and applies the result limit.

## Evaluation details

```sh
make eval
```

Requires the imported database and a working Gemini key. The evaluation first checks presentation invariance across 18 fixed configurations. It then compares complete SQL result sets with a separate raw-catalog oracle for 36 category/colour/price combinations on structured products. It reports constraint violations, precision, recall, and empty-result correctness. The model checks report routing and expected constraint subset accuracy on five messages, domain routing and response contracts on seven messages, retrieval plus citation/abstention results on four help questions, and an end-to-end order-status routing check. The sample is intentionally small; results are not a general accuracy estimate. The natural-language metric checks expected fields, not unexpected additions. The oracle does not assess sparse product enrichment, all constraint types, or the model's interpretation. An earlier completed run on 2026-12-18 with Gemini 3.5 Flash Lite, before the seven domain-routing cases were added, returned: 0 violations, precision 187/187, recall 187/187, empty-result correctness 36/36, routing 5/5, expected constraint subset 5/5, expected help section retrieval 3/3, and citation/abstention 4/4. A later run passed the seven domain-routing cases but stopped during help checks after an HTTP 429 response. These small samples do not establish general accuracy; repeat runs may differ.

Run the offline unit checks with:

```sh
make test
```

`GEMINI_MODEL` and `GEMINI_TIMEOUT` can be changed in `.env`; the default is `gemini-3.5-flash-lite` with a 20-second request timeout. SQL uses a five-second connection timeout. The import excludes all records for duplicate SKUs because their price and stock are ambiguous (three SKUs in the supplied data). The data is an imported snapshot, not live inventory.

## Local PostgreSQL setup on this machine

A PostgreSQL 17.5 runtime and data directory have been created under `.local-postgres/`; this directory and `.env` are ignored by Git. It uses a private Unix socket with local trust authentication and no TCP listener. The existing `.env` points to that socket. The database is not configured to start automatically. From this project directory, start or stop it with:

```sh
.local-postgres/runtime/bin/pg_ctl -D .local-postgres/data -l .local-postgres/server.log -o "-k $PWD/.local-postgres/socket -p 55432 -c listen_addresses=''" -w start
.local-postgres/runtime/bin/pg_ctl -D .local-postgres/data -w stop
```

Run `source .venv/bin/activate` before the CLI or `make eval`. This machine-specific setup is separate from the portable Docker setup above.

## 500-case evaluation

The expanded suite is generated deterministically from the raw catalog and run with `make eval500`. It has 380 complete variant-set checks, 20 live natural-language product searches through Gemini, 60 help-section retrieval checks, and 40 order-status abstention checks. Each case runs in a fresh temporary virtual environment and a fresh process. Up to eight cases run concurrently; live Gemini cases are serialized with a short delay. `eval/large/cases.jsonl` is the inspectable corpus, and `eval/large/results.json` contains per-case outcomes. A failed check returns a nonzero exit code.

Install `uv`, then prepare the dedicated grader environment and its offline package cache:

```sh
uv venv --python python3 .grader-venv
UV_CACHE_DIR="$PWD/.grader-cache" uv pip install --reinstall --python .grader-venv/bin/python -r requirements.txt
make eval500
```

Set `UV_CACHE_DIR` to a writable cache holding the pinned requirements when running offline. The runner creates and deletes each case environment under the system temporary directory. The product oracle reads the original catalog directly and excludes duplicate SKUs; it does not query the imported database for expected answers. Live cases compare the model's parsed constraints and displayed SKUs to that oracle. Help retrieval checks whether the expected current section appears in the top eight, but does not grade answer wording. These generated cases are useful regression checks, not a statistically representative sample of shopper messages.

## Out-of-scope challenge set

`make eval100` generates 100 seeded, distinct requests outside clothing shopping and store policies, then runs the live assistant for each one in its own temporary virtual environment. Every case records an explicit expected response (`type: other` and the default scope message). The cases cover arithmetic, general knowledge, creative writing, weather, travel, groceries, translation, learning advice, jokes, and flight booking. The corpus is in `eval/large/out_of_scope.jsonl`; detailed results go to `eval/large/out_of_scope_results.json`. This set checks whether the assistant avoids pretending that unrelated tasks are store requests. It does not measure policy-answer quality or product-search quality.

The saved 2026-12-18 run finished at **500/500** in the scoped suite and **99/100** in the unrelated-request suite. Those results predate the subsequent routing-prompt change; the expanded suites have not been rerun since that change. The historical failure, its exact prompt and response, and coverage limits are documented in [the large eval report](eval/large/REPORT.md).
