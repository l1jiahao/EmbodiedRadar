import html
import os
import re
from pathlib import Path
from typing import Dict, Any, List


def esc(s: str) -> str:
    return html.escape(str(s or ""))


def pretty_math(s: str) -> str:
    s = s.replace("π_0.5", "π<sub>0.5</sub>").replace("π₀.₅", "π<sub>0.5</sub>")
    s = s.replace("ReF^2T", "ReF<sup>2</sup>T").replace("ReF²T", "ReF<sup>2</sup>T")
    s = s.replace("R^2", "R<sup>2</sup>").replace("r=", "<i>r</i>=")
    return s


def inline_md_for_html(text: str) -> str:
    t = esc(text)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = pretty_math(t)
    return t


def build_funnel_svg(stats: Dict[str, Any]) -> str:
    return f"""
<div class="funnel-wrap">
  <svg viewBox="0 0 820 156" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="论文抓取与分层过滤漏斗">
    <defs>
      <linearGradient id="gBlue" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#1e3a5f"/>
        <stop offset="100%" stop-color="#2b5a8c"/>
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

    <rect x="8" y="34" width="152" height="86" rx="10" fill="url(#gBlue)"/>
    <text x="84" y="64" text-anchor="middle" fill="#bfdbfe" font-size="11" font-weight="600">5 大板块去重总计</text>
    <text x="84" y="92" text-anchor="middle" fill="#ffffff" font-size="22" font-weight="700">{stats['unique_total']:,} 篇</text>
    <text x="84" y="109" text-anchor="middle" fill="#dbeafe" font-size="9.5">RO · CV · AI · LG · CL</text>

    <path d="M 160 62 C 185 62, 185 44, 208 44" stroke="#64748b" stroke-width="1.6" fill="none" marker-end="url(#arrow)"/>
    <path d="M 160 92 C 185 92, 185 112, 208 112" stroke="#64748b" stroke-width="1.6" fill="none" marker-end="url(#arrow)"/>

    <rect x="212" y="12" width="158" height="62" rx="8" fill="#f0f9ff" stroke="#0284c7" stroke-width="1.4"/>
    <text x="291" y="35" text-anchor="middle" fill="#0369a1" font-size="10.5" font-weight="600">新投稿 &amp; 交叉 (New+Cross)</text>
    <text x="291" y="58" text-anchor="middle" fill="#0c4a6e" font-size="17" font-weight="700">{stats['unique_new_cross']:,} 篇</text>

    <rect x="212" y="84" width="158" height="60" rx="8" fill="#fffbeb" stroke="#d97706" stroke-width="1.4"/>
    <text x="291" y="107" text-anchor="middle" fill="#b45309" font-size="10.5" font-weight="600">更新稿 (Replacements)</text>
    <text x="291" y="129" text-anchor="middle" fill="#78350f" font-size="17" font-weight="700">{stats['unique_replacements']:,} 篇</text>

    <line x1="370" y1="43" x2="404" y2="43" stroke="#64748b" stroke-width="1.6" marker-end="url(#arrow)"/>
    <line x1="370" y1="114" x2="404" y2="114" stroke="#64748b" stroke-width="1.6" marker-end="url(#arrow)"/>

    <rect x="408" y="12" width="166" height="62" rx="8" fill="#f0fdfa" stroke="#0d9488" stroke-width="1.4"/>
    <text x="491" y="34" text-anchor="middle" fill="#0f766e" font-size="10.5" font-weight="600">具身候选池（LLM 复核）</text>
    <text x="491" y="54" text-anchor="middle" fill="#134e4a" font-size="15.5" font-weight="700">{stats['candidates_new_cross']} 篇</text>
    <text x="491" y="67" text-anchor="middle" fill="#115e59" font-size="9">DeepSeek 筛出 {stats['llm_kept_new_cross']} 篇有效</text>

    <rect x="408" y="84" width="166" height="60" rx="8" fill="#fffbeb" stroke="#d97706" stroke-width="1.4"/>
    <text x="491" y="106" text-anchor="middle" fill="#b45309" font-size="10.5" font-weight="600">cs.RO 重点更新候选</text>
    <text x="491" y="129" text-anchor="middle" fill="#78350f" font-size="15.5" font-weight="700">{stats['candidates_repl']} 篇</text>

    <line x1="574" y1="43" x2="606" y2="43" stroke="#64748b" stroke-width="1.6" marker-end="url(#arrow)"/>
    <line x1="574" y1="114" x2="606" y2="114" stroke="#64748b" stroke-width="1.6" marker-end="url(#arrow)"/>

    <rect x="610" y="10" width="202" height="66" rx="8" fill="url(#gTeal)"/>
    <text x="711" y="30" text-anchor="middle" fill="#ccfbf1" font-size="10" font-weight="600">白名单 + 语义核验 · 最终入选</text>
    <text x="711" y="50" text-anchor="middle" fill="#ffffff" font-size="14" font-weight="700">Tier 1: {stats['tier1_count']}  |  Tier 2: {stats['tier2_count']}</text>
    <text x="711" y="66" text-anchor="middle" fill="#e6fffa" font-size="10">细分方向补充关注: {stats['supp_count']} 篇</text>

    <rect x="610" y="84" width="202" height="60" rx="8" fill="url(#gAmber)"/>
    <text x="711" y="106" text-anchor="middle" fill="#fef3c7" font-size="10" font-weight="600">特别附录 · 重要更新精选</text>
    <text x="711" y="129" text-anchor="middle" fill="#ffffff" font-size="15.5" font-weight="700">{stats['repl_count']} 篇</text>
  </svg>
</div>
"""


CSS = """
@page { size: A4 portrait; margin: 15mm 13mm 16mm 13mm; }
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; background: #fff; color: #1e293b;
  font-family: "Noto Sans CJK SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "WenQuanYi Zen Hei", sans-serif;
  font-size: 9pt; line-height: 1.5;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
a { color: #0369a1; text-decoration: none; }
code {
  font-family: "Noto Sans Mono CJK SC", "SF Mono", "Menlo", "Consolas", monospace; font-size: 7.4pt;
  background: #f1f5f9; color: #0f172a; padding: 0.4pt 2.6pt; border-radius: 3px;
}
.hero {
  background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 58%, #0f766e 100%);
  color: #fff; padding: 17pt 19pt 14pt 19pt; border-radius: 10px; margin-bottom: 10pt;
}
.hero-eyebrow {
  display: inline-block; font-size: 7.3pt; font-weight: 600; letter-spacing: 0.08em;
  text-transform: uppercase; color: #99f6e4; background: rgba(255,255,255,0.12);
  padding: 2pt 7pt; border-radius: 999px; margin-bottom: 6pt;
}
.hero h1 { margin: 0 0 4pt 0; font-size: 18.5pt; line-height: 1.24; font-weight: 700; }
.hero-sub { margin: 0; font-size: 8.6pt; color: #cbd5e1; }
.kpi-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 7pt; margin-top: 11pt; }
.kpi-card {
  background: rgba(255,255,255,0.11); border: 1px solid rgba(255,255,255,0.18);
  border-radius: 7px; padding: 6pt 7pt; text-align: center;
}
.kpi-val { font-size: 13.5pt; font-weight: 700; line-height: 1.15; color: #fff; }
.kpi-lbl { font-size: 7pt; color: #dbeafe; margin-top: 2pt; }
.callout {
  border-radius: 6px; padding: 6.5pt 9.5pt; margin: 7pt 0 9pt 0;
  font-size: 8pt; line-height: 1.45; break-inside: avoid;
}
.callout-note { background: #f0f9ff; border-left: 3.5px solid #0284c7; color: #0c4a6e; }
.callout-important { background: #fffbeb; border-left: 3.5px solid #d97706; color: #78350f; }
.sec-h2 {
  font-size: 12.4pt; font-weight: 700; color: #0f172a;
  margin: 11pt 0 5.5pt 0; padding-bottom: 3pt; border-bottom: 2px solid #0f766e; break-after: avoid;
}
.page-break-before { break-before: page; margin-top: 0; }
.sec-h3 {
  font-size: 9.6pt; font-weight: 700; color: #1e3a5f; margin: 8pt 0 4pt 0;
  padding: 2pt 0 2pt 6.5pt; border-left: 3px solid #2563eb; background: #f8fafc; break-after: avoid;
}
.funnel-wrap {
  margin: 6pt 0 8pt 0; padding: 6pt 8pt; border: 1px solid #e2e8f0;
  border-radius: 8px; background: #f8fafc; break-inside: avoid;
}
.trends-grid {
  display: grid; grid-template-columns: 1fr 1fr; gap: 6pt; margin: 5pt 0 9pt 0; break-inside: avoid;
}
.trend-card {
  background: #f8fafc; border: 1px solid #e2e8f0; border-top: 2.5px solid #0f766e;
  border-radius: 6px; padding: 6pt 8pt; font-size: 7.85pt; line-height: 1.42; color: #334155;
}
.trend-idx { font-size: 10.2pt; font-weight: 800; color: #0d9488; margin-bottom: 1.5pt; line-height: 1; }
.paper-card {
  border: 1px solid #e2e8f0; border-left: 3.5px solid #1e3a5f; border-radius: 6px;
  padding: 4.8pt 8pt 4.3pt 8pt; margin-bottom: 4.8pt; background: #fff; break-inside: avoid;
}
.paper-head { display: flex; align-items: flex-start; gap: 5.5pt; margin-bottom: 2.4pt; }
.paper-num {
  flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center;
  width: 14pt; height: 14pt; border-radius: 3.5px; background: #1e3a5f; color: #fff;
  font-size: 7.1pt; font-weight: 700; margin-top: 0.7pt;
}
.paper-title { flex: 1; font-size: 8.55pt; font-weight: 700; color: #0f172a; line-height: 1.3; }
.paper-title a { color: #0f172a; }
.paper-title a.ext { color: #0369a1; font-weight: 600; font-size: 7.3pt; }
.paper-id {
  flex-shrink: 0; font-family: "Noto Sans Mono CJK SC", monospace; font-size: 6.7pt;
  color: #475569; background: #f1f5f9; padding: 1pt 3.8pt; border-radius: 3px; margin-top: 0.7pt;
}
.paper-bullets { margin: 0; padding-left: 18pt; font-size: 7.7pt; line-height: 1.39; color: #334155; }
.paper-bullets li { margin-bottom: 1.2pt; }
.badge {
  display: inline-block; font-size: 6.4pt; font-weight: 700; padding: 0.5pt 3.5pt;
  border-radius: 3px; vertical-align: middle; white-space: nowrap; margin-left: 2pt;
}
.badge-venue { background: #dbeafe; color: #1e40af; border: 0.5px solid #93c5fd; }
.badge-warn { background: #fee2e2; color: #991b1b; border: 0.5px solid #fca5a5; }
.data-table {
  width: 100%; border-collapse: collapse; margin: 5pt 0 8pt 0; font-size: 7.25pt; line-height: 1.32;
}
.data-table thead { display: table-header-group; }
.data-table tr { break-inside: avoid; }
.data-table th {
  background: #1e3a5f; color: #fff; font-weight: 600; padding: 4pt 4.5pt;
  border: 0.5px solid #1e3a5f; font-size: 7.25pt;
}
.data-table td {
  padding: 2.9pt 4.5pt; border-bottom: 0.5px solid #e2e8f0; vertical-align: top; color: #334155;
}
.data-table tbody tr:nth-child(even) td { background: #f8fafc; }
.compact-stats-table { font-size: 7.6pt; }
.compact-stats-table th { background: #334155; border-color: #334155; padding: 4pt 5pt; }
.compact-stats-table td { padding: 3.4pt 5pt; }
.compact-stats-table tbody tr:last-child td {
  background: #f1f5f9; font-weight: 600; color: #0f172a;
  border-top: 1px solid #94a3b8; border-bottom: 1px solid #94a3b8;
}
.papers-table th:nth-child(1), .papers-table td:nth-child(1) { width: 11.5%; }
.papers-table th:nth-child(2), .papers-table td:nth-child(2) { width: 21.5%; }
.papers-table th:nth-child(3), .papers-table td:nth-child(3) { width: 22%; }
.papers-table th:nth-child(4), .papers-table td:nth-child(4) { width: 11.5%; }
.papers-table th:nth-child(5), .papers-table td:nth-child(5) { width: 33.5%; }
.repl-table th:nth-child(1), .repl-table td:nth-child(1) { width: 11.5%; }
.repl-table th:nth-child(2), .repl-table td:nth-child(2) { width: 24.5%; }
.repl-table th:nth-child(3), .repl-table td:nth-child(3) { width: 29%; }
.repl-table th:nth-child(4), .repl-table td:nth-child(4) { width: 35%; }
.supp-table th:nth-child(1), .supp-table td:nth-child(1) { width: 15%; }
.supp-table th:nth-child(2), .supp-table td:nth-child(2) { width: 30%; }
.supp-table th:nth-child(3), .supp-table td:nth-child(3) { width: 55%; }
.reading-list {
  margin: 5pt 0 0 0; padding: 7.5pt 11pt 7pt 21pt; background: #f0fdfa;
  border: 1px solid #99f6e4; border-left: 3.5px solid #0f766e; border-radius: 7px;
  font-size: 7.95pt; line-height: 1.45; break-inside: avoid;
}
.reading-list li { margin-bottom: 3pt; }
.usage-box {
  margin-top: 8pt; padding: 6pt 9pt; background: #f8fafc; border: 1px solid #cbd5e1;
  border-radius: 6px; font-size: 7.5pt; color: #475569; break-inside: avoid;
}
"""


def fmt_authors_line(p: Dict[str, Any]) -> str:
    orgs = ", ".join(p.get("affiliations_norm") or []) or "未在 HTML 列出（待核验）"
    pis = p.get("matched_pis") or []
    pi_str = f"（重点学者：{', '.join(pis[:6])}）" if pis else ""
    auth_preview = ", ".join(p.get("authors", [])[:6]) + (" 等" if len(p.get("authors", [])) > 6 else "")
    if pi_str:
        return f"**{orgs}**{pi_str}"
    return f"**{orgs}** — {auth_preview}"


def render_markdown(digest: Dict[str, Any], out_md: Path) -> None:
    st = digest["stats"]
    meta = digest["meta"]
    usage = digest.get("llm_usage", {})
    lines: List[str] = []
    lines.append(f"# arXiv 具身智能论文精选报告（{digest['listing_date']}）\n")
    lines.append(f"> [!NOTE]\n> **抓取批次**：`{digest['listing_date']}`（覆盖 `cs.RO` / `cs.CV` / `cs.AI` / `cs.LG` / `cs.CL`）。")
    lines.append(f"> 本报告由混合流水线自动生成：本地 Python 抓取与白名单打分 + DeepSeek (`{usage.get('fast_model', 'disabled')}`) 并发语义复核与数字回验。\n")

    lines.append("## 一、筛选漏斗与统计\n")
    lines.append("| 板块 | 列表日期 | 新投稿 (New) | 交叉 (Cross) | 更新 (Replacement) |")
    lines.append("| :--- | :--- | :---: | :---: | :---: |")
    for cat, m in meta.items():
        lines.append(f"| `{cat}` | {m['listing_date']} | {m['new_count']} | {m['cross_count']} | {m['replacement_count']} |")
    lines.append(f"| **去重合计** | — | **{st['unique_new_cross']}（New + Cross）** | — | **{st['unique_replacements']}（Replacement-only）** |\n")

    if digest.get("trends"):
        lines.append("## 二、核心趋势速览\n")
        for idx, t in enumerate(digest["trends"][:4], 1):
            lines.append(f"{idx}. **{t.get('title', '')}**：{t.get('detail', '')}")
        lines.append("")

    # Tier 1 grouped by sub_topic
    lines.append(f"## 三、Tier 1：S 级必读论文（{len(digest['tier1'])} 篇）\n")
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for p in digest["tier1"]:
        topic = p.get("sub_topic") or "其他具身方向"
        grouped.setdefault(topic, []).append(p)
    num = 1
    for topic, plist in grouped.items():
        lines.append(f"### {topic}（{len(plist)} 篇）\n")
        for p in plist:
            venue = f" **`{p['venue']}`**" if p.get("venue") else ""
            proj = f" · [Project/Code]({p['links'][0]})" if p.get("links") else ""
            warn = " ⚠️`待复核数字`" if p.get("hallucination_warnings") else ""
            lines.append(f"{num}. **[{p['title']}]({p['url']})** (`{p['source_cat']}`){venue}{proj}{warn}")
            lines.append(f"   - **单位与学者**：{fmt_authors_line(p)}")
            lines.append(f"   - **核心看点**：{p.get('highlight_cn') or p.get('abstract', '')[:160]}")
            lines.append("")
            num += 1

    # Tier 2 table
    lines.append(f"## 四、Tier 2：A 级值得关注论文（{len(digest['tier2'])} 篇）\n")
    lines.append("| arXiv ID | 标题与链接 | 核验单位 / 重点学者 | 状态 / 会议 | 核心亮点与关键指标 |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")
    for p in digest["tier2"]:
        title_s = p.get("title_short") or p["title"][:48]
        orgs = ", ".join((p.get("affiliations_norm") or [])[:4]) or "待核验"
        pis = p.get("matched_pis") or []
        org_cell = f"{orgs}" + (f" ({', '.join(pis[:2])})" if pis else "")
        venue_cell = f"**{p['venue']}**" if p.get("venue") else f"`{p['source_cat']}`"
        warn = " ⚠️" if p.get("hallucination_warnings") else ""
        lines.append(f"| `{p['id']}` | [{title_s}]({p['url']}) | {org_cell} | {venue_cell} | {(p.get('highlight_cn') or '')[:140]}{warn} |")
    lines.append("")

    # Supplementary
    if digest.get("supplementary"):
        lines.append(f"## 五、细分方向补充关注（{len(digest['supplementary'])} 篇）\n")
        lines.append("| 类别 | 论文 | 单位 / 关键信息 |")
        lines.append("| :--- | :--- | :--- |")
        for p in digest["supplementary"]:
            title_s = p.get("title_short") or p["title"][:42]
            orgs = ", ".join((p.get("affiliations_norm") or [])[:3]) or "待核验"
            lines.append(f"| {p.get('sub_topic', '其他')} | [{title_s} (`{p['id']}`)]({p['url']}) | {orgs} — {(p.get('highlight_cn') or '')[:110]} |")
        lines.append("")

    # Replacements
    if digest.get("replacements"):
        lines.append(f"## 六、特别附录：重要更新论文（`cs.RO` Replacements，{len(digest['replacements'])} 篇）\n")
        lines.append("| arXiv ID | 标题与链接 | 单位与核心学者 | 更新 / 会议亮点 |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for p in digest["replacements"]:
            title_s = p.get("title_short") or p["title"][:46]
            orgs = ", ".join((p.get("affiliations_norm") or [])[:4]) or "待核验"
            pis = p.get("matched_pis") or []
            org_cell = f"{orgs}" + (f" ({', '.join(pis[:2])})" if pis else "")
            v = f"**{p['venue']}** — " if p.get("venue") else ""
            lines.append(f"| `{p['id']}` | [{title_s}]({p['url']}) | {org_cell} | {v}{(p.get('highlight_cn') or '')[:120]} |")
        lines.append("")

    if digest.get("reading_route"):
        lines.append("## 七、推荐阅读路线\n")
        for line in digest["reading_route"]:
            lines.append(f"- {line}")
        lines.append("")

    if usage:
        lines.append("---")
        lines.append(
            f"*DeepSeek API 消耗统计：调用 {usage.get('calls', 0)} 次 ｜ "
            f"Prompt {usage.get('prompt_tokens', 0):,} tok（Cache 命中 {usage.get('cache_hit_tokens', 0):,}）｜ "
            f"Completion {usage.get('completion_tokens', 0):,} tok ｜ "
            f"数字回验预警 {usage.get('papers_with_num_warnings', 0)} 篇*"
        )

    out_md.write_text("\n".join(lines), encoding="utf-8")


def render_pdf(digest: Dict[str, Any], out_html: Path, out_pdf: Path) -> None:
    from playwright.sync_api import sync_playwright

    st = digest["stats"]
    meta = digest["meta"]
    usage = digest.get("llm_usage", {})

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

    # Tier 1 cards grouped
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for p in digest["tier1"]:
        grouped.setdefault(p.get("sub_topic") or "其他具身方向", []).append(p)
    t1_blocks = [f'<h2 class="sec-h2">三、Tier 1：S 级必读论文（{len(digest["tier1"])} 篇）</h2>']
    num = 1
    for topic, plist in grouped.items():
        t1_blocks.append(f'<h3 class="sec-h3">{esc(topic)}（{len(plist)} 篇）</h3>')
        for p in plist:
            v_badge = f'<span class="badge badge-venue">{esc(p["venue"])}</span>' if p.get("venue") else ""
            w_badge = f'<span class="badge badge-warn">待核对数字</span>' if p.get("hallucination_warnings") else ""
            ext_link = f' <a class="ext" href="{esc(p["links"][0])}">[Project/Code]</a>' if p.get("links") else ""
            t1_blocks.append(
                f'<div class="paper-card">'
                f'  <div class="paper-head">'
                f'    <span class="paper-num">{num}</span>'
                f'    <div class="paper-title"><a href="{esc(p["url"])}">{esc(p["title"])}</a> '
                f'      <code>{esc(p["source_cat"])}</code>{v_badge}{ext_link}{w_badge}</div>'
                f'    <span class="paper-id">arXiv:{esc(p["id"])}</span>'
                f'  </div>'
                f'  <ul class="paper-bullets">'
                f'    <li><strong>单位与学者：</strong>{inline_md_for_html(fmt_authors_line(p))}</li>'
                f'    <li><strong>核心看点：</strong>{inline_md_for_html(p.get("highlight_cn") or p.get("abstract", "")[:170])}</li>'
                f'  </ul>'
                f'</div>'
            )
            num += 1

    # Tier 2 rows
    t2_rows = []
    for p in digest["tier2"]:
        title_s = esc(p.get("title_short") or p["title"][:48])
        orgs = ", ".join((p.get("affiliations_norm") or [])[:4]) or "待核验"
        pis = p.get("matched_pis") or []
        org_cell = esc(orgs) + (f" (<strong>{esc(', '.join(pis[:2]))}</strong>)" if pis else "")
        venue_cell = f'<span class="badge badge-venue">{esc(p["venue"])}</span>' if p.get("venue") else f'<code>{esc(p["source_cat"])}</code>'
        warn = '<span class="badge badge-warn">核对</span>' if p.get("hallucination_warnings") else ""
        t2_rows.append(
            f'<tr><td><code>{esc(p["id"])}</code></td>'
            f'<td><a href="{esc(p["url"])}">{title_s}</a></td>'
            f'<td>{org_cell}</td><td>{venue_cell}</td>'
            f'<td>{inline_md_for_html(p.get("highlight_cn") or "")}{warn}</td></tr>'
        )

    # Supp rows
    supp_html = ""
    if digest.get("supplementary"):
        s_rows = []
        for p in digest["supplementary"]:
            title_s = esc(p.get("title_short") or p["title"][:44])
            orgs = esc(", ".join((p.get("affiliations_norm") or [])[:3]) or "待核验")
            s_rows.append(
                f'<tr><td>{esc(p.get("sub_topic","其他"))}</td>'
                f'<td><a href="{esc(p["url"])}">{title_s} (<code>{esc(p["id"])}</code>)</a></td>'
                f'<td>{orgs} — {inline_md_for_html(p.get("highlight_cn") or "")}</td></tr>'
            )
        supp_html = (
            f'<h2 class="sec-h2">五、细分方向补充关注（{len(digest["supplementary"])} 篇）</h2>'
            f'<table class="data-table supp-table"><thead><tr><th>类别</th><th>论文</th><th>单位 / 关键信息</th></tr></thead>'
            f'<tbody>{"".join(s_rows)}</tbody></table>'
        )

    # Replacement rows
    repl_html = ""
    if digest.get("replacements"):
        r_rows = []
        for p in digest["replacements"]:
            title_s = esc(p.get("title_short") or p["title"][:46])
            orgs = ", ".join((p.get("affiliations_norm") or [])[:4]) or "待核验"
            pis = p.get("matched_pis") or []
            org_cell = esc(orgs) + (f" (<strong>{esc(', '.join(pis[:2]))}</strong>)" if pis else "")
            v_badge = f'<span class="badge badge-venue">{esc(p["venue"])}</span> ' if p.get("venue") else ""
            r_rows.append(
                f'<tr><td><code>{esc(p["id"])}</code></td>'
                f'<td><a href="{esc(p["url"])}">{title_s}</a></td>'
                f'<td>{org_cell}</td>'
                f'<td>{v_badge}{inline_md_for_html(p.get("highlight_cn") or "")}</td></tr>'
            )
        repl_html = (
            f'<h2 class="sec-h2 page-break-before">六、特别附录：重要更新论文（<code>cs.RO</code> Replacements，{len(digest["replacements"])} 篇）</h2>'
            f'<div class="callout callout-important">以下为 <code>{esc(digest["listing_date"])}</code> 的 Replacement 更新稿（非当日首发），多为知名团队改版或顶会录用更新。</div>'
            f'<table class="data-table repl-table"><thead><tr><th>arXiv ID</th><th>标题与链接</th><th>单位与核心学者</th><th>更新 / 会议亮点</th></tr></thead>'
            f'<tbody>{"".join(r_rows)}</tbody></table>'
        )

    # Reading route
    route_html = ""
    if digest.get("reading_route"):
        li = "".join(f"<li>{inline_md_for_html(x)}</li>" for x in digest["reading_route"])
        route_html = f'<h2 class="sec-h2">七、推荐阅读路线</h2><ul class="reading-list">{li}</ul>'

    usage_html = ""
    if usage:
        usage_html = (
            f'<div class="usage-box"><strong>流水线成本与校验统计：</strong>'
            f'模型 <code>{esc(usage.get("fast_model","none"))}</code> · '
            f'并发调用 {usage.get("calls",0)} 次 · '
            f'Prompt {usage.get("prompt_tokens",0):,} tokens（Cache 命中 {usage.get("cache_hit_tokens",0):,}）· '
            f'Completion {usage.get("completion_tokens",0):,} tokens · '
            f'耗时 {usage.get("elapsed_sec",0)}s · '
            f'原文数字回验预警 {usage.get("papers_with_num_warnings",0)} 篇</div>'
        )

    doc_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>arXiv 具身智能论文精选报告（{esc(digest['listing_date'])}）</title><style>{CSS}</style></head>
<body>
  <header class="hero">
    <div class="hero-eyebrow">Embodied AI Hybrid Pipeline · {esc(digest['listing_date'])}</div>
    <h1>arXiv 具身智能论文精选报告</h1>
    <p class="hero-sub">覆盖 cs.RO · cs.CV · cs.AI · cs.LG · cs.CL ｜ 本地规则白名单 + DeepSeek 并发语义提取与数字回验</p>
    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-val">{st['unique_total']:,}</div><div class="kpi-lbl">去重抓取总数</div></div>
      <div class="kpi-card"><div class="kpi-val">{st['unique_new_cross']:,}</div><div class="kpi-lbl">新投稿 &amp; 交叉</div></div>
      <div class="kpi-card"><div class="kpi-val">{st['tier1_count']}</div><div class="kpi-lbl">Tier 1 · S 级必读</div></div>
      <div class="kpi-card"><div class="kpi-val">{st['tier2_count']}</div><div class="kpi-lbl">Tier 2 · A 级关注</div></div>
      <div class="kpi-card"><div class="kpi-val">{st['repl_count']}</div><div class="kpi-lbl">重要更新 (Repl.)</div></div>
    </div>
  </header>

  <div class="callout callout-note"><strong>数据与核验说明：</strong>抓取批次为 <code>{esc(digest['listing_date'])}</code>；作者单位优先提取自 arXiv HTML5 源码，再结合本地可编辑白名单（<code>whitelist.json</code>）与 DeepSeek 语义复核分级。所有定量指标均经 Python 原文子串自动回验，未匹配项会以红色徽章提示人工复核。</div>

  <h2 class="sec-h2">一、筛选漏斗与统计</h2>
  {build_funnel_svg(st)}
  <table class="data-table compact-stats-table">
    <thead><tr><th>板块</th><th>列表日期</th><th style="text-align:center">新投稿 (New)</th><th style="text-align:center">交叉 (Cross)</th><th style="text-align:center">更新 (Replacement)</th></tr></thead>
    <tbody>{"".join(stat_rows)}</tbody>
  </table>
  {usage_html}

  {trends_html}
  {"".join(t1_blocks)}

  <h2 class="sec-h2 page-break-before">四、Tier 2：A 级值得关注论文（{len(digest['tier2'])} 篇）</h2>
  <table class="data-table papers-table">
    <thead><tr><th>arXiv ID</th><th>标题与链接</th><th>核验单位 / 重点学者</th><th>状态 / 会议</th><th>核心亮点与关键指标</th></tr></thead>
    <tbody>{"".join(t2_rows)}</tbody>
  </table>

  {supp_html}
  {repl_html}
  {route_html}
</body></html>"""

    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc_html, encoding="utf-8")

    header_tpl = (
        f'<div style="width:100%;font-family:Noto Sans CJK SC,sans-serif;font-size:6.8pt;'
        f'color:#64748b;padding:0 13mm;display:flex;justify-content:space-between;">'
        f'<span>arXiv 具身智能论文精选报告（{esc(digest["listing_date"])}）</span>'
        f'<span>本地白名单 + DeepSeek 混合流水线</span></div>'
    )
    footer_tpl = (
        '<div style="width:100%;font-family:Noto Sans CJK SC,sans-serif;font-size:6.8pt;'
        'color:#64748b;padding:0 13mm;display:flex;justify-content:space-between;">'
        '<span>数据来源：arXiv.org（cs.RO / cs.CV / cs.AI / cs.LG / cs.CL）</span>'
        '<span>第 <span class="pageNumber"></span> / <span class="totalPages"></span> 页</span></div>'
    )

    with sync_playwright() as p:
        kw = {"headless": True}
        if os.path.exists("/usr/bin/google-chrome"):
            kw["executable_path"] = "/usr/bin/google-chrome"
        browser = p.chromium.launch(**kw)
        page = browser.new_page()
        page.goto(f"file://{out_html}", wait_until="load")
        page.emulate_media(media="print")
        page.wait_for_timeout(300)
        page.pdf(
            path=str(out_pdf),
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template=header_tpl,
            footer_template=footer_tpl,
            margin={"top": "15mm", "bottom": "16mm", "left": "13mm", "right": "13mm"},
        )
        browser.close()
