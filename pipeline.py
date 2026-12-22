#!/usr/bin/env python3
"""
arXiv Embodied AI Hybrid Pipeline (Local Rule Engine + DeepSeek API + PDF Renderer)

Usage:
  export DEEPSEEK_API_KEY="sk-..."   # (or configure via credential card)
  python3 pipeline.py                # fetch live arXiv + DeepSeek + render MD/PDF
  python3 pipeline.py --skip-fetch --raw-json /path/to/arxiv_new_all.json \
      --aff-cache /path/to/affiliations_cache.json
  python3 pipeline.py --no-llm       # pure rule-based mode (0 LLM tokens)
  python3 pipeline.py --use-pro-trends  # use deepseek-v4-pro for trend synthesis
"""

import argparse
import concurrent.futures
import datetime as dt
import html
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
import render_report  # noqa: E402

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; arxiv-embodied-pipeline/1.0)"}

SUB_TOPICS = [
    "VLA 与通用策略",
    "世界模型与 WAM",
    "灵巧手与触觉",
    "人形与腿式控制",
    "Agentic 与具身导航",
    "3D 感知与评测基准",
    "具身安全与诊断",
    "其他具身方向",
]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def load_dotenv(env_path: Path) -> None:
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


def clean_html_text(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def http_get_text(url: str, timeout: int = 30, max_bytes: Optional[int] = None) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes) if max_bytes else resp.read()
        return data.decode("utf-8", errors="replace")


# -------------------- Stage 1: Fetch arXiv /new --------------------

def parse_new_page(page_html: str, cat: str) -> Tuple[str, List[Dict[str, Any]]]:
    date_m = re.search(r"Showing new listings for\s+([^<]+)", page_html)
    listing_date = clean_html_text(date_m.group(1)) if date_m else "unknown"
    sections = re.split(r"(<h3>.*?</h3>)", page_html, flags=re.DOTALL)
    current = ""
    papers: List[Dict[str, Any]] = []
    for chunk in sections:
        h3 = re.match(r"<h3>(.*?)</h3>", chunk, flags=re.DOTALL)
        if h3:
            current = clean_html_text(h3.group(1))
            continue
        if "New submissions" in current:
            sec_type = "new"
        elif "Cross submissions" in current or "Cross-lists" in current:
            sec_type = "cross"
        elif "Replacement submissions" in current:
            sec_type = "replacement"
        else:
            continue
        for dt_html, dd_html in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", chunk, flags=re.DOTALL):
            id_m = re.search(r"arXiv:(\d{4}\.\d{4,5})", dt_html)
            if not id_m:
                continue
            aid = id_m.group(1)
            title_m = re.search(
                r"class=['\"]list-title mathjax['\"]>\s*<span class=['\"]descriptor['\"]>Title:</span>(.*?)</div>",
                dd_html, flags=re.DOTALL,
            )
            authors_m = re.search(r"class=['\"]list-authors['\"]>(.*?)</div>", dd_html, flags=re.DOTALL)
            authors = (
                [clean_html_text(a) for a in re.findall(r"<a[^>]*>(.*?)</a>", authors_m.group(1), flags=re.DOTALL)]
                if authors_m else []
            )
            subj_m = re.search(
                r"class=['\"]list-subjects['\"]>\s*<span class=['\"]descriptor['\"]>Subjects:</span>(.*?)</div>",
                dd_html, flags=re.DOTALL,
            )
            comm_m = re.search(
                r"class=['\"]list-comments mathjax['\"]>\s*<span class=['\"]descriptor['\"]>Comments:</span>(.*?)</div>",
                dd_html, flags=re.DOTALL,
            )
            abs_m = re.search(r"<p class=['\"]mathjax['\"]>(.*?)</p>", dd_html, flags=re.DOTALL)
            papers.append({
                "id": aid,
                "url": f"https://arxiv.org/abs/{aid}",
                "title": clean_html_text(title_m.group(1)) if title_m else "",
                "authors": authors,
                "subjects": clean_html_text(subj_m.group(1)) if subj_m else "",
                "comments": clean_html_text(comm_m.group(1)) if comm_m else "",
                "abstract": clean_html_text(abs_m.group(1)) if abs_m else "",
                "section": sec_type,
                "source_cat": cat,
            })
    return listing_date, papers


def fetch_all_categories(cfg: Dict[str, Any]) -> Dict[str, Any]:
    all_by_id: Dict[str, Dict[str, Any]] = {}
    meta: Dict[str, Any] = {}
    rank = {"new": 0, "cross": 1, "replacement": 2}
    for cat in cfg["categories"]:
        url = f"https://arxiv.org/list/{cat}/new"
        print(f"[fetch] {url}", flush=True)
        page_html = http_get_text(url, timeout=30)
        listing_date, papers = parse_new_page(page_html, cat)
        meta[cat] = {
            "listing_date": listing_date,
            "parsed_count": len(papers),
            "new_count": sum(1 for p in papers if p["section"] == "new"),
            "cross_count": sum(1 for p in papers if p["section"] == "cross"),
            "replacement_count": sum(1 for p in papers if p["section"] == "replacement"),
        }
        print(f"  {cat}: {listing_date} | new={meta[cat]['new_count']} cross={meta[cat]['cross_count']} repl={meta[cat]['replacement_count']}", flush=True)
        for p in papers:
            pid = p["id"]
            if pid not in all_by_id:
                p["seen_in"] = [f"{cat}:{p['section']}"]
                all_by_id[pid] = p
            else:
                all_by_id[pid]["seen_in"].append(f"{cat}:{p['section']}")
                if rank[p["section"]] < rank[all_by_id[pid]["section"]]:
                    all_by_id[pid]["section"] = p["section"]
                    all_by_id[pid]["source_cat"] = cat
        time.sleep(cfg.get("arxiv_fetch_delay_sec", 1.0))
    return {"meta": meta, "papers": list(all_by_id.values())}


# -------------------- Stage 2: Pre-filter + Affiliation HTML --------------------

def prefilter_candidates(raw_data: Dict[str, Any], wl: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    kw_pat = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in wl["non_cs_ro_embodied_keywords"]) + r")\b", re.I)
    excl_pats = [re.compile(x, re.I) for x in wl.get("exclude_title_regex", [])]

    def excluded(p: Dict[str, Any]) -> bool:
        return any(ep.search(p["title"]) for ep in excl_pats)

    new_cross_cands: List[Dict[str, Any]] = []
    repl_cands: List[Dict[str, Any]] = []
    for p in raw_data["papers"]:
        if excluded(p):
            continue
        seen_ro_nc = any(s.startswith("cs.RO:") and not s.endswith("replacement") for s in p["seen_in"])
        seen_ro_repl = any(s == "cs.RO:replacement" for s in p["seen_in"])
        if p["section"] in ("new", "cross"):
            if seen_ro_nc or kw_pat.search(p["title"] + " " + p["abstract"]):
                new_cross_cands.append(p)
        elif seen_ro_repl:
            repl_cands.append(p)
    return new_cross_cands, repl_cands


def extract_aff_html(pid: str, max_bytes: int = 120000) -> Dict[str, Any]:
    url = f"https://arxiv.org/html/{pid}"
    try:
        chunk = http_get_text(url, timeout=15, max_bytes=max_bytes)
        m = re.search(
            r'<div class="ltx_authors">(.*?)</div>\s*(?:<div class="ltx_dates">|<div class="ltx_abstract">|<h6|<section|<div class="ltx_classification">)',
            chunk, flags=re.DOTALL,
        )
        if not m:
            m = re.search(r'<div class="ltx_authors">(.*?)</div>', chunk, flags=re.DOTALL)
        raw_auth = m.group(1) if m else ""
        auth_txt = clean_html_text(raw_auth)
        # If empty authors div, fall back to stripped head of <article>
        if len(auth_txt) < 25:
            am = re.search(r"<article[^>]*>(.*?)(?:Abstract|ABSTRACT)", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", chunk, flags=re.DOTALL | re.I), flags=re.DOTALL)
            if am:
                auth_txt = clean_html_text(am.group(1))[:1200]
        emails = sorted(set(re.findall(r"[\w.+-]+@([\w-]+\.[\w.-]+)", chunk)))
        emails = [e.rstrip(".") for e in emails if "arxiv.org" not in e.lower() and "example." not in e.lower()]
        abs_m = re.search(r'<div class="ltx_abstract">(.*?)</div>', chunk, flags=re.DOTALL)
        links = re.findall(r'href="(https?://[^"]+)"', raw_auth + " " + (abs_m.group(1) if abs_m else ""))
        links = [l for l in links if not any(x in l for x in ("arxiv.org", "doi.org", "orcid.org", "openreview.net"))]
        return {
            "status": "ok",
            "authors_block": auth_txt[:1400],
            "email_domains": emails[:10],
            "links": list(dict.fromkeys(links))[:3],
        }
    except urllib.error.HTTPError as e:
        return {"status": f"http_{e.code}", "authors_block": "", "email_domains": [], "links": []}
    except Exception as e:
        return {"status": f"err_{type(e).__name__}", "authors_block": "", "email_domains": [], "links": []}


def populate_affiliations(
    papers: List[Dict[str, Any]], cache_path: Path, delay: float = 0.3, max_bytes: int = 120000
) -> Dict[str, Any]:
    cache: Dict[str, Any] = load_json(cache_path) if cache_path.exists() else {}
    missing = [p["id"] for p in papers if p["id"] not in cache]
    if missing:
        print(f"[aff] Fetching HTML affiliations for {len(missing)} papers (cached={len(cache)})...", flush=True)
        for i, pid in enumerate(missing, 1):
            cache[pid] = extract_aff_html(pid, max_bytes=max_bytes)
            if i % 20 == 0 or i == len(missing):
                save_json(cache_path, cache)
                print(f"  [aff] {i}/{len(missing)}", flush=True)
            time.sleep(delay)
    else:
        print(f"[aff] All {len(papers)} papers found in cache ({cache_path.name}).", flush=True)
    return cache


# -------------------- Stage 3: Deterministic Whitelist Scoring --------------------

def score_paper_rules(p: Dict[str, Any], aff: Dict[str, Any], wl: Dict[str, Any]) -> Dict[str, Any]:
    haystack = (aff.get("authors_block", "") + " " + p.get("comments", "")).lower()
    emails = [e.lower() for e in aff.get("email_domains", [])]
    authors_lower = [a.lower() for a in p.get("authors", [])]

    def match_terms(terms: List[str], target: str) -> List[str]:
        hits = []
        for term in terms:
            tl = term.lower()
            if re.search(r"(?<![a-z])" + re.escape(tl) + r"(?![a-z])", target):
                hits.append(term)
        return hits

    t1_orgs = match_terms(wl["tier1_orgs"], haystack)
    t2_orgs = match_terms(wl["tier2_orgs"], haystack)
    t1_mail = [d for d in wl["tier1_email_domains"] if any(e.endswith(d) for e in emails)]
    t2_mail = [d for d in wl["tier2_email_domains"] if any(e.endswith(d) for e in emails)]

    # Prominent PIs match exact author name or word-bounded full name
    matched_pis = []
    for pi in wl["prominent_pis"]:
        pl = pi.lower()
        pat = r"(?<![a-z])" + re.escape(pl) + r"(?![a-z])"
        if any(pl == a or re.search(pat, a) for a in authors_lower):
            matched_pis.append(pi)

    # Venue detection (only treat Accepted/Published/To appear, ignore "Submitted to")
    comments = p.get("comments", "")
    venue = ""
    if comments and not re.search(r"\b(submitted|under review|preprint)\b", comments, re.I):
        for pat in wl["top_venues_regex"]:
            vm = re.search(pat, comments, re.I)
            if vm:
                venue = re.sub(r"\s+", " ", vm.group(0)).upper()
                if "RA-L" in venue:
                    venue = "IEEE RA-L"
                break

    score = 0
    if t1_orgs or t1_mail:
        score += 4 + min(len(set(t1_orgs + t1_mail)) - 1, 2)
    if t2_orgs or t2_mail:
        score += 2 + min(len(set(t2_orgs + t2_mail)) - 1, 1)
    if matched_pis:
        score += 3 + min(len(matched_pis) - 1, 3)
    if venue:
        score += 3
    if aff.get("links"):
        score += 0.5
    if "cs.RO" in p.get("source_cat", "") or any(s.startswith("cs.RO:") for s in p.get("seen_in", [])):
        score += 1

    # Detect likely historical reprints from comments
    is_likely_old = bool(re.search(r"\b(200\d|201\d|202[0-4])\b.*(published|proceedings|rss|icra|iros|cvpr)", comments, re.I))

    return {
        "rule_score": round(score, 2),
        "matched_t1_orgs": t1_orgs[:5],
        "matched_t2_orgs": t2_orgs[:5],
        "matched_emails": sorted(set(t1_mail + t2_mail))[:5],
        "matched_pis": matched_pis[:6],
        "venue": venue,
        "links": aff.get("links", []),
        "authors_block": aff.get("authors_block", ""),
        "is_likely_old": is_likely_old,
    }


# -------------------- Stage 4: DeepSeek API Concurrent Map --------------------

class UsageTracker:
    def __init__(self, fast_model: str):
        self.lock = threading.Lock()
        self.fast_model = fast_model
        self.calls = 0
        self.errors = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cache_hit_tokens = 0
        self.papers_with_num_warnings = 0

    def add(self, usage: Dict[str, Any]):
        with self.lock:
            self.calls += 1
            self.prompt_tokens += int(usage.get("prompt_tokens", 0) or 0)
            self.completion_tokens += int(usage.get("completion_tokens", 0) or 0)
            self.cache_hit_tokens += int(usage.get("prompt_cache_hit_tokens", 0) or 0)

    def add_error(self):
        with self.lock:
            self.errors += 1

    def to_dict(self, elapsed: float) -> Dict[str, Any]:
        return {
            "fast_model": self.fast_model,
            "calls": self.calls,
            "errors": self.errors,
            "prompt_tokens": self.prompt_tokens,
            "cache_hit_tokens": self.cache_hit_tokens,
            "completion_tokens": self.completion_tokens,
            "papers_with_num_warnings": self.papers_with_num_warnings,
            "elapsed_sec": round(elapsed, 2),
        }


def call_deepseek_json(
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout: int = 60,
    max_tokens: int = 600,
    disable_thinking: bool = True,
    tracker: Optional[UsageTracker] = None,
) -> Dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload: Dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
        "max_tokens": max_tokens,
    }
    if disable_thinking:
        payload["thinking"] = {"type": "disabled"}
    body = json.dumps(payload).encode("utf-8")
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if tracker and "usage" in data:
                tracker.add(data["usage"])
            content = (data["choices"][0]["message"].get("content") or "").strip()
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content).strip()
            return json.loads(content)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:200]
            last_err = RuntimeError(f"HTTP {e.code}: {err_body}")
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        except Exception as e:
            last_err = e
            time.sleep(1.2 * (attempt + 1))
    if tracker:
        tracker.add_error()
    raise last_err or RuntimeError("Unknown DeepSeek API error")


_WORD_TO_NUM = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13",
    "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19", "twenty": "20",
}


def verify_numbers_against_source(key_numbers: List[str], source_text: str) -> List[str]:
    norm_words = source_text.lower()
    for w, d in _WORD_TO_NUM.items():
        norm_words = re.sub(rf"\b{w}\b", d, norm_words)
    norm_src = norm_words.replace(",", "").replace(" ", "").replace("–", "-").replace("—", "-")
    warnings = []
    for num in key_numbers or []:
        ns = str(num).strip()
        if not ns:
            continue
        core = re.findall(r"\d+(?:\.\d+)?(?:/\d+)?", ns)
        if not core:
            continue
        if not all(c in norm_src for c in core):
            warnings.append(ns)
    return warnings


EXTRACT_SYSTEM = f"""你是一位具身智能(Embodied AI)论文审稿助手。请仅根据提供的标题、作者、注释、HTML头部单位片段与摘要，严格输出 JSON 对象，禁止编造任何原文未出现的机构、会议或实验数字！

JSON 字段定义：
- is_embodied: bool（是否属于具身智能/机器人操作/VLA/WAM/导航/灵巧手/触觉/人形/腿式/空间智能/具身安全；纯医疗CT/BIM/概念擦除/车队调度/通用NLP等设为 false）
- is_reprint: bool（若注释或头部明确显示是往年旧文重投如 RSS 2012/ICRA 2020 设为 true）
- sub_topic: string（必须从以下枚举选一个：{", ".join(SUB_TOPICS)}）
- title_short: string（简短英文标题或缩写，<=42字符，如 "RoLT" 或 "Drift-WAM"）
- affiliations_norm: string[]（规范化后的机构列表，最多5个，优先从HTML单位片段/邮箱域名提取；若均缺失则返回 []，不要猜）
- highlight_cn: string（1-2句中文，凝练“方法创新 + 关键定量结果”，必须忠于摘要，<=115字）
- key_numbers: string[]（在 highlight_cn 中引用的关键实验数字/比例/耗时原样列出，如 ["99.1%", "45.5 ms", "3.9x"]，无则 []）
- value_score: integer（1-5分，仅基于方法新颖性、真机验证、开源与顶会信息，不要盲猜未提及的机构名声）"""


def run_deepseek_extraction(
    papers: List[Dict[str, Any]],
    cfg: Dict[str, Any],
    api_key: str,
    tracker: UsageTracker,
) -> Dict[str, Dict[str, Any]]:
    results: Dict[str, Dict[str, Any]] = {}
    base_url = cfg["deepseek_base_url"]
    model = cfg["fast_model"]
    timeout = cfg.get("request_timeout_sec", 60)

    def worker(p: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        aff_hint = p.get("authors_block", "")[:650]
        user_msg = (
            f"ID: {p['id']}\n"
            f"Title: {p['title']}\n"
            f"Authors: {', '.join(p['authors'][:12])}{' ...' if len(p['authors'])>12 else ''}\n"
            f"Comments: {p.get('comments','')}\n"
            f"EmailDomains: {', '.join(p.get('matched_emails',[]) or p.get('email_domains',[]))}\n"
            f"HTMLHeaderSnippet: {aff_hint}\n"
            f"Abstract: {p['abstract'][:1800]}"
        )
        out = call_deepseek_json(base_url, api_key, model, EXTRACT_SYSTEM, user_msg, timeout=timeout, max_tokens=500, tracker=tracker)
        return p["id"], out

    print(f"[llm] Extracting {len(papers)} papers via {model} (workers={cfg.get('max_workers',6)})...", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=cfg.get("max_workers", 6)) as ex:
        futs = [ex.submit(worker, p) for p in papers]
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            done += 1
            try:
                pid, parsed = fut.result()
                results[pid] = parsed
            except Exception as e:
                print(f"  [llm] warn: {e}", flush=True)
            if done % 20 == 0 or done == len(papers):
                print(f"  [llm] {done}/{len(papers)} done", flush=True)
    return results


def run_trend_synthesis(
    tier1: List[Dict[str, Any]],
    tier2: List[Dict[str, Any]],
    repl: List[Dict[str, Any]],
    cfg: Dict[str, Any],
    api_key: str,
    tracker: UsageTracker,
) -> Tuple[List[Dict[str, str]], List[str]]:
    model = cfg["pro_model"] if cfg.get("use_pro_for_trends") else cfg["fast_model"]
    compact_lines = []
    for tag, grp in [("T1", tier1), ("T2", tier2[:18]), ("Repl", repl[:10])]:
        for p in grp:
            orgs = "/".join((p.get("affiliations_norm") or [])[:2])
            compact_lines.append(f"[{tag}|{p['id']}|{p.get('sub_topic','')}|{orgs}] {p.get('title_short') or p['title'][:36]}: {(p.get('highlight_cn') or '')[:90]}")

    sys_p = """你是具身智能领域首席研究员。根据提供的今日精选论文精简清单，输出严格 JSON：
{
  "trends": [
    {"title": "10字以内小标题", "detail": "60-95字总结，点出2-4个具体代表工作ID/简称"}
  ],
  "reading_route": [
    "**最值得先精读的 5 篇**：...",
    "**世界模型 / WAM 路线**：...",
    "**灵巧手与触觉路线**：...",
    "**Agentic / 导航路线**：..."
  ]
}
要求 trends 恰好 4 条，reading_route 恰好 4 条，所有论文简称和 arXiv ID 必须来自输入清单，禁止编造。"""
    try:
        out = call_deepseek_json(
            cfg["deepseek_base_url"], api_key, model, sys_p, "\n".join(compact_lines),
            timeout=cfg.get("request_timeout_sec", 60), max_tokens=1000, tracker=tracker,
        )
        return out.get("trends", [])[:4], out.get("reading_route", [])[:4]
    except Exception as e:
        print(f"[llm] trend synthesis failed: {e}", flush=True)
        return [], []


# -------------------- Stage 5: Merge, Tier & Render --------------------

def fallback_subtopic(text: str) -> str:
    tl = text.lower()
    if any(k in tl for k in ("jailbreak", "safety", "harm", "refusal", "near-miss")):
        return "具身安全与诊断"
    if any(k in tl for k in ("humanoid", "quadruped", "legged", "locomotion", "whole-body")):
        return "人形与腿式控制"
    if any(k in tl for k in ("tactile", "dexterous", "in-hand", "grasp", "force")):
        return "灵巧手与触觉"
    if any(k in tl for k in ("world model", "world-action", "wam", "jepa")):
        return "世界模型与 WAM"
    if any(k in tl for k in ("navigation", "vln", "agent", "rua", "robot-use")):
        return "Agentic 与具身导航"
    if any(k in tl for k in ("pose", "benchmark", "evaluation", "slam", "spatial intelligence")):
        return "3D 感知与评测基准"
    if any(k in tl for k in ("vla", "vision-language-action", "diffusion policy", "imitation")):
        return "VLA 与通用策略"
    return "其他具身方向"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(BASE_DIR / "config.json"))
    ap.add_argument("--whitelist", default=str(BASE_DIR / "whitelist.json"))
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--raw-json", default="")
    ap.add_argument("--aff-cache", default="")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--use-pro-trends", action="store_true")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--date", default="")
    args = ap.parse_args()

    t0 = time.time()
    load_dotenv(BASE_DIR / ".env")
    cfg = load_json(Path(args.config))
    wl = load_json(Path(args.whitelist))
    if args.use_pro_trends:
        cfg["use_pro_for_trends"] = True

    out_dir = Path(args.out_dir or cfg["output_dir"])
    if not out_dir.is_absolute():
        out_dir = BASE_DIR / out_dir
    cache_dir = Path(cfg["cache_dir"])
    if not cache_dir.is_absolute():
        cache_dir = BASE_DIR / cache_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    # 1. Fetch or load raw arXiv listings
    if args.skip_fetch or args.raw_json:
        raw_path = Path(args.raw_json) if args.raw_json else cache_dir / "arxiv_new_all.json"
        raw_data = load_json(raw_path)
        print(f"[fetch] Loaded {len(raw_data['papers'])} papers from {raw_path}", flush=True)
    else:
        raw_data = fetch_all_categories(cfg)
        save_json(cache_dir / "arxiv_new_all.json", raw_data)

    meta = raw_data["meta"]
    listing_date = next(iter(meta.values()))["listing_date"] if meta else "unknown"
    date_slug = args.date or dt.date.today().isoformat()
    if not args.date:
        dm = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", listing_date)
        if dm:
            try:
                parsed_d = dt.datetime.strptime(f"{dm.group(1)} {dm.group(2)} {dm.group(3)}", "%d %B %Y").date()
                date_slug = parsed_d.isoformat()
            except ValueError:
                pass

    unique_nc = sum(1 for p in raw_data["papers"] if p["section"] in ("new", "cross"))
    unique_repl = sum(1 for p in raw_data["papers"] if p["section"] == "replacement")

    # 2. Pre-filter candidates & populate HTML affiliations
    nc_cands, repl_cands = prefilter_candidates(raw_data, wl)
    aff_path = Path(args.aff_cache) if args.aff_cache else cache_dir / "affiliations_cache.json"
    aff_cache = populate_affiliations(
        nc_cands + repl_cands, aff_path,
        delay=cfg.get("fetch_delay_sec", 0.3),
        max_bytes=cfg.get("max_html_bytes", 120000),
    )

    # 3. Deterministic rule scoring
    def enrich(lst: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for p in lst:
            aff = aff_cache.get(p["id"], {})
            sc = score_paper_rules(p, aff, wl)
            if sc["is_likely_old"]:
                continue
            item = dict(p)
            item.update(sc)
            item["email_domains"] = aff.get("email_domains", [])
            out.append(item)
        out.sort(key=lambda x: (-x["rule_score"], x["id"]))
        return out

    nc_scored = enrich(nc_cands)
    repl_scored = enrich(repl_cands)
    print(f"[score] Scored new+cross={len(nc_scored)}, repl={len(repl_scored)}", flush=True)

    # 4. DeepSeek API Map stage (only shortlist top candidates to cap spend!)
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    use_llm = (not args.no_llm) and bool(api_key)
    if not args.no_llm and not api_key:
        print("[warn] DEEPSEEK_API_KEY not set — falling back to rule-only mode (0 LLM tokens).", flush=True)

    nc_for_llm = nc_scored[: cfg.get("max_new_cross_for_llm", 95)]
    repl_for_llm = [p for p in repl_scored if p["rule_score"] >= 3.0][: cfg.get("max_repl_for_llm", 25)]

    tracker = UsageTracker(cfg["fast_model"] if use_llm else "disabled")
    llm_map: Dict[str, Dict[str, Any]] = {}
    if use_llm:
        llm_map = run_deepseek_extraction(nc_for_llm + repl_for_llm, cfg, api_key, tracker)

    # Merge + anti-hallucination numeric check
    def merge_group(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        kept = []
        for p in items:
            lm = llm_map.get(p["id"])
            if lm:
                if lm.get("is_embodied") is False or lm.get("is_reprint") is True:
                    continue
                p["sub_topic"] = lm.get("sub_topic") if lm.get("sub_topic") in SUB_TOPICS else fallback_subtopic(p["title"] + " " + p["abstract"])
                p["title_short"] = lm.get("title_short") or p["title"][:42]
                p["affiliations_norm"] = lm.get("affiliations_norm") or p.get("matched_t1_orgs") or p.get("matched_t2_orgs") or []
                p["highlight_cn"] = lm.get("highlight_cn") or p["abstract"][:160]
                p["key_numbers"] = lm.get("key_numbers") or []
                p["value_score"] = int(lm.get("value_score", 3) or 3)
                warns = verify_numbers_against_source(p["key_numbers"], p["abstract"] + " " + p.get("comments", ""))
                p["hallucination_warnings"] = warns
                if warns:
                    tracker.papers_with_num_warnings += 1
                p["final_score"] = round(p["rule_score"] + 0.6 * p["value_score"], 2)
            else:
                p["sub_topic"] = fallback_subtopic(p["title"] + " " + p["abstract"])
                p["title_short"] = p["title"][:42]
                p["affiliations_norm"] = p.get("matched_t1_orgs") or p.get("matched_t2_orgs") or []
                p["highlight_cn"] = p["abstract"][:160] + "..."
                p["key_numbers"] = []
                p["value_score"] = 0
                p["hallucination_warnings"] = []
                p["final_score"] = p["rule_score"]
            kept.append(p)
        kept.sort(key=lambda x: (-x["final_score"], -x["rule_score"], x["id"]))
        return kept

    nc_final = merge_group(nc_for_llm)
    repl_final = merge_group(repl_for_llm)

    # Split into Tier 1 / Tier 2 / Supplementary based on verified institution/PI/venue signal
    tier1: List[Dict[str, Any]] = []
    tier2: List[Dict[str, Any]] = []
    supp: List[Dict[str, Any]] = []

    t1_max = cfg.get("tier1_target_max", 28)
    t2_max = cfg.get("tier2_target_max", 28)
    supp_max = cfg.get("supp_target_max", 16)

    for p in nc_final:
        has_t1 = bool(p["matched_t1_orgs"] or [d for d in p["matched_emails"] if d in wl["tier1_email_domains"]])
        has_pi = bool(p["matched_pis"])
        has_venue = bool(p["venue"])
        has_t2 = bool(p["matched_t2_orgs"] or p["matched_emails"])
        if len(tier1) < t1_max and ((has_t1 and (has_pi or has_venue or p["rule_score"] >= 8.0)) or (len(p["matched_pis"]) >= 2)):
            tier1.append(p)
        elif len(tier2) < t2_max and (has_t1 or has_venue or has_pi or (has_t2 and p["final_score"] >= 5.0)):
            tier2.append(p)
        elif len(supp) < supp_max and (has_t2 or p["value_score"] >= 4):
            supp.append(p)

    repl_top = repl_final[: cfg.get("repl_target_max", 16)]

    # Optional trend synthesis via compact summaries
    trends, reading_route = ([], [])
    if use_llm and tier1:
        trends, reading_route = run_trend_synthesis(tier1, tier2, repl_top, cfg, api_key, tracker)

    usage_dict = tracker.to_dict(time.time() - t0) if use_llm else {"fast_model": "disabled", "calls": 0, "prompt_tokens": 0, "cache_hit_tokens": 0, "completion_tokens": 0, "papers_with_num_warnings": 0, "elapsed_sec": round(time.time() - t0, 2)}

    # Build compact digest JSON (tiny enough for main model review!)
    def compact_paper(p: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": p["id"],
            "url": p["url"],
            "title": p["title"],
            "title_short": p.get("title_short", ""),
            "source_cat": p["source_cat"],
            "section": p["section"],
            "authors": p["authors"][:14],
            "affiliations_norm": p.get("affiliations_norm", []),
            "matched_pis": p.get("matched_pis", []),
            "venue": p.get("venue", ""),
            "links": p.get("links", []),
            "sub_topic": p.get("sub_topic", ""),
            "highlight_cn": p.get("highlight_cn", ""),
            "key_numbers": p.get("key_numbers", []),
            "hallucination_warnings": p.get("hallucination_warnings", []),
            "rule_score": p["rule_score"],
            "final_score": p["final_score"],
        }

    digest = {
        "listing_date": listing_date,
        "date_slug": date_slug,
        "meta": meta,
        "stats": {
            "unique_total": len(raw_data["papers"]),
            "unique_new_cross": unique_nc,
            "unique_replacements": unique_repl,
            "candidates_new_cross": len(nc_scored),
            "llm_kept_new_cross": len(nc_final),
            "candidates_repl": len(repl_scored),
            "tier1_count": len(tier1),
            "tier2_count": len(tier2),
            "supp_count": len(supp),
            "repl_count": len(repl_top),
        },
        "trends": trends,
        "reading_route": reading_route,
        "tier1": [compact_paper(p) for p in tier1],
        "tier2": [compact_paper(p) for p in tier2],
        "supplementary": [compact_paper(p) for p in supp],
        "replacements": [compact_paper(p) for p in repl_top],
        "llm_usage": usage_dict,
    }

    json_out = out_dir / f"digest_{date_slug}.json"
    md_out = out_dir / f"digest_{date_slug}.md"
    html_out = cache_dir / f"digest_{date_slug}.html"
    pdf_out = out_dir / f"digest_{date_slug}.pdf"
    usage_out = out_dir / f"usage_report_{date_slug}.json"

    save_json(json_out, digest)
    save_json(usage_out, usage_dict)
    render_report.render_markdown(digest, md_out)
    print(f"[out] Wrote {json_out.name} ({json_out.stat().st_size/1024:.1f} KB) and {md_out.name} ({md_out.stat().st_size/1024:.1f} KB)", flush=True)

    if not args.no_pdf:
        render_report.render_pdf(digest, html_out, pdf_out)
        print(f"[out] Wrote {pdf_out.name} ({pdf_out.stat().st_size/1024:.1f} KB)", flush=True)

    print(f"[done] stats={digest['stats']} | usage={usage_dict}", flush=True)


if __name__ == "__main__":
    main()
