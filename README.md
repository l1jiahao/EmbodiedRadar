<div align="center">

# 📡 EmbodiedRadar v2

**Your Quality-First Daily Signal Radar for Embodied AI on arXiv — Anti-Fluff Rubric Scoring + Full-Text 5-Part Deep Reading Cards.**

*每天 90 秒，从 2,400+ 篇 arXiv 新论文中以“内容质量主导、反灌水、黑马可直通”机制精准筛出高价值具身智能工作，并对 Tier 1 自动抓取正文生成五段式深度精读 A4 PDF 日报。*

[![License: MIT](https://img.shields.io/badge/License-MIT-0f766e.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-1e3a5f.svg)](https://www.python.org/)
[![arXiv](https://img.shields.io/badge/Source-arXiv.org-b31b1b.svg)](https://arxiv.org/list/cs.RO/new)
[![DeepSeek Powered](https://img.shields.io/badge/LLM-DeepSeek%20Flash%20%7C%20V4%20Pro-2563eb.svg)](https://platform.deepseek.com/)
[![Agent Skill](https://img.shields.io/badge/Agent-SKILL.md%20Ready-d97706.svg)](SKILL.md)

[English](#why-embodiedradar-v2) · [中文简介](#为什么升级到-embodiedradar-v2) · [Quickstart](#quickstart) · [Sample PDF](examples/digest_2026-12-22.pdf) · [Architecture Doc](docs/PIPELINE_ARCHITECTURE.md)

</div>

---

## Why EmbodiedRadar v2?

Every arXiv mailing drops **1,000–2,400+ papers** across `cs.RO`, `cs.CV`, `cs.AI`, `cs.LG`, `cs.CL`, `eess.SY`, and `cs.GR`. Pure prestige/whitelist filtering suffers from both **false negatives** (missing dark-horse breakthroughs or HTML-404 papers) and **false positives** (multi-lab collages, workshop papers, or low-novelty incremental tweaks floating to the top). Meanwhile, abstract-only summaries never tell you a paper's real limitations.

**EmbodiedRadar v2** solves recall, precision, and depth with a **Quality-First Two-Stage Pipeline**:

```mermaid
flowchart LR
    A["arXiv /new (7 Cats)<br/>RO · CV · AI · LG · CL · SY · GR<br/>(2,400+ papers)"] --> B["Local Python (0 Tokens)<br/>HTML5 + PDF Page-1 Fallback<br/>Canonical Org/PI Prior (0–5)"]
    B --> C["Stage A · DeepSeek Flash<br/>Broad Screening (up to 260)<br/>Rubric Content Score (0–10)<br/>+ Anti-Fluff Penalties"]
    C --> D["Stage B · DeepSeek Flash<br/>Full-Text HTML5/PDF Extract<br/>Tier 1 (10–15) 5-Part Cards<br/>+ Numeric Verification"]
    D --> E["Markdown + A4 PDF<br/>+ 6 KB QA Summary"]
```

- **🎯 Core 6-Track Focus & Frontier-First Ordering** — Strictly focuses on **World Models / WAM**, **VLA / General Manipulation**, **Embodied Agents & Planning**, **Dexterous Hands & Tactile**, **Humanoid & Legged Control**, and **Embodied Evaluation & Safety** (automatically rejecting pure autonomous driving, UAV obstacle-avoidance flight, agricultural segmentation, pure HRI surveys/policy, and non-embodied math/NLP). Tier 1 always opens with **WAM → VLA → Embodied Agents** and highlights **Foundation-Model (`基础模型/FM`)** works.
- **⚖️ Quality-First + Frontier Scoring (No Prestige Lock)** — Ranks by `final_score = content_score(0–10) + 0.55 × prior_score(0–5) + frontier_bonus(0–1.05)` with anchored 1–5 rubrics for Relevance, Novelty, and Empirical Rigor plus explicit fluff penalties. Tier 1 enforces a strict content quality gate while allowing **dark-horse papers from unlisted startups/universities** to enter on merit.
- **🛡️ Hardened Whitelist & PDF Page-1 Fallback** — Canonical deduplicated organizations (no alias/domain double-counting), case-sensitive safe matching (eliminates `fair`/`meta`/`1x`/`hit` false hits), org-disambiguated high-collision PIs with Unicode normalization, clause-aware venue tiers (explicitly excluding workshops/demos), and automatic `pypdf` page-1 fallback when arXiv HTML5 is 404 or broken.
- **📖 Stage-B Full-Text 5-Part Deep Reading Cards (Tier 1: 10–15 papers)** — Automatically extracts `Introduction`, `Method`, `Experiments`, and `Limitations/Conclusion` from arXiv HTML5 (with full PDF fallback) to deliver:
  1. **问题与动机** (What problem it solves & why it matters)
  2. **核心方法** (How the mechanism actually works)
  3. **实验效果** (Sim vs. real-robot quantitative results vs. baselines)
  4. **核心贡献** (Concise transferable takeaways)
  5. **局限与缺陷** (Explicitly split into **Author-Stated Limitations** vs. **Critical Reviewer Perspective**)
- **📧 Built-in Daily Email Delivery with A4 PDF Attachment** — Zero-dependency Python stdlib SMTP module ([`send_email.py`](send_email.py), or `python3 pipeline.py --send-email`) emails a crisp HTML executive digest + attached A4 PDF straight to your inbox before 8:00 AM SGT via GitHub Actions or local cron.

---

## 为什么升级到 EmbodiedRadar v2？

相比 v1 的“白名单出身主导 + 115 字摘要一句话总结”，**v2 彻底解决了漏杀、水文刷分与看不懂动机/缺陷三大痛点**：

1. **防漏杀**：覆盖 7 大板块（新增 `eess.SY`、`cs.GR`）与全板块具身 Replacement；HTML5 缺失或 LaTeXML 破损时自动回退 **PDF 首页解析**；Stage A 放宽至 260 篇粗筛；取消“必须 T1 机构才能进 Tier 1”的出身硬锁。
2. **防“水文提级” & 前沿大模型置顶**：机构按 Canonical Org 去重且封顶、高危短词仅在作者栏区分大小写匹配、高重名 PI 绑定机构核验并按作者位去重、会议识别显式剔除 Workshop；排序改为 **内容质量主导（0–10 分 + 反灌水扣分）+ 有界先验（0–5 分）+ 前沿方向/大模型加成（0–1.05 分）**，Tier 1 优先前置 **世界模型/WAM → VLA → 具身 Agent** 与大模型融合前沿。
3. **真正看懂动机、贡献与缺陷**：对精选出的 **Tier 1（10–15 篇）** 自动抓取正文 `Introduction / Method / Experiments / Limitations` 节选，输出**五段式深度精读卡**，并严格区分**【作者自述局限】**与**【审稿批判视角】**；**Tier 2（15–20 篇）** 输出完整无截断的 4 要素结构化速览。

### 实测基准（`2026-12-22` 超级大日 · 2,418 篇去重论文）

| Metric | EmbodiedRadar v2 (`2026-12-22`) |
| :--- | :---: |
| Unique papers fetched (7 categories) | **2,418** (1,552 New+Cross + 866 Repl.) |
| Stage A rubric-screened candidates | **295** (260 New+Cross + 35 Repl.) |
| Stage B full-text 5-part deep reads (Tier 1) | **15 / 15** (14 HTML5 + 1 PDF, 100% with Limitations) |
| Final digest structure | **Tier 1: 15** (5 WAM · 7 VLA · 1 Agent · 2 Humanoid) · **Tier 2: 20** · **Repl.: 10** |
| API calls (`deepseek-flash`, `thinking: disabled`) | **311** (0 JSON/API errors) |
| Numeric hallucination warnings | **0 / 45** |
| Token usage | 620,744 prompt (329,856 cache hit) + 99,816 completion |

> 👀 **Check the real v2 sample**: [examples/digest_2026-12-22.pdf](examples/digest_2026-12-22.pdf) · [examples/digest_2026-12-22.md](examples/digest_2026-12-22.md) · [examples/review_summary_2026-12-22.txt](examples/review_summary_2026-12-22.txt) · [examples/usage_report_2026-12-22.json](examples/usage_report_2026-12-22.json)

---

## Quickstart

### 1. Clone & install

```bash
git clone https://github.com/l1jiahao/EmbodiedRadar.git
cd EmbodiedRadar

pip install -r requirements.txt
playwright install chromium   # skip if Google Chrome is already installed

# Set your DeepSeek API key (and optional SMTP creds; never commit .env!)
cp .env.example .env
chmod 600 .env
# Edit .env -> DEEPSEEK_API_KEY=sk-...
```

> On Linux, install `fonts-noto-cjk` (`sudo apt-get install -y fonts-noto-cjk`) for crisp Chinese PDF typography.

### 2. Run the pipeline

```bash
# Full run: live 7-category arXiv fetch + PDF fallback + Stage A/B DeepSeek + MD/PDF
python3 pipeline.py

# Full run + email HTML summary & attached A4 PDF (requires SMTP_* and EMAIL_TO in .env)
python3 pipeline.py --send-email

# Catch-up mode: fetch /recent (last 5 announcement days) if a daily run was missed
python3 pipeline.py --recent

# Skip Stage B full-text extraction (faster abstract-only mode)
python3 pipeline.py --no-deep

# Re-run from cached snapshots without hitting arXiv again
python3 pipeline.py --skip-fetch
```

Outputs land in `outputs/`:
- `digest_<date>.pdf` — A4 print-ready PDF with 5-part Tier 1 cards (WAM → VLA → Agent first), structured Tier 2/Repl tables, vector funnel & clickable links
- `digest_<date>.md` — Clean GitHub-flavored Markdown report
- `digest_<date>.json` — Structured v2 JSON (includes full sub-scores, FM flags, fluff flags, and 5-part fields)
- `review_summary_<date>.txt` — Ultra-lean ~7 KB QA audit summary for instant agent/human inspection
- `usage_report_<date>.json` — Exact DeepSeek token, cache-hit, warning & latency telemetry

---

## Automate Daily Delivery Before 8:00 AM SGT (GitHub Actions + Email)

A ready-to-run daily workflow is included at [`.github/workflows/daily_digest.yml`](.github/workflows/daily_digest.yml):
1. Go to **Settings → Secrets and variables → Actions** and add:
   - `DEEPSEEK_API_KEY` — your DeepSeek API key
   - `SMTP_HOST` — e.g. `smtp.gmail.com` / `smtp.qq.com` / `smtp.163.com`
   - `SMTP_PORT` — `465` (SSL, default) or `587` (STARTTLS)
   - `SMTP_USER` — sender email address
   - `SMTP_PASS` — SMTP App Password / 邮箱授权码
   - `EMAIL_TO` — recipient email address(es), comma-separated
2. The workflow runs at **23:30 UTC Mon–Fri (= 07:30 SGT Tue–Sat)** — landing cleanly **before 8:00 AM SGT** with each of arXiv's 5 weekly batches (zero duplicates), emailing the HTML summary + A4 PDF attachment and uploading all artifacts.

---

## Customization

- **[`config.json`](config.json)** — Categories, DeepSeek models, Stage A/B concurrency & caps (`max_new_cross_for_llm`, `tier1_target_min/max`, `tier2_target_max`, `repl_target_max`), and PDF fallback limits.
- **[`whitelist.json`](whitelist.json)** — Canonical deduplicated Tier-1/2 labs (with case-sensitive safe aliases & email domains), org-disambiguated PIs, tiered main-track venue regexes, embodied keywords, and exclusion rules.

For the complete v2 specification, scoring math, and JSON schema, see **[`docs/PIPELINE_ARCHITECTURE.md`](docs/PIPELINE_ARCHITECTURE.md)**.

---

## License

Released under the [MIT License](LICENSE). If **EmbodiedRadar** saves you reading time or LLM tokens, consider giving it a ⭐ **Star**!
