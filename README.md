# Private AI Platform — TCO Analyzer (illustrative demo)

A deterministic, web-based total cost of ownership calculator comparing a private AI platform, public cloud APIs, and a DIY build across a 3–5 year horizon.

> **All pricing and cost-model values are illustrative.** They live in one file, `tco_app/data/pricing_assumptions.py`, and are not quotes or advice. Replace them with your own figures. Public cloud list prices there were recorded from vendor pricing pages (see that file for URLs) and should be re-verified before use.

## What It Does

Given a customer's Private AI Platform estimated costs and workload profile, the tool produces:

- **3-year and 5-year TCO comparison** — Platform vs. selected public cloud model vs. DIY build (CapEx mode)
- **Consumption OpEx analysis** — monthly payment, TCV, break-even utilization vs. cloud (Consumption mode)
- **Cloud AI Spend Baseline** — multi-service, multi-cloud inventory of current AI spend (replaces single spend field)
- **Cumulative spend curve** — month-by-month capital and operating expenditure over the full term
- **Value drivers breakdown** — compute avoidance, egress elimination, and net adjusted savings decomposed
- **Token economics** — cost per 1M tokens at varying GPU utilization levels
- **Config Validator** — lightweight hardware summary, model fit table (fp16/int4), fine-tuning capacity, and workload tier assessment
- **Exportable outputs** — Excel, CSV, and PDF executive report (charts included) for both pricing modes, all including the Cloud AI Spend Baseline section

All cost outputs derive from the Platform estimated costs entered at runtime. No Platform prices are hardcoded. Cloud prices are derived from a static public API rate card (per-model, not per-platform), stamped with a review date — there is no live fetch.

## Pricing Modes

| Mode | Description |
|---|---|
| **CapEx** | One-time subscription SKU. Compares 3-year or 5-year TCO across Platform, cloud, and DIY options. Includes payback period and savings adjusted for management overhead. |
| **Consumption (OpEx)** | Monthly metered consumption billed by GPU/hr at a committed utilization tier. Compares TCV against equivalent cloud spend. Includes break-even utilization analysis. |

Both modes produce full CSV, Excel, and PDF exports with embedded charts.

## UI Tabs

| Tab | Contents |
|---|---|
| **💰 Pricing & Baseline** | Consumption rate fields (GL mode only, at top), Private AI Platform Estimated Costs, Cloud AI Spend Builder, Data Transfer & Egress, Token Economics, Colocation, Power & Facility, GPU Infrastructure Staffing |
| **🖥 Config Validator** | Hardware summary metrics, workload tier badge, model fit table (fp16/int4 VRAM), fine-tuning capacity table, auto-generated narrative bullets |
| **📊 Results** | TCO comparison charts, Platform cost (TCO) waterfall, token economics chart, export buttons (CSV / Excel / PDF) |

## Cloud AI Spend Builder

Replaces the old single "monthly AI spend" field. Customers can enumerate individual services across multiple providers:

- Add rows: service/model name, provider, billing model (token/hr/seat/flat), monthly USD
- Each row is deletable
- The total flows into `TCOBaseline.monthly_ai_spend_usd` for all downstream calculations
- All rows appear in every export format (PDF baseline section, Excel "Cloud Services" sheet, CSV CLOUD_SERVICES rows)

## Running

### Docker (recommended)

```bash
# Build the image
docker compose build

# Start in the background
docker compose up -d

# View logs
docker compose logs -f platform-tco

# Stop
docker compose down
```

The app will be available at `http://localhost:8501`.

> If you have `make` installed, the Makefile wraps these as `make build`, `make up`, `make logs`, `make down`.

### Local dev (Python 3.11+)

```bash
# macOS / Linux
python -m venv venv
source venv/bin/activate
pip install -r tco_app/requirements.txt
cd tco_app && streamlit run app.py

# Windows
python -m venv venv
venv\Scripts\activate
pip install -r tco_app\requirements.txt
cd tco_app && streamlit run app.py
```

### Tests

```bash
# Run from the project root
PYTHONPATH=tco_app pytest tests/ -v

# With coverage
PYTHONPATH=tco_app pytest tests/ -v --tb=short --cov=tco_app --cov-report=term-missing
```

Tests run inside the Docker container if you don't have Python packages installed locally. The image only bakes in `tco_app/` (not the top-level `tests/`), so mount the test directory and point `PYTHONPATH` at the app root:

```bash
docker compose run --rm -v "$(pwd)/tests:/tests" -e PYTHONPATH=/app platform-tco pytest /tests -v

# or, equivalently:
make test-docker
```

Tests run against pure engine functions — no Streamlit, no network I/O.

## Architecture

```
.
├── Dockerfile                 # Multi-stage build, non-root user, kaleido/Chromium deps
├── docker-compose.yml         # Single-service compose file for local and server deployment
├── Makefile                   # run / test / build / up / down / logs / deploy shortcuts
├── tests/                        # 152 unit tests total (pure engine, no Streamlit / no I/O)
│   ├── conftest.py               # sys.path setup so engine/ imports resolve in tests
│   ├── test_tco.py               # calculate_tco + calculate_consumption
│   ├── test_tokenomics.py        # calculate_tokenomics + helpers
│   ├── test_token_demand.py      # calculate_token_demand
│   ├── test_projections.py       # chart-backing series + cost waterfall
│   ├── test_results_metrics.py   # Results-tab display metrics
│   └── test_config_validator.py  # VRAM fit / instances / fine-tune / throughput
└── tco_app/
    ├── app.py                    # Streamlit UI — inputs, chart rendering, results, exports
    ├── engine/                   # all pure functions — no Streamlit imports, no I/O
    │   ├── models.py             # Pydantic v2 input/output contracts
    │   ├── tco.py                # CapEx TCO + Consumption calculation
    │   ├── tokenomics.py         # Token economics
    │   ├── token_demand.py       # Per-workload token-demand forecast + cloud-cost trajectory
    │   ├── projections.py        # Chart-backing series (cumulative spend, payback, value drivers, cost waterfall)
    │   ├── results_metrics.py    # Results-tab display metrics (blended $/1M, savings %, TTNT, power)
    │   ├── config_validator.py   # VRAM fit, model instances, fine-tune capacity, peak tokens/sec
    │   ├── pricing_fetcher.py     # Public model pricing → GPU-hr rate card (date-stamped, no live fetch)
    │   └── __init__.py
    ├── data/
    │   ├── constants.py          # GPU specs, platform configs, model metadata
    │   ├── pricing_assumptions.py # ALL pricing / cost-model assumptions (illustrative)
    │   └── __init__.py
    ├── exports/
    │   ├── pdf_export.py         # generate_pdf() / generate_consumption_pdf()
    │   ├── excel_export.py       # generate_excel() / generate_consumption_excel()
    │   ├── csv_export.py         # generate_csv() / generate_consumption_csv()
    │   └── pptx_export.py        # generate_pptx() / generate_consumption_pptx()
    └── .streamlit/
        └── config.toml           # dark theme
```

All engine functions are pure — no Streamlit imports, no side effects, deterministic given the same inputs. Both the headline TCO numbers **and** the broader customer-facing tier (token-demand forecast, chart series, Results-tab metrics, Config Validator) are engine-computed and unit-tested; `app.py` renders engine output rather than recomputing it.

Note: `sizing.py` has been removed. Config Validator math (VRAM fit, model instances, fine-tuning capacity, peak tokens/sec) lives in `engine/config_validator.py`, driven by `MODEL_VRAM_GB` / `PRECISION_SPECS` in `data/constants.py`; the tab formats display rows from those results.

## Key Design Principles

**No hardcoded Platform pricing** — all cost outputs flow from the Platform estimated costs the user enters. The tool never assumes a price for any configuration.

**Illustrative assumptions, one file** — structural ratios (DIY hardware premium, residual value, support %, management buffer, engineering cost by tier, reference savings ranges) are synthetic values in `data/pricing_assumptions.py`. The tool never assumes a price for any configuration; platform costs are entered at runtime.

**Static per-model cloud pricing, no live scraping** — hyperscaler marketplaces (AWS Bedrock, Azure AI Foundry, GCP Vertex AI) host many models at very different price points, so a single flat rate per platform would misrepresent whatever model a customer actually runs. Instead, `pricing_fetcher.py` derives a GPU-hour-equivalent rate from the specific model selected in the Token Economics section, using its published input/output token price from `CLOUD_MODEL_PRICES` in `data/constants.py` and the workload's actual input/output token mix. There is no live fetch; the displayed timestamp (`CLOUD_PRICING_AS_OF`) tells you how fresh the rate card is. Update rates by editing `CLOUD_MODEL_PRICES` and bumping `CLOUD_PRICING_AS_OF` in `data/constants.py`.

**Dynamic management cost buffer** — the gross savings adjustment scales with the customer's GPU ops staffing: 0 FTEs → 25% (illustrative midpoint), 1–2 FTEs → 20%, 3+ FTEs → 15%. Produces a more defensible adjusted savings figure for customers with existing GPU infrastructure expertise.

## Extending

**New cloud model** — add an entry to `CLOUD_MODEL_PRICES` in `data/constants.py` with `input`/`output` price per 1M tokens and a `provider` label; it appears automatically in the "Cloud API models" multiselect and propagates through all charts and exports.

**New Platform configuration** — add an entry to `PLATFORM_CONFIGS` in `data/constants.py`. The key `"size_tier"` must be one of `developer | small | medium | large`.

**New GPU type** — add an entry to `GPU_SPECS` in `data/constants.py` with `vram_gb`, `tdp_w`, and `tokens_per_sec_inference`. Add a corresponding entry to `MODEL_VRAM_GB` in `data/constants.py` (or `app.py`) if you want it to appear in the Config Validator model fit table.

## Methodology

| Claim | Basis | Status |
|---|---|---|
| Platform costs | User-entered estimated costs | Never hardcoded |
| Cloud GPU/hr rates | Public API list price for the selected model, blended by workload mix (date-stamped in UI) | Re-verify before use |
| Cloud egress | User-entered GB/day × per-GB rate | Zero for the private platform |
| Power costs | User $/kWh + PUE (illustrative defaults if not provided) | Disclosed in output |
| DIY hardware premium, residual value, support, management buffer | Synthetic ratios in `pricing_assumptions.py` | Illustrative |

## License

MIT — see `LICENSE`.
