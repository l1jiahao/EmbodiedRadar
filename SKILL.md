---
name: embodied-radar
description: Daily Embodied AI arXiv paper radar (v2). Fetches 7 categories (cs.RO/CV/AI/LG/CL/eess.SY/cs.GR), extracts verified affiliations via HTML5 + PDF page-1 fallback, scores with canonical org/PI priors and quality-first anti-fluff DeepSeek rubrics, runs Stage-B full-text extraction for 5-part deep reading cards on Tier 1 (10-15 papers), and renders publication-grade Markdown and A4 PDF digests.
---

# EmbodiedRadar v2

Use this skill when the user asks for today's or the latest arXiv Embodied AI papers across **VLA/Manipulation, World Models/WAM, Dexterous Hands & Tactile, Humanoid & Legged Control, Embodied Agents, and Embodied Eval & Safety**, wants quality-first anti-fluff filtering, or wants a 5-part deep-read PDF/Markdown digest.

## Workflow

1. **Ensure configuration**:
   - Reads `DEEPSEEK_API_KEY` from the environment or a local gitignored `.env` file (`chmod 600`; never commit keys).
   - If `DEEPSEEK_API_KEY` is unavailable, run with `--no-llm`.
   - Customize canonical labs, org-disambiguated PIs, venue tiers, and keywords in `whitelist.json`.

2. **Run the two-stage pipeline**:

   ```bash
   python3 pipeline.py                # Live 7-cat arXiv fetch + PDF fallback + Stage A/B DeepSeek + MD/PDF
   python3 pipeline.py --recent       # Catch-up mode across /recent (last 5 announcement days)
   python3 pipeline.py --skip-fetch   # Re-run from cached snapshots
   python3 pipeline.py --no-pdf       # Faster JSON + Markdown + QA summary only
   python3 pipeline.py --no-deep      # Skip Stage B full-text extraction
   python3 pipeline.py --no-llm       # Pure deterministic rule mode (0 LLM tokens)
   ```

3. **Keep main-model context lean (review only what matters)**:
   - Do **not** read raw `cache/arxiv_new_all.json`, `cache/affiliations_cache.json`, or `cache/fulltext_cache.json`.
   - Inspect only `outputs/review_summary_<date>.txt` (~6 KB) and `outputs/usage_report_<date>.json` to verify counts, scores, full-text coverage, and any flagged `hallucination_warnings`.

4. **Deliver outputs**:
   - Share `outputs/digest_<date>.pdf` and `outputs/digest_<date>.md`, summarizing the listing date, funnel counts, any numeric warnings, and top Tier 1 papers.
