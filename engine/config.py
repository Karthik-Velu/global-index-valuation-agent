"""Central configuration: paths, model routing, and scoring weights.

Everything tunable lives here so the "intelligent" behaviour (model choice) and
the "non-intelligent" behaviour (scoring math) are both transparent and cheap to
adjust. The market-feedback loop can rewrite SCORE_WEIGHTS over time.
"""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # dotenv is optional
    pass

# --- Paths -----------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "agent.db"
# Single JSON contract the dashboard reads. Engine writes, frontend consumes.
DASHBOARD_JSON = DATA_DIR / "dashboard_data.json"

# --- Model routing (provider-agnostic, WATERFALL) -------------------------
# model_id = "scheme:model" — scheme in: ollama | openrouter | groq | deepseek |
# zai/glm | anthropic. Each ROLE has an ordered CHAIN of models: tier 1 is tried
# first, and on rate-limit / auth / server error the router falls through to the
# next tier (engine/llm.py). Models without a key/endpoint are skipped silently, so
# the chain "just works" with whatever you've configured — down to $0 local Ollama.
#
# Reorder or swap tiers by setting MODEL_<ROLE>_CHAIN in .env to a comma-separated
# list, e.g.  MODEL_AGENT_CHAIN="groq:llama-3.3-70b-versatile, ollama:qwen2.5"
# A single MODEL_<ROLE> (back-compat) is honored as tier 1 if set.
_cheap_env = os.getenv("MODEL_CHEAP")
_smart_env = os.getenv("MODEL_SMART")
_agent_env = os.getenv("MODEL_AGENT")
MODEL_CHEAP = _cheap_env or "ollama:qwen2.5"
MODEL_SMART = _smart_env or "anthropic:claude-opus-4-8"
MODEL_AGENT = _agent_env or MODEL_CHEAP

# Default waterfalls (best/most-capable first). Unavailable tiers are skipped.
# `ollamacloud:` = Ollama Cloud hosted (needs OLLAMA_API_KEY); `ollama:` = local daemon.
_AGENT_FALLBACKS = [
    "groq:openai/gpt-oss-120b",                       # Groq free tier — same gpt-oss-120b, fast
    "ollamacloud:gpt-oss:120b",                       # Ollama Cloud — needs usage credits since Nov 2026 (402)
    "openrouter:deepseek/deepseek-chat-v3-0324:free", # OpenRouter free (only if OPENROUTER_API_KEY)
    "ollama:qwen2.5",                                 # local, offline, $0
]
# Retired by their providers, so dropped (2026-12-11): groq:llama-3.3-70b-versatile
# (Groq shut it down 2026-08-16, now HTTP 404) and ollamacloud:deepseek-v3.2 (Ollama
# retired it 2026-07-15, now HTTP 410). See docs/JOURNAL.md, 2026-12-11.
_CHEAP_FALLBACKS = [
    "groq:openai/gpt-oss-20b",                        # Groq free tier — light/fast
    "groq:openai/gpt-oss-120b",
    "ollamacloud:gpt-oss:20b",                        # Ollama Cloud — needs usage credits
    "openrouter:meta-llama/llama-3.3-70b-instruct:free",
    "ollama:qwen2.5",
]
_SMART_FALLBACKS = [
    "anthropic:claude-opus-4-8",                      # frontier for the rare weekly synthesis
    "groq:openai/gpt-oss-120b",
    "ollamacloud:gpt-oss:120b",
]
# The Builder agent (engine/builder.py) writes real code, so it wants a
# coding-specialised model — but deliberately NOT a frontier one. Owner decision
# (2026-08-01): "claude code would be costly — let's use some other cheaper
# chinese model that is good for coding." These are the open Chinese coding
# models already reachable through providers we hold keys for, strongest first.
# Every one is orders of magnitude cheaper than a frontier model, and the whole
# chain degrades to $0 local Ollama. See ADR-028.
_CODER_FALLBACKS = [
    "ollamacloud:qwen3-coder:480b",   # Qwen3-Coder — Apache-2.0, purpose-built for code
    "ollamacloud:glm-4.6",            # Z.ai GLM — strong on multi-file edits
    "ollamacloud:deepseek-v3.1",      # DeepSeek — cheap, strong general coder
    "ollamacloud:gpt-oss:120b",       # proven-reliable tier in this deployment (95/95 for analyst)
    "groq:moonshotai/kimi-k2-instruct",
    "openrouter:qwen/qwen3-coder:free",
    "ollama:qwen2.5-coder",           # local, offline, $0
]


def _dedupe(seq):
    seen, out = set(), []
    for x in seq:
        x = (x or "").strip()
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _chain(env_name, default):
    raw = os.getenv(env_name, "").strip()
    if raw:
        return _dedupe(raw.split(","))
    return _dedupe(default)


MODEL_AGENT_CHAIN = _chain("MODEL_AGENT_CHAIN", ([_agent_env] if _agent_env else []) + _AGENT_FALLBACKS)
MODEL_CHEAP_CHAIN = _chain("MODEL_CHEAP_CHAIN", ([_cheap_env] if _cheap_env else []) + _CHEAP_FALLBACKS)
MODEL_SMART_CHAIN = _chain("MODEL_SMART_CHAIN", ([_smart_env] if _smart_env else []) + _SMART_FALLBACKS)
MODEL_CODER_CHAIN = _chain("MODEL_CODER_CHAIN", ([os.getenv("MODEL_CODER")] if os.getenv("MODEL_CODER") else []) + _CODER_FALLBACKS)

# Let the learned scorecard reorder a role's chain by reliability. Off by default
# so your explicit tier order stays authoritative; flip on once metrics accumulate.
ADAPTIVE_ROUTING = os.getenv("ADAPTIVE_ROUTING", "false").lower() in ("1", "true", "yes", "on")

# Embedding model for semantic memory retrieval (engine/memory.py). Free + local by
# default; dim must match migration 0008 (nomic-embed-text = 768). No model -> memory
# retrieval degrades to lexical + scope/recency (still works).
MODEL_EMBED = os.getenv("MODEL_EMBED", "ollama:nomic-embed-text")
EMBED_DIM = int(os.getenv("EMBED_DIM", "768"))

# Semantic-memory lifecycle thresholds (engine/memory.py).
MEM_ACTIVATE_EVIDENCE = int(os.getenv("MEM_ACTIVATE_EVIDENCE", "2"))   # candidate->active
MEM_ACTIVATE_CONF = float(os.getenv("MEM_ACTIVATE_CONF", "0.60"))
MEM_PROMOTE_CONF = float(os.getenv("MEM_PROMOTE_CONF", "0.85"))        # active->promote (curate to .md)
MEM_RETIRE_CONF = float(os.getenv("MEM_RETIRE_CONF", "0.20"))          # below this -> retired
MEM_DECAY_HALFLIFE_DAYS = float(os.getenv("MEM_DECAY_HALFLIFE_DAYS", "180"))  # confidence decay

# Provider credentials / endpoints (only the ones you use need to be set).
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
ZAI_API_KEY = os.getenv("ZAI_API_KEY", "").strip()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "").strip()  # set for Ollama Cloud (remote endpoint)

# --- Supabase (client-side) — Phase D auth + per-user watchlist ---
# The anon/publishable key is DESIGNED to be public — it's an RLS-scoped client
# key, not a secret (supabase.com/docs/guides/api/api-keys); DATABASE_URL above
# stays the only credential that must never leave the server. Embedded into
# dashboard_data.json's meta so the no-build static frontend (dashboard/auth.js)
# can init supabase-js without a value hardcoded into checked-in HTML. Both
# empty -> the frontend hides the auth/watchlist UI and degrades to the existing
# anonymous localStorage-only pin/dismiss flow.
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "").strip()


def sec_user_agent() -> str:
    """SEC EDGAR's fair-use policy requires a descriptive User-Agent identifying
    the requester (app name + contact) — see sec.gov/os/webmaster-faq#developers.
    No placeholder default: an impersonal fallback is exactly what SEC's policy
    is meant to catch, and silently sending one risks a block that only shows up
    as mysterious EDGAR failures later. Raises loudly, at call time, so ingestion
    fails fast with a clear fix instead of degrading quietly."""
    ua = os.getenv("SEC_USER_AGENT", "").strip()
    if not ua:
        raise RuntimeError(
            "SEC_USER_AGENT is not set — SEC EDGAR requires a descriptive "
            "User-Agent (format: 'app-name contact-email', e.g. "
            "'global-index-valuation-agent you@example.com'). Add it as a "
            "GitHub Actions secret/env var before calling SEC EDGAR.")
    return ua

# --- Scoring weights -------------------------------------------------------
# Value (cheapness) is a blend of yield-style metrics. Higher yield = cheaper.
# Weights are normalised internally, so relative magnitude is what matters.
VALUE_WEIGHTS = {
    "earnings_yield": 0.40,  # E/P  — primary cheapness signal
    "book_yield": 0.20,      # B/P
    "sales_yield": 0.15,     # S/P
    "cashflow_yield": 0.10,  # CF/P
    "dividend_yield": 0.15,  # cash returned to holders
}

# Opportunity (true GARP): cheap AND growing in fundamentals, not overheated.
# `growth` is real revenue/earnings growth of the index's top holdings (+ forward
# analyst estimates), NOT price momentum. Momentum is demoted to confirmation only.
OPPORTUNITY_WEIGHTS = {
    "value": 0.40,         # being cheap (#3)
    "growth": 0.40,        # fundamental revenue/earnings growth (#4)
    "momentum": 0.12,      # price already turning up = mild confirmation
    "mean_reversion": 0.08,  # depressed vs its own range = room to recover
}

# --- Fundamental growth (top-holdings sampled) ---
GROWTH_TOP_N = 10           # holdings sampled per index proxy
GROWTH_WINSOR = (-0.50, 1.50)  # clip per-stock growth to [-50%, +150%] before weighting
GROWTH_FWD_WEIGHT = 0.5     # weight on forward (analyst) vs trailing realized growth
HIGH_GROWTH_QUANTILE = 0.75  # top 25% by growth (within kind) -> "high growth" tag
FETCH_FORWARD_GROWTH = True  # also pull analyst +1y estimates (slower; best-effort)

# Markets in the richest valuation quantile are gated out of "opportunity"
# (we want growth that is NOT, or less, overvalued — your requirement #4).
OVERVALUED_QUANTILE = 0.80  # top 20% by richness flagged "overvalued"

# A cheap market that is also deeply down + still falling is a likely value trap.
VALUE_TRAP_MOM_12M = -0.15   # 12m total return below -15%
VALUE_TRAP_DRAWDOWN = -0.20  # >20% below its 52w high

# --- "Strong fundamentals, trading below its long-run average price" screens (strategies.py) ---
# The reference is the average close over the last LONG_AVG_YEARS (user, 2026-10-07: a
# 5-year average instead of 52 weeks), or over all the history on file when that is
# shorter but at least LONG_AVG_MIN_DAYS. Stock prices (Massive plan) start 2024-10-04,
# so stock averages are ~2 years until history accumulates or the plan covers 5 years;
# every row carries long_avg_years so the window is always stated, never implied.
LONG_AVG_YEARS = 5
LONG_AVG_DAYS = 252 * LONG_AVG_YEARS   # trading days
LONG_AVG_MIN_DAYS = 252                # under a year of prices: no long average at all
# Note the value-trap flag above is PRICE-only (cheap + down + still falling) and
# never looks at fundamentals — which is exactly the gap these screens fill:
# beaten down AND the business is still growing.
ON_SALE_DISCOUNT = -0.10        # price at least 10% below its long-run (up to 5-year) average
DEEP_DISCOUNT = -0.20           # ... at least 20% below, for the deep-value variant
DEEP_VALUE_MIN_SCORE = 60       # deep variant also needs a value score this high
TURNING_UP_MIN_RANGE = 0.15     # "turning up": back at least 15% of the way off its 52w low
STRONG_MIN_GROWTH_SCORE = 50    # fundamental growth at least median vs peers
STRONG_MIN_COVERAGE = 0.25      # an index's growth figures must cover >=25% of its weight
                                # (EM Small Cap scored 100/100 on growth from 4% coverage)
# Plausibility gates. Real data showed P/Es of 0.0003-2 at the TOP of the stock ranking —
# wrong share counts (CHWY: 100 shares) and foreign filers' local-currency profits against
# USD prices (KEP, POSCO, KB…). The existing quality checks catch only ~1 in 3 of these.
SANE_MIN_PE = 3.0
SANE_MIN_PS = 0.05
SANE_MIN_MARKET_CAP = 3e8       # stocks only (indices have no market cap here)

# --- Multi-year growth history (stocks; engine/growthhistory.py) ---
# Growth for a stock = MULTI_YEAR_WEIGHT x its up-to-6-year revenue/earnings CAGR
# + the rest x last year, so one rebound or one-off year can't carry the score.
MULTI_YEAR_WEIGHT = 2 / 3
# "Fundamentally strong" with >= growthhistory.MIN_CHANGES years of history:
STRONG_MIN_PROFITABLE_YEARS = 0.8   # profitable in >= 80% of the years (one loss in seven)
STRONG_MIN_REV_UP_YEARS = 0.6       # revenue up in >= 60% of years (4 of 6)
STRONG_MIN_NI_UP_YEARS = 0.6        # earnings up in >= 60% of years (4 of 6)
STRONG_MAX_REV_VOL = 0.25           # std of yearly revenue growth; above = boom-bust
STRONG_MIN_LATEST_REV = -0.05       # and not shrinking materially right now
# "Steady compounder": grew almost every year (5 of 6), never lost money, low volatility.
STEADY_MIN_UP_YEARS = 0.8
STEADY_MAX_REV_VOL = 0.12
STEADY_MAX_NI_VOL = 0.35
STEADY_MIN_CAGR = 0.03

# How many headline insights to surface at the very top of the dashboard.
TOP_INSIGHTS = 6
