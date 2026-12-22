import html
import os
import re
from pathlib import Path
from typing import Dict, Any, List


def esc(s: str) -> str:
    return html.escape(str(s or ""))


def pretty_math(s: str) -> str:
    s = s.replace("π_0.5", "π<sub>0.5</sub>").replace("π₀.₅", "π<sub>0.5</sub>")
    s = s.replace("π_0", "π<sub>0</sub>").replace("π₀", "π<sub>0</sub>")
    s = s.replace("ReF^2T", "ReF<sup>2</sup>T").replace("ReF²T", "ReF<sup>2</sup>T")
    s = s.replace("R^2", "R<sup>2</sup>")
    return s


def inline_md_for_html(text: str) -> str:
    t = esc(text)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = pretty_math(t)
    return t


def build_funnel_svg(stats: Dict[str, Any], categories: List[str]) -> str:
    cat_short = " · ".join(c.split(".")[-1] for c in categories)
    screened = stats.get("screened_new_cross", stats.get("candidates_new_cross", 0))
    return f"""
<div class="funnel-wrap">
  <svg viewBox="0 0 820 158" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="论文抓取与两阶段质量漏斗">
    <defs>
      <linearGradient id="gBlue" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#0f172a"/>
        <stop offset="100%" stop-color="#1e3a5f"/>
      </linearGradient>
      <linearGradient id="gTeal" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#0f766e"/>
        <stop offset="100%" stop-color="#14b8a6"/>
      </linearGradient>
      <linearGradient id="gAmber" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#b45309"/>
        <stop offset="100%" stop-color="#d97706"/>
      </linearGradient>
      <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b"/>
      </marker>
    </defs>

    <rect x="6" y="32" width="154" height="92" rx="10" fill="url(#gBlue)"/>
    <text x="83" y="61" text-anchor="middle" fill="#93c5fd" font-size="10.5" font-weight="600">{len(categories)} 大板块去重总计</text>
    <text x="83" y="89" text-anchor="middle" fill="#ffffff" font-size="21" font-weight="700">{stats['unique_total']:,} 篇</text>
    <text x="83" y="109" text-anchor="middle" fill="#cbd5e1" font-size="8.6">{esc(cat_short)}</text>

    <path d="M 160 62 C 184 62, 184 44, 206 44" stroke="#64748b" stroke-width="1.6" fill="none" marker-end="url(#arrow)"/>
    <path d="M 160 94 C 184 94, 184 115, 206 115" stroke="#64748b" stroke-width="1.6" fill="none" marker-end="url(#arrow)"/>

    <rect x="210" y="10" width="160" height="66" rx="8" fill="#f0f9ff" stroke="#0284c7" stroke-width="1.4"/>
    <text x="290" y="31" text-anchor="middle" fill="#0369a1" font-size="10" font-weight="600">新投稿 &amp; 交叉 (New+Cross)</text>
    <text x="290" y="53" text-anchor="middle" fill="#0c4a6e" font-size="16.5" font-weight="700">{stats['unique_new_cross']:,} 篇</text>
    <text x="290" y="67" text-anchor="middle" fill="#0369a1" font-size="8.6">具身预筛候选 {stats['candidates_new_cross']} 篇</text>

    <rect x="210" y="86" width="160" height="60" rx="8" fill="#fffbeb" stroke="#d97706" stroke-width="1.4"/>
    <text x="290" y="107" text-anchor="middle" fill="#b45309" font-size="10" font-weight="600">更新稿 (Replacements)</text>
    <text x="290" y="128" text-anchor="middle" fill="#78350f" font-size="16" font-weight="700">{stats['unique_replacements']:,} 篇</text>
    <text x="290" y="140" text-anchor="middle" fill="#b45309" font-size="8.4">全板块具身候选 {stats['candidates_repl']} 篇</text>

    <line x1="370" y1="43" x2="402" y2="43" stroke="#64748b" stroke-width="1.6" marker-end="url(#arrow)"/>
    <line x1="370" y1="116" x2="402" y2="116" stroke="#64748b" stroke-width="1.6" marker-end="url(#arrow)"/>

    <rect x="406" y="10" width="174" height="66" rx="8" fill="#f0fdfa" stroke="#0d9488" stroke-width="1.4"/>
    <text x="493" y="30" text-anchor="middle" fill="#0f766e" font-size="10" font-weight="600">Stage A · 质量 Rubric 初筛</text>
    <text x="493" y="52" text-anchor="middle" fill="#134e4a" font-size="15.5" font-weight="700">评估 {screened} 篇</text>
    <text x="493" y="67" text-anchor="middle" fill="#115e59" font-size="8.6">去水 &amp; 核验保留 {stats['llm_kept_new_cross']} 篇核心具身</text>

    <rect x="406" y="86" width="174" height="60" rx="8" fill="#fffbeb" stroke="#d97706" stroke-width="1.4"/>
    <text x="493" y="107" text-anchor="middle" fill="#b45309" font-size="10" font-weight="600">更新稿质量复核</text>
    <text x="493" y="129" text-anchor="middle" fill="#78350f" font-size="15" font-weight="700">精选 {stats['repl_count']} 篇</text>

    <line x1="580" y1="43" x2="610" y2="43" stroke="#64748b" stroke-width="1.6" marker-end="url(#arrow)"/>
    <line x1="580" y1="116" x2="610" y2="116" stroke="#64748b" stroke-width="1.6" marker-end="url(#arrow)"/>

    <rect x="614" y="8" width="200" height="70" rx="8" fill="url(#gTeal)"/>
    <text x="714" y="28" text-anchor="middle" fill="#ccfbf1" font-size="9.8" font-weight="600">Stage B · 正文五段精读 &amp; 分层</text>
    <text x="714" y="49" text-anchor="middle" fill="#ffffff" font-size="13.8" font-weight="700">Tier 1 精读: {stats['tier1_count']} 篇</text>
    <text x="714" y="67" text-anchor="middle" fill="#e6fffa" font-size="10.2" font-weight="600">Tier 2 结构化速览: {stats['tier2_count']} 篇</text>

    <rect x="614" y="86" width="200" height="60" rx="8" fill="url(#gAmber)"/>
    <text x="714" y="108" text-anchor="middle" fill="#fef3c7" font-size="9.8" font-weight="600">特别附录 · 重要更新精选</text>
    <text x="714" y="131" text-anchor="middle" fill="#ffffff" font-size="15" font-weight="700">{stats['repl_count']} 篇</text>
  </svg>
</div>
"""


CSS = """
@page { size: A4 portrait; margin: 14mm 12mm 15mm 12mm; }
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; background: #fff; color: #1e293b;
  font-family: "Noto Sans CJK SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "WenQuanYi Zen Hei", sans-serif;
  font-size: 8.8pt; line-height: 1.48;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
a { color: #0369a1; text-decoration: none; }
code {
  font-family: "Noto Sans Mono CJK SC", "SF Mono", "Menlo", "Consolas", monospace; font-size: 7.2pt;
  background: #f1f5f9; color: #0f172a; padding: 0.4pt 2.6pt; border-radius: 3px;
}
.hero {
  background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 55%, #0f766e 100%);
  color: #fff; padding: 15pt 18pt 13pt 18pt; border-radius: 10px; margin-bottom: 9pt;
}
.hero-eyebrow {
  display: inline-block; font-size: 7.2pt; font-weight: 600; letter-spacing: 0.08em;
  text-transform: uppercase; color: #99f6e4; background: rgba(255,255,255,0.12);
  padding: 2pt 7pt; border-radius: 999px; margin-bottom: 5pt;
}
.hero h1 { margin: 0 0 3.5pt 0; font-size: 18pt; line-height: 1.24; font-weight: 700; }
.hero-sub { margin: 0; font-size: 8.3pt; color: #cbd5e1; }
.kpi-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6.5pt; margin-top: 10pt; }
.kpi-card {
  background: rgba(255,255,255,0.11); border: 1px solid rgba(255,255,255,0.18);
  border-radius: 7px; padding: 5.5pt 6pt; text-align: center;
}
.kpi-val { font-size: 13pt; font-weight: 700; line-height: 1.15; color: #fff; }
.kpi-lbl { font-size: 6.8pt; color: #dbeafe; margin-top: 2pt; }
.callout {
  border-radius: 6px; padding: 6pt 9pt; margin: 6pt 0 8pt 0;
  font-size: 7.8pt; line-height: 1.44; break-inside: avoid;
}
.callout-note { background: #f0f9ff; border-left: 3.5px solid #0284c7; color: #0c4a6e; }
.callout-important { background: #fffbeb; border-left: 3.5px solid #d97706; color: #78350f; }
.sec-h2 {
  font-size: 12pt; font-weight: 700; color: #0f172a;
  margin: 10pt 0 5pt 0; padding-bottom: 2.5pt; border-bottom: 2px solid #0f766e; break-after: avoid;
}
.page-break-before { break-before: page; margin-top: 0; }
.sec-h3 {
  font-size: 9.4pt; font-weight: 700; color: #1e3a5f; margin: 7.5pt 0 4pt 0;
  padding: 2pt 0 2pt 6.5pt; border-left: 3px solid #2563eb; background: #f8fafc; break-after: avoid;
}
.funnel-wrap {
  margin: 5pt 0 7pt 0; padding: 5pt 7pt; border: 1px solid #e2e8f0;
  border-radius: 8px; background: #f8fafc; break-inside: avoid;
}
.trends-grid {
  display: grid; grid-template-columns: 1fr 1fr; gap: 6pt; margin: 5pt 0 8pt 0; break-inside: avoid;
}
.trend-card {
  background: #f8fafc; border: 1px solid #e2e8f0; border-top: 2.5px solid #0f766e;
  border-radius: 6px; padding: 6pt 8pt; font-size: 7.7pt; line-height: 1.42; color: #334155;
}
.trend-idx { font-size: 9.8pt; font-weight: 800; color: #0d9488; margin-bottom: 1.5pt; line-height: 1; }

/* Tier 1 Five-Part Deep Reading Card */
.deep-card {
  border: 1px solid #cbd5e1; border-left: 4px solid #0f766e; border-radius: 7px;
  padding: 6.5pt 9pt 6pt 9pt; margin-bottom: 7pt; background: #fff; break-inside: avoid;
}
.paper-head { display: flex; align-items: flex-start; gap: 5.5pt; margin-bottom: 3pt; }
.paper-num {
  flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center;
  width: 15pt; height: 15pt; border-radius: 4px; background: #0f172a; color: #fff;
  font-size: 7.4pt; font-weight: 700; margin-top: 0.6pt;
}
.paper-title { flex: 1; font-size: 8.75pt; font-weight: 700; color: #0f172a; line-height: 1.3; }
.paper-title a { color: #0f172a; }
.paper-title a.ext { color: #0369a1; font-weight: 600; font-size: 7.2pt; }
.paper-id {
  flex-shrink: 0; font-family: "Noto Sans Mono CJK SC", monospace; font-size: 6.7pt;
  color: #475569; background: #f1f5f9; padding: 1pt 4pt; border-radius: 3px; margin-top: 0.6pt;
}
.meta-bar {
  display: flex; flex-wrap: wrap; align-items: center; gap: 4pt;
  font-size: 7.3pt; color: #475569; margin-bottom: 4.5pt; padding-bottom: 3.5pt;
  border-bottom: 0.6px dashed #e2e8f0;
}
.meta-orgs { color: #1e293b; }
.five-grid { display: flex; flex-direction: column; gap: 3pt; font-size: 7.65pt; line-height: 1.42; color: #1e293b; }
.five-row { display: flex; align-items: baseline; gap: 5pt; }
.five-lbl {
  flex-shrink: 0; width: 52pt; font-weight: 700; font-size: 7.2pt;
  padding: 0.8pt 3.5pt; border-radius: 3px; text-align: center;
}
.lbl-prob { background: #eff6ff; color: #1d4ed8; border: 0.5px solid #bfdbfe; }
.lbl-meth { background: #f0fdfa; color: #0f766e; border: 0.5px solid #99f6e4; }
.lbl-res  { background: #ecfdf5; color: #047857; border: 0.5px solid #a7f3d0; }
.lbl-con  { background: #f5f3ff; color: #6d28d9; border: 0.5px solid #ddd6fe; }
.lbl-lim  { background: #fff7ed; color: #c2410c; border: 0.5px solid #fed7aa; }
.five-body { flex: 1; }
.contrib-list { margin: 0; padding-left: 12pt; }
.contrib-list li { margin-bottom: 1pt; }
.lim-split { display: flex; flex-direction: column; gap: 1.5pt; }
.lim-tag { font-weight: 700; color: #9a3412; font-size: 7.2pt; }
.lim-crit { font-weight: 700; color: #b91c1c; font-size: 7.2pt; }

/* Badges */
.badge {
  display: inline-block; font-size: 6.35pt; font-weight: 700; padding: 0.6pt 3.6pt;
  border-radius: 3px; vertical-align: middle; white-space: nowrap; margin-left: 2pt;
}
.badge-venue { background: #dbeafe; color: #1e40af; border: 0.5px solid #93c5fd; }
.badge-score { background: #0f172a; color: #f8fafc; }
.badge-sub { background: #f1f5f9; color: #334155; border: 0.5px solid #cbd5e1; }
.badge-real { background: #dcfce7; color: #166534; border: 0.5px solid #86efac; }
.badge-fm { background: #ede9fe; color: #5b21b6; border: 0.5px solid #c4b5fd; }
.badge-ft { background: #ccfbf1; color: #115e59; border: 0.5px solid #5eead4; }
.badge-warn { background: #fee2e2; color: #991b1b; border: 0.5px solid #fca5a5; }

/* Tables */
.data-table {
  width: 100%; border-collapse: collapse; margin: 5pt 0 8pt 0; font-size: 7.25pt; line-height: 1.36;
}
.data-table thead { display: table-header-group; }
.data-table tr { break-inside: avoid; }
.data-table th {
  background: #1e3a5f; color: #fff; font-weight: 600; padding: 4pt 4.5pt;
  border: 0.5px solid #1e3a5f; font-size: 7.2pt; text-align: left;
}
.data-table td {
  padding: 2.8pt 4.2pt; border-bottom: 0.5px solid #e2e8f0; vertical-align: top; color: #334155;
}
.data-table tbody tr:nth-child(even) td { background: #f8fafc; }
.compact-stats-table { font-size: 7.5pt; }
.compact-stats-table th { background: #334155; border-color: #334155; padding: 3.5pt 5pt; }
.compact-stats-table td { padding: 3pt 5pt; }
.compact-stats-table tbody tr:last-child td {
  background: #f1f5f9; font-weight: 600; color: #0f172a;
  border-top: 1px solid #94a3b8; border-bottom: 1px solid #94a3b8;
}
.t2-table th:nth-child(1), .t2-table td:nth-child(1) { width: 12.5%; }
.t2-table th:nth-child(2), .t2-table td:nth-child(2) { width: 25.5%; }
.t2-table th:nth-child(3), .t2-table td:nth-child(3) { width: 62%; }
.struct-line { margin-bottom: 1.1pt; }
.struct-k { font-weight: 700; color: #0f172a; }
.struct-lim { color: #9a3412; }

.reading-list {
  margin: 5pt 0 0 0; padding: 7pt 11pt 6.5pt 21pt; background: #f0fdfa;
  border: 1px solid #99f6e4; border-left: 3.5px solid #0f766e; border-radius: 7px;
  font-size: 7.85pt; line-height: 1.45; break-inside: avoid;
}
.reading-list li { margin-bottom: 3pt; }
.usage-box {
  margin-top: 6pt; padding: 5.5pt 9pt; background: #f8fafc; border: 1px solid #cbd5e1;
  border-radius: 6px; font-size: 7.3pt; color: #475569; break-inside: avoid;
}
"""


DEFAULT_TOPIC_ORDER = [
    "世界模型与 WAM",
    "VLA 与通用操作",
    "具身 Agent 与规划",
    "灵巧手与触觉",
    "人形与腿式控制",
    "具身评测与安全",
]


def ordered_topic_groups(papers: List[Dict[str, Any]], digest: Dict[str, Any]) -> List[tuple[str, List[Dict[str, Any]]]]:
    order = digest.get("topic_display_order") or DEFAULT_TOPIC_ORDER
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for p in papers:
        grouped.setdefault(p.get("sub_topic") or "VLA 与通用操作", []).append(p)
    ordered_keys = [t for t in order if t in grouped] + [t for t in grouped if t not in order]
    return [(k, grouped[k]) for k in ordered_keys]


def fmt_authors_line(p: Dict[str, Any]) -> str:
    orgs = ", ".join(p.get("affiliations_norm") or []) or "未在首页标明机构"
    pis = p.get("matched_pis") or []
    pi_str = f"（核验 PI：{', '.join(pis[:5])}）" if pis else ""
    auth_preview = ", ".join(p.get("authors", [])[:5]) + (" 等" if len(p.get("authors", [])) > 5 else "")
    if pi_str:
        return f"**{orgs}**{pi_str}"
    return f"**{orgs}** — {auth_preview}"


def fmt_score_text(p: Dict[str, Any]) -> str:
    fb = p.get("frontier_bonus", 0.0)
    fb_str = f" + 前沿 {fb:.2f}" if fb else ""
    return (
        f"综合 {p.get('final_score', 0):.1f} "
        f"(内容 {p.get('content_score', 0):.1f} [相关{p.get('relevance_score',0)}/创新{p.get('novelty_score',0)}/扎实{p.get('rigor_score',0)}] "
        f"+ 先验 {p.get('prior_score', 0):.1f}{fb_str})"
    )


def fmt_fulltext_label(src: str) -> str:
    return {"html5": "HTML5正文精读", "pdf": "PDF正文精读", "abstract_only": "摘要精读"}.get(src, "摘要精读")


def render_markdown(digest: Dict[str, Any], out_md: Path) -> None:
    st = digest["stats"]
    meta = digest["meta"]
    usage = digest.get("llm_usage", {})
    cats = digest.get("categories") or list(meta.keys())
    cat_str = " / ".join(f"`{c}`" for c in cats)

    lines: List[str] = []
    lines.append(f"# EmbodiedRadar 具身智能论文精读日报（{digest['listing_date']}）\n")
    lines.append(f"> [!NOTE]")
    lines.append(f"> **抓取批次**：`{digest['listing_date']}`（覆盖 {cat_str}）。")
    lines.append(f"> **核心聚焦（优先前置）**：世界模型/WAM · VLA/通用操作 · 具身 Agent · 灵巧手/触觉 · 人形/腿式控制 · 具身评测与安全（深度结合大模型/基础模型前沿工作优先排序）。")
    lines.append(
        f"> **筛选机制**：本地去重机构/PI核验（含 PDF 首页回退） + DeepSeek (`{usage.get('fast_model', 'disabled')}`) "
        f"Stage A 质量 Rubric 初筛（内容分主导 + WAM/VLA/Agent 与基础模型前沿加权） + Stage B Tier 1 正文五段式深度精读 + 原文数字回验。\n"
    )

    lines.append("## 一、筛选漏斗与统计\n")
    lines.append("| 板块 | 列表日期 | 新投稿 (New) | 交叉 (Cross) | 更新 (Replacement) |")
    lines.append("| :--- | :--- | :---: | :---: | :---: |")
    for cat, m in meta.items():
        lines.append(f"| `{cat}` | {m['listing_date']} | {m['new_count']} | {m['cross_count']} | {m['replacement_count']} |")
    lines.append(
        f"| **去重合计** | — | **{st['unique_new_cross']}（New + Cross）** | — | **{st['unique_replacements']}（Replacement-only）** |\n"
    )
    lines.append(
        f"- 漏斗流转：去重总计 **{st['unique_total']}** 篇 → 新投/交叉预筛 **{st['candidates_new_cross']}** 篇 → "
        f"Stage A 评估 **{st.get('screened_new_cross', st['candidates_new_cross'])}** 篇 → "
        f"去噪留存核心具身 **{st['llm_kept_new_cross']}** 篇 → "
        f"**Tier 1 五段精读 {st['tier1_count']} 篇** ｜ **Tier 2 结构化速览 {st['tier2_count']} 篇** ｜ **重要更新 {st['repl_count']} 篇**。\n"
    )

    if digest.get("trends"):
        lines.append("## 二、核心趋势速览\n")
        for idx, t in enumerate(digest["trends"][:4], 1):
            lines.append(f"{idx}. **{t.get('title', '')}**：{t.get('detail', '')}")
        lines.append("")

    # Tier 1: Five-part deep reading cards in fixed strategic topic order (WAM -> VLA -> Agent first!)
    lines.append(f"## 三、Tier 1：S 级深度精读（{len(digest['tier1'])} 篇 · 正文五段式解析）\n")
    num = 1
    for topic, plist in ordered_topic_groups(digest["tier1"], digest):
        lines.append(f"### {topic}（{len(plist)} 篇）\n")
        for p in plist:
            venue = f" **`{p['venue']}`**" if p.get("venue") else ""
            fm_b = " `基础模型/FM`" if p.get("uses_foundation_model") else ""
            real_b = " `真机验证`" if p.get("has_real_robot") else ""
            ft_b = f" `{fmt_fulltext_label(p.get('fulltext_source', 'abstract_only'))}`"
            proj = f" · [Project/Code]({p['links'][0]})" if p.get("links") else ""
            warn = f" ⚠️`待复核数字: {', '.join(p['hallucination_warnings'])}`" if p.get("hallucination_warnings") else ""
            lines.append(f"{num}. **[{p['title']}]({p['url']})** (`{p['source_cat']}`){venue}{fm_b}{real_b}{ft_b}{proj}{warn}")
            lines.append(f"   - **单位与评分**：{fmt_authors_line(p)} ｜ `{fmt_score_text(p)}`")
            lines.append(f"   - **1. 问题与动机**：{p.get('problem_and_motivation') or p.get('problem_short', '')}")
            lines.append(f"   - **2. 核心方法**：{p.get('method_mechanism') or p.get('method_short', '')}")
            lines.append(f"   - **3. 实验效果**：{p.get('empirical_results') or p.get('result_short', '')}")
            contribs = [c.rstrip("。；; ") for c in (p.get("core_contributions") or []) if c.strip()]
            if contribs:
                lines.append("   - **4. 核心贡献**：" + "；".join(contribs) + "。")
            lim_auth = re.sub(r"^(?:【?作者自述】?[:：]\s*)+", "", (p.get("limitations_author") or "正文未单列").strip())
            lim_crit = re.sub(r"^(?:【?审稿视角】?[:：]\s*)+", "", (p.get("limitations_critical") or p.get("limitation_cue") or "").strip())
            lines.append(f"   - **5. 局限与缺陷**：【作者自述】{lim_auth} 【审稿视角】{lim_crit}")
            lines.append("")
            num += 1

    # Tier 2: Structured quick-scan (ZERO hard char truncation!)
    lines.append(f"## 四、Tier 2：A 级结构化速览（{len(digest['tier2'])} 篇）\n")
    lines.append("| 论文与方向 | 单位 / 评分 / 标签 | 结构化要点（问题 · 方法 · 效果 · 局限线索） |")
    lines.append("| :--- | :--- | :--- |")
    for p in digest["tier2"]:
        title_s = p.get("title_short") or p["title"][:48]
        orgs = ", ".join((p.get("affiliations_norm") or [])[:3]) or "未标明"
        pis = p.get("matched_pis") or []
        org_cell = orgs + (f" ({', '.join(pis[:2])})" if pis else "")
        badges = []
        if p.get("venue"):
            badges.append(f"**{p['venue']}**")
        if p.get("uses_foundation_model"):
            badges.append("`FM`")
        if p.get("has_real_robot"):
            badges.append("`真机`")
        if p.get("links"):
            badges.append(f"[Code/Proj]({p['links'][0]})")
        badge_str = " ".join(badges)
        score_s = f"`{p.get('final_score', 0):.1f}` (内{p.get('content_score', 0):.1f})"
        warn = " ⚠️" if p.get("hallucination_warnings") else ""
        parts = []
        if p.get("problem_short"):
            parts.append(f"**问题**：{p['problem_short']}")
        if p.get("method_short"):
            parts.append(f"**方法**：{p['method_short']}")
        if p.get("result_short"):
            parts.append(f"**效果**：{p['result_short']}{warn}")
        if p.get("limitation_cue"):
            parts.append(f"**局限线索**：{p['limitation_cue']}")
        body_cell = "<br>".join(parts)
        lines.append(
            f"| [{title_s}]({p['url']})<br>`{p['id']}` · {p.get('sub_topic', '')} | "
            f"{org_cell}<br>{score_s} {badge_str} | {body_cell} |"
        )
    lines.append("")

    # Replacements (ZERO truncation!)
    if digest.get("replacements"):
        lines.append(f"## 五、特别附录：重要更新精选（全板块具身 Replacements，{len(digest['replacements'])} 篇）\n")
        lines.append("| 论文与方向 | 单位 / 会议 / 评分 | 更新与核心要点 |")
        lines.append("| :--- | :--- | :--- |")
        for p in digest["replacements"]:
            title_s = p.get("title_short") or p["title"][:46]
            orgs = ", ".join((p.get("affiliations_norm") or [])[:3]) or "未标明"
            pis = p.get("matched_pis") or []
            org_cell = orgs + (f" ({', '.join(pis[:2])})" if pis else "")
            v = f"**{p['venue']}** · " if p.get("venue") else ""
            score_s = f"`{p.get('final_score', 0):.1f}`"
            parts = []
            if p.get("problem_short"):
                parts.append(f"**问题**：{p['problem_short']}")
            if p.get("method_short"):
                parts.append(f"**方法**：{p['method_short']}")
            if p.get("result_short"):
                parts.append(f"**效果**：{p['result_short']}")
            lines.append(
                f"| [{title_s}]({p['url']})<br>`{p['id']}` · `{p['source_cat']}` | "
                f"{org_cell}<br>{v}{score_s} | {'<br>'.join(parts)} |"
            )
        lines.append("")

    if digest.get("reading_route"):
        lines.append("## 六、推荐阅读路线\n")
        for line in digest["reading_route"]:
            lines.append(f"- {line}")
        lines.append("")

    if usage:
        lines.append("---")
        lines.append(
            f"*DeepSeek API 消耗统计：模型 `{usage.get('fast_model', 'disabled')}` ｜ "
            f"总调用 {usage.get('calls', 0)} 次（Stage A 初筛 {usage.get('stage_a_calls', 0)} + Stage B 正文精读 {usage.get('stage_b_calls', 0)}）｜ "
            f"Prompt {usage.get('prompt_tokens', 0):,} tok（Cache 命中 {usage.get('cache_hit_tokens', 0):,}）｜ "
            f"Completion {usage.get('completion_tokens', 0):,} tok ｜ "
            f"耗时 {usage.get('elapsed_sec', 0)}s ｜ 数字回验预警 {usage.get('papers_with_num_warnings', 0)} 篇*"
        )

    out_md.write_text("\n".join(lines), encoding="utf-8")


def render_pdf(digest: Dict[str, Any], out_html: Path, out_pdf: Path) -> None:
    from playwright.sync_api import sync_playwright

    st = digest["stats"]
    meta = digest["meta"]
    usage = digest.get("llm_usage", {})
    cats = digest.get("categories") or list(meta.keys())

    # Stats rows
    stat_rows = []
    for cat, m in meta.items():
        stat_rows.append(
            f"<tr><td><code>{esc(cat)}</code></td><td>{esc(m['listing_date'])}</td>"
            f'<td style="text-align:center">{m["new_count"]}</td>'
            f'<td style="text-align:center">{m["cross_count"]}</td>'
            f'<td style="text-align:center">{m["replacement_count"]}</td></tr>'
        )
    stat_rows.append(
        f"<tr><td>去重合计</td><td>—</td>"
        f'<td style="text-align:center" colspan="2">{st["unique_new_cross"]}（New + Cross）</td>'
        f'<td style="text-align:center">{st["unique_replacements"]}（Replacement-only）</td></tr>'
    )

    # Trends
    trends_html = ""
    if digest.get("trends"):
        t_cards = "".join(
            f'<div class="trend-card"><div class="trend-idx">0{i}</div>'
            f'<div><strong>{esc(t.get("title",""))}</strong>：{esc(pretty_math(t.get("detail","")))}</div></div>'
            for i, t in enumerate(digest["trends"][:4], 1)
        )
        trends_html = f'<h2 class="sec-h2">二、核心趋势速览</h2><div class="trends-grid">{t_cards}</div>'

    # Tier 1 Five-Part Deep Reading Cards in strategic topic order (WAM -> VLA -> Agent first!)
    t1_blocks = [
        f'<h2 class="sec-h2">三、Tier 1：S 级深度精读（{len(digest["tier1"])} 篇 · 正文五段式解析）</h2>'
    ]
    num = 1
    for topic, plist in ordered_topic_groups(digest["tier1"], digest):
        t1_blocks.append(f'<h3 class="sec-h3">{esc(topic)}（{len(plist)} 篇）</h3>')
        for p in plist:
            v_badge = f'<span class="badge badge-venue">{esc(p["venue"])}</span>' if p.get("venue") else ""
            fm_badge = '<span class="badge badge-fm">基础模型/FM</span>' if p.get("uses_foundation_model") else ""
            real_badge = '<span class="badge badge-real">真机验证</span>' if p.get("has_real_robot") else ""
            ft_badge = f'<span class="badge badge-ft">{esc(fmt_fulltext_label(p.get("fulltext_source", "abstract_only")))}</span>'
            w_badge = '<span class="badge badge-warn">待核对数字</span>' if p.get("hallucination_warnings") else ""
            ext_link = f' <a class="ext" href="{esc(p["links"][0])}">[Project/Code]</a>' if p.get("links") else ""
            fb = p.get("frontier_bonus", 0.0)
            fb_part = f' · 前沿 +{fb:.2f}' if fb else ""
            score_badge = (
                f'<span class="badge badge-score">综合 {p.get("final_score", 0):.1f}</span>'
                f'<span class="badge badge-sub">内容 {p.get("content_score", 0):.1f} · '
                f'相关{p.get("relevance_score",0)}/创新{p.get("novelty_score",0)}/扎实{p.get("rigor_score",0)} · '
                f'先验 {p.get("prior_score", 0):.1f}{fb_part}</span>'
            )

            contribs = p.get("core_contributions") or []
            if contribs:
                contrib_html = '<ul class="contrib-list">' + "".join(
                    f"<li>{inline_md_for_html(c)}</li>" for c in contribs
                ) + "</ul>"
            else:
                contrib_html = inline_md_for_html(p.get("method_short", ""))

            lim_auth_raw = re.sub(r"^(?:【?作者自述】?[:：]\s*)+", "", (p.get("limitations_author") or "正文未单列").strip())
            lim_crit_raw = re.sub(r"^(?:【?审稿视角】?[:：]\s*)+", "", (p.get("limitations_critical") or p.get("limitation_cue") or "").strip())
            lim_auth = esc(lim_auth_raw)
            lim_crit = esc(lim_crit_raw)
            lim_html = (
                f'<div class="lim-split">'
                f'<div><span class="lim-tag">作者自述：</span>{pretty_math(lim_auth)}</div>'
                f'<div><span class="lim-crit">审稿视角：</span>{pretty_math(lim_crit)}</div>'
                f'</div>'
            )

            t1_blocks.append(
                f'<div class="deep-card">'
                f'  <div class="paper-head">'
                f'    <span class="paper-num">{num}</span>'
                f'    <div class="paper-title"><a href="{esc(p["url"])}">{esc(p["title"])}</a> '
                f'      <code>{esc(p["source_cat"])}</code>{v_badge}{fm_badge}{real_badge}{ft_badge}{ext_link}{w_badge}</div>'
                f'    <span class="paper-id">arXiv:{esc(p["id"])}</span>'
                f'  </div>'
                f'  <div class="meta-bar">'
                f'    <span class="meta-orgs">{inline_md_for_html(fmt_authors_line(p))}</span>'
                f'    <span>{score_badge}</span>'
                f'  </div>'
                f'  <div class="five-grid">'
                f'    <div class="five-row"><span class="five-lbl lbl-prob">问题与动机</span><div class="five-body">{inline_md_for_html(p.get("problem_and_motivation") or p.get("problem_short", ""))}</div></div>'
                f'    <div class="five-row"><span class="five-lbl lbl-meth">核心方法</span><div class="five-body">{inline_md_for_html(p.get("method_mechanism") or p.get("method_short", ""))}</div></div>'
                f'    <div class="five-row"><span class="five-lbl lbl-res">实验效果</span><div class="five-body">{inline_md_for_html(p.get("empirical_results") or p.get("result_short", ""))}</div></div>'
                f'    <div class="five-row"><span class="five-lbl lbl-con">核心贡献</span><div class="five-body">{contrib_html}</div></div>'
                f'    <div class="five-row"><span class="five-lbl lbl-lim">局限与缺陷</span><div class="five-body">{lim_html}</div></div>'
                f'  </div>'
                f'</div>'
            )
            num += 1

    # Tier 2 structured table (ZERO truncation!)
    def build_struct_rows(papers_list: List[Dict[str, Any]], include_lim: bool = True) -> str:
        rows = []
        for p in papers_list:
            title_s = esc(p.get("title_short") or p["title"][:48])
            orgs = ", ".join((p.get("affiliations_norm") or [])[:3]) or "未标明"
            pis = p.get("matched_pis") or []
            org_cell = esc(orgs) + (f"<br><strong>{esc(', '.join(pis[:2]))}</strong>" if pis else "")
            v_badge = f'<span class="badge badge-venue">{esc(p["venue"])}</span>' if p.get("venue") else f'<code>{esc(p["source_cat"])}</code>'
            fm_badge = '<span class="badge badge-fm">FM</span>' if p.get("uses_foundation_model") else ""
            r_badge = '<span class="badge badge-real">真机</span>' if p.get("has_real_robot") else ""
            w_badge = '<span class="badge badge-warn">核对</span>' if p.get("hallucination_warnings") else ""
            ext_link = f' <a href="{esc(p["links"][0])}">[Code]</a>' if p.get("links") else ""
            score_line = f'<span class="badge badge-score">{p.get("final_score", 0):.1f}</span><span class="badge badge-sub">内{p.get("content_score", 0):.1f}</span>'

            body_lines = []
            if p.get("problem_short"):
                body_lines.append(f'<div class="struct-line"><span class="struct-k">问题：</span>{inline_md_for_html(p["problem_short"])}</div>')
            if p.get("method_short"):
                body_lines.append(f'<div class="struct-line"><span class="struct-k">方法：</span>{inline_md_for_html(p["method_short"])}</div>')
            if p.get("result_short"):
                body_lines.append(f'<div class="struct-line"><span class="struct-k">效果：</span>{inline_md_for_html(p["result_short"])}{w_badge}</div>')
            if include_lim and p.get("limitation_cue"):
                body_lines.append(f'<div class="struct-line struct-lim"><span class="struct-k">局限线索：</span>{inline_md_for_html(p["limitation_cue"])}</div>')

            rows.append(
                f'<tr>'
                f'<td><code>{esc(p["id"])}</code><br><span style="color:#64748b;font-size:6.6pt">{esc(p.get("sub_topic",""))}</span><br>{score_line}</td>'
                f'<td><strong><a href="{esc(p["url"])}">{title_s}</a></strong>{ext_link}<br>{org_cell}<br>{v_badge}{fm_badge}{r_badge}</td>'
                f'<td>{"".join(body_lines)}</td>'
                f'</tr>'
            )
        return "".join(rows)

    t2_rows_html = build_struct_rows(digest["tier2"], include_lim=True)

    repl_html = ""
    if digest.get("replacements"):
        repl_rows_html = build_struct_rows(digest["replacements"], include_lim=False)
        repl_html = (
            f'<h2 class="sec-h2 page-break-before">五、特别附录：重要更新精选（全板块具身 Replacements，{len(digest["replacements"])} 篇）</h2>'
            f'<div class="callout callout-important">以下为 <code>{esc(digest["listing_date"])}</code> 的重要 Replacement 更新稿（覆盖全部 {len(cats)} 个板块的具身核心工作，非当日首发），多为新近顶会录用、开源发布或重大实验扩充。</div>'
            f'<table class="data-table t2-table"><thead><tr><th>ID / 方向 / 分值</th><th>标题 / 单位 / 状态</th><th>核心问题 · 方法 · 实验效果</th></tr></thead>'
            f'<tbody>{repl_rows_html}</tbody></table>'
        )

    route_html = ""
    if digest.get("reading_route"):
        li = "".join(f"<li>{inline_md_for_html(x)}</li>" for x in digest["reading_route"])
        route_html = f'<h2 class="sec-h2">六、推荐阅读路线</h2><ul class="reading-list">{li}</ul>'

    usage_html = ""
    if usage:
        usage_html = (
            f'<div class="usage-box"><strong>流水线成本与校验统计：</strong>'
            f'模型 <code>{esc(usage.get("fast_model","none"))}</code> · '
            f'调用 {usage.get("calls",0)} 次（Stage A {usage.get("stage_a_calls",0)} + Stage B 正文精读 {usage.get("stage_b_calls",0)}）· '
            f'Prompt {usage.get("prompt_tokens",0):,} tok（Cache 命中 {usage.get("cache_hit_tokens",0):,}）· '
            f'Completion {usage.get("completion_tokens",0):,} tok · '
            f'耗时 {usage.get("elapsed_sec",0)}s · '
            f'原文数字回验预警 {usage.get("papers_with_num_warnings",0)} 篇</div>'
        )

    cat_header = " · ".join(cats)
    doc_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>EmbodiedRadar 具身智能论文精读日报（{esc(digest['listing_date'])}）</title><style>{CSS}</style></head>
<body>
  <header class="hero">
    <div class="hero-eyebrow">EmbodiedRadar v2 · Quality-First Two-Stage Pipeline · {esc(digest['listing_date'])}</div>
    <h1>具身智能论文精读日报</h1>
    <p class="hero-sub">覆盖 {esc(cat_header)} ｜ 优先前置 World Model/WAM · VLA · 具身 Agent 与大模型融合前沿</p>
    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-val">{st['unique_total']:,}</div><div class="kpi-lbl">去重抓取总数</div></div>
      <div class="kpi-card"><div class="kpi-val">{st.get('screened_new_cross', st['candidates_new_cross'])}</div><div class="kpi-lbl">Stage A 质量初筛</div></div>
      <div class="kpi-card"><div class="kpi-val">{st['tier1_count']}</div><div class="kpi-lbl">Tier 1 · 五段精读</div></div>
      <div class="kpi-card"><div class="kpi-val">{st['tier2_count']}</div><div class="kpi-lbl">Tier 2 · 结构速览</div></div>
      <div class="kpi-card"><div class="kpi-val">{st['repl_count']}</div><div class="kpi-lbl">重要更新 (Repl.)</div></div>
    </div>
  </header>

  <div class="callout callout-note"><strong>筛选与防幻觉说明：</strong>核心优先展示<strong>世界模型/WAM、VLA/通用操作、具身 Agent</strong>以及深度结合大模型/基础模型的前沿进展，并覆盖灵巧手/触觉、人形控制与具身评测安全（自动过滤自动驾驶、无人机避障、纯问卷社科与灌水文）。排序采用 <code>综合分 = 内容分(0–10) + 0.55×先验分(0–5) + 前沿方向/大模型加成(0–1.05)</code>，Tier 1 设内容硬门槛且支持黑马直通，自动抓取正文生成五段式精读卡并做数字回验。</div>

  <h2 class="sec-h2">一、筛选漏斗与统计</h2>
  {build_funnel_svg(st, cats)}
  <table class="data-table compact-stats-table">
    <thead><tr><th>板块</th><th>列表日期</th><th style="text-align:center">新投稿 (New)</th><th style="text-align:center">交叉 (Cross)</th><th style="text-align:center">更新 (Replacement)</th></tr></thead>
    <tbody>{"".join(stat_rows)}</tbody>
  </table>
  {usage_html}

  {trends_html}
  {"".join(t1_blocks)}

  <h2 class="sec-h2 page-break-before">四、Tier 2：A 级结构化速览（{len(digest['tier2'])} 篇）</h2>
  <table class="data-table t2-table">
    <thead><tr><th>ID / 方向 / 分值</th><th>标题 / 单位 / 状态</th><th>核心问题 · 方法 · 实验效果 · 局限线索</th></tr></thead>
    <tbody>{t2_rows_html}</tbody>
  </table>

  {repl_html}
  {route_html}
</body></html>"""

    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc_html, encoding="utf-8")

    header_tpl = (
        f'<div style="width:100%;font-family:Noto Sans CJK SC,sans-serif;font-size:6.8pt;'
        f'color:#64748b;padding:0 12mm;display:flex;justify-content:space-between;">'
        f'<span>EmbodiedRadar v2 具身智能论文精读日报（{esc(digest["listing_date"])}）</span>'
        f'<span>质量主导排序 · 正文五段式精读</span></div>'
    )
    footer_tpl = (
        f'<div style="width:100%;font-family:Noto Sans CJK SC,sans-serif;font-size:6.8pt;'
        f'color:#64748b;padding:0 12mm;display:flex;justify-content:space-between;">'
        f'<span>数据来源：arXiv.org（{esc(cat_header)}）</span>'
        f'<span>第 <span class="pageNumber"></span> / <span class="totalPages"></span> 页</span></div>'
    )

    with sync_playwright() as p:
        kw = {"headless": True}
        if os.path.exists("/usr/bin/google-chrome"):
            kw["executable_path"] = "/usr/bin/google-chrome"
        browser = p.chromium.launch(**kw)
        page = browser.new_page()
        page.goto(f"file://{out_html.resolve()}", wait_until="load")
        page.emulate_media(media="print")
        page.wait_for_timeout(300)
        page.pdf(
            path=str(out_pdf),
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template=header_tpl,
            footer_template=footer_tpl,
            margin={"top": "14mm", "bottom": "15mm", "left": "12mm", "right": "12mm"},
        )
        browser.close()
