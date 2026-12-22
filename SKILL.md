---
name: embodied-radar
description: Daily Embodied AI arXiv paper radar. Fetches the latest cs.RO/cs.CV/cs.AI/cs.LG/cs.CL announcements, extracts verified affiliations from arXiv HTML5, scores via a customizable lab/PI whitelist, offloads bulk semantic filtering & Chinese summarization to DeepSeek API with anti-hallucination number verification, and renders publication-grade Markdown and A4 PDF digests.
---

# EmbodiedRadar

Use this skill when the user asks for today's or the latest arXiv Embodied AI / Robotics / VLA / World-Action Model / Humanoid / Dexterous Manipulation papers, wants them filtered by top labs and prominent scholars, or wants a formatted Markdown/PDF daily digest.

## Workflow

1. **Ensure configuration**:
   - The skill reads `DEEPSEEK_API_KEY` from the environment or a local gitignored `.env` file (never hardcode or commit API keys).
   - If `DEEPSEEK_API_KEY` is unavailable, run in zero-token rule mode with `--no-llm`.
   - Customize tracked labs, email domains, PIs, venues, and keywords in `whitelist.json`.

2. **Run the hybrid pipeline**:

   ```bash
   python3 pipeline.py                # Live arXiv fetch + DeepSeek batch extract + MD/PDF
   python3 pipeline.py --no-pdf       # Faster JSON + Markdown only
   python3 pipeline.py --no-llm       # Pure deterministic rule mode (0 LLM tokens)
   python3 pipeline.py --use-pro-trends  # Use deepseek-v4-pro for trend synthesis
   ```

3. **Keep main-model context lean (review only what matters)**:
   - Do **not** read raw `cache/arxiv_new_all.json` or full `cache/affiliations_cache.json`.
   - Inspect only `outputs/usage_report_<date>.json`, flagged `hallucination_warnings`, and the compact Tier 1 / trend summary from `outputs/digest_<date>.json`.
   - Verify any paper marked with a numeric warning or missing HTML affiliation before presenting final takeaways.

4. **Deliver outputs**:
   - Share `outputs/digest_<date>.pdf` (if rendered) and `outputs/digest_<date>.md`, highlighting the listing date, key counts, flagged warnings, and top recommended papers.
