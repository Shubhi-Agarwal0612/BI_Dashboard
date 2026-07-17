# Intelligent BI Dashboard

**Natural-language BI built for reliability.** Connect a PostgreSQL database and get business reports without writing SQL — with validated read-only execution, self-correction, and a measured evaluation harness.

![Dashboard overview](docs/images/overview.png)

---

## The problem this targets

The obvious failure in natural-language-to-SQL is a query that crashes. That one is easy — the database tells you.

The failure that matters is a query that **runs cleanly, returns a plausible result, and is quietly wrong.** No error. No crash. A tidy number that a non-technical user has no way to question.

Every design decision here targets that failure mode rather than novelty. The evaluation exists to measure it, not to flatter it.

---

## How it works

```
Connect DB → Extract schema → Suggest reports (LLM 1) → Generate + run SQL (LLM 2) → Results + charts
```

**Two models, orchestrated in code — not an agent loop.** One model reads the schema and proposes reports; a second writes SQL for each. The flow between them lives in Python, because the steps are knowable in advance. The only self-directed part is a bounded self-correction loop: if a query errors, the error is fed back to the model, up to a fixed retry limit.

**Schema extraction is database-agnostic.** Tables, columns, types, and foreign keys are read from the PostgreSQL system catalogs at runtime — no hardcoded names. It excludes views, and collapses partition-child tables back into one logical table (Pagila's `payment` is partitioned, which would otherwise confuse the model with hidden partitions).

**Every query runs inside a `READ ONLY` transaction.** PostgreSQL itself rejects any write or schema change — the guarantee comes from the database, not from a prompt asking nicely. Executing (rather than only planning) also surfaces runtime errors a plan check would miss: type errors, division by zero.

**Validated SQL is cached per report.** Once a query is generated, corrected, and confirmed to run, it is stored and reused. Model variability is confined to the first generation; later runs of the same report make no model call and execute the same trusted query. If a cached query later fails — a schema change, say — the system regenerates and re-caches.

**Chart selection is rule-based, not model-based.** Mapping data shape to chart type is a solved, deterministic problem. Rules are instant, free, and every suggestion can be explained. Model calls are reserved for the genuinely hard part: turning language into SQL.

---

## Evaluation

Measured on `llama-3.3-70b-versatile` against a labelled test set of 31 cases (8 easy, 10 medium, 7 hard, 6 edge).

| | |
|---|---|
| **Raw harness score** | 20 / 29 scored cases — **69%** |
| **Verified accuracy** | 23 / 28 scored cases — **82%** |

The raw score is always reported alongside the verified one. The gap is not a self-graded correction: **every scored failure was verified by running both the generated and the known-correct query against the database and comparing full result sets**, not by inspecting sample rows. It resolved to three genuine scoring artefacts (the model was right; the strict comparison marked it wrong) and one mis-specified test case removed from scoring.

Scoring compares **returned data**, not query text — many different queries can be correct.

### The failure profile is the point

Five cases are genuine misses, and none of them crashed. Every one runs cleanly and returns a plausible, wrong result:

- **Silent wrong aggregation** — grouped actors by name instead of ID, merging distinct same-named actors into one inflated row.
- **Silent precision loss** — truncated rental durations to whole days *before* averaging, quietly discarding precision nobody asked to drop.
- **Inverted logic** — a mis-nested subquery inverted the question and returned 999 of 1000 films instead of the 42 requested.
- **Missing window function** — answered "top 3 per category" with a single global `LIMIT`, so one high-volume category filled every slot and the rest vanished.
- **Correlated-subquery collapse** — returned an empty result where real rows exist.

That profile isn't luck. The validation layer already removes queries that *fail*, so what survives to the evaluation is precisely the "runs but wrong" class the project exists to catch. **The evaluation is a silent-error detector.**

### The harness caught its own bugs

One gold query was mis-specified, and the comparison logic had a gap in its shape-tolerance branch. Both are documented and corrected. A harness that surfaces its own errors is more trustworthy than one that silently passes everything.

---

## Screenshots

**Explore — browsable report suggestions per area**

![Explore](docs/images/explore.png)

**Data map — tables and their foreign-key relationships, read from the catalogs**

![Data map](docs/images/datamap.png)

**Empty results say so, and show the query**

![Empty result](docs/images/empty-result.png)

An empty result is the quietest failure the system can produce: the query runs, the database reports no error, the user gets nothing. Here the model filtered to `rental_date >= NOW() - INTERVAL '1 year'` against a dataset whose rentals are from 2022 — valid SQL, zero rows, no error. The interface says the query ran and shows it, so the user can see the question was read more narrowly than intended.

---

## Running it locally

### Prerequisites

- PostgreSQL 12+
- Python 3.11+
- Node 18+
- A [Groq](https://console.groq.com) API key

### 1. Databases

**Pagila** (the sample database being analysed):

```bash
git clone https://github.com/devrimgunduz/pagila.git
psql -U postgres -c "CREATE DATABASE pagila;"
psql -U postgres -d pagila -f pagila/pagila-schema.sql
psql -U postgres -d pagila -f pagila/pagila-data.sql
```

Any PostgreSQL database works — schema extraction is generic. Pagila is just what the evaluation is built against.

**`bi_app`** (the application's own database — kept separate, so the system only ever *reads* from the user's database):

```bash
psql -U postgres -c "CREATE DATABASE bi_app;"
psql -U postgres -d bi_app -c "
CREATE TABLE user_reports (
    id          serial PRIMARY KEY,
    username    text NOT NULL,
    table_name  text NOT NULL,
    reports     jsonb NOT NULL,
    is_active   boolean DEFAULT true,
    created_at  timestamp DEFAULT CURRENT_TIMESTAMP
);"
```

### 2. Backend

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env      # then add your GROQ_API_KEY

cd app/backend
uvicorn main:app --reload
```

API docs at `http://localhost:8000/docs`.

### 3. Frontend

```bash
cd app/frontend
npm install
npm run dev
```

Open `http://localhost:5173`, enter your database details, and connect.

### 4. Evaluation (optional)

```bash
cd app/backend
python3 evaluation.py full     # all 31 cases
python3 evaluation.py          # only known failures (cheap)
```

---

## Models

| Model | Used for |
|---|---|
| `llama-3.3-70b-versatile` | Report suggestion and SQL generation; all reported accuracy figures |
| `llama-3.1-8b-instant` | Cheap dry runs while iterating |

---

## Limitations

- **The connection lives in server memory.** It is a module-level global, so the application cannot run as more than one instance — a user connected on one would be unrecognised by another. A session layer is the prerequisite for any real deployment.
- **No authentication.** The username is supplied by the frontend and taken at face value.
- **Evaluated on one database.** The 82% figure is Pagila-specific. Schema extraction is generic, but the accuracy number is not a general claim.
- **Database credentials are sent to the API and held server-side in plaintext.** Prototype-level.
- **Ambiguity is not surfaced.** Where a request has more than one valid reading — the same metric reachable through different join paths — the system picks one interpretation rather than presenting a choice. This was built and then deliberately removed: reliably *detecting* semantic ambiguity is itself a model judgement, which would mean routing every report through a generator returning multiple queries and replacing the current reliable path. Every report shows the query it ran, so the interpretation is at least visible.
- **Only PostgreSQL.** Schema extraction reads `pg_catalog` directly, which was chosen deliberately for partition detection — but it is not portable to other databases.

---

## Design notes

A few decisions worth the reasoning:

**`pg_catalog` over `information_schema`** — the standard-compliant option can't distinguish a partitioned parent from its children. Portability was traded for correctness on a Postgres-only tool.

**No minimum report count** — the suggester is explicitly told never to pad. A report the data can't answer is worse than no report.

**Rules where rules suffice** — chart selection and table labelling use deterministic rules and catalog reads. Knowing when *not* to use a model is part of the design.

**Lazy fetching, after a reversal** — report suggestions were originally fetched for every table upfront, justified by caching making repeat visits free. That priced the cached path and never priced the uncached one — and a first visit is always uncached. Measured live, it was ~15 model calls before first paint. Now fetched per area on open.

---

## License

MIT
