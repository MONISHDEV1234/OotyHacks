# Spec card: DataStore (fixtures + gold)

| Owner | Tier | Hour | Time box | Folder |
|---|---|---|---|---|
| BE | P0 | H1–H3 | 2 × 60 min | `backend/api/store/` |

**Goal**: One interface, two implementations, so endpoints never care where data comes from; hot reload on new gold.

**Read first**: `../04-api.md` § 2, `../05-storage-media-state.md` § 1, `../02-data-pipeline.md` § 4 (gold tables)

**Inputs**: Fixture JSON; `data/gold/app/*` (from `make stub-export && make pipeline`).

**Outputs**: `base.py`, `fixtures.py`, `gold.py`, `gold_views.sql`, the gold watcher.

**Steps**
1. Protocol from `04` § 2.
2. FixtureStore: load JSON, filter/sort/paginate in Python with the same semantics as SQL.
3. GoldStore: DuckDB views, bound parameters, keyset paging, JSON column parsing into Pydantic.
4. Watcher on `gold/app/manifest.json`: build new store, swap atomically.
5. Review overlay from SQLite merged at response time.

**Acceptance criteria**
1. The same API test suite passes against both stores.
2. Swapping gold during a request never returns a mixed result (test with a forced swap).
3. List query p95 ≤ 100 ms warm on 100k stub rows.

**Out of scope**: Writing to gold; app state writes (card `api-inbox-feedback`).
