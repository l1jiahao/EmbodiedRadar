#!/usr/bin/env python3
"""
Standalone & integrated SMTP email sender for EmbodiedRadar daily digest.
Uses Python stdlib only (smtplib + email.message.EmailMessage).
Attaches the A4 PDF digest and sends a crisp inline-CSS HTML executive summary.

Required env vars (via .env or GitHub Actions Secrets):
  SMTP_HOST   e.g. smtp.gmail.com / smtp.qq.com / smtp.163.com / smtp.office365.com
  SMTP_PORT   optional, default 465 (SSL); 587 automatically uses STARTTLS
  SMTP_USER   sender login email
  SMTP_PASS   App Password / SMTP authorization code
  EMAIL_TO    recipient email(s), comma-separated
  EMAIL_FROM  optional display header, defaults to SMTP_USER
"""

import argparse
import html
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List, Optional


def _esc(s: str) -> str:
    return html.escape(str(s or ""))


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def build_email_bodies(digest: Dict[str, Any]) -> tuple[str, str]:
    """Return (plain_text, html_body) concise executive email summary."""
    st = digest["stats"]
    listing_date = digest["listing_date"]
    order = digest.get("topic_display_order") or [
        "世界模型与 WAM",
        "VLA 与通用操作",
        "具身 Agent 与规划",
        "灵巧手与触觉",
        "人形与腿式控制",
        "具身评测与安全",
    ]
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for p in digest.get("tier1", []):
        grouped.setdefault(p.get("sub_topic") or "VLA 与通用操作", []).append(p)
    ordered_topics = [t for t in order if t in grouped] + [t for t in grouped if t not in order]

    # Plain-text version
    txt_lines = [
        f"EmbodiedRadar 具身智能精读日报（{listing_date}）",
        f"去重总计 {st['unique_total']} 篇 -> Tier 1 五段精读 {st['tier1_count']} 篇 | Tier 2 速览 {st['tier2_count']} 篇 | 重要更新 {st['repl_count']} 篇",
        "",
    ]
    if digest.get("trends"):
        txt_lines.append("【核心趋势】")
        for i, t in enumerate(digest["trends"][:4], 1):
            txt_lines.append(f"{i}. {t.get('title', '')}: {t.get('detail', '')}")
        txt_lines.append("")
    txt_lines.append("【Tier 1 深度精读清单（完整五段式精读见附件 PDF）】")
    idx = 1
    for topic in ordered_topics:
        txt_lines.append(f"\n## {topic}")
        for p in grouped[topic]:
            orgs = ", ".join((p.get("affiliations_norm") or [])[:3]) or "未标明"
            prob = p.get("problem_and_motivation") or p.get("problem_short") or ""
            txt_lines.append(f"{idx}. [{p['id']}] {p['title']} ({orgs}) | 分值 {p.get('final_score', 0):.1f}")
            txt_lines.append(f"   问题与动机：{prob}")
            txt_lines.append(f"   链接：{p['url']}")
            idx += 1

    # Inline-CSS HTML version
    trends_html = ""
    if digest.get("trends"):
        items = "".join(
            f'<li style="margin-bottom:6px;"><strong>{_esc(t.get("title",""))}</strong>：{_esc(t.get("detail",""))}</li>'
            for t in digest["trends"][:4]
        )
        trends_html = (
            '<h3 style="color:#0f172a;border-bottom:2px solid #0f766e;padding-bottom:4px;margin:18px 0 8px;">一、核心趋势速览</h3>'
            f'<ol style="margin:0;padding-left:20px;color:#334155;font-size:13px;line-height:1.6;">{items}</ol>'
        )

    t1_sections = []
    num = 1
    for topic in ordered_topics:
        cards = []
        for p in grouped[topic]:
            orgs = ", ".join((p.get("affiliations_norm") or [])[:3]) or "未标明"
            fm_tag = (
                '<span style="background:#ede9fe;color:#5b21b6;font-size:11px;padding:1px 6px;border-radius:3px;margin-left:4px;">基础模型/FM</span>'
                if p.get("uses_foundation_model") else ""
            )
            real_tag = (
                '<span style="background:#dcfce7;color:#166534;font-size:11px;padding:1px 6px;border-radius:3px;margin-left:4px;">真机</span>'
                if p.get("has_real_robot") else ""
            )
            venue_tag = (
                f'<span style="background:#dbeafe;color:#1e40af;font-size:11px;padding:1px 6px;border-radius:3px;margin-left:4px;">{_esc(p["venue"])}</span>'
                if p.get("venue") else ""
            )
            code_link = (
                f' · <a href="{_esc(p["links"][0])}" style="color:#0369a1;text-decoration:none;">[Project/Code]</a>'
                if p.get("links") else ""
            )
            prob = _esc(p.get("problem_and_motivation") or p.get("problem_short") or "")
            res = _esc(p.get("empirical_results") or p.get("result_short") or "")
            cards.append(
                f'<div style="border:1px solid #e2e8f0;border-left:4px solid #0f766e;border-radius:6px;padding:10px 12px;margin-bottom:10px;background:#ffffff;">'
                f'<div style="font-size:14px;font-weight:700;color:#0f172a;margin-bottom:4px;">'
                f'{num}. <a href="{_esc(p["url"])}" style="color:#0f172a;text-decoration:none;">{_esc(p["title"])}</a>'
                f'{venue_tag}{fm_tag}{real_tag}{code_link}</div>'
                f'<div style="font-size:12px;color:#475569;margin-bottom:6px;">'
                f'<strong>{_esc(orgs)}</strong> · <code>arXiv:{_esc(p["id"])}</code> · 综合 <strong>{p.get("final_score",0):.1f}</strong> (内容 {p.get("content_score",0):.1f})</div>'
                f'<div style="font-size:13px;color:#1e293b;line-height:1.55;margin-bottom:4px;"><strong style="color:#1d4ed8;">问题与动机：</strong>{prob}</div>'
                f'<div style="font-size:13px;color:#1e293b;line-height:1.55;"><strong style="color:#047857;">实验效果：</strong>{res}</div>'
                f'</div>'
            )
            num += 1
        t1_sections.append(
            f'<h4 style="color:#1e3a5f;background:#f8fafc;border-left:3px solid #2563eb;padding:4px 8px;margin:14px 0 8px;font-size:13.5px;">'
            f'{_esc(topic)}（{len(grouped[topic])} 篇）</h4>' + "".join(cards)
        )

    html_body = f"""<!DOCTYPE html>
<html lang="zh-CN"><body style="margin:0;padding:16px;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;">
  <div style="max-width:740px;margin:0 auto;background:#ffffff;border-radius:10px;overflow:hidden;border:1px solid #e2e8f0;">
    <div style="background:linear-gradient(135deg,#0f172a,#1e3a5f 60%,#0f766e);color:#ffffff;padding:18px 22px;">
      <div style="font-size:11px;letter-spacing:0.08em;color:#99f6e4;text-transform:uppercase;">EmbodiedRadar v2 · {_esc(listing_date)}</div>
      <h2 style="margin:6px 0 4px;font-size:20px;">具身智能论文精读日报</h2>
      <div style="font-size:12.5px;color:#cbd5e1;">
        去重抓取 {st['unique_total']:,} 篇 → Stage A 初筛 {st.get('screened_new_cross', 0)} 篇 →
        <strong>Tier 1 五段精读 {st['tier1_count']} 篇</strong> · Tier 2 速览 {st['tier2_count']} 篇 · 重要更新 {st['repl_count']} 篇
      </div>
    </div>
    <div style="padding:16px 22px;">
      <div style="background:#f0f9ff;border-left:4px solid #0284c7;padding:10px 12px;border-radius:4px;font-size:12.5px;color:#0c4a6e;margin-bottom:12px;">
        📎 <strong>完整排版 PDF 已随附件发送</strong>（含全部 {st['tier1_count']} 篇正文五段式精读卡 [问题/方法/效果/贡献/作者自述与审稿缺陷]、{st['tier2_count']} 篇结构化速览与 {st['repl_count']} 篇重要更新；重点优先展示 World Model/WAM、VLA 与具身 Agent 前沿工作）。
      </div>
      {trends_html}
      <h3 style="color:#0f172a;border-bottom:2px solid #0f766e;padding-bottom:4px;margin:18px 0 8px;">二、Tier 1 深度精读速览（共 {st['tier1_count']} 篇）</h3>
      {"".join(t1_sections)}
      <div style="margin-top:16px;padding-top:10px;border-top:1px solid #e2e8f0;font-size:11.5px;color:#64748b;">
        由 EmbodiedRadar v2 自动生成并发送 · 完整五段式精读与方法/局限拆解请直接打开附件 PDF 阅读。
      </div>
    </div>
  </div>
</body></html>"""
    return "\n".join(txt_lines), html_body


def send_digest_email(
    digest: Dict[str, Any],
    pdf_path: Optional[Path] = None,
    state_file: Optional[Path] = None,
    force: bool = False,
) -> bool:
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "465").strip() or "465")
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    email_to = os.environ.get("EMAIL_TO", "").strip()
    email_from = os.environ.get("EMAIL_FROM", "").strip() or smtp_user

    if not (smtp_host and smtp_user and smtp_pass and email_to):
        print("[email] Skipped: missing SMTP_HOST / SMTP_USER / SMTP_PASS / EMAIL_TO env vars.", flush=True)
        return False

    listing_date = digest.get("listing_date", "unknown")
    if state_file and state_file.exists() and not force:
        last_sent = state_file.read_text(encoding="utf-8").strip()
        if last_sent == listing_date:
            print(f"[email] Skipped duplicate send: listing_date '{listing_date}' was already emailed.", flush=True)
            return False

    recipients = [x.strip() for x in email_to.split(",") if x.strip()]
    plain_body, html_body = build_email_bodies(digest)

    msg = EmailMessage()
    msg["Subject"] = f"[EmbodiedRadar] 具身智能精读日报（{digest.get('date_slug', '')}）· {digest['stats']['tier1_count']} 篇五段精读"
    msg["From"] = email_from
    msg["To"] = ", ".join(recipients)
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    if pdf_path and pdf_path.exists():
        pdf_bytes = pdf_path.read_bytes()
        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=f"EmbodiedRadar_{digest.get('date_slug', 'digest')}.pdf",
        )

    ctx = ssl.create_default_context()
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, context=ctx, timeout=30) as srv:
            srv.login(smtp_user, smtp_pass)
            srv.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as srv:
            srv.ehlo()
            srv.starttls(context=ctx)
            srv.ehlo()
            srv.login(smtp_user, smtp_pass)
            srv.send_message(msg)

    if state_file:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(listing_date, encoding="utf-8")

    print(f"[email] Sent digest ({listing_date}) to {', '.join(recipients)} (pdf_attached={bool(pdf_path and pdf_path.exists())}).", flush=True)
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description="Send EmbodiedRadar digest email with PDF attachment via SMTP")
    ap.add_argument("--digest-json", required=True, help="Path to outputs/digest_<date>.json")
    ap.add_argument("--pdf", default="", help="Optional path to outputs/digest_<date>.pdf")
    ap.add_argument("--state-file", default="", help="Optional path to last_sent_date.txt for duplicate guard")
    ap.add_argument("--force", action="store_true", help="Send even if listing_date matches last_sent_date")
    args = ap.parse_args()

    base_dir = Path(__file__).resolve().parent
    _load_dotenv(base_dir / ".env")
    digest = json.loads(Path(args.digest_json).read_text(encoding="utf-8"))
    pdf_p = Path(args.pdf) if args.pdf else Path(args.digest_json).with_suffix(".pdf")
    state_p = Path(args.state_file) if args.state_file else None
    send_digest_email(digest, pdf_path=pdf_p if pdf_p.exists() else None, state_file=state_p, force=args.force)


if __name__ == "__main__":
    main()
