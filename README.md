<div align="center">

# 📡 EmbodiedRadar

**Your Daily Signal Radar for Embodied AI on arXiv — Filtered by Top Labs, Prominent PIs & Top Venues.**

*每天 30 秒，从 1,000+ 篇 arXiv 新论文中精准雷达扫描具身智能重磅工作，输出带矢量漏斗图与可点击链接的 A4 出版级 PDF 日报。*

[![License: MIT](https://img.shields.io/badge/License-MIT-0f766e.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-1e3a5f.svg)](https://www.python.org/)
[![arXiv](https://img.shields.io/badge/Source-arXiv.org-b31b1b.svg)](https://arxiv.org/list/cs.RO/new)
[![DeepSeek Powered](https://img.shields.io/badge/LLM-DeepSeek%20Flash%20%7C%20V4%20Pro-2563eb.svg)](https://platform.deepseek.com/)
[![Agent Skill](https://img.shields.io/badge/Agent-SKILL.md%20Ready-d97706.svg)](SKILL.md)

[English](#why-embodiedradar) · [中文简介](#为什么做-embodiedradar) · [Quickstart](#quickstart) · [Sample PDF](examples/digest_2026-12-21.pdf) · [Architecture Doc](docs/PIPELINE_ARCHITECTURE.md)

</div>

---

## Why EmbodiedRadar?

Every arXiv mailing drops **1,000+ papers** across `cs.RO`, `cs.CV`, `cs.AI`, `cs.LG`, and `cs.CL`. Feeding hundreds of kilobytes of raw abstracts directly into a frontier LLM burns huge token budgets — and still hallucinates metrics or misses affiliations.

**EmbodiedRadar** solves both signal-to-noise **and** token cost with a **3-tier hybrid architecture**:

```mermaid
flowchart LR
    A["arXiv /new<br/>RO · CV · AI · LG · CL<br/>(1,000+ papers)"] --> B["Layer 1 · Local Python<br/>0 Tokens<br/>HTML5 affiliation + whitelist"]
    B --> C["Layer 2 · DeepSeek Flash<br/>thinking: disabled<br/>Concurrent JSON + Num Verify"]
    C --> D["Layer 3 · Render & Review<br/>Markdown + A4 PDF<br/>(Optional Agent Audit)"]
```

- **🎯 Real Affiliation & PI Filtering** — Directly extracts author blocks, email domains, and project URLs from arXiv HTML5 sources (no blind web-search guessing), then scores against an editable [whitelist.json](whitelist.json) covering **60+ Tier-1 labs**, **70+ Tier-2 institutions**, **140+ prominent PIs**, and **top venues** (`ICLR`, `ICML`, `NeurIPS`, `CoRL`, `RSS`, `ICRA`, `IROS`, `CVPR`, `HRI`, `AAAI`, `RA-L`, `T-RO`).
- **⚡ Ultra-Low Token Cost & Fast Execution** — Disables thinking tokens on `deepseek-flash` (`"thinking": {"type": "disabled"}`) for strict JSON extraction, slashing completion tokens by **85.5%** and cutting wall-clock time to **30.1 seconds** end-to-end (including Chrome PDF rendering).
- **🛡️ Anti-Hallucination Numeric Guardrail** — Every metric in `key_numbers` is automatically verified against the original abstract text (with English number-word normalization `zero`–`twenty`). Unverified numbers get flagged with a red warning badge in both Markdown and PDF.
- **📄 Publication-Grade PDF & Markdown** — Outputs a clean A4 portrait digest with dynamic SVG filtering funnel, conference pill badges, repeating table headers, running page numbers, and **hundreds of clickable arXiv/GitHub hyperlinks**.
- **🤖 Agent Skill Ready** — Ships with [SKILL.md](SKILL.md) so AI coding agents can invoke it directly as a daily research skill without polluting their main context window.

---

## 为什么做 EmbodiedRadar？

每天 arXiv 公布上千篇新论文，直接把几百 KB 英文摘要塞给旗舰大模型既烧 Token、又容易编造指标或误判团队背景。**EmbodiedRadar** 把确定性抓取、白名单打分、PDF 排版全部下沉到本地 Python（**0 Token**），把海量摘要语义去噪和中文精炼交给高性价比 **DeepSeek API** 并发处理，并用 **Python 原文数字回验** 兜底防幻觉，让主模型或研究者每天只需要看精简摘要和预警项。

### 实测基准（`2026-12-21` 批次 · 1,043 篇去重论文）

| Metric | First Run (`deepseek-flash` default thinking) | Optimized (`thinking: disabled`) | Improvement |
| :--- | :---: | :---: | :---: |
| API calls | 270 (with retries) | **121** (120 extract + 1 trend) | **-55%** |
| JSON parse errors | 60 | **0** | **100% first-try valid** |
| Prompt tokens | 264,805 | **115,002** (29,184 cache hit) | **-57%** |
| Completion tokens | 129,766 | **18,876** | **-85.5%** |
| End-to-end time (incl. PDF) | 265.04 s | **30.13 s** | **8.8× faster** |

> 👀 **Check a real generated sample**: [examples/digest_2026-12-21.md](examples/digest_2026-12-21.md) · [examples/digest_2026-12-21.pdf](examples/digest_2026-12-21.pdf) · [examples/usage_report_2026-12-21.json](examples/usage_report_2026-12-21.json)

---

## Quickstart

### 1. Clone & configure

```bash
git clone https://github.com/l1jiahao/EmbodiedRadar.git
cd EmbodiedRadar

# Optional: only needed for PDF rendering (core pipeline uses Python stdlib only!)
pip install -r requirements.txt
playwright install chromium   # skip if Google Chrome is already installed

# Set your DeepSeek API key (never commit .env!)
cp .env.example .env
chmod 600 .env
# Edit .env -> DEEPSEEK_API_KEY=sk-...
```

> On Linux, install `fonts-noto-cjk` (`sudo apt-get install -y fonts-noto-cjk`) for crisp Chinese PDF typography. macOS and Windows fall back to `PingFang SC` / `Microsoft YaHei` automatically.

### 2. Run the pipeline

```bash
# Full run: live arXiv fetch + DeepSeek batch extract + Markdown & A4 PDF
python3 pipeline.py

# Zero-token deterministic rule mode (no API key required)
python3 pipeline.py --no-llm

# Use deepseek-v4-pro for trend synthesis (still uses deepseek-flash per paper)
python3 pipeline.py --use-pro-trends

# Skip PDF rendering (JSON + Markdown only)
python3 pipeline.py --no-pdf

# Re-run from cached snapshots without hitting arXiv again
python3 pipeline.py --skip-fetch --raw-json cache/arxiv_new_all.json --aff-cache cache/affiliations_cache.json
```

Outputs land in `outputs/`:
- `digest_<date>.json` — Compact structured digest (ideal for downstream agents / bots)
- `digest_<date>.md` — Clean GitHub-flavored Markdown report
- `digest_<date>.pdf` — A4 print-ready PDF with vector funnel & clickable links
- `usage_report_<date>.json` — Exact DeepSeek token, cache-hit, warning & latency telemetry

---

## Automate with GitHub Actions

A ready-to-run daily workflow is included at [`.github/workflows/daily_digest.yml`](.github/workflows/daily_digest.yml):
1. Go to **Settings → Secrets and variables → Actions** and add `DEEPSEEK_API_KEY` (optional — falls back to `--no-llm` mode if unset).
2. The workflow runs **Mon–Fri at 01:30 UTC (09:30 SGT)** and uploads `JSON / MD / PDF` as workflow artifacts (or trigger manually via **Actions → Run workflow**).

---

## Customization

Everything tunable lives in two JSON files — no Python edits needed:
- **[`config.json`](config.json)** — arXiv categories, DeepSeek models (`deepseek-flash` / `deepseek-v4-pro`), concurrency (`max_workers`), LLM paper caps (`max_new_cross_for_llm`, `max_repl_for_llm`), and tier limits (`tier1_target_max`, `tier2_target_max`, etc.).
- **[`whitelist.json`](whitelist.json)** — Add your own target labs, startup teams, email domains, PIs, conference regexes, embodied AI keywords, and exclusion rules.

For the full design specification, exact scoring weights, JSON schemas, and iteration backlog, see **[`docs/PIPELINE_ARCHITECTURE.md`](docs/PIPELINE_ARCHITECTURE.md)**.

---

## Use as an Agent Skill

Drop this repository into your agent's skills directory (it includes a standard [`SKILL.md`](SKILL.md) with YAML frontmatter). The skill instructs the agent to run `pipeline.py` locally and inspect only the compact `usage_report` + flagged numeric warnings instead of burning context tokens on raw arXiv abstracts.

---

## Repository Structure

```text
EmbodiedRadar/
├── pipeline.py                         # Main 5-stage hybrid pipeline (stdlib + optional .env)
├── render_report.py                    # JSON -> Markdown / HTML / A4 PDF renderer
├── config.json                         # Models, concurrency, caps & paths
├── whitelist.json                      # Editable Tier-1/2 labs, PIs, venues & keywords
├── SKILL.md                            # Reusable AI Agent Skill definition
├── requirements.txt                    # playwright (optional, for PDF output)
├── .env.example                        # Safe credential placeholder
├── .github/workflows/daily_digest.yml  # Scheduled GitHub Actions workflow
├── docs/PIPELINE_ARCHITECTURE.md       # Full architecture & iteration guide (中文)
└── examples/                           # Real 2026-12-21 generated sample (MD / PDF / usage)
```

---

## Roadmap

- [ ] PDF page-1 text fallback for rare papers without arXiv HTML5 source
- [ ] Survey / handbook preservation rule (avoid filtering out major spatial/embodied handbooks)
- [ ] Ultra-lean `review_summary_<date>.txt` (~6 KB) for instant daily agent/human QA
- [ ] Optional Feishu / WeCom / Telegram / Email push integration
- [ ] Incremental cross-day deduplication & topic trend tracking

---

## Contributing & License

Contributions to expand `whitelist.json` (emerging robotics labs, new PIs, open-source embodied startups) or improve scoring/rendering are very welcome via PR!

Released under the [MIT License](LICENSE). If **EmbodiedRadar** saves you reading time or LLM tokens, consider giving it a ⭐ **Star**!
