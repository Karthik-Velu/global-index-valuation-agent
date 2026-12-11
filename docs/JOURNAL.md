# Work journal

A running log of what happened each work session — the narrative that git history and
the decision log don't fully capture. Newest entry on top.

**Convention:** at the end of a session, prepend a dated entry: what was built, what was
learned, what's still open. Keep it to what a future session would want to know.

---

## 2026-12-11: Every AI call had failed since 9 Nov; moved the chains to Groq gpt-oss-120b
- **Found:** `model_invocations` shows the last successful call on 9 Nov 2026 (analyst,
  Ollama Cloud `gpt-oss:120b`) and about 100 failures after it, all `error_kind = other`.
  The agents have raised no proposals since 2 Nov. The real errors were in the analyst's
  investigations in `dashboard/dashboard_data.json` (first in the 16 Nov refresh):
  - Ollama Cloud `gpt-oss:120b` and `gpt-oss:20b`: HTTP 402, "add usage credits or
    subscribe". Ollama moved to per-token credits on 31 Aug 2026; the free plan keeps only a
    small monthly allowance, which this account had used up by 10 Nov.
  - Groq `llama-3.3-70b-versatile`: HTTP 404. Groq shut it down on 16 Aug 2026 (announced
    17 Jun). The key still authenticates. No Groq call has succeeded since 15 Aug.
  - Ollama Cloud `deepseek-v3.2`: HTTP 410, retired 15 Jul 2026. It never succeeded here.
  - No code change caused it: nothing but daily plan docs merged between 9 and 16 Nov.
- **Why nobody saw it:** `_classify` had no label for 402/404/410, every caller falls back
  to deterministic text so the jobs stayed green, the daily plan never read
  `model_invocations`, and the Model-Upgrade agent crashed on `Decimal` stats (7 Dec) on
  the first run where it had something to flag.
- **Built:** agent and smart chains now start with `groq:openai/gpt-oss-120b` (the same model
  the agents used on Ollama); cheap starts with `groq:openai/gpt-oss-20b`. Retired ids
  dropped, here and in the screen builder and the review console. New error kinds
  `billing` (402) and `model_gone` (404/410) with long cooldowns; "exhausted: None" now says
  no tier was available. The daily plan signals report the week's AI calls and warn when
  none succeeded. Model-Upgrade writes plain numbers. Tests: `tests/test_llm_routing.py`,
  plus a render case in `tests/test_dailyplan.py`.
- **Open:**
  - Groq's free tier caps `gpt-oss-120b` at 8K tokens a minute; long agent prompts may hit
    429 and fall through to Ollama (which needs credits). Watch the new daily-plan line.
  - The review console's Edge Function only changes once it is redeployed, and needs
    `GROQ_API_KEY` among its function secrets.
  - Builder's `coder` chain was left alone (dispatch-only): `deepseek-v3.1`, `glm-4.6` and
    `qwen3-coder:480b` on Ollama Cloud have not been rechecked.
  - The `smart` role has failed slowly since October on Ollama (likely an empty completion
    within 350 tokens); not addressed here.

## 2026-11-05: Agents v2, the needs register and canonical keys
- **Built:** the 13 root causes from the 31 Oct queue review, in one PR. A needs register in
  `data_needs` (migration 0017), seeded insert-only with the genuine needs the review found;
  canonical dedup keys (`engine/canonical.py`) with a Python backfill that re-keys the legacy
  rows before the first capture or expiry pass; need gating, distinct-signal evidence and
  scope merge in `capture()`; expiry with an audit event; discovery with a registry licence
  gate, a fuller prompt and no registry writes; protected registry upserts and the invented
  leads marked; sector research rotated by coverage, with catalogue codes in the prompt and
  an XBRL gate behind `XBRL_VERIFY`; enrich keeping scope and grounding `how_used`; and the
  no-clobber fix in both apply paths. ADR-044. Tests: `tests/test_proposals.py`,
  `tests/test_agents.py` (a shared fake DB in `tests/_fakepg.py`).
- **Learned:**
  - Ingestion reads `engine/sources/metric_catalog.json`, not the `metric_catalog` table that
    an approval writes, so an approved KPI is collected by nothing until someone adds it to the
    file. Every `catalog_kpi` proposal's `how_used` now says so.
  - Left open, `stock_fundamentals` would have let EDINET proposals bypass the parked Japan
    need, so it is `answered_by_roadmap` (ADR-031), set once by the migration.
  - With `XBRL_VERIFY` off, every KPI routes to the parked non-XBRL need, so research would
    have spent model calls to raise nothing. It now skips the model in that case.
  - The 0013 status check is an inline constraint, so 0017 drops it through `pg_constraint`
    whatever it is called before adding the new one with `expired`.
  - No Postgres or Deno here: the migration's re-runnability is checked statically, and the
    Edge Function by a static mirror test plus a careful read.
- **Open:** the owner deploys the Edge Function; run `apply_migrations()` twice on a branch
  database to confirm 0017 for real; decide on `XBRL_VERIFY=1` for the Wednesday run; the
  non-XBRL need's review date (2027-06-30) is a placeholder, as the brief gave none; after the
  first Wednesday run, check the `rekeyed` and `expired` events in `proposal_events`.

## 2026-11-05: catalogue audit (report only)
- **Built:** `engine/catalogaudit.py`, a deterministic job that gives every `metric_catalog`
  row a verdict and a suggested action, written to `data/catalog_audit.json` and `.md`;
  `.github/workflows/catalog-audit.yml` (dispatch only, `contents: read`, restores Tier B
  the way `tierb-dump.yml` does, never saves the cache, optional `frames` input); and
  `tests/test_catalogaudit.py` (in-memory DuckDB, fake Postgres, fake SEC getter).
  `catalog.xbrl_tag_map()` now takes optional rows so the audit judges a catalogue by the
  exact map ingestion builds from it.
- **Learned:**
  - On the JSON alone, 11 rows are dead before any data is read. Eight are `in_xbrl` rows
    whose every tag is claimed first by another code (first wins in the tag map): for
    example `revenue_total` by `total_revenue`, and `free_cash_flow` and `capex` by
    `capital_expenditures`, `capex_total` and `operating_cash_flow`. Three computed rows
    (`sga_ratio`, `implied_cap_rate`, `interest_coverage`) name no input the catalogue
    collects.
  - Ingestion reads only the us-gaap, dei and ifrs-full namespaces, so a `srt:` tag is
    well formed but never collected.
  - A tag such as 'us-gaap_X' gets into the tag map verbatim, but no filed fact is ever
    named that, so it can never match.
  - A computed row can name another computed code (`net_debt_to_ebitda` from
    `ebitda_margin`), which has no stored rows, so the audit counts it as its weakest
    own input rather than as zero.
- **Open:** dispatch `catalog-audit.yml` with `frames` after merge, then fix the dead,
  malformed and drifted rows by hand. Fold the frames fetch into a shared SEC helper once
  PR #78 (agents v2) lands.

## 2026-11-03: share census S0 (ADR-043)
- **Built:** `engine/sharescensus.py` (modes `--cache`, `--store`, `--companyfacts`),
  `engine/shares.py` (pure `fact_rows`, `classify_accessions`, `select`; not imported by the
  pipeline), `.github/workflows/shares-census.yml` (dispatch only, restore-only Tier B, no
  `tierb-writer` group), 12 trimmed companyfacts fixtures and a trimmed store dump under
  `tests/fixtures/shares/`, and `tests/test_shares_census.py`. ADR-043 and
  `docs/SHARES_PLAN.md` land with it.
- **Today's row is reproduced with the live code,** not a copy: `edgar._iter_facts` with the
  tag map and the ingest key, `tierb.metrics_asof`, `_resolve_shares_concept`, the
  `_nth_per_security` ordering and `growthhistory.annual_series`.
- **Cache run** (688 cached CIKs as 696 securities, asof 2026-10-31, 46 seconds; biased
  towards the flagged set, so advisory only):
  - the old check reproduces exactly: 691 issuers, 1,287 rows;
  - store vs simulation: the dumped Tier B rows for the 20 golden tickers with share rows
    match the simulation row for row (1,965 share rows, 2,747 numerator rows for the 11
    tickers the truncated metrics dump holds in full, today's row for all 20), so T11 is 0;
  - C: 26 securities move more than 5% under accession-first selection. Ten are the
    collision set the plan predicts (EMN 1.960, RDWR, INMD, AGNT, PSFE, FMC 1.196, EDU,
    TEVA, DNA, SF). Thirteen step back to an older accession because S5's
    count-against-count votes quarantine the newest count: post-period issuance (CLBK, QXO,
    EDIT, LAES), MBLY's partial class, reverse splits and small caps that S6's band rules
    are meant to settle. DSY, REPX and GOAI are the rest;
  - F: p90 of |log(C/W)| 6.3% (T4 over 5%); accepted C/W p1 0.82, p99 1.22; 8 weighted
    averages rejected as mis-scaled (MCD's in millions among them);
  - E: 83 out-of-band cases, 10 unexplained (12%, T5 over 10%);
  - G: 13 counts past the ceiling (SJ, WMG, SOUN, VICR, AOS, GTN, REGN, LEVI, BRK-B and
    others); 19 of 31 missing, stale or class-incomplete have a valid weighted average;
  - M: 1,597 fact rows per issuer, about 4.95M projected (T12 under 8M);
  - D (no splits in cache mode): rule (b) flags 31 live counts. Many are clean counts of
    treasury-heavy issuers (KR, MPC, VRSN) whose 400-day neighbourhood holds quarter-end
    issued rows; others follow splits their own EDGAR tags confirm (KLAC, NOW, PIPR, DD),
    which a `splits` row explains in the store modes.
- **Learned:**
  - `_resolve_shares_concept` cannot run on a single issued-only security (pandas will not
    map through an empty datetime table); the census adds a sentinel security, and the
    universe-wide call in `score_frame` never hits it.
  - 20-F covers are dated at year-end and often filed more than 120 days later (Magic
    Software, 135), so `shares.py` allows 200 days for 20-F and 40-F covers.
  - CIK 876779 (Magic Software) is RMTHF in the store; the dump's MGIC finds nothing.
  - Review fixes (2026-11-05): the per-security measures (band, scale, drift, NCI, diluted
    over basic) read companyfacts filed after asof, so `census_facts` now cuts its fact rows
    at asof and a test checks every CSV column against fixtures cut at two dates;
    `--companyfacts` checks `SEC_USER_AGENT` before reading anything, where it used to count
    every fetch as missing and write an empty census; the live `net_income` row now follows
    `score_frame` for a security whose two recent years have no net income; and
    `--cache` with `--store-dump` but no `--securities` reports B as unavailable instead of
    crashing on T11.
- **Open:** dispatch `shares-census.yml` in `store` then `companyfacts` mode and record every
  threshold here and in PLAN; decide whether S5's votes should keep post-period issuance
  covers before S5 ships alone; rule (b) of the S3 guard should compare like concepts.

## 2026-10-31 (later): the daily plan loop engine
- **Built:** `daily-plan.yml` (signals job, planning agent, publish job) and
  `daily-plan-go.yml` (the owner's `go`, a build agent, a PR that never merges itself);
  `engine/dailyplan.py`; the agents' instructions in `.github/daily-plan/`; and
  `tests/test_dailyplan.py` (fake GitHub API). ADR-042.
- **Verified:** the collector ran read-only against the live GitHub API and Postgres and
  rendered the right numbers (run 41049989081: 33 min, 104 tagged, quality 71/100). A
  temporary push trigger then test-fired the signals job on the branch (run 41190386064):
  it updated today's #58 comment in place, uploaded the artifact, reached Postgres and
  skipped the agent jobs with no token. The agent and `go` paths first run after merge.
- **Learned:**
  - `claude-code-action` refuses a non-human trigger in agent mode unless the bot is in
    `allowed_bots`, and it checks the actor's write access, including on `workflow_run`.
  - GitHub won't accept workflow-file changes pushed with the Actions token, so a `go` step
    that touches `.github/workflows/` needs a session to land it.
  - `upload-artifact@v4` skips hidden paths unless `include-hidden-files: true`.
  - The first standup, written by hand from the owner's account without the day marker,
    would have been read as an owner reply; it now carries the marker.
  - 161 console proposals are pending, and the latest backtest is id 4, from 25 Jul.
- **Open:** the owner adds `CLAUDE_CODE_OAUTH_TOKEN`; the first automatic run after the
  Sun 1 Nov sweep; check that the plan PR merges itself once green.

## 2026-10-31: Daily plan loop, and Phase 0 into PLAN.md
- **Built:** a daily plan loop: a Daily log at the top of `docs/PLAN.md`, a pinned standup
  issue (#58), and a CLAUDE.md convention (read replies and signals, log the day, propose
  one meaty step, start it only on the owner's `go`). Phase 0 rebuilt in PLAN.md from git.
- **Verified:** P0.1a's first rotating daily on main (30 Oct): 104 tagged, 105 s, 0 fetch
  errors, save green.
- **Learned:**
  - Both local clones lag GitHub: `~/Documents/Agent` by 223 commits and
    `~/global-index-valuation-agent` by 60 (with uncommitted experiments). The work happens
    in cloud sessions, so GitHub `main` is the reference, not either folder.
  - Data quality has been a steady 71 to 72 since September, not a new drop, and open
    issues rise about 11 a week. One check, `shares_multiclass_unsummed`, is 73% of them;
    fixing it alone is worth about 21 points (71 to about 92).
  - The Phase 0 list was never committed: only P0.0, P0.1a, P0.2, P0.5a, P0.11, D02, D04
    and D14a appear in the repo.
- **Open:** the daily-loop engine (owner deciding); the Sun 1 Nov sweep; the full Phase 0
  list; P0.2 before D04?; the 14 Oct owner actions.

## 2026-10-28 — Rotating tagging (D02) + 1 Nov safety net (P0.1a)
- **Built:** rotating SIC tagging (new securities + ~1/30 of tagged ones per day, with a
  no-fetch re-classification pass, a time budget and a kill switch) and the `data-pipeline.yml`
  safety net (save on failure behind a store-readability gate, `timeout --foreground` under the
  step cap, per-attempt cache keys, one Tier B writer per branch). ADR-041. Tests:
  `tests/test_tagging.py` (fake DB; includes a 30-run full-rotation check).
- **Learned:**
  - On a step timeout the runner signals only the step's shell; the python child keeps running
    as an orphan. `exec timeout --foreground` makes python itself get SIGINT.
  - Plain `timeout` (no `--foreground`) also signals its whole process group; in a shell that
    owns the group it took down the caller in a local test.
  - A re-run keeps `run_id`, and `actions/cache/save` never overwrites a key: without
    `run_attempt` in the key, a re-run's save is silently dropped.
  - Default concurrency keeps only one pending run and cancels it when another queues;
    `queue: max` keeps up to 100.
- **Open:** verify the first rotating daily on main (tagged ~100–200, tagging < 5 min, save step
  green), then the Sun 1 Nov sweep (target < 300 min, cache saved). Node 24 action upgrades and
  the watchdog (P0.0) are still to do.

## 2026-10-19 — Model v2: business drivers, risk/upside catalogue, fixed vs floating
- **Built:**
  - The `capacity_v1` revenue model, events with `distribution()` (regimes), fixed/floating
    outputs with hedges, and the watch list and next-prints table.
  - The CoreWeave spec, rebuilt from primary IR documents: 10-K, 10-Qs, call transcripts and
    decks.
- **Learned:**
  - CoreWeave revenue is about 98% take-or-pay. Revenue per billing MW-year has been stable at
    US$10.4–11.9m, the right unit to forecast.
  - Backlog covers about 96–98% of 2026–27 revenue but about 33% by 2030, so revenue risk sits
    in delivery timing and renewals, not utilisation.
  - 72% of debt is fixed after swaps. A +100bp shock adds about US$0.35bn to FY27 interest and
    US$0.69bn to FY28, mostly through new fixed debt priced at the higher rate.
  - The sandbox reaches the company's IR file host (q4cdn) even though sec.gov is blocked.
  - YouTube blocks transcript fetches from this cloud IP; the owner pasted the transcript
    instead.
- **Open:** see PLAN (the 10-Q re-read; the Microsoft renewal estimate).

---

## 2026-10-18 — Stress-test & projection model for Key reports
- **Built:** the `model-engine.js` + `model.js` interactive model, and a CoreWeave spec
  calibrated to guidance (FY26 revenue, capex, adjusted operating income and the Q3 interest
  guide all pass).
- **Debt stack:** read from the 10-Q debt note: 18 tranches summing exactly to US$35,551m
  principal, with repayment schedules that reproduce the 10-Q maturity table.
- **Learned:**
  - Interest risk is mostly in debt not yet borrowed. About 31% of today's stack floats, but by
    end-2028 about 79% floats or is new borrowing. Each +100bp on SOFR adds about US$0.43bn to
    FY27 interest and US$0.89bn to FY28.
  - Value per share is driven by the exit multiple, revenue growth and capex. Net income is
    driven by GPU useful life and capex.
- **Open:** a template for non-levered companies; the Firecrawl credits are nearly exhausted.

---

## 2026-10-17 — Key reports section + CoreWeave initiation + "why didn't we flag it?" audit
- **Built:**
  - The `#/reports` section, with a JSON report format, an XSS-safe renderer, print-to-PDF and
    CI validation.
  - `engine/reports.py`, a deterministic EDGAR statements job.
  - The CoreWeave report. It took 5 research agents and 5 adversarial reviewers; 71 findings
    were raised, 2 of them blockers (a soft bear case, and a stance not reconciled with the
    scenario weights), and both were fixed.
- **Learned:**
  - CRWV's metric codes hold mislabelled lines (`ppe_net` holds accumulated depreciation,
    `inventory_and_days` holds cost of revenue). Key report tables on the XBRL concept.
  - CoreWeave switched from thousands to millions in 2026 filings, so prefer the earlier,
    more precise vintage when a later filing only rounds.
  - XBRL cash capex is well below the company's headline capex, which includes accrued and
    vendor-financed additions.
  - **Why nothing flagged CRWV:** it was never in a stock list. Short history kept it out of
    picks, and with no share count (multi-class) there are no multiples. Missing valuation
    then scores as "Cheap". There is no credit or news signal, and market-level views were
    generic "Nasdaq/semis rich".
  - The sandbox cannot reach sec.gov or the company IR site (proxy 403), and Firecrawl ran out
    of credits. Primary-document sourcing therefore relied on mirrors and is flagged in PLAN.
- **Open:** the Phase G follow-ups in PLAN, the link click-through, and the filings
  `period_end` backfill (needs a go-ahead).

---

## 2026-10-14 — TradingView-style screener, AI screen builder, charts, watchlists, alerts

**Asked:** "ensure some key features of trader view is available… ensure filters and
screeners can be created by user using ai chat". The user chose: screener + AI chat,
price charts, watchlists and alerts on saved screens, with a Vercel function on free
models. A login-based "My portfolio" was also asked for and is split out as PR 2. Built
PR 1 (ADR-037, user guide [SCREENER.md](SCREENER.md)):
- one filter language for browser, Vercel function and Python job, with parity vectors
  in a new CI workflow;
- migration 0015 (9 tables, trusted gate, quota);
- the daily/weekly screen jobs;
- `api/screen-builder.js`;
- the Screener / Watchlists / Alerts tabs, stock drawer and charts.

**Learned (from an adversarial design review before any code, then the build):**
- **The licensing premise was false.** The spec assumed raw Massive bars were never
  public. In fact:
  - the `tierb-store` release asset and the weekly Actions artifact tar the whole Tier B
    store, `prices/` included, on a public repo;
  - `dashboard_data.json` already publishes price/P/E/market cap for 179 distinct stocks (305 breakdown rows).

  ADR-037 says so plainly, gates only the new surfaces, and leaves the fix to the owner
  (STATUS 00.e). Writing the ADR as originally specced would have recorded a false
  compliance claim.
- **"Signed in" means "anyone".** Magic-link signup is open, so an untrusted user's saved
  stock screen plus the owner-run alert job would have been an oracle over the gated
  universe. Fixed in two places: RLS `with check` on stocks screens, and a trust re-check
  at run time.
- **Supabase default privileges grant ALL on new tables.** A `grant update (seen)`
  alone doesn't restrict anything. Every new table runs `revoke all` first and then
  gets exact grants.
- **Exception text leaks.** psycopg's `DETAIL: Failing row contains (…)` carries user
  ids and tickers, and the pipeline report is a public artifact. Screen jobs record
  class + SQLSTATE only, with a test.
- **The screener's `data_ok` had to be the picks rules exactly.** The spec's version
  differed on short history, NULL currency/country and overlapping counts.
  `picks.exclusion_reasons()` was extracted with golden-tested output identical to
  before.
- **Chart fundamentals** come from `growthhistory.annual_series()`, not raw FY rows
  (ADR-035's year-vs-quarter trap). The long-average line is horizontal over its real
  window, not a rolling line (ADR-036 honesty).
- **Coverage guard.** A P/E coverage floor of 0.8 would block every healthy day: P/E
  coverage is only ~0.64 because loss-makers have none. The guard uses price+market-cap
  coverage (≥0.8, ~0.91 healthy) and compares P/E coverage run-over-run.
- **Measured on a local Tier B copy:**
  - snapshot projection: 3,120 rows in 0.9 s, 0.9 MB payload;
  - chart cache: ~7.5 MB projected (25 MB budget), ~22 s.

**Verified:**
- Node DSL suite and Python parity suite.
- `test_screen_builder.js` with a stubbed fetch.
- `test_screenjobs.py`, including picks before/after equality.
- 70 RLS assertions on a throwaway Postgres 16 with a Supabase stub.

**Not verified live:** no real Supabase branch, no deployed function, no production run.

**Open:**
- Owner actions in STATUS 00. (a)–(d): Vercel keys (separate, Production-only), Auth
  settings, admin function redeploy, the first-run check.
- Decisions in STATUS 00. (e)–(g): the pre-existing Massive exposure, the derived-data
  terms review, PR 2 My portfolio.
- Parser gaps: stock region words; "5-year average P/E".
- Alert delivery beyond the app.

---

## 2026-10-07 (later) — "on sale" now vs the 5-year average price

User asked for a 5-year average instead of 52 weeks (ADR-036).
- **Funds/markets:** fetch 5 years from Yahoo and get a true 5-year average from the next
  refresh. Yahoo is blocked from cloud sessions, so this was verified by code path only;
  confirm on the 12 Oct refresh that `long_avg_years` is ~5.0 on scoreboard rows.
- **Stocks:** Tier B prices start 2024-10-04, so the average covers ~2.0 years for 2,793
  stocks. 140 have under a year and get no long average.
- **On 5 Oct data:** on sale 67 → 73, steady compounders on sale 26 → 29. New entrants sit
  well below their 2-year average but not their 1-year one (HRB, ACN, FDS, PAYX, PGR).

**Open:** whether to move stock prices to a plan with 5 years of history (also unblocks the
survivorship backfill, ADR-032, and a longer backtest). Asked the user.

---

## 2026-10-07 — growth consistency over time, and a year-vs-quarter bug under it

**Asked:** judge growth by consistency and volatility over several years, not last year
alone, and suggest stocks on that basis. Built ADR-035 (`engine/growthhistory.py`):
- multi-year CAGR, years up, years profitable and growth volatility (up to 6 years);
- a `consistency_score`;
- a stricter, record-based "fundamentally strong";
- "steady compounder" screens.

**Bug found first:** the "annual" (FY) rows include the quarterly breakdowns 10-Ks carry,
so last-year growth compared a year with a quarter for 177 companies. 36 companies were
valued on a quarter as if it were a year. The fiscal year-end now comes from the latest
annual report, which also handles 52/53-week years (COST, DPZ).

**Real-data effect (asof 2026-10-05):**
- strong+sane 402 → 281;
- "quality on sale" 108 → 67;
- 122 steady compounders, 26 of them on sale.

Drops with reasons:
- AMGN: earnings flat over 6 yrs despite +89% last year.
- MCD: earnings up 3 of 6 years.
- GPOR: earnings swing ~±104%/yr, loss years.
- ARES: revenue swings ~±26%/yr.
- BKE: earnings up 3 of 6.

**Data problems logged, not fixed:**
- SBAC's 10-K "revenue" is a sub-line ($245M vs ~$2.7B).
- GLPI revenue history is $103M → $0 → $1.5B.
- ONE Gas has no revenue after 2022.
- HRB's 2020-21 entries are a quarter and a 2-month stub from its fiscal-year change.

These are concept-mapping gaps (ties into missing_revenue: 299). The history rules now
contain them: latest unbroken run only, a revenue record of at least 3 years for the
multi-year test, CAGRs that end recently, and stub/quarter detection. Stock picks now
also require at least 3 years of history.

**Open:**
- Vectorise `growthhistory.features` (~3 s per score_frame; the backtest calls it per
  rebalance).
- Watch `consistency_score` IC in the next backtest.
- Fix the revenue concept mapping for the cases above.

---

## 2026-10-06 — "Quality on sale" screens + Top picks; the gates were the real work

**Built (user request):** three 52-week-discount screens on fundamentally strong names
(markets and stocks), and a "Top picks this week" block at the top of the dashboard —
3 markets/funds, 5 stocks, and a "Quality on sale" list, each with rule-generated reasons
and cautions (ADR-034). Populates on the next Monday refresh (needs `ma252_ratio` and the
whole-universe stock screen, which only `refresh.yml` computes).

**Real-data run (Tier B bundle, asof 2026-10-05):** 3,120 stocks scored in ~45 s; 52-week
average available for 94%; 404 strong+sane; 108 stocks and 3 markets (TUR, KWEB, TAN)
"quality on sale", 23 deep-discount, 3 turning up. Picks: XOP, TUR, AFK · KNTK, AMGN, JNJ,
DKL, HRB · on sale BKE, GPOR, LHX, NOC, PHIN, ARES, MCD, IBM.

**Learned — the stock-level data has more holes than the quality score shows:**
- **Share counts.** 307 of 2,885 securities resolved to `CommonStockSharesIssued`, which
  includes treasury stock, because a fresher quarterly balance-sheet "issued" line beat an
  older cover-page outstanding count. Blue chips with big buybacks were all overstated:
  MCD 1,661M vs 710M (P/E 45 vs 19), IBM, XOM, JPM, CAT, DE, BNY. Fixed with a guard
  (outstanding ≤400 days old and ≥25% of issued wins); 69 corrected. The 25% floor exists
  because multi-class filers (LEVI: Class A only = 10% of issued) make "outstanding" the
  wrong answer too — that is the still-open `shares_multiclass_unsummed` issue (690 tickers).
- **Currency.** ~242 filers report in EUR/CNY/GBP/BRL/CAD/JPY… and are divided by USD
  prices. TME showed P/E 3.4. Gated out of picks; the real fix is FX-converting
  fundamentals at ingest.
- **ADRs.** EDGAR share counts are ordinary shares; prices are per ADR (Rentokil 5:1 → P/E
  107 vs ~21). 495 foreign listings gated out of picks until ADR ratios are ingested.
- **Implausible valuations.** 104 stocks with 0 < P/E < 3; the quality checks flag only ~32.
  The existing per-market `stock_breakdown` in the drawer still shows some (SHOP, TGS,
  CEPU, SPG, CMCSA, ITUB) — it doesn't apply `data_sane` yet.
- **SIC.** The 3800-3899 range → Healthcare also caught defense (3812: LHX, NOC, DRS, TDY),
  test equipment (3825) and semi-equipment optics (3827: KLAC). Overridden; 3823/3826/3829
  left mixed on purpose (DHR/TMO are genuinely healthcare). Takes effect at the next daily
  tagging run.

**Open:** apply `data_sane` to the drawer's stock breakdown; FX-convert non-USD
fundamentals; ADR ratios; multi-class share summing; watch `on_sale_score` IC in the next
backtest before promoting the screen beyond "rule-based".

---

## 2026-10-02 — one SEC timeout killed a whole run; the log proved the buffering theory

`data-pipeline.yml` run #100 failed — the first red daily run in the series. Read to the
traceback: `sectoragent/tagging.py::_submission` → `requests.ReadTimeout` from
`data.sec.gov` (20s read timeout, after an SSL-handshake timeout), raised out of
`tag_securities()` and out of `datapipeline.run()`, because step 3 (tagging) was the
one network step NOT wrapped "recorded, not fatal" like its neighbours (corp actions,
fx). One slow response for one company took down the quality scan, recalibration and
all three agents that run after it.

**Knock-on, measured not assumed:** the job's step list shows `Post Restore Tier B
store` **skipped** — `actions/cache` only saves on success — so the run's Tier B writes
(Thursday's prices, new fundamentals) were discarded with the runner. Self-healing: the
price ingest catches up over a 30-day window, so the next run should report `days: 2`
(that is the catch-up, not a new gap), and fundamentals re-scan the 7-day filing window.

**Fixed (PR, merged):** per-company — a `RequestException` skips that CIK and counts
it (`fetch_errors`), keeping the first error's text so it is diagnosable; a tag missed
today is refreshed tomorrow, exactly what the existing non-200 branch already did.
Per-step — tagging is wrapped like fx/corp actions. Reproduced first: the old code
raises the same `ReadTimeout` on a mocked mid-loop timeout; the new code tags the
others and records `fetch_errors: 1` with the message.

**The buffering theory, confirmed by this failure:** in the log, the `corp actions:`
and `fx:` lines appear *after* the traceback, though those steps ran long before
tagging. stderr (traceback) is unbuffered; stdout is block-buffered in CI and flushed
at exit. That is the mechanism behind the "~50-60 min unattributed window" (every
stdout line from corp actions to `pipeline done` lands with one timestamp). Tagging is
the prime suspect for most of that window — one SEC call plus ~4 Supabase round trips
(Tokyo, from a US runner) per security, ~3,000 securities, every day — and the run died
at 12:24, almost exactly when green runs finish. That is inference; the step now prints
its own `seconds`, flushed, so the next run measures it. If confirmed, the obvious
follow-up is to re-tag only untagged/stale securities (SIC codes rarely change), which
would also remove ~3,000 daily chances of this failure. Not done — measure first.

Also: yesterday's partial dividend fetch (`n_errors: 1`, page 12 timeout) self-healed
as the code predicted — today 747 matched, no errors.

---

## 2026-09-28 — the migration queue had been jammed since August, in a green run

Today's health check was routine — all three scheduled workflows green, `refresh.yml` #18
published `asof 2026-09-28` — but one line in the pipeline log turned out not to be noise:

```
WARNING: migration apply failed: policy "admins: read" for table "admins" already exists
```

It was in the previous day's log too, so the first instinct was "known, benign." It was
neither. Reading `db.apply_migrations()` rather than pattern-matching on the word WARNING:

* Postgres has **no `CREATE POLICY IF NOT EXISTS`**. Every other statement in
  `0013_admin_proposals.sql` is guarded (`create table if not exists`, `create index if
  not exists`, `create or replace function`, `on conflict do nothing`); the nine policies
  were the one class that isn't re-runnable.
* The runner has a branch that forgives already-exists DDL — but it catches
  `psycopg.errors.UniqueViolation` (23505, the pg_type catalog race). A duplicate policy
  raises **`DuplicateObject` (42710)**, which falls to the bare `raise` below it.
* That `raise` is inside the `for f in sorted(...)` loop, so it doesn't just skip 0013 —
  **it aborts the whole batch.** Every migration sorting after the failure never runs.

Confirmed against the live DB rather than inferred: `schema_migrations` records
`0001..0012` only — 0013 and 0014 are *not* recorded — yet all five tables, all nine
policies, `is_admin()` and `proposals.how_used` are present. So 0013/0014 were applied
out-of-band (Supabase SQL editor / MCP `apply_migration`, which records into
`supabase_migrations.schema_migrations`, not our own table). The engine therefore retried
0013 on **every single pipeline run**, died on the first policy, and skipped 0014 — for
roughly eight weeks.

**Nothing is currently broken because of it.** The schema happens to be correct, so no
code is reading a missing column. What was broken is the *mechanism*: the next migration
anyone adds (0015+) would never have applied, and the only symptom would have been a
truncated warning line in a green run. That is the same failure shape as the NaN bug on
2026-09-04 — a real fault wearing a success exit code — and the second time in a month
that the interesting information was below where I stopped reading.

Fixed:
* `0013` and `0011` (same latent trap, but it applied cleanly first time so it never
  jammed) now `drop policy if exists` before each `create policy`. Verified for real:
  ran the whole RLS block twice through inside a transaction against the production
  schema and rolled it back — clean both passes, 9 policies before and after, no trace.
* `apply_migrations()` now raises a message that **names the file that failed and lists
  the migrations stuck behind it** (`migration 0013_… failed: … — 1 later migration(s)
  blocked behind it: 0014_proposal_how_used.sql`). Abort-on-failure is kept: a later
  migration may assume an earlier one's schema, so continuing past a failure is the more
  dangerous choice. The bug was never the abort — it was the silence.
* `datapipeline.py` truncates that message at 400 chars instead of 160, because the
  actionable half is the tail.

Next pipeline run should print `applied migrations: ['0013_admin_proposals.sql',
'0014_proposal_how_used.sql']` once, and then never mention them again.

**Open, unchanged, all awaiting a decision:** `shares_multiclass_unsummed` (1231 of 1691
issues — the single change between quality 72/100 and ~90); the delisted-price probe
gating the survivorship backfill; a price-store freshness assertion; and the ~50-60 min
unattributed window in each pipeline run.

Also noted for the weeks ahead: the accuracy panel is still suppressed
(`MIN_TRACK_EVALS = 12`, 10 evaluations exist) and will *stay* at 10 until the 5 October
refresh, because `min_horizon_days = 25` and the three-week freeze left no cohort between
2026-08-10 and 2026-09-07. It crosses 12 around 12 October — and it will go live reading
`avg_hit_rate 1.0`, which is 12 heavily overlapping measurements of one market episode
against a single terminal price snapshot, not 12 independent wins. Worth reshaping before
a reader sees it, not after.

---

## 2026-09-07 — the dashboard is unfrozen, and the fix is verified end to end

`refresh.yml` run #15 succeeded (13:12→13:25 UTC) — the first green weekly refresh since
2026-08-10, and the proof that ADR-033 was the right diagnosis.

Worth recording *how* it was verified, because "the job exited 0" would not have been
enough. The chain checked was: workflow success → `dashboard_data.json` committed with
`asof 2026-09-07` (commit `d065f57`, first touch since 08-10) → Vercel **production**
deployment on that exact commit READY. Only the last link proves a reader sees new
numbers, and it needed checking rather than assuming, because the workflow's
"Trigger Vercel redeploy" step shows as **skipped** — it is gated on
`env.VERCEL_DEPLOY_HOOK != ''` and that secret is unset, so deploys ride Vercel's Git
integration. The data commit carries `[skip ci]`, which looked like it might suppress the
build; the Vercel deployment list says otherwise. Assumption checked, assumption wrong.

The direct evidence that the NaN fix works: `accuracy` in the published payload is
`{evaluations: 10, avg_rank_ic: 0.141, avg_hit_rate: 1.0}`. That is the exact code path
that killed three refreshes, now completing and grading ten past cohorts. `avg_hit_rate`
of 1.0 is flattering and should not be read as skill at n=10 — `MIN_TRACK_EVALS = 12`
still renders it as "not yet meaningful — 10/12", which is the point of that guard. Note
it is a *real* 1.0, not the fabricated `0.0` the old `float(NaN > NaN)` would have
written.

**Also today:** the daily health check was widened to all three scheduled workflows
(`data-pipeline.yml`, `refresh.yml`, `builder.yml`). Its narrowness was the actual
failure in this whole episode — the bug froze the dashboard, but the check is why nobody
was told for three weeks. Fixing the bug without fixing the check would have left the
blind spot in place.

Monday's pipeline run (#75) was healthy and incremental: 65 candidates, `tierb_only=True`,
Tier-B export a clean no-op, quality 72/100 at 1,686 issues. Prices wrote **0 rows,
days: 0** — correct, not a gap: Sunday's full sweep already carried Friday's close and
Monday's pre-market run has no new session to fetch.

---

## 2026-09-06 — the full price rebuild finished, and we now know how deep it goes

The first-Sunday monthly full sweep (run #74, 08:12→13:03 UTC, 4h50m, all 23 steps
green) completed the **full price history rebuild** for the first time. It walked
backwards from cursor 2025-12-12 and terminated on its own:

```
backfill COMPLETE — history floor: 403 NOT_AUTHORIZED (plan history limit)
prices: {'tickers': 3027, 'written': 906437, 'days': 330, 'missing': [],
         'mode': 'full', 'floor': '403 NOT_AUTHORIZED (plan history limit)'}
```

This is designed behaviour, not a fault — `prices.py` walks back until the plan
refuses and records the floor (`_meta_write(full_rebuild_started=False, floor=…)`).
What is new is the **number**. We are willing to go back `_MAX_LOOKBACK_YEARS = 11`;
Massive's current plan cut us off after ~330 trading days, at a cursor around
**2024-09/10**. So our price history is floored at roughly **two years**, and that
floor is a billing limit, not a data-availability one.

**Why this matters more than it looks.** Three open decisions were all resting on the
assumption that price history simply accumulates:
- `STATUS.md` step 4 says to re-run the backtest "as more price history accumulates"
  until `n_periods >= 12` clears the significance gate. History accumulates *forward*
  only. The bottom of the window is fixed until the plan changes, so patience alone
  will not deepen the backtest — it only widens it one day at a time.
- `STATUS.md` step 5 (decide on Massive Starter, $29/mo, 5y) now has a measured
  justification rather than a hypothetical one: 5y vs the ~2y we actually have.
- The survivorship backfill (ADR-032) is gated on "does Massive serve price history
  for delisted tickers?" This result adds a prior question that applies to *live*
  tickers too: even where it serves them, it only serves ~2 years. A 2024Q3 cohort
  sits right at that edge.

Nothing to fix; the number just needs to be on the record before those decisions get
made on a stale assumption.

**Rest of the sweep, for completeness:** mode `full`, 3,037 candidates → 2,989
securities, 5,871,760 metrics, 132,935 filings, `tierb_only=True`, no `tierb_error`;
Tier-B export a clean no-op; store 5,954,457 rows; corp actions over the full
2025-08-02..2026-09-06 window (6,952 dividends, 132 splits matched); fx `2026-09-04`
(Friday's close — correct, the weekend has no session). The two full-sweep-only steps
both did real work rather than skipping: universe refresh ran 3m06s and pushed
`data(universe): monthly refresh (universescan)`, and the store bundle rebuilt to
70.3 MB and uploaded to the `tierb-store` release. Quality 72/100 with 1,686 issues
(4 error) versus 1,670 (3) on the dailies — the rise tracks the universe growing, not
a regression.

---

## 2026-09-04 — NaN is truthy, and it cost three weeks of dashboard

**The dashboard had been stale since 2026-08-10 and the daily health check never said so.**
`refresh.yml` failed on 08-17, 08-24 and 08-31; `data-pipeline.yml` was green throughout.
The check only ever looked at the pipeline workflow, so "healthy" was reported every
morning while the user-facing artifact rotted. That is a gap in the check, not bad luck.

**The bug.** `psycopg.errors.InvalidTextRepresentation: Token "NaN" is invalid`, from
`ledger.evaluate_accuracy`. The chain, reproduced end to end before touching anything:

1. GULF and FM have no quote — the run log even prints `px=None`.
2. In a pandas float column `None` becomes `NaN`, and **`bool(NaN) is True`**.
3. So `if r.get("price")` (pipeline) and `if price and now` (ledger) both let it through.
4. `now / price - 1.0` is `NaN`, which poisons `rank_ic` for the *entire* cohort — and
   `_spearman`'s zero-variance guard cannot catch it, because `NaN.std()` is `NaN` and
   `NaN == 0` is `False`. Checking the inputs was never enough; check the answer.
5. `json.dumps` emits bare `NaN`. Postgres takes that in `double precision` and **rejects
   it in `jsonb`** — so the insert dies, and with it the whole weekly refresh, *after* all
   the expensive fetching was done.

**Worth more than the crash:** `hit_rate = float(top > bottom)` evaluates to `0.0` when
both are NaN. Had the `detail` column not been jsonb, this would never have crashed — it
would have quietly written "that call failed" about cohorts we could not grade at all,
into the market feedback loop that is supposed to keep the system honest. The jsonb
rejection was doing us a favour. Fixed to store NULL.

**Fixed** in `engine/ledger.py` + `engine/pipeline.py` (ADR-033): keep non-finite values
out, store NULL rather than inventing a number, and make the grading best-effort so it
can never again take down the publish.

**Also learned:** I told the user twice that this was a "growth-fetch failure" and asked
for approval to make that stage non-fatal. That was wrong — I had pattern-matched on the
Yahoo 404s filling the log (`MARI.KA`, `UBL.KA`, …) without reading to the traceback. The
growth fetch was fine; it reached 750/799 and those 404s are per-symbol and tolerated. The
real failure was 40 lines further down. Read to the traceback before naming a cause.

**Still open:** widening the daily health check to every scheduled workflow, so a green
`data-pipeline.yml` can never again mask a dead `refresh.yml`.

---

## 2026-08-07 (later) — the survivorship hole, measured: 16.9%, not 55%

Picked up the top remaining launch blocker: the backtest's survivorship bias had been
"documented but unquantified" for weeks, which is a polite way of saying nobody knew
whether it mattered. Built `engine/sources/secfsds.py` to measure it against the SEC's
quarterly Financial Statement Data Sets, and `survivorship-probe.yml` to run it in CI
(the sandbox still cannot reach sec.gov — same egress wall as Frankfurter and
filings.xbrl.org).

**The interesting part is that the first two answers were both wrong, in the same way.**

Run 1 said **56.8%** of 2024Q3 periodic filers are missing from `securities`. True, and
close to useless: `sub.txt` counts every periodic filer, including closed-end funds, ABS
trusts with no equity, and blank-check shells that were never candidates for a stock
ranking. Filtered those out by SIC → **54.8%**. The filter moved it by 2 points, because
`PERIODIC_FORMS` had already excluded most funds (they file N-CSR, not 10-K). Small
confound, correctly removed, barely mattered.

The confound *underneath* it was the big one. "Missing from `securities`" is not "dead".
The universe was deliberately capped at ~2,500 US + 483 foreign by size, so a company
alive and listed today but below that cut also counts as missing. Splitting the missing
set against the current `company_tickers.json`:

| | count | share of 2024Q3 operating filers |
|---|---|---|
| **delisted** — filed then, not listed now | **894** | **16.9%** |
| still listed, outside our size cut | 2,010 | 37.9% |
| *(total missing)* | *2,904* | *54.8%* |

Only the first row is survivorship bias. Those companies are gone from the market and
absent *because of how they ended* — bankruptcy, acquisition, delisting — which is the
correlation that flatters returns. The second row is a size choice we made, symmetric
across winners and losers, and undone by ingesting more.

So the number is **16.9%**, not 55%. Still material — every backtest figure is flattered
— but a third of the headline, and it points at completely different work. Sanity check
that made me trust it: 16.9% over ~2 years is ≈8%/yr attrition, right on historical US
delisting rates.

**The lesson, and it is the same lesson twice in one session:** a number that is
*arithmetically correct* can still answer the wrong question, and it will look
authoritative while doing it. Both times the fix was to ask "what else could produce
this number besides the thing I am claiming it measures?" I caught the fund confound
before reporting. I nearly reported 54.8% as the survivorship figure and only caught the
truncation confound because the SIC filter moved so little that it was worth asking why.

### Still open
- **The fix is NOT started, deliberately.** Fundamentals for dead CIKs are free —
  companyfacts serves them forever, EDGAR never reuses a CIK. **Prices are the
  question:** Massive's coverage of delisted tickers is unverified and gates the whole
  backfill. Probe a sample of delisted CIKs for price history before committing.
- One quarter (2024Q3) measured. The probe takes `--year/--quarter`, so a sweep across
  several quarters would show whether 16.9% is stable or drifting.
- The other backtest gaps are untouched: transaction costs, benchmark-relative Sharpe,
  TTM multiples, forward growth at stock level.

---

## 2026-08-07 — market-readiness review, and two things that were never wired

Session spent on "what's left before this can be shown to anyone". The audit is
in the conversation; the durable part is what it found, because two of the four
blockers turned out to be **code that was never written**, not code that broke.

### The daily job was re-ingesting the whole market for nothing

`recent_filer_ciks()` asked EDGAR's daily index for *"CIKs that filed ANYTHING in
the last 7 days"* — its own docstring said so. Nearly every listed issuer files a
Form 4 in a given week, so that set is very nearly "is a public company": ~2,000
of ~3,000 tickers re-pulled **daily**, growing through earnings season
(1,709 → 1,763 → 1,857 → 1,949 over four days) and taking the job from 1h55m to
2h34m against GitHub's 6h ceiling.

Nearly all of it wrote nothing. `ingest_tickers()` reads companyfacts XBRL and
nothing else, and companyfacts only changes on a **periodic report**. Now
filtered to 10-K/10-Q/20-F/40-F (+ `/A`).

Parsing the form column is a new way to be wrong, so there's a guard: if more
rows carry a filing path than parse to a readable form, distrust the filter and
re-read unfiltered, loudly. **That guard shipped with the exact bug it exists to
prevent** — `forms=None` still demanded a parseable form, so the fallback dropped
the very rows that triggered it and returned an empty set. The test asserting
"the fallback is non-empty" caught it. A shrinking ingest and a quiet week look
identical from outside; only one of them may happen silently.

### The scoreboard existed in one file and nowhere else

`index_metrics` has been in the schema since `0001_core.sql` with **0 rows** —
nothing ever wrote to it. So the entire index-level product lived in
`dashboard_data.json`, rewritten each refresh, no history, no second copy.
`predictions` keeps the scores but not the ratios, so P/E, P/B, P/S and dividend
yield existed nowhere else at all.

That made questions unanswerable rather than merely hard, and it bit: an external
source put COWZ at 11.9x against our 15.9x and there was nothing to reconcile
against. Now persisted per `(index_key, asof)`, best-effort.

Two things it turned up on the way: `indices` had gone stale at 93 rows against a
133-row universe, and it's the FK target — a straight insert would have failed
for every index added since. And with history there's finally something to check
against, so `index_metric_drift()` flags a P/E or P/B moving >1.5x between
snapshots. A slow aggregate on a weekly cadence shouldn't do that.

### The front page claimed a track record it didn't have

The header read `IC -0.00 · hit 100% (3 runs)` — no measured skill next to a
perfect-looking hit rate that is purely an artefact of n=3. Below 12 evaluations
it now says "not yet meaningful — 3/12". The provisional figures moved to the
tooltip rather than vanishing: the goal is to stop the number being read as
evidence, not to stop it being seen. 12 is a floor for "worth showing", not a
significance test — a t-stat on the IC series should replace it.

### Evaluated and rejected: Supabase as a GitHub Actions replacement

Edge Functions cap at **400s wall clock / 256MB** (docs checked, not recalled).
The pipeline runs 9,240s in Python with pandas + duckdb and already OOM'd twice
on 7GB runners. Not a close call. Supabase **Cron** would genuinely fix the
scheduling drift (starts logged 06:26–08:52 against a 06:00 cron; Builder gaps to
3h43m) via `pg_cron` → `pg_net` → `workflow_dispatch` — but that needs a PAT with
`actions:write`, a deliberate widening from today's Issues-only token. Owner's
call, not taken.

**Still open:** the backtest gaps are the remaining launch blocker — survivorship
bias above all (universe = *current* SEC filers, so anything delisted before
ingestion is invisible, which flatters every result), plus transaction costs,
benchmark-relative Sharpe and TTM multiples. Then non-US: the ESEF ingest isn't
built, and non-US prices still need a licence decision (ADR-031). Smaller:
proposal #64 awaits "Send back for changes"; `capex_intensity`/`inventory_days`
sit at `applies_to='all'`; ToS, privacy policy, rate limiting and error tracking
are all still unticked in ARCHITECTURE.md §6.

---

## 2026-08-03 — three bugs that all looked like something else

A day about the gap between a thing being *wired* and a thing *working*. Three
independent versions of it, none of which announced itself honestly.

### 1. The approver's note reached the Builder and the Builder ignored it

Yesterday's ADR-029 got `decision_note` into the Builder's payload. Proposal #64
was then approved with *"along with flagging - it should result in information
being used by one of the agents to eventually suggest next steps of
improvements"* — and revision 1, drafted **on the merge commit of the PR that
added the plumbing**, came back flagging-only with no mention of an agent. The
instruction was sitting in the payload next to a `note_on_priority` field saying
it outranked the proposal. The model simply deprioritised it.

Auditing that turned up a second, quieter version on the DATA path: nothing read
`decision_note` at all when applying a `catalog_kpi`. Approving with "only
Industrial Materials" would still have written `applies_to='all'`.

ADR-030 fixes both, deliberately differently. Scope became a **typed field** the
approver edits in the console — never parsed out of the note, because inferring
meaning from free text is the exact bug ADR-029 documents and doing it to the
human's sentence would repeat it one level up. The Builder now must return
`instruction_followed`, gets one corrective re-ask, and if it still misses, the
plan is saved carrying a visible `[!]` line quoting what it ignored.

**A payload field is a request; only a gate is a requirement.**

### 2. Every dashboard filter was dead in Safari

One line: `['#search','#fRegion','#fDev','#fBand','#fHideRich'].forEach(s =>
$(s).oninput = renderTable)`. Right event for the text box, wrong one for the
other four. Chrome fires `input` on a `<select>`; WebKit does not — so the
region, market and band dropdowns and the hide-overvalued checkbox did nothing
at all in Safari and on every iOS browser, while working perfectly in the
desktop testing.

The galling part: this was reported before, as "filtering Sectors by region
returns nothing". It reproduced on Chrome as a genuinely empty result for Europe
and Asia-Pacific, so the **empty-state copy** got rewritten to explain the
coverage boundary — an accurate explanation of the wrong bug, which then made
the dead control look intentional. A filter that cannot fire and a filter that
legitimately matches nothing are indistinguishable from the outside.

Fixed by splitting the binding by what each control emits. Found two more on the
same path while verifying: `renderFilters()` was wiping the user's selection on
every `render()`, and the comment claiming "every sector proxy is US or Global"
had been false since EUFN was added on 07-31.

### 3. Non-US coverage started, and the probe earned its keep immediately

ADR-031: non-US fundamentals come from regulators, one jurisdiction at a time —
the EDGAR pattern repeated. Europe first (`filings.xbrl.org`, one adapter for 28
countries, free, `redistribution_ok`), Japan second (EDINET, public domain),
India deferred with reasons rather than left looking like an oversight.

Europe first because we already speak the taxonomy, and that was **measured**:
all 10 `ifrs-full` concepts pinned in `catalog._CANONICAL` for 20-F filers are
already in `xbrl_tag_map()`, and against a real ESEF filing `Revenue`,
`ProfitLoss`, `ProfitLossFromOperatingActivities`,
`CashFlowsFromUsedInOperatingActivities`, `Equity` and `GrossProfit` all resolve
with no new mapping written. That is the full set the scoring path needs.

Shipping the **probe** before the parser was the right call and paid immediately
— run 1 found three wrong assumptions in my own code: `json_url`/`package_url`
come back relative to the *site* root (so the one measurement the probe existed
to take never happened), the default sort returns 2020-2022 filings, and
`entity.identifier` is an LEI for SE/PL but an 8-digit EDRPOU code for UA.
All three would otherwise have surfaced as a broken ingest.

**Not solved, and recorded so nothing is built on a false premise:** ESEF closes
the fundamentals gap, not the valuation gap. Massive is `/locale/us` only, so a
European row has revenue and earnings but no price — growth, margins and ROE
work; P/E, P/B and the backtest do not. Every broad feed that would fix both is
personal-use-only on the tier we would buy.

### The lesson that cost the most

The probe went through four CI runs fighting my own logging, not the source.
`tee`ing stdout put the digest inside `probe.json` and broke `json.load`; moving
it to stderr fixed the file but a piped stdout is block-buffered, so the JSON
flushed at exit and the digest I had just moved *to be last* printed **first**.
`--out` fixed it properly. **A tool that emits both a machine-readable payload
and a human summary must own its file rather than be piped — otherwise buffering
decides the ordering for you.** Worth remembering next time a research script
grows a second output.

**Still open:** the non-US price licence decision; `capex_intensity` and
`inventory_days` at `applies_to='all'` (cosmetic — both `in_xbrl=false`, so they
compute nothing); proposal #64 revision 1 still needs *Send back for changes* to
exercise the ADR-030 gate; and the ESEF ingest itself — keyed on
`entity.identifier` + `period_end`, annual consolidated only, through
`engine.metrics` into Tier B, plus a migration adding `securities.lei`.

---

## 2026-08-03 — plumbing the instruction through was not the same as it being followed

Yesterday's fix (ADR-029) made the approver's note *reach* the Builder. Today we
found out that reaching is not obeying.

Proposal #64 was approved at 08:40 with the instruction *"along with flagging - it
should result in information being used by one of the agents to eventually suggest
next steps of improvements."* Builder run #14 drafted revision 1 at 10:12 on sha
`187b112c` — the merge commit of the very PR that added the plumbing — so the
sentence WAS in the payload, next to a `note_on_priority` field saying it outranks
the original proposal. The plan came back flagging-only:

> *"…raises a warning with the two values, dates and the inferred scaling factor…
> so the pipeline now flags likely unit-mismatch cases earlier."*

No agent. No next steps. The model simply deprioritised it, and nothing in the
system noticed. **A payload field is a request; only a gate is a requirement.**

The audit that followed found a second, quieter version of the same thing on the
DATA path: the note was written to `proposals.decision_note` and read by *nothing*
when applying a `catalog_kpi`. A note saying "only Industrial Materials" would have
produced `applies_to='all'` exactly as before.

Both are fixed, in deliberately different ways — see ADR-030. Scope is now an
editable field in the console (typed, never parsed out of prose); the Builder must
return `instruction_followed`, gets one corrective re-ask, and if it still misses,
the plan is saved carrying a visible `[!]` line quoting the instruction it ignored.

**Also learned, and worth not re-deriving:** approving a `catalog_kpi` with no XBRL
tags changes no number. `catalog.load()` reads `engine/sources/metric_catalog.json`;
the Postgres `metric_catalog` table is a mirror the engine never consults for
computation, and `validate_catalog()` only walks `in_xbrl` metrics. So
`capex_intensity` and `inventory_days` are recorded definitions awaiting a formula,
not live metrics. The console and the action detail now say so instead of claiming
"the next data run collects it."

**Correction to yesterday's read:** the Builder schedule is irregular, not broken.
Run #14 fired three minutes after I called it dead, and every hour since has fired
(21:13, 22:14, 23:16, 01:00, 04:52 …). Approval → draft took ~92 minutes. The
measured drops in `builder.yml`'s comment stand; the conclusion drawn from them
didn't.

**Still open:** `capex_intensity` and `inventory_days` sit at `applies_to='all'`
from before the fix — narrowing them is the owner's call. #64's revision 1 is still
the flagging-only plan; sending it back through the console now produces a gated
revision 2. 53 of the 61 queued proposals are still un-written-up (enrich runs 20
a night from the next pipeline run; run #39 predated that limit and did 6).

---

## 2026-08-02 — the first real approval did something other than what it said

The queue went live and the owner approved one proposal: `capex_intensity`,
the one the agents had raised 15 times. It worked — status `actioned`, their
email on the decision, the catalog row created. First proof the loop closes.

It also did the wrong thing, quietly.

The proposal read *"propose for Industrial Materials: Capex Intensity"*. That
sector existed **only in the sentence** — the payload, a legacy backfilled row,
had no sector field. So `_apply_catalog_kpi` fell back to `applies_to="all"` and
the KPI was applied to every company in the universe. Nothing in the console
showed the difference between what was read and what was written.

That is precisely the failure ADR-028 was written to prevent, and it landed on
the very first click. Worth sitting with: the safeguard existed for *code*
proposals (approve English, then approve a plan) and for terminal states, but
the data path had no equivalent — I had treated "a KPI is just an INSERT" as
meaning it needed no preview. An INSERT with the wrong scope is still wrong.

**What the owner noticed independently.** They asked the console's chat whether
the metric applied only to certain segments, and got "the record does not
contain that". Truthful — and my fault: the chat context sent `proposal`,
`reason`, `expected_outcome` and everything else *except* `payload`, which is
where sector, XBRL tags and definition live. I had built the one field that
answers scope questions and then not shown it to the thing answering them.

**What changed.** Three things, all merged today:
- the console renders "Exactly what gets written" — the actual row, read off the
  same payload the apply step uses, with an explicit warning when the prose names
  a sector the payload lacks;
- scope now carries provenance (declared / inferred-from-text / defaulted) into
  `notes` and into the confirmation message;
- `how_used` is a first-class column (migration 0014) — what will consume this
  once it exists — asked for by all three agents, filled by `enrich()`, rendered
  in the console, sent to the chat, and carried into the GitHub issue the Builder
  reads. Owner directive, and the right one: `reason` says why it was raised,
  `expected_outcome` says what improves, and neither answers "what reads it?".

**A near-miss worth recording.** The guard that stops you approving an
un-written-up proposal first used a length heuristic on the prose. It let
`"LLM sub-sector KPI proposal"` through at 27 characters — waving past the exact
proposal that caused the incident. Replaced with `needs_enrichment`, which the
engine sets from its own completeness gate. Heuristics on text were the wrong
instinct when the system already had an authoritative flag.

**Also today:** enrichment was doing 6 rows a night against a 61-row backlog —
ten days of deciding on raw agent text. Now 20.

**Still open:** `capex_intensity` remains `applies_to='all'`. Not obviously
wrong — capex ÷ revenue means something everywhere — but not knowingly chosen,
so it stays the owner's call.

---

## 2026-08-01 — the agents had been talking to nobody for two weeks

The finding that framed the whole session: **166 agent proposals had accumulated
and not one had ever been applied.** Nothing was broken. There was simply no way
to say yes, no, or later, so `taxonomy_changes` had become a write-only log that
the agents appended to nightly and nothing ever read.

The cost was compounding quietly:
- `capex_intensity` proposed **15 times in 7 days**, each with different wording;
- `timeseries_jump` raised **8 times in 8 distinct wordings** — every single one
  phrased differently;
- Quality-Triage cycling the same 4 targets every night;
- 281 sector-research lessons decayed and retired without ever being acted on.

**The design decision that mattered most** was what makes two proposals "the
same". The tempting answer is to hash the (normalised) text. The real data kills
that idea outright: 8 distinct wordings of one identical idea would produce 8
rows and reproduce the exact flood the queue exists to stop. So the dedup key is
`(kind, target)` — the identity of a *decision*, not of a phrasing. Backfill then
collapsed **166 rows into 61 real decisions** (56 catalog KPIs from 135 mentions,
5 quality checks from 31), and the queue opens sorted by how insistently each was
actually raised.

That choice also makes "declined and not brought up again" true rather than
aspirational: a rejected idea can't sneak back through a synonym, and the block
lives at the single write path in `capture()` rather than in a filter someone
might forget.

**The other thing I kept refusing to flatten:** approving a *data* proposal
changes the system now; approving a *code* proposal cannot. The console says
"Approve & apply now" for one and "Approve & start build — nothing has changed
yet" for the other, and a code proposal only becomes `actioned` when its PR
merges. It would have been easy to mark it actioned at approval and it would
have been a lie in the only case that matters — when the build fails.

**What testing caught** (both worth remembering):
1. The Builder's write allowlist checked the *raw* path string, so
   `engine/../.env` passed the prefix test and then passed the containment test
   too, because it really does resolve inside the repo. `_safe_path` now
   normalises before checking anything. The ordering *is* the security property.
2. In the console, deciding a proposal triggered a reload that destroyed the
   confirmation message, and the card simultaneously left the current tab — so
   clicking Approve told you nothing at all. The outcome banner now survives the
   refresh that proves it worked.

**Still open / next session:**
- ~~The console needs `meta.supabase` published~~ — the weekly `refresh.yml` run
  landed mid-session and published it, so sign-in works as soon as this deploys.
- The Edge Function is deployed and ACTIVE but could not be exercised over HTTP
  from the sandbox (network policy blocks the Supabase host), so its handlers are
  verified by construction and by the client harness, not by a live round trip.
  First real click is the true test.
- Nothing has been decided yet: all 61 sit `pending`. The first review session is
  the thing that proves the loop closes.

---

## 2026-07-31 (night) — growth_score anomaly: not blocked after all, and now diagnosable

I had listed the `growth_score` anomaly as "needs more price history" and moved
on. That was wrong: run id=4's **full 39-period detail is persisted in Postgres**
(`backtest_runs.metrics.periods`, 86 KB) and this session has DB access. The data
to investigate has been sitting there since 07-25.

**What the real data says.** Pulled every period × horizon × signal:

| signal | 6m mean rank-IC | 6m hit-rate | 1m → 12m hit-rate |
|---|---|---|---|
| opportunity_score | +0.0437 | **1.000** (39/39) | 0.795 → 0.923 → 1.000 → 0.949 |
| value_score | +0.0244 | **1.000** (39/39) | 0.795 → 0.872 → 1.000 → 1.000 |
| growth_score | **+0.0266** | **0.000** (0/39) | 0.282 → 0.154 → 0.000 → 0.000 |

`value_score` and `growth_score` have *near-identical* positive 6m IC and
*opposite* quartile verdicts. And growth's hit-rate degrades **monotonically with
horizon** — that pattern is the clue.

**Ruled out: a sign/ordering bug.** Read `_evaluate_period` — `sort_values()` is
ascending, `[:q]` is bottom, `[-q:]` is top, `hit_rate = top > bottom`. Correct.
And hit_rate is clearly not globally broken, since other signals score 39/39.

**The actual explanation: the two statistics measure different things.**
`rank_ic` is a Spearman correlation over the whole ~2,700-name cross-section and
is immune to outliers. `hit_rate` compares **arithmetic means** of the extreme
quartiles and is dominated by them. One period makes it vivid — growth_score at
6m: `rank_ic +0.0978`, yet `top_q_ret -5.83%` vs `bottom_q_ret +3.68%`. A handful
of blowups in the top-growth quartile crush its *mean* while most of its members
still rank fine; longer horizons give blowups more time to compound, which is
exactly the monotonic degradation observed.

**Shipped the test rather than the conclusion.** Added median quartile returns
(`hit_rate_median`, `top_q_med`, `bottom_q_med`, `spread_median`) plus a summary
`hit_rate_mean_vs_median_gap`. Median is robust to precisely this, so if the
hypothesis holds the next run will show growth_score's mean- and median-based
hit-rates disagreeing while the other signals agree. Reported **alongside** the
mean-based figures, never replacing them — the existing metric isn't wrong, and
silently swapping it would break comparability with runs 1–4.

Verified the diagnostic discriminates before shipping: a synthetic fat-tail
fixture (positive rank relationship + 40 blowups injected into the top quartile)
reproduces the exact observed signature — IC +0.064, mean-hit 0.0, median-hit 1.0
— while a clean fixture has both agree. `_aggregate` also tolerates runs 1–4,
which predate the fields, instead of crashing on re-aggregation.

**Lesson worth keeping:** "blocked on data" deserves re-checking before it's
repeated. This one was self-inflicted — the data was already persisted, by an
earlier commit in this same session whose whole point was to persist it.

---

## 2026-07-31 (evening) — Closing two audit items: LLM tag provenance, issuer attribution 85.7% → 97%

Picked off the unfinished items that did NOT need the live data access this
sandbox lacks.

**1. `_fallback_tag` disclosure gap (open since the 2026-07-22 audit).**
`_fallback_brief` always disclosed itself in its own text ("LLM narrative
disabled — ..."), but `_fallback_tag` returned strings like "Cheap and growing —
GARP sweet spot" that are **indistinguishable from model output**. A reader
couldn't tell a rule-derived label from a model's read.

Fixed with structured provenance rather than by appending "(deterministic)" to
the text — the tag is user-facing UI copy, and that suffix on 133 rows is noise.
`cheap_tags_with_provenance()` returns `{tag, source}` per market; `tag_source`
rides in the published JSON; the dashboard marks only the fallback ("· rule-based"
with a tooltip), since labelling the normal case would be clutter.

The case that made per-key provenance necessary rather than a single run-level
flag: **partial fallback**. When the model answers but omits some keys (or
returns a blank string for one), those individual markets silently fall back, so
one run can mix generated and deterministic tags. Verified all four paths — LLM
off, full answer, partial/blank answer, and call raising — plus that the legacy
`cheap_tags()` still returns plain strings for any other caller.

**2. Issuer attribution 114/133 → 129/133 (97%).** Researched the 19 unattributed
proxies against primary sources instead of recall. Confirmed and added: the
Global X single-country family (ARGT, GREK, PGAL, NORW, NGE, PAK, GXG — verified
against Global X Funds SEC filings, CIK 1432353); four more iShares (**VLUE**,
KSA, QAT, UAE — verified against ishares.com/blackrock.com product pages); plus
KWEB (KraneShares), SCHD (Schwab), COWZ (Pacer), ASHR (Xtrackers/DWS).

VLUE mattered most — it is the dashboard's current top-ranked pick, and was
showing "issuer not attributed" on the one row a user is most likely to click.

Two of the new entries carry `url=None`: the issuer NAME is confirmed but the
root domain wasn't verified from here, so the UI renders the name as plain text
rather than a link. That is a third UI state, now handled explicitly — a link we
haven't checked is precisely what ADR-027 refuses to ship.

**Still unattributed, deliberately: JETS, DXJ, DEM, GULF.** Plausible answers
exist for each; none confirmed against a primary source in this sweep, so they
render ticker-only. Guessing here would be a factual error shown to someone
making a money decision.

---

## 2026-07-31 (later) — Questionnaire sweep: quality check narrowed, backtest HAC-corrected, regional sectors researched

Ran an open-questions questionnaire past the user and worked the answers.

**Corrected a stale claim of my own.** The questionnaire offered "extend backtest
depth (only 9 periods, gate needs 12+)" — that was already solved on 07-25 by
ADR-022's weekly cadence (39 periods; `opportunity_score` significant at all four
horizons). The genuinely open weakness was the *uncorrected overlap*, which ADR-022
had explicitly deferred as a caveat. Fixed that instead.

**1. `shares_concept_disagreement` → `shares_multiclass_unsummed`.** The v1 check
fired exactly 421× on three consecutive runs, unchanged even after the ADR-027
tie-break shipped — because it flagged *normal EDGAR*: the three concepts behind
`shares_outstanding` legitimately differ (cover-page date vs balance-sheet date vs
issued-incl-treasury). Narrowed to the actually-broken case: the SAME concept
carrying multiple values for one (security, period_end), i.e. an unsummed
dual-class issuer. Verified on a DuckDB fixture — a CMCSA-shaped cross-concept
spread no longer fires; a GOOG-shaped same-concept split does.

**2. Newey-West (HAC) t-stat in the backtest.** Weekly rebalancing makes adjacent
ICs serially correlated; the plain t-stat assumes independence and so overstates
significance worst where overlap is worst. Added a Bartlett-kernel HAC SE with the
lag derived from real window overlap; `significant` now gates on the corrected
statistic, with `t_stat_naive` kept alongside (synthetic: 13.31 → 6.64).

Two bugs found *by testing the estimator instead of trusting it* — worth
remembering, since both would have silently produced confident-looking numbers:
- At 12m/weekly the theoretical lag is 52 against n≈39. Bartlett HAC destabilises
  as lag → n: measured, lag=25 gave a **smaller** SE than lag=0, which would have
  made an overlapping series look *more* significant — the exact inverse of the
  correction's purpose. Capped at n/4, with `lag_capped` reported so partial
  correction stays visible.
- The degenerate guard `gamma0 <= 0` let a constant series' float dust (~3e-17)
  through, yielding an absurd t-stat off zero variance. Now a relative tolerance.

**3. Regional sectors — researched, and the gap is mostly structural.** The user's
"no sectors under Europe/Asia-Pacific" turns out to have a real, checkable answer:
US-listed *regional sector* ETFs barely exist. The iShares MSCI Europe sector family
(ESIF/ESIH/ESIT/ESIN/ESIE) is **UCITS**, listed on LSE/Xetra — adopting it would
break both the US-listed invariant this universe rests on and the LRS access route
ADR-027 documents. **EUFN** is the one usable addition (US-listed, $3.89B AUM, 99
holdings, iShares since 2010) and is now in the universe, so Europe shows 1 sector
instead of 0. No liquid US-listed **Asia-Pacific sector** ETF was found — the
nearest, KTEC, is China/HK tech, a country-tech slice rather than a regional
sector — so Asia-Pacific stays at zero and the empty state says so honestly.

**Also:** fixed `~/.claude/stop-hook-git-check.sh` to skip commits committed by
`GitHub <noreply@github.com>` (PR merge commits) — it had been flagging them every
session, and its suggested `--reset-author` fix would have rewritten published
`main` history *and* reattributed the user's merge commit to us. Verified against
all four cases (GitHub merge, our signed commit, our unsigned commit, wrong email).

**4. Tier B dump job — the recurring blocker, made non-recurring.** Twice now an
investigation has died on the same wall: Tier B is the sole metric store but only
materialises inside a CI runner, and `data.sec.gov` is unreachable from the
sandbox, so "what do this issuer's raw rows actually look like?" can't be answered
where the analysis happens. Both times (CMCSA 07-27, multi-class 07-29) the answer
came from reading code rather than data — which found real bugs, but left the
data question open. `engine/tierbdump.py` + `.github/workflows/tierb-dump.yml`
fix that: dispatch, download the artifact, analyse anywhere.

Deliberately **parameterised presets, not a `--sql` flag.** Arbitrary SQL was the
obvious first instinct and is more flexible, but it would turn a dispatchable
workflow into a general query endpoint against production data with results
published as an artifact. The three presets cover the real investigations; a new
shape needs a reviewed commit, which is the point. Job is `permissions:
contents: read` so it cannot push even by accident. Verified all three presets on
a DuckDB fixture (the multiclass preset correctly returns GOOG-shaped rows and
skips CMCSA-shaped cross-concept spreads) plus every error path — no store, bad
preset, missing `--tickers`.

**Still open:** the 19 unattributed issuers; deep per-fund links (need issuer-site
access — `ishares.com` 403s automated fetches); per-class share summing itself
(now *detected* by the narrowed check and *dumpable* via the new job, but nothing
sums yet — the next session has both tools it was missing); and the operator
actions the user said they'd do — rotate `OLLAMA_API_KEY`/`GROQ_API_KEY` (repo is
public) and set the Supabase secrets.

---

## 2026-07-31 — UI: "how to invest" (ADR-027) + two silent-blank fixes the user hit

User feedback, three specific gaps — all reproduced against the real snapshot before
touching anything, all real:

1. **"No sectors when I click Europe or Asia-Pacific."** Confirmed, and it is a
   *universe* gap, not a filter bug: all 37 sector proxies are tagged `Global` (14)
   or `North America` (23). Zero non-US regional sectors exist, because the liquid
   sector ETFs are US- or globally-scoped. Filtering to Europe correctly matched
   nothing — and then rendered a completely blank table, which reads as breakage.
2. **"No stock-level breakdown from a sector/index."** Partly a misread, mostly ours:
   all 37 sectors *do* have breakdowns, but **61 of 132 markets don't** (41 countries,
   10 regions, 5 broad, 5 style), and `stockBreakdownBlock()` returned `''` for them —
   a silent blank with no explanation. The cause is structural: our stock universe is
   EDGAR-derived (US filers), so a market with no SEC-filing constituents has nothing
   to break down.
3. **"No links on how to invest — most important, and for an Indian investor."**
   Entirely true. There was no link anywhere in the app; the investability line was
   static text.

**Shipped.** New `engine/investing.py` → `meta.access_route` (India/LRS explainer),
per-row `issuer`, `meta.issuer_coverage`, `meta.stock_coverage`; a "How to invest"
block in the drawer; a real empty-state for the table that *names the actual reason*
(derived from the data: "Sectors coverage currently spans Global, North America") with
a Clear-filters escape hatch; and an explained empty-state for missing breakdowns.
New DISCLAIMER section (route info ≠ advice; no broker endorsement; tax/LRS points are
general and time-sensitive).

**Three constraints held deliberately (ADR-027).** No fabricated URLs — issuer deep
links aren't derivable from a ticker (EWY → `/products/239681/`) and issuer sites 403
automated lookups, so deep links can't be verified pre-ship; root domains only. No
issuer guessing — 113/132 (85.6%) attributed, the other 19 render "issuer not
attributed" rather than a plausible guess. No broker named — the LRS *mechanism*, not
a provider. The user was asked and explicitly chose this trade-off over INDmoney deep
links (its MCP connector had dropped, so the URL scheme was unverifiable).

Verified by rendering the actual HTML fragments against the live snapshot with a DOM
stub (`scratchpad/render_test.js`) — empty state, both breakdown states, invest block
with and without a known issuer — and asserting only root domains appear in `href`s.

**Still open:** regional sector coverage needs real research into which regional sector
ETFs exist and are liquid — that's a Source-Discovery agent job, not something to guess
tickers for. Deep per-fund issuer links need an id-resolver run from an environment
with issuer-site access. The 19 unattributed issuers need a verified source.

---

## 2026-07-29 — Daily health check: tierb_only visibility fix confirmed live; shares_outstanding tie-break fixed

Two consecutive daily health checks (07-28, 07-29) confirmed the `tierb_only` fix
shipped in PR #15 is working — `'tierb_only': True` now appears in the ingest stats
line for the first time since cutover. No `tierb_error`, tierb reconcile clean no-op
both days. Recurring, non-actionable pattern: `data-pipeline.yml`'s 06:00 UTC cron has
fired 2-3 hours late for 3 days running (platform-side GitHub Actions scheduling,
confirmed via YAML/config review — not a repo issue).

**The `shares_concept_disagreement` check (shipped 07-27) found a real, widespread
problem, not a one-off.** It fired 421 times out of 1,005 securities in the 07-28 run
(~42%) — the single largest issue category, pulling quality score from 93→86/100 (still
well above collapse). Quality-Triage ran on it automatically twice (07-28, 07-29) but
both proposals were too generic to act on. Couldn't verify real per-ticker XBRL data
this session either (Tier B is CI-only, not present locally; `data.sec.gov` returned
403 from this sandbox) — so traced the actual bug by reading code instead:
`stockvaluation.py::_nth_per_security()` picks the latest `period_end` per
(security_id, metric_code) via a plain sort+`tail(1)`, with **no tie-break** when
multiple XBRL concepts (dei vs us-gaap tags) report `shares_outstanding` for the exact
same `period_end` — common (e.g. a 10-K cover-page date matching fiscal year end). The
winner was whichever row happened to be inserted last — an ingest-order accident, not a
choice. That's the real mechanism behind the wrong CMCSA P/E.

**Fixed:** added `_resolve_shares_concept()` — deterministically prefers
`dei:EntityCommonStockSharesOutstanding` > `us-gaap:CommonStockSharesOutstanding` >
`us-gaap:CommonStockSharesIssued`, per `metric_catalog.json`'s own documented guidance
("dei:... is the cleanest for current market cap"). Verified with a synthetic fixture
reproducing the CMCSA shape (two concepts, same period_end, ~2x value gap) plus a
shuffled-row-order run to confirm the pick is order-independent, and confirmed it
composes correctly with the existing latest-period selection. **Still open:** true
per-class summing (Class A + Class B reported separately under the SAME concept via
XBRL dimensional members) is a different failure mode this does NOT fix — needs
per-class dimensional data `fundamental_metrics` doesn't carry today. Recorded as an
update to lesson 807 (now `active`, confidence 0.65) rather than a new lesson, so the
investigation trail stays in one place.

---

## 2026-07-27 — Phase D: auth + per-user watchlist, display currency, investability panel

Closed the P3 "localStorage dead-end" (ARCHITECTURE.md) and gave Phase C's stock
breakdown the "can I actually buy this" context it was missing since it shipped
(2026-07-25) with ratios/scores only.

**Investigated before building anything.** Grepped the whole ingestion path for
`currency` handling before assuming what "currency" in the task scope meant: found
`securities.currency` exists in the schema (migration 0001) but `edgar.py` never sets
it on insert — every tracked security is US-ticker-listed by construction
(`universescan.py`), so it's silently always NULL today. Also confirmed
`dashboard_data.json` had genuinely zero currency-denominated fields anywhere — every
number the dashboard shows (P/E, dividend yield %, growth %) is dimensionless by
design. That ruled out "fix a currency bug" as the scope and pointed at the real gap:
Phase C's `market_breakdown()` computes `price`/`market_cap` internally (needed for the
P/E calc) but never passed them through to the dashboard. Built the feature around that
actual gap rather than a guessed one.

**Shipped**, in dependency order (full detail: `docs/PLAN.md` Phase D, ADR-023..026):
1. `engine/sources/fx.py` — Frankfurter (ECB, free, keyless) daily rates, new
   `fx_rates` table (migration 0012), wired into `datapipeline.py`'s daily run.
2. `pipeline.py` reads the latest FX snapshot back into `dashboard_data.json`'s
   `meta.fx`, and embeds `SUPABASE_URL`/`SUPABASE_ANON_KEY` (new `engine/config.py`
   constants, read from `.env`) into `meta.supabase` — the no-build frontend has
   nowhere else to safely get config without hardcoding it into checked-in HTML.
3. `stockvaluation.py`: `_universe()` now selects `currency` (coalesced to `'USD'` —
   see investigation above) and `market_breakdown()`'s per-stock output gained
   `price`/`market_cap`/`currency`/`country` — the investability panel's data.
4. `dashboard/auth.js` (new) — thin `supabase-js` wrapper: magic-link sign-in,
   `user_watchlist` CRUD (migration 0011, written earlier this session but never
   wired to any UI until now). Degrades to `Auth.available() === false` (never
   throws) when Supabase isn't configured or the CDN script didn't load.
5. `dashboard/app.js` — `convertUSD()`/`money()`/`marketCap()` for client-side
   display-currency conversion (never touches a score); a ★ toggle in the market
   drawer wired to `Auth.toggleWatch`; sign-in/sign-out header controls.
6. `index.html` — supabase-js CDN script (loaded synchronously, *not* `defer` —
   first draft used `defer` and would have raced `auth.js`, which runs unde­ferred
   at the bottom of body and executes before a deferred head script does; caught
   before shipping, not in review).
7. `DISCLAIMER.md` — FX rates are indicative/display-only; watchlist data is
   user-generated, not advice, stored by Supabase under its own terms.

**Learned:** the biggest risk on a loosely-specified task list (task names like "Update
dashboard/app.js: currency, investability panel, watchlist star, auth UI" with no
further spec) wasn't the implementation — it was guessing the wrong feature shape.
Reading the actual data contract (`dashboard_data.json`, `market_breakdown()`'s output
dict) before writing any frontend code turned "currency" from an ambiguous word into a
concrete, small, correctly-scoped feature (display-only conversion of two fields that
already existed one function-return away from being shipped).

**Not done, deliberately:** a multi-currency fundamentals pipeline (ADR-023 — the
ratios are dimensionless, re-deriving them per currency would be a no-op); turning the
watchlist into a learning signal / `user_vector` (still P3's unbuilt half — a watchlist
is a saved list today, not personalisation yet). Operator action still needed to
activate in production: add `SUPABASE_URL`/`SUPABASE_ANON_KEY` as GitHub repo secrets
(refresh.yml is already wired to pass them through — no build step to inject client-side
config otherwise).

**Addendum, same day — the investability panel immediately found a real bug.** The
user spotted Comcast (CMCSA) showing an implausible P/E (2.46x) in the just-shipped
panel. Investigated with the tools actually available in this sandbox (Postgres via
Supabase MCP; SEC EDGAR and Tier B's Parquet store were both unreachable — the proxy
blocks `data.sec.gov`, and Tier B only exists in CI): confirmed `market_cap` implies
only ~2.06B CMCSA shares vs. Comcast's real multi-billion count, and found two real
code issues by reading `engine/sources/edgar.py` and cross-checking production data:
(1) **confirmed & fixed** — `filing_rows[accn]` took whichever XBRL fact was iterated
first as the filing's `period_end`/`fiscal_period`, not necessarily the filing's own
primary period (a 10-Q's comparative prior-year figures can be iterated first); proven
via prod query: 3 real CMCSA 10-Qs filed months apart all recorded
`period_end='2024-12-31'`. Fixed to keep the fact with the latest `end` per accession.
(2) **suspected, not fixed** — `shares_outstanding` merges 3 XBRL concepts into one
metric_code with no per-class dedup key; `metric_catalog.json`'s own notes say
multi-class issuers' per-class facts should be summed, but no code does that. Rather
than guess a fix I couldn't verify without live data, added a new quality.py check
(`shares_concept_disagreement`, comparing `raw_tag` variants) to surface this class of
issue going forward, and recorded a `lessons` row (id 807, scope
`quality:shares_concept_disagreement`) with the full investigation so a future session
with real Tier B/EDGAR access can finish the diagnosis without re-deriving it. This is
exactly the Quality-Triage feedback loop (`engine/qualitytriage.py`) working as
designed — the new check will fire on the next ingest, triage will explain root cause
+ propose a follow-up check via LLM, and it'll land in the same `lessons` table
alongside this manual entry.

---

## 2026-07-25 — Weekly rebalance cadence gives the first `significant: true` results; Analyst/Model-Upgrade verified live; Phase C shipped

Three real threads today, all started from direct user follow-ups on
yesterday's work.

**1. "What about the other two agents?"** Manually test-fired `refresh.yml`
(added a push trigger mirroring `backtest.yml`'s, temporarily forced
`--model-upgrade` past its monthly gate) instead of waiting for Monday.
Verified against Postgres directly, not just "the step didn't crash": Analyst
made 24 real successful LLM calls but wrote zero `theses` — legitimate, not a
bug (its own playbook says "no thesis beats a bad one," and 4 ReAct steps is
tight for a genuinely novel task). Model-Upgrade correctly found nothing to
flag (no model/role has 20+ accumulated calls yet — the deterministic gate
working as designed, not a failure). `smart_brief` fell through 2 failing
tiers before succeeding on Groq. One real, boring incident: the run's final
git-commit step failed with a `non-fast-forward` rejection because this
session pushed 3 more commits to the branch while the ~19-minute run had an
already-stale checkout — the Postgres writes (the actual verification target)
were unaffected. Reverted the temporary force once done.

**2. "Why do we need to wait for time to pass?"** — a sharp catch. Recalibration
had been stuck at 9 backtest periods for days; I'd been telling the user to
just wait for more history to accumulate. They asked why we couldn't just
backfill 2 more years. Investigated and confirmed in `engine/sources/prices.py`:
Massive's `403 NOT_AUTHORIZED` floor is a ROLLING entitlement evaluated fresh
against *today's* date on every request — re-requesting older dates today
hits the identical 403 immediately, no workaround exists on the free tier.
Presented three real options (paid tier / finer rebalance cadence / keep
waiting); user chose finer cadence. `REBALANCE_FREQ` went from `"MS"`
(monthly) to `"W-FRI"` (weekly) — same ~9-month window, ~39 periods instead
of 9. Made the real tradeoff (overlapping windows → serially correlated IC
series → the t-stat gate doesn't adjust for it) explicit in the DATA itself
(`significance_caveat` field, `cadence` persisted in `backtest_runs.metrics`),
not just in comments, so a "significant: true" downstream can never be
silently misread as fully rigorous. Documented as ADR-022.

Re-fired `backtest.yml` under the new cadence — real result: **`opportunity_score`
clears `significant: true` at ALL FOUR horizons for the first time**
(t-stats 3.07/8.08/15.39/8.88, mean rank-IC 0.012/0.030/0.044/0.027,
hit-rate up to 100% at 6m). `value_score` clears it at 6m/12m. And — this is
the part worth remembering — **the extra data didn't resolve the growth_score
mystery, it sharpened it**: growth_score now clears `significant: true` at 3m
AND 6m by rank-IC, while its hit-rate is STILL 0% at 6m and 12m. A metric
that's "significantly correlated" while its top-quartile picks lose to its
bottom-quartile picks every single period is exactly what a real signal-
construction bug (not noise) looks like. Flagged as the clearest concrete
next investigation; not chased further this session — today's job was to
unblock the significance gate, not re-litigate growth_score.

**3. "Let's do Phase C changes as well."** Built `stockvaluation.market_breakdown()`
— reuses the (ticker, weight) top-holdings `datasource.py` already fetches
for the index-level growth calc, matches against the EDGAR-tracked stock
universe, scores matches with the same `score_frame()` used everywhere else
(one universe-wide call, sliced per market — not N calls), ranks by
`opportunity_score`. Wired into `pipeline.py` (new `stock_breakdown` payload
key, best-effort/non-fatal) and `dashboard/app.js` (a new "Top stocks within
this market" section in the drill-down drawer). Scratch-tested with synthetic
data and caught a real bug before it shipped: `scored.set_index("ticker")`
silently drops the ticker column from each row's dict (it becomes the index
key instead, not a field) — every breakdown row's `ticker` was coming back
`None`. Fixed with `drop=False`. Coverage will be uneven across markets (only
holdings we've actually EDGAR-ingested show up) — expected given the current
US-heavy universe, not a bug.

**Process note for a future session**: when firing a long-running CI job
(15-20+ min) from this branch, avoid pushing MORE commits to the same branch
while it's in flight if that workflow ends in a `git push` step — it doesn't
break the actual work (Postgres writes succeed independently), but it does
reliably lose the final "commit results back to git" step to a
non-fast-forward rejection. Either batch pushes before firing, or accept the
snapshot-commit loss on genuinely concurrent runs.

---

## 2026-07-24 (later) — Verified Phase B agents produced real output; re-ran backtest, found a real bug in recalibration's counter

Two things closed out today, both started from the user asking "did agents work?"
and "let's get to next steps" — genuine verification led to a genuine finding.

**Agents verified end-to-end, not just "didn't crash."** Queried Postgres directly
(user explicitly authorized this after I'd flagged I couldn't reach the CI artifact
— its download URL is Azure blob storage, blocked by this sandbox's egress policy,
confirmed via a live 403). `model_invocations` showed 100% success (4/4 quality_triage,
4/4 sector_research, 3/3 source_discovery, all `ollamacloud:gpt-oss:120b`).
`taxonomy_changes`/`lessons` had real, substantive content: Quality-Triage's 4 root-
cause diagnoses (one correctly identified that financial-institution filers don't
use a universal `TotalRevenue` XBRL tag), Sector-KPI Research's 20 real KPI proposals
across 4 thin sub-sectors. This closes the loop PR #11/#12 had left open ("scratch-
tested, not live-verified").

**Re-ran `backtest.yml`** (recalibration had flagged `full_rebacktest` twice, 37→58
corrections). Real result: numbers came back nearly IDENTICAL to the 2026-07-22 run
(`opportunity_score` rank-IC 0.008/0.024/0.043/0.032 vs 0.009/0.026/0.042/0.031 —
noise-level difference), window barely moved (+4 days, still 9 periods), still not
significant (`n_periods=9 < 12`), `growth_score`'s 0%-hit-rate anomaly unchanged.

That near-identical result was itself the signal: 58 "material corrections" in 2
days should have moved *something*, and it didn't. Investigated and found a real
bug: `recalibration.py` counts every `taxonomy_changes` row with `kind='catalog'`
as a correction that invalidates the last backtest — but `research.py`'s Sector-KPI
Research agent (daily as of Phase B, was monthly) writes its UNAPPLIED KPI
*proposals* under that same `kind`, indistinguishable from `validate.py`'s actually-
applied catalog fixes. A proposal nobody's reviewed yet cannot have moved a score.
Fixed by giving proposals their own `kind='catalog_proposal'` (`research.py`) —
confirmed via grep that no other code path reads `kind='catalog'`, so this is a
pure precision fix, not a behavior change anywhere else. Quality-Triage
(`kind='quality_check'`) and Model-Upgrade (`kind='model_routing'`) were already
correctly excluded from the count; Sector-KPI Research was the one gap, and it
only became a live problem once its cadence went from monthly to daily.

Lesson for next time: when a "material corrections" counter and a re-run's actual
numeric delta disagree, trust the numbers and go looking in the counter, not the
other way around.

---

## 2026-07-23 (later) — LLM path switched on in production

Right after PR #11 merged, the user gave the explicit go-ahead on the open
decision flagged in that PR: turn the LLM path back on in `refresh.yml`.
Added `OLLAMA_API_KEY`/`GROQ_API_KEY` to the workflow's `env:` (mirroring
`data-pipeline.yml`), dropped `--no-llm`, and added `--agent` (the Analyst
agent now runs every weekly refresh, matching its "per valuation run"
cadence in docs/AGENTS.md) alongside the already-conditional
`--model-upgrade` gate. `cheap_tags`/`smart_brief` — built long ago but dark
in production this whole time — are live now too. Everything still degrades
to the deterministic path if a model tier is ever unavailable; nothing here
is a hard dependency. Next real check: confirm the first live `refresh.yml`
run actually produces a non-fallback `smart_brief` and real `theses` rows.

---

## 2026-07-23 — Phase B: the last 3 agents (Quality-Triage, Model-Upgrade, Analyst)

User said "let's start phase B" after the Phase A hardening wrapped. Researched
first (docs/AGENTS.md, docs/ARCHITECTURE.md's Pillar 1/5 specs, docs/MEMORY.md,
existing agent code — `discover.py`/`research.py` — and the DB schema) before
writing any code, then had a Plan subagent turn that research into a concrete
design, verified its more surprising claims by reading the actual files myself
(all confirmed correct), then built all 3.

**What shipped:** `engine/qualitytriage.py`, `engine/modelupgrade.py`, and a
new `engine/agent/` package (`select.py`/`tools.py`/`react.py`/`reflect.py`/
`agent.py`) plus migration `0010_theses.sql`. Full design rationale lives in
ADR-019/020/021 and docs/PLAN.md's new "Phase B" section — not repeating it
here. Two things worth a future session re-reading before touching this code:

1. **No tool-use API exists anywhere in `engine/llm.py`** — checked both the
   Anthropic and OpenAI-compat branches of `_call()`; neither sends a
   `tools=`/function-calling parameter. The Analyst's ReAct loop is therefore a
   manual JSON-action-per-turn loop (model replies `{"thought","tool","args"}`,
   we dispatch and feed the result back), not a call into a real tool-use
   API. This was a deliberate choice (ADR-020), not an oversight — extending
   `llm.py` to support real tool-use is real scope creep against "build the 3
   agents" and would touch infrastructure every other agent depends on.
2. **`fetch_news` (Google News RSS, no key) is a genuine licensing judgment
   call**, not settled precedent — ADR-003's "redistribute only public-domain
   data" was written about what the public dashboard serves, and I read
   "an LLM transiently reads a few headlines to inform one sentence" as a
   different shape of use. Recorded explicitly as ADR-021 so it's a decision a
   future session (or the user) can revisit on its own terms rather than an
   implicit choice buried in `tools.py`.

**Testing:** no local Postgres was available this session (unlike the
corpactions work, which had one), so verification is scratch-tested against
the no-DB/no-LLM degradation paths every agent in this codebase is held to,
plus the DB-independent pure-Python logic (react loop step budget, JSON-parse-
failure handling, tool dispatch, a duplicate-kwarg-safety check for when the
model hallucinates a protected arg name, and Model-Upgrade's threshold logic
in both directions) via monkeypatched `llm.call`/`modelrouting.scorecard`. All
passing. Real end-to-end verification (actual `theses`/`taxonomy_changes` rows
landing, actual LLM tool selection) is still pending a live CI run against the
real DB and a configured model — flagged as the natural next check once this
merges, not claimed as already proven.

**Left open, flagged to the user rather than decided unilaterally:**
`refresh.yml` (the weekly production refresh) currently runs
`engine.cli refresh --no-cache --no-llm` and doesn't export
`OLLAMA_API_KEY`/`GROQ_API_KEY` at all — so the already-built `cheap_tags`/
`smart_brief` LLM path has been dark in production this whole time, not just
the new agents. Wiring in `--agent`/`--model-upgrade` accomplishes nothing
there until that's turned on. That's a bigger call than "add 3 agents" (it
activates a previously-dormant feature in the weekly cron), so it's a PR-review
question for the user rather than something bundled in silently.

---

## 2026-07-22 (even later) — corpactions-backfill.yml: 4 real CI failures, 4 real fixes

After PR #10 went up, subscribed to its activity and babysat `corpactions-backfill.yml`
through 4 consecutive failures — each one a genuinely different root cause, not the
same bug recurring, which is why each got its own fix rather than a blanket retry:

1. **Postgres catalog race.** The new migration 0009 landed in the same commit as an
   edit to `data-pipeline.yml`, so both workflows' push-triggered runs fired
   simultaneously and both tried `CREATE TABLE IF NOT EXISTS dividends` on the same
   production DB at once — `CREATE TABLE IF NOT EXISTS` is NOT safe under concurrent
   execution; Postgres can still raise `UniqueViolation` on the internal `pg_type`
   catalog entry. Confirmed with a local two-thread reproduction. Fixed:
   `db.apply_migrations()` now treats that specific race (UniqueViolation +
   "already exists" in the message) as success rather than a failure, since the
   loser of the race achieved the same end state as the winner.
2. **Zero progress visibility + too-aggressive pacing.** The next run consumed its
   full 30-minute timeout with NOT ONE LINE of output before being killed.
   `corpactions.py` had no progress logging anywhere, and its default pagination
   pacing (1s/page) was far more aggressive than `prices.py`'s proven-safe 13s/page
   for the same provider/tier — consistent with silent repeated 429 backoffs, though
   without any logging there was no way to actually confirm that from the log alone.
   Fixed: per-page progress prints, pacing matched to 13s, page size raised
   1000→5000 (incorrectly, see #3).
3. **`limit=5000` → 400 Bad Request.** The very next run "succeeded" in under a
   minute — but wrote zero rows. Both dividends and splits fetches 400'd instantly.
   The progress logging from fix #2 is what surfaced this cleanly: Polygon/Massive's
   v3 REFERENCE endpoints (dividends, splits) cap `limit` at 1000, a lower, different
   ceiling than the aggregates/grouped-daily endpoints `prices.py` uses (up to
   50000) — fix #2's own page-size bump had silently broken things. Reverted to
   1000. Also hardened `_get()` to include the response body in raised errors
   (`requests`' default discards it — exactly the detail that would have made this
   diagnosable on the FIRST 400, not after another guess-and-check round), and made
   the CLI exit non-zero when `ingest()` reports fetch errors, so a fully-failed run
   can't report a misleading green checkmark again.
4. **The real one: architecture, not a parameter.** With pacing and limit both
   correct, the next run made clean, steady, error-free progress — 394,000 dividend
   rows across 394 pages at a rock-solid ~13.5s/page — and STILL hit the 90-minute
   timeout mid-fetch, having not even started on splits. Worse: because the old
   design accumulated every page into a Python list and only wrote to Postgres
   ONCE, at the very end, ALL 394,000 already-fetched rows were discarded when the
   timeout cancelled the job. This was the "stop and reconsider the approach"
   moment flagged in my own check-in instructions rather than a 5th blind patch.
   Root cause: the "whole US market" (Massive's reference endpoints have no
   multi-ticker filter, so a bulk query can't ask for less server-side) is vastly
   bigger than our ~3,000-ticker tracked universe, and a full 2-year window was
   simply too much total data to fetch in one CI job at a safe pace. But the 2-year
   window itself was the wrong ask: `stockvaluation.py`'s `dividend_yield` only ever
   needs a TRAILING 12-MONTH window (see `_dividend_features`) — the 2y figure was
   copied from `prices.py`'s precedent (which genuinely needs deep history for
   backtesting) without checking whether corp actions needed the same depth. Fixed:
   shrunk `_FULL_DAYS` 730→400 (~13mo, covers TTM with a buffer — empirically
   roughly half the request volume) and `_INCREMENTAL_DAYS` 400→35 (the daily
   pipeline step needs to be fast, not just eventually-consistent); rewrote
   `_paginated`/`ingest()` to persist PER PAGE via an `on_page` callback instead of
   accumulating and batching at the end — verified with a new interruption-safety
   test (mocks a failure on page 2, confirms page 1's row is already durably in
   Postgres). Idempotent `ON CONFLICT DO NOTHING` means a run that still doesn't
   finish in one sitting isn't wasted — a re-fire makes real forward progress
   instead of repeating the same doomed fetch.

**Lesson for future capacity planning:** before defaulting a new bulk-fetch job's
window to match an existing job's precedent (prices.py's 2y), check whether the
NEW job's actual downstream need is the same depth — it often isn't, and copying
the number without re-deriving it from the actual requirement is how a 4x-larger-
than-necessary fetch volume ends up silently baked into a timeout budget.

---

## 2026-07-22 (later) — Phase A hardening: growth_score confirmed, corp actions shipped, production audit

Picked up "Phase A" (from the roadmap discussion after the first real backtest)
plus an explicit user directive: a thorough hardcoding/dummy-data/dummy-connection
audit ahead of an imminent production launch.

**growth_score anomaly resolved with real numbers.** The earlier backtest run only
persisted the aggregate summary; re-ran `backtest.yml` after teaching
`backtest.py::_persist` to also store per-period detail (`backtest_runs` id=2), then
pulled the 6m growth_score series directly from Postgres. Confirmed: `hit_rate` is
**0% in all 9/9 periods** (not a coarse-statistic artifact as first hypothesized —
top-quartile-by-growth-score names' mean forward return trailed the bottom
quartile's every single time, by up to -29pp in Apr/May 2025), while `rank_ic` (the
full ~2,700-name Spearman correlation) is mildly positive Nov'24–Mar'25 then flips
negative Apr–Jul'25. Two live hypotheses, not distinguished yet: a real growth-trap
effect in this regime, or the documented latest-FY-only (not TTM) fundamentals
caveat. Needs more history/regimes, not chased further with 9 periods.

**Production-readiness audit** (two parallel sub-agents: backend data/sources,
dashboard/CI/config) surfaced real issues, now fixed:
- Dead Stooq adapter was still registered in `adapters.py` and probed daily by the
  ingestion agent, a year after Massive replaced it (ADR-017) — removed + deleted
  the module.
- `SEC_USER_AGENT` silently fell back to a hardcoded placeholder at 3 call sites
  (`edgar.py`, `universescan.py`, `sectoragent/tagging.py`) when unset — exactly
  what SEC's fair-use policy exists to catch. Added `config.sec_user_agent()`,
  raising loudly at call time (found a 4th call site — `sectoragent/tagging.py` —
  only because the local scratch test suite caught the resulting ImportError after
  the first pass; a reminder that "grep for the pattern" isn't the same as
  "run the tests").
- `probe.py`'s quality scorer gave a source that returned zero records (no error)
  hardcoded 60/70 completeness/sanity subscores instead of reflecting the empty
  response — a fully broken adapter scored ~43/100 ("middling") instead of near-
  zero, on the exact score that drives active-adapter selection. Fixed to
  short-circuit to 0 on an empty-but-no-error response.
- 5 one-shot migration/repair CI workflows (cutover, retruncate, activate,
  universe-backfill, universe-validate) all completed their job but still carried
  a `push:` trigger scoped to their own file — any future incidental edit would
  silently re-fire a destructive job (TRUNCATE, full-universe regen). Dropped to
  `workflow_dispatch` only (`price-backfill.yml`/`backtest.yml` keep their push
  trigger — still the only way this session's GitHub integration, no
  `actions:write`, can fire them).
- README/DISCLAIMER/dashboard footer's "no backtest yet" language was true when
  written, false now — updated to the accurate (still honest: not yet
  significant) status.
- `.env.example` didn't document `SEC_USER_AGENT`/`MASSIVE_API_KEY` (both actually
  required) and listed `SUPABASE_URL`/`ANON_KEY`/`SERVICE_ROLE_KEY`/`R2_*`, none of
  which any code in the repo reads — cleaned up.
- Stale "(Stooq)" references in CLAUDE.md (the always-loaded orientation file) and
  3 docs files.
- Still open, not code fixes I can make myself: rotate `OLLAMA_API_KEY`/
  `GROQ_API_KEY` (pasted into chat during initial setup, more pressing now the
  repo is public), and a minor disclosure-marker inconsistency in
  `llm.py::_fallback_tag` vs `_fallback_brief` (rated worth-fixing-not-urgent by
  the audit; deferred in favor of Phase A).

**Corporate actions ingestion shipped (ADR-018)** — the other half of Phase A, and
itself a real hardcoding fix: `stockvaluation.py` shipped with `dividend_yield`
**hardcoded to 0.0 for every single stock**, documented as a known gap. Built
`engine/sources/corpactions.py`: Massive's `/v3/reference/dividends` and
`/v3/reference/splits` are both ticker-optional and date-range filterable
(`.gte`/`.lte` suffixes), so one paginated bulk query per type pulls every
dividend/split across the whole market for a window — same one-call-covers-
everything shape as `prices.py`'s grouped-daily endpoint, not a per-ticker sweep.
New Postgres `dividends`/`splits` tables (migration 0009 — relational, low-volume,
same tier as `filings`, not Tier B). `stockvaluation.py::_dividend_features` now
computes real trailing-12-month dividends-per-share ÷ price, point-in-time
(`ex_dividend_date <= asof`, same no-look-ahead discipline as fundamentals/prices).
Splits are NOT re-applied to prices — `prices.py` already fetches split-adjusted
bars from the same provider, so the `splits` table is an audit trail, not a
derivation source. Wired into the daily pipeline (step 2d) + a new
`corpactions-backfill.yml` for one-time ~2y history (not yet fired this session).

**Side effect: migrations are now self-healing.** While wiring migration 0009,
found that NO CI workflow anywhere calls `db.apply_migrations()` — each of the
first 8 migrations needed someone to remember to run it by hand. Added it as step 0
of `datapipeline.py::run()` (idempotent, tracked in `schema_migrations`).

**Recalibration trigger confirmed wired** (by code review, not a live run):
`recalibration.py` reads the latest `backtest_runs` row — which now exists for
real (2 rows) — and `datapipeline.py` step 6 calls `recalibration.run()` on every
pipeline execution. The `pending_initial` branch ("no backtest yet") is already
behind us; no separate activation step needed.

**Tested:** all new code against the local sandbox Postgres (`tester@127.0.0.1:5445/
giva`) — a synthetic corp-actions scenario (dividend-payer, non-payer, split-only
ticker; an out-of-TTM-window old dividend correctly excluded; an untracked-ticker
row correctly dropped; idempotent re-ingest) end-to-end through
`stockvaluation.score_frame()`, confirming the real (not hardcoded) dividend_yield.
Re-ran the existing backtest/prices/universe scratch suites — all still green (the
universe test's one pre-existing failure reproduces identically on the unmodified
code too, confirmed via `git stash` — local test-DB state pollution in
`_ingest_universe`, not a regression from this session's changes).

---

## 2026-07-22 — FIRST REAL BACKTEST: opportunity_score shows the strongest early signal

`backtest.yml` finally ran clean after two instant failures (0 billable runner-ms
both times — a private-repo GitHub Actions minutes/spending cap, confirmed via a
control-test push to an unrelated, already-working workflow that failed identically).
**The user made the repo public** (unlimited free Actions minutes on public repos),
which fixed it immediately. A real bug was also found and fixed along the way
(`github.event.inputs.*` — the bare `inputs` context is invalid on a push trigger,
commit 36ffbde) but wasn't the actual blocker for this failure; both fixes are
correct and both are now shipped.

**Result** (`backtest_runs` id=1, queried directly from Supabase via MCP since the
GitHub Actions artifact download is blocked by this session's egress policy —
api.github.com direct access and signed-URL artifact downloads are both denied by
design, "do not retry or route around it"): window auto-detected as
**2024-10-20 .. 2025-07-17, 9 monthly rebalance dates** — narrower than the full
~2y price span because the walk-forward loop needs the 12m horizon's forward
return already sitting in Tier B too, which pins the window's end ~12 months
before the latest price date.

| horizon | signal | mean rank-IC | hit-rate | pct positive | t-stat | significant |
|---|---|---|---|---|---|---|
| 1m | opportunity_score | 0.009 | 77.8% | 55.6% | 1.15 | false |
| 1m | value_score | -0.006 | 77.8% | 44.4% | -0.29 | false |
| 3m | opportunity_score | 0.026 | 88.9% | 100% | 3.47 | false |
| 3m | value_score | 0.007 | 88.9% | 55.6% | 0.27 | false |
| 6m | **opportunity_score** | **0.042** | **100%** | **100%** | **5.84** | false |
| 6m | value_score | 0.023 | 100% | 55.6% | 0.91 | false |
| 12m | opportunity_score | 0.031 | 100% | 88.9% | 4.43 | false |
| 12m | value_score | 0.024 | 100% | 88.9% | 2.37 | false |

`opportunity_score` (the combined GARP score) is the standout across every single
horizon — positive rank-IC and improving hit-rate at every step, t-stats up to
5.84. **None are marked `significant`**, but not because the signal is weak: the
gate requires `n_periods >= 12`, and this maiden run only has 9 (the t-stat
threshold |t|>=2 is otherwise cleared comfortably at 3m/6m/12m). Read this as a
genuinely encouraging first look, not yet statistically proven — exactly the
"real data exposes what synthetic can't" moment this whole multi-week effort was
for, except this time the surprise is a promising signal rather than a bug.

`value_score` moves the same direction, weaker. `growth_score` and
`momentum_score` show no real signal; `growth_score` has an odd split — small
positive mean rank-IC alongside **0% hit-rate** at 6m and 12m — flagged as
unexplained, not investigated further this session (could be a very small
top/bottom-quartile bin size at n=9 periods producing noisy hit-rate, or
something more structural; worth a look once more periods accumulate).

**Also learned:** this session's sandboxed network cannot reach api.github.com
directly or download GitHub Actions artifacts (signed Azure blob URLs 403 at the
proxy) — by design, per the agent-proxy policy ("403/407: do not retry or route
around it, report the blocked host"). When CI produces a result that needs
pulling out of GitHub and Postgres has it too, query Postgres directly (Supabase
MCP) instead of fighting the artifact download.

**Status:** the critical path from "Massive adapter built" to "first real
backtest" is done. Recalibration should activate on the next daily pipeline run
now that `backtest_runs` has a real row — worth confirming on the next health
check. Next: corp actions (dividends/splits), the Quality-Triage agent, and
surfacing bottom-up rankings in the dashboard.

---

## 2026-07-20 (cont'd) — backtest.yml blocked: GitHub Actions capacity, not code

After the real backfill landed (1,420,695 rows), fired `backtest.yml` — it
failed at startup in 3 seconds, 0 billable runner-ms (no runner ever
assigned). First hypothesis: the run step referenced the bare `inputs`
context, valid only for `workflow_dispatch`, but this fires via `push`.
Fixed to use `github.event.inputs.*` instead — but the re-fire failed
**identically**. A control-test push to `price-validate.yml` (which had
fired successfully at 12:59 UTC) *also* failed the same way at 16:00 UTC.
All 10 workflows still show `state: active` (not disabled at the
definition level).

**Conclusion: this isn't a code/YAML issue.** Something blocked ALL new
workflow runs on this repo starting between 15:17 UTC (backfill completion)
and 15:53 UTC (first backtest fire) — most likely an Actions minutes quota
or spending-limit cap reached, tripped by the ~113-minute backfill job
plus the day's other runs. I have no billing/admin access to confirm or
fix this — **the user needs to check repo/org Settings → Billing and
plans → Actions** (spending limit or included-minutes usage) and either
wait for reset or raise the limit. The `github.event.inputs.*` fix stays
in `backtest.yml` regardless — it's a real, independent correctness fix,
just not what's blocking this specific failure.

**Status:** price data is safely landed (1,420,695 rows, real). The first
real backtest is one `backtest.yml` re-fire away once Actions capacity is
restored — no further code changes needed on this end.

---

## 2026-07-20 — MASSIVE_API_KEY added: first real-network run finds and fixes a real bug

User added the `MASSIVE_API_KEY` repo secret. Fired the chain: `price-validate.yml`
passed cleanly first try — 30/30 validation-batch coverage, ETF proxies (SPY/EWJ/EWG/
IXN/VT) confirmed present in grouped-daily, ~22 months of history entitled on the free
tier (3y/6y probes correctly 403 `NOT_AUTHORIZED`). Then `price-backfill.yml` completed
in under a minute with `written: 0` — clearly wrong for a ~105-minute backfill.

**Root cause:** `bulk_ingest`'s full-rebuild fresh start set `walk_from = date.today()`,
and `_weekdays_backward()` yields the start date itself first. Today's trading session
isn't complete when CI runs (pre-/mid-market), so grouped-daily has no data for it yet —
Massive returns a 403 that the code blanket-maps to `NotEntitled`, indistinguishable from
a genuine beyond-entitlement error. That made "today" a false floor before a single valid
day was ever tried, even though 2026-07-16 and 2024-09-27 had both just been proven to
work via validate. The incremental path had the same latent issue (window also ended at
`date.today()`), plus `fetch_day_into` had no catch-all for `NotEntitled` — a bad day
would have crashed daily ingestion uncaught rather than degrading gracefully.

**Fix:** `_last_complete_trading_day()` excludes today from both walks; hardened
`fetch_day_into`. The existing mock (`fake_get_full`) always returned valid data for
"today," which is precisely why this was untestable synthetically — real validation
against the live API caught something the sandbox structurally couldn't. Added two
regression scenarios (mid-window error doesn't crash; today-403 doesn't floor at day
zero) — this is the argument for why STATUS.md flagged "not yet run against real
market data" as a real risk, not a formality. All 12 prices.py scenarios plus
stockvaluation/backtest suites verified green (stood up a local Postgres 16 +
pgvector in-session to actually run the DB-backed scratch suite, since the DB
container from earlier sessions doesn't persist).

Re-fired `price-backfill.yml` with the fix. **Next: monitor to completion, then fire
`backtest.yml` for the first real rank-IC/hit-rate report.**

---

## 2026-07-14 — Massive adapter built (ADR-017): date-driven prices, gated on the key

**Decision context:** the user set the end-state directive (product is done only when
ALL agents are built — now in CLAUDE.md) and chose Massive (ex-Polygon.io) over
Tiingo. Verified against Massive's official client source + doc snapshots before
building: `api.massive.com`, Bearer auth, env convention literally `MASSIVE_API_KEY`,
grouped-daily = whole market per call, free tier = 5 req/min + 2y history, 429 on
limit, raw-redistribution needs a business plan (derived-data clause: human review
flagged). Full ADR-017.

**Built (engine/sources/prices.py rewritten):** ingestion is now DATE-driven —
grouped-daily gives 1 call/day operation and a ~105-min 2y backfill. Resumable full
rebuild (cursor persisted in `<store>/prices_meta.json` after EVERY day — min(date)
alone would never advance past zero-row holidays), capped incremental (30d max, 7d
on empty store, so the daily pipeline can't wander into backfill costs), per-ticker
split re-base path kept, 429 Retry-After (floored 60s), history floor detected
empirically (403 OR 5 consecutive empty weekdays — no US market week is all
holidays). ET-timezone date conversion for per-ticker bars (ms epochs are
ET-midnight-anchored; naive UTC conversion lands on the wrong calendar day).
9 mocked scenarios all pass; stockvaluation/backtest/tierb suites unaffected.

**CI:** price-validate.yml now asserts grouped coverage (≥25/30 batch tickers),
**SPY/ETF presence** (ETF-in-market=stocks is strongly indicated but not verbatim-
documented — we assert instead of assume), and probes the key's real history depth.
price-backfill.yml runs the resumable rebuild with --max-minutes 300. Everything
fails fast and loud if the `MASSIVE_API_KEY` secret is missing — the user adds it on
their own schedule; nothing else blocks.

## 2026-07-09 — Stooq is bot-walled from CI; two production days lost to the unmerged hydrate fix

**Stooq blocker:** `price-validate.yml` (30 known-good tickers) failed twice — first
a trivial import bug (fixed), then genuinely: every single request got back an
identical 796-byte "This site requires JavaScript to verify your browser" page,
HTTP 200, for all 30 tickers uniformly. Added `PRICES_DEBUG=1` (prints status/
headers/body-head per request — the only way to see this, since the dev sandbox
has no outbound network at all right now) to confirm it's a real anti-bot wall
against GitHub Actions' IPs, not a URL/parsing bug in our adapter. This is a hard
blocker for Stooq's per-ticker CSV endpoint from CI — not something worth trying
to route around (that's evasion territory, not a bug fix). ADR-016's Stooq choice
needs revisiting: either a keyed free-tier source (Tiingo was the pre-blessed
fallback in STATUS.md/ARCHITECTURE.md) or another keyless option — needs the
user's call since provisioning a key is their action, not something I can do.

**The other cost of holding PR #8 open:** the daily main-branch pipeline failed for
a SECOND consecutive day (2026-07-09, same "Tier B store missing" error as
2026-07-08) because the hydrate fix (commit d0cf8b9) was sitting unmerged in PR #8
while I held it back waiting on the backtest work to validate. The fix itself was
independently proven working (its own dev-branch verification run succeeded same
day it was written) — the cost was pure process, not a code problem. Lesson:
holding an open PR to sequence a risky follow-on change has a real cost if the PR
also contains an unrelated, already-verified production fix — split them, or merge
the safe part immediately instead of bundling. Merged PR #8 as soon as this became
visible; the backtest/valuation/prices code riding along is safe on main (additive,
gated on `tierb.enabled()`, and its own CI workflows only trigger on the feature
branch's own path, never main).

## 2026-07-08 (later) — prices, stock valuation, and the backtest harness built (ADR-016)

**User direction:** "let's get to backtesting" — the critical path item since Phase 1
completed. Built all three pieces in one session: prices, stock-level scoring, and
the walk-forward backtest.

**Built**
- **Prices in Tier B** — a second Parquet dataset (`security_id, date` PK, no
  restatement vintage). Generalized `tierb.py`'s base/delta write helpers to take a
  dataset dir + partition expression instead of duplicating them (the module's own
  docstring already anticipated "prices next"). `engine/sources/prices.py`: Stooq
  (free, keyless — every security already trades under a US ticker, so one adapter
  covers the whole universe with the uniform `TICKER.US` symbol format), daily
  incremental (anti-join append) + full/split-safe refresh (delete a ticker's
  history, then re-fetch — bounded memory throughout, never holds the whole store
  in Python, same discipline as the EDGAR OOM fix).
- **Stock-level valuation** (`engine/stockvaluation.py`) — point-in-time pe/pb/ps/
  pcf from `tierb.metrics_asof` + prices, trailing YoY growth (FY-only for flow
  metrics so a raw quarterly figure can't masquerade as annual; latest-available for
  balance-sheet snapshots), momentum/mean-reversion from price history. Hands off to
  the SAME `engine.metrics.compute()` the index product uses — one scoring formula,
  not two to keep in sync — peer-grouped by sector instead of country/style.
- **The backtest** (`engine/backtest.py`) — monthly walk-forward, no look-ahead
  (`metrics_asof(t)` + prices ≤ t), fixed-horizon (1/3/6/12m) forward returns via a
  bounded as-of price match, rank-IC + hit-rate + decile spread per signal, an
  IC-population guard and a t-stat significance gate. Persists to the `backtest_runs`
  table that's existed since ADR-005/migration 0005 — recalibration.py already reads
  it, so the trigger activates the moment a real run lands.
- CI: `price-validate.yml` (30 known-good tickers — the first REAL network test of
  the Stooq adapter, since the dev sandbox has no outbound access at all right now)
  gates `price-backfill.yml` (full-universe, multi-hour) before it fires;
  `backtest.yml` runs once price history exists. Daily pipeline gained a price
  step (step 2c) — cheap incremental, rides the monthly full-sweep flag for splits.

**Learned**
- `pandas.Series.add(other, fill_value=0.0)` rescues a genuinely-NaN VALUE in one
  operand (not just index-alignment gaps) — confirmed before trusting it: a stock
  with one missing valuation factor (e.g. no P/E because it's unprofitable) gets
  neutral-0 for that factor, not a NaN-poisoned whole score. This is what let
  `stockvaluation.py` reuse `metrics.compute()` unchanged at much sparser stock-level
  breadth than the index-level aggregates it was written for.
- The dev sandbox's outbound network went down mid-session (confirmed via the agent
  proxy status — even `sec.gov`, reachable all session until then, started 403ing).
  Everything price/backtest-related was built and verified with SYNTHETIC data
  instead — including an end-to-end test with an ENGINEERED signal (fundamental
  growth → forward price drift) that the backtest harness correctly recovered
  (mean rank-IC 0.8–0.95) and correctly refused to call "significant" despite huge
  t-stats when too few rebalance periods existed. Real-network validation is
  necessarily a CI-only next step (`price-validate.yml`), same as the Stooq/EDGAR
  URL-format uncertainties earlier in the project were resolved by iterating in CI.

**Open / next:** run `price-validate.yml`, then the full backfill, then the first
real backtest. Known, documented gaps: no survivorship control, no transaction
costs, no benchmark Sharpe, latest-FY (not TTM) multiples, no per-stock forward
growth, no dividend yield — all in PLAN.md.

## 2026-07-08 — refill repaired: Postgres 909 MB → 29 MB; two more failure modes closed

The re-truncate landed on run 4. The gate's journey taught two lessons:

- **Runs 1–2:** the superset gate refused — 4,691 "Postgres-only" rows that
  `export --incremental` could not close ("0 new rows"). They were **same-PK
  variants**, not missing data: both stores keep one row per PK
  (first-write-wins), but Tier B's base holds the June point-in-time capture
  while the refill held July's refetch (net_income ×2,153,
  cash_and_investments ×2,075, total_revenue ×292 … — in-place EDGAR
  revisions between fetches). Keeping the earlier capture IS the
  point-in-time semantics. `cutover` now separates the two cases: missing
  PKs still refuse; variants are archived to `<store>/pg_variants/` (carried
  by the bundle — nothing discarded) and the truncate proceeds.
- **Run 3:** hung 60 minutes on a dead pooler socket mid-stream —
  `pg_stat_activity` showed NO runner connection while the client blocked
  forever. `db.connect()` now sets TCP keepalives (+30s connect_timeout):
  dead peers raise in ~2 min instead of silently burning a job timeout.

End state: `fundamental_metrics` empty (32 kB), **database 29 MB** (was 909);
Tier B sole store at **3,527,837 rows / 21.3 MB**; bundle published as the
`tierb-store` release asset (durable hydration for `tierbsync pull`,
refreshed monthly by the pipeline).

## 2026-07-07 (later) — the refill incident: Postgres grew back to 3.5M rows

The post-cutover backfill quietly REFILLED `fundamental_metrics` (~900 MB, over the
Supabase cap). Chain: a CI cache miss dropped the Tier B store → `tierb.enabled()`
false → ingestion had no writer, and the "is Postgres empty?" check defaulted to
dual-write → ~444k rows landed in the truncated table → the NEXT run saw a
non-empty table, concluded "pre-cutover", and dual-wrote all 3.07M. Tier B itself
was fine (3,527,837 rows — a verified superset of the refill).

**Fixes** (all tested against scratch PG):
- `edgar.ingest_tickers` now ABORTS loudly when the store is missing AND Postgres
  is empty — the post-cutover cache-miss case must hydrate (`tierbsync pull`),
  never silently re-inflate Postgres.
- `tierbsync cutover` gate is now **superset** (every PG row ∈ Tier B), not full
  equality — Tier B legitimately holds more after partial runs, and equality
  would have blocked the repair.
- `tierb-retruncate.yml` one-shot: restore newest store → superset-gated cutover
  → publish the bundle as a **GitHub release asset** (`tierb-store` tag). The
  daily pipeline refreshes that asset on the monthly sweep — `tierbsync pull`
  now has a hydration source that survives cache eviction (the root cause).

Lesson: a data-detected mode switch (empty table = post-cutover) needs BOTH sides
guarded — the detector was fine, but the fallback when its co-input (the store)
vanished re-created the old mode. Fail loudly when state inputs disappear.

## 2026-07-07 — cutover executed; universe 501 → 2,983; the OOM saga

**Cutover (07:06 UTC):** all verify gates passed against production, store bundled
(90-day artifact), `fundamental_metrics` truncated. Postgres ~20 MB (ops/dashboard
only); Tier B is the sole metric store. Ingestion self-detects via the empty table.

**Universe:** US top-2,500 (public float, median-over-9-frames + size-proxy
cross-check) + foreign discovery finalized at **inclusion = files 20-F/40-F + has a
US ticker** (285 auto + 198 curated across 26+ markets: China 63, Israel 59, UK 49…).
Two discovery iterations were needed: USD-only frames kept just the USD-reporting
cohort (80), and even multi-currency frames proved SPARSE for IFRS filers — frames
sizing is ordering-only now.

**The OOM saga:** backfill runners died twice at ~40 min with "runner received a
shutdown signal". Root cause: `edgar._facts_cache` retains every companyfacts JSON
(1–10 MB each) — fine at 501 companies, OOM at ~700 of 3,300. Fix: `cache=False` in
bulk ingest (the cache serves only the adapter's repeated samples) + progress lines.
Lesson: module-level caches that survive a 500-item workload are still time bombs at
6× scale; and "runner shutdown signal" in Actions is the OOM signature, not infra flake.

**Still open:** transient quality collapse (0/100, no_fundamentals errors) until the
backfill completes — securities rows persisted from killed runs while their metric
rows died with the runner. Self-heals on the next successful sweep.

## 2026-07-06 (evening) — storage inversion + real scale (ADR-015)

**User direction:** much more than 1,200 companies; Postgres only for dashboard-facing
state; ETF proxies stay the priority signal (baskets later where no ETF exists).

**Built**
- **Immediate cutover (user-approved):** `tierbsync cutover` — verify gates must pass,
  bundle archived, then `truncate fundamental_metrics`. Ingestion **self-detects** the
  empty table and writes metrics Tier-B-only (the truncate IS the switch; no flag).
- **`discover-foreign`** (universescan): all 20-F/40-F filers from EDGAR's form
  indexes (the exact FPI definition), assets-ranked via us-gaap + ifrs-full instant
  frames, business-address country classification (Cayman-inc → China solved),
  ≥$100M assets, ≤1,000/market for the 30 target markets. Curated list becomes an
  override. `us_target` → 2,500.
- **Index universe 94 → 132:** global sectors (IXN/IXJ/…), US industries (IGV/KRE/
  ITB/…), factor styles incl. international (VLUE/SCHD/COWZ/EFV/IQLT/…), regions.
- **`tierb-cutover.yml`** one-shot: verify → archive → truncate → expand-us →
  discover-foreign → full backfill (multi-hour) → coverage + quality → compact/bundle.
- Full sweep cadence weekly → **monthly** (first Sunday); dailies stay incremental.

**Learned**
- The dual-write window and the scale-up are mutually exclusive: 23M rows ≈ 6 GB in
  Postgres vs ~150 MB in Parquet — the cutover had to come first, and the 6 live
  validation runs earlier today stood in for the proving window.

## 2026-07-06 (later) — global universe expansion built, gated on cutover

**Built** (ADR-014)
- **Universe as committed data** — `engine/sources/universe_stocks.json`: 198 curated
  SEC-filer (20-F/40-F) stocks across the top-10 markets of Europe, Asia, and the rest
  of the world (with honest per-market coverage gaps documented), plus `stocks_us`
  generated by `engine/universescan.py expand-us` (top ~1,000 by `dei:EntityPublicFloat`
  via the XBRL frames API). The pipeline reconciles the DB to the file — the old 501
  lived only in the DB.
- **IFRS canonical mappings** in `catalog._CANONICAL` (`Revenue`, `ProfitLoss`,
  `CashFlowsFromUsedInOperatingActivities`, …) so 20-F foreign filers resolve the same
  core metric_codes — quality checks and scoring work unchanged.
- **Incremental daily ingestion** — EDGAR's daily index filters the universe to
  companies that actually filed recently (+ new seed tickers); Sunday runs full-sweep.
  Keeps CI minutes flat while the universe grows ~2.5×. `edgar.ingest_tickers` now
  takes `country_by_ticker` (was hard-coded 'United States').
- **Expansion gate:** while Postgres still dual-writes (pre-cutover), only the
  30-company cross-region validation batch ingests (ADR-011) — the full expansion
  would blow the Supabase 500 MB cap. It joins automatically post-cutover.
- `universe-validate.yml` (one-shot CI): generates stocks_us, ingests the validation
  batch, prints per-market core-metric coverage + quality score.

**Gate A also passed today** (see below): 1,469,371 rows verified, store 6.6 MB.

## 2026-07-06 — Tier B built (Parquet + DuckDB), dormant until export

**Built**
- **`engine/tierb.py`** — the Tier-B access layer (mirror of `db.py`): in-memory DuckDB
  over `data/tierb/` Parquet with a PK-dedupe view (base + delta), `append_metrics()`
  (anti-join ≙ ON CONFLICT DO NOTHING), `delete_metric_code()` (atomic rewrite-and-swap),
  and **`metrics_asof()`** — the no-look-ahead point-in-time API the backtest will use.
- **`engine/tierbsync.py`** — export (full/incremental) / verify / compact / bundle /
  pull. Verify = Gate A: row counts, bidirectional set equality, AAPL net_income
  vintage identity, no-look-ahead behaviour on a real restatement.
- **Call sites wired, data-gated:** everything switches on `tierb.have_tierb()` — until
  the store exists, zero behaviour change. Once exported: EDGAR ingestion dual-writes,
  the pipeline reconciles (incremental export step 2b), quality/validate/recalibration
  read DuckDB (`quality_report.json` gains `"metrics_engine"`), suspect purges hit both
  stores. CI: daily workflow caches `data/tierb`, weekly workflow compacts + uploads a
  90-day bundle artifact.
- ADR-013 records the design (psycopg streaming, filings stay in Postgres, gated cutover).

**Learned / fixed**
- The DuckDB postgres extension is a **runtime download** — it failed behind the cloud
  session's egress policy (403). Switched to streaming via psycopg (already a dep):
  more portable, no moving parts, and lets incremental sync pull only rows past the
  `ingested_at` high-water mark (kind to Supabase free-tier egress).
- Tested end-to-end against a scratch Postgres 16: export → verify (all gates) →
  incremental (exact, idempotent) → compact → re-verify → bundle → pull; quality/
  validate produce **identical issues and verdicts on both engines** (Gate B rehearsal,
  every check exercised); dual-write adds identical row counts to both stores; the
  full-export refusal guard blocks the post-cutover data-loss scenario.
- `value` is a reserved-ish token in DuckDB — quote it as an alias.
- An adversarial multi-angle review before merge caught real gaps: a falsy-zero skip
  in the source-disagreement check (fixed in BOTH engines), an incremental-sync window
  that could permanently orphan rows missed by a failed dual-write (now self-heals on
  count drift), and silent Postgres fallbacks that could mask a broken store for the
  whole proving window (now one `tierb.enabled()` gate + count-parity guards that warn
  and fall back only when Tier B is genuinely behind).

**Open / next**
- **Activate**: run `tierbsync export` + `verify` with the real `DATABASE_URL` (this
  session had no keys), confirm quality stays 99/100 on `metrics_engine: tierb`,
  watch a ~1-week dual-write window, then cut over (pg_dump archive → Tier-B-only
  writes → truncate `fundamental_metrics` → DB ~20 MB).
- Then prices (Tiingo, into Tier B) → stock-level valuation → backtest.
- Still open: rotate `OLLAMA_API_KEY`/`GROQ_API_KEY`; bank revenue composition; FDXF.

## 2026-06-27 — providers, waterfall, memory, full ingestion, cloud handoff

**Built**
- **Waterfall LLM router** (`engine/llm.py`): per-role provider chains, cooldowns on
  429/error, degrades to deterministic text. Model-specific learning (`model_scorecard`,
  `model_profiles`, migration 0006). Shared model-agnostic playbooks in `engine/context/`.
- **3-tier semantic memory** (`engine/memory.py`, migrations 0007–0008): capture →
  consolidate → verify/decay → promote; pgvector retrieval (3 graceful modes);
  `belief_at()` for point-in-time. Wired into agents + the pipeline.
- **Providers keyed:** Ollama Cloud (`ollamacloud:gpt-oss:120b`, tier-1) + Groq
  (`llama-3.3-70b-versatile`, fallback), both in `.env` + GitHub secrets + CI.
- **Full universe ingested:** 501 large-caps, **1.45M point-in-time metric rows**, 31k
  filings.
- **Cloud/mobile handoff:** refreshed `docs/STATUS.md`, added `CLAUDE.md` (auto-loads),
  this journal + `docs/DECISIONS.md`.

**Learned / fixed**
- 🐛 **Apple had no earnings** — derived/ratio metrics stole raw XBRL concepts via first-wins
  mapping. Fixed with `catalog._CANONICAL` (ADR-010). Validate-before-scale (ADR-011) caught it.
- Data-quality checks were over-sensitive and the score didn't scale: negative revenue is
  *real* for insurers (AIG 2008), earnings/CF/equity legitimately swing/flip. Rate-based
  scoring + scale-tuned checks → **99/100** across 501 companies (ADR-009).
- `gpt-oss` is a reasoning model — small token budgets got consumed before output; raised
  agent budgets to 1500 and added an empty-completion fall-through.
- Storage at 501 stocks = 387 MB (near Supabase's 500 MB free cap) → decided on Tier B
  (Parquet/DuckDB) over a bigger DB (ADR-012).
- Agents proposed genuinely useful license-clean sources for the non-US expansion: FRED,
  ECB, UK Companies House, EU ESEF, Canada SEDAR, ASX — recorded as leads + lessons.

**Open / next**
- **Build Tier B** (Parquet + DuckDB, local first) — move `fundamental_metrics` out of
  Postgres, then **prices → stock-level valuation → backtest** (the critical path).
- Rotate `OLLAMA_API_KEY` + `GROQ_API_KEY` (pasted in chat during setup).
- `ollama pull nomic-embed-text` to enable semantic (vs lexical) memory retrieval.
- Sector-aware bank revenue (GS/TFC/SYF); re-ingest failed company FDXF.

## 2026-06-26 — Phase 1 foundation

Index-level product live on Vercel; cloud Postgres as source of truth; SEC EDGAR
stock-level ingestion designed (point-in-time, sector-aware 110-KPI catalog); jobs-vs-agents
architecture and the sequenced data pipeline established. See `docs/STATUS.md` history.
