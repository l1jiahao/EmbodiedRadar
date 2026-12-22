#!/usr/bin/env python3
"""
EmbodiedRadar v2 — Hybrid arXiv Embodied AI Daily Pipeline
(Local Rule Engine + PDF Fallback + Stage-A Rubric Screening + Stage-B Full-Text 5-Part Deep Read + PDF Renderer)

Usage:
  export DEEPSEEK_API_KEY="sk-..."   # (or place in local gitignored .env)
  python3 pipeline.py                # fetch live arXiv + DeepSeek + render MD/PDF
  python3 pipeline.py --recent       # fetch /recent (last 5 announcement days) for catch-up
  python3 pipeline.py --skip-fetch --raw-json cache/arxiv_new_all.json
  python3 pipeline.py --no-llm       # pure rule-based mode (0 LLM tokens)
  python3 pipeline.py --use-pro-trends
"""

import argparse
import concurrent.futures
import datetime as dt
import html
import io
import json
import logging
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
import render_report  # noqa: E402

try:
    from pypdf import PdfReader  # type: ignore
    logging.getLogger("pypdf").setLevel(logging.ERROR)
except ImportError:
    PdfReader = None

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; EmbodiedRadar/2.0)"}

SUB_TOPICS = [
    "世界模型与 WAM",
    "VLA 与通用操作",
    "具身 Agent 与规划",
    "灵巧手与触觉",
    "人形与腿式控制",
    "具身评测与安全",
]

SERIOUS_FLUFF_FLAGS = {
    "sim_only_minor_gain",
    "vlm_prompt_wrapper",
    "weak_or_no_numbers",
    "incremental_tweak",
}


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


def normalize_ascii(s: str) -> str:
    """Strip diacritics (e.g., Martín-Martín -> Martin-Martin, Zürich -> Zurich)."""
    if not s:
        return ""
    decomposed = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def clean_html_text(s: str) -> str:
    s = re.sub(r"<(script|style|math)[^>]*>.*?</\1>", " ", s, flags=re.DOTALL | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def http_get_bytes(url: str, timeout: int = 30, max_bytes: Optional[int] = None, retries: int = 2) -> bytes:
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read(max_bytes) if max_bytes else resp.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(1.2 * (attempt + 1))
                continue
            raise
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
                continue
            raise
    raise last_err or RuntimeError(f"Failed to fetch {url}")


def http_get_text(url: str, timeout: int = 30, max_bytes: Optional[int] = None, retries: int = 2) -> str:
    data = http_get_bytes(url, timeout=timeout, max_bytes=max_bytes, retries=retries)
    return data.decode("utf-8", errors="replace")


# -------------------- Stage 1: Fetch arXiv /new or /recent --------------------

def parse_listing_page(page_html: str, cat: str, recent_mode: bool = False) -> Tuple[str, List[Dict[str, Any]]]:
    date_m = re.search(r"Showing new listings for\s+([^<]+)", page_html)
    listing_date = clean_html_text(date_m.group(1)) if date_m else "unknown"
    sections = re.split(r"(<h3>.*?</h3>)", page_html, flags=re.DOTALL)
    current = ""
    papers: List[Dict[str, Any]] = []
    first_date_seen = ""
    for chunk in sections:
        h3 = re.match(r"<h3>(.*?)</h3>", chunk, flags=re.DOTALL)
        if h3:
            current = clean_html_text(h3.group(1))
            if recent_mode and not first_date_seen:
                dm = re.search(r"([A-Za-z]+,\s+\d{1,2}\s+[A-Za-z]+\s+\d{4})", current)
                if dm:
                    first_date_seen = dm.group(1)
            continue

        if recent_mode:
            # /recent groups by date headings; treat entries as "new" (cross-lists have "(cross-list from ...)")
            sec_type = "new"
        elif "New submissions" in current:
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
            entry_sec = sec_type
            if recent_mode and "cross-list" in dt_html.lower():
                entry_sec = "cross"
            title_m = re.search(
                r"class=['\"]list-title[^'\"]*['\"]>\s*<span class=['\"]descriptor['\"]>Title:</span>(.*?)</div>",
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
                r"class=['\"]list-comments[^'\"]*['\"]>\s*<span class=['\"]descriptor['\"]>Comments:</span>(.*?)</div>",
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
                "section": entry_sec,
                "source_cat": cat,
                "announcement_heading": current[:60] if recent_mode else listing_date,
            })
    if listing_date == "unknown" and first_date_seen:
        listing_date = f"Recent (latest: {first_date_seen})"
    return listing_date, papers


def fetch_all_categories(cfg: Dict[str, Any], recent_mode: bool = False) -> Dict[str, Any]:
    all_by_id: Dict[str, Dict[str, Any]] = {}
    meta: Dict[str, Any] = {}
    rank = {"new": 0, "cross": 1, "replacement": 2}
    for cat in cfg["categories"]:
        url = f"https://arxiv.org/list/{cat}/recent?show=500" if recent_mode else f"https://arxiv.org/list/{cat}/new"
        print(f"[fetch] {url}", flush=True)
        try:
            page_html = http_get_text(url, timeout=30)
            listing_date, papers = parse_listing_page(page_html, cat, recent_mode=recent_mode)
        except Exception as e:
            print(f"  [fetch] warn: failed {cat}: {e}", flush=True)
            meta[cat] = {"listing_date": "error", "parsed_count": 0, "new_count": 0, "cross_count": 0, "replacement_count": 0}
            continue
        meta[cat] = {
            "listing_date": listing_date,
            "parsed_count": len(papers),
            "new_count": sum(1 for p in papers if p["section"] == "new"),
            "cross_count": sum(1 for p in papers if p["section"] == "cross"),
            "replacement_count": sum(1 for p in papers if p["section"] == "replacement"),
        }
        print(
            f"  {cat}: {listing_date} | new={meta[cat]['new_count']} "
            f"cross={meta[cat]['cross_count']} repl={meta[cat]['replacement_count']}",
            flush=True,
        )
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
                # Fill abstract if missing from a recent listing view
                if not all_by_id[pid].get("abstract") and p.get("abstract"):
                    all_by_id[pid]["abstract"] = p["abstract"]
        time.sleep(cfg.get("arxiv_fetch_delay_sec", 0.8))
    return {"meta": meta, "papers": list(all_by_id.values())}


# -------------------- Stage 2: Pre-filter + HTML5 / PDF Affiliations --------------------

def build_unambiguous_pi_patterns(wl: Dict[str, Any]) -> List[re.Pattern]:
    pats = []
    for entry in wl.get("prominent_pis", []):
        if isinstance(entry, str):
            norm = normalize_ascii(entry).lower()
            pats.append(re.compile(r"(?<![a-z])" + re.escape(norm) + r"(?![a-z])"))
    return pats


def prefilter_candidates(raw_data: Dict[str, Any], wl: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    kw_pat = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in wl["non_cs_ro_embodied_keywords"]) + r")\b", re.I)
    excl_pats = [re.compile(x, re.I) for x in wl.get("exclude_title_regex", [])]
    unambig_pi_pats = build_unambiguous_pi_patterns(wl)

    def excluded(p: Dict[str, Any]) -> bool:
        return any(ep.search(p["title"]) for ep in excl_pats)

    def has_unambiguous_pi(p: Dict[str, Any]) -> bool:
        auth_norm = [normalize_ascii(a).lower() for a in p.get("authors", [])]
        for pat in unambig_pi_pats:
            if any(pat.search(a) for a in auth_norm):
                return True
        return False

    new_cross_cands: List[Dict[str, Any]] = []
    repl_cands: List[Dict[str, Any]] = []
    for p in raw_data["papers"]:
        if excluded(p):
            continue
        seen_ro_nc = any(s.startswith("cs.RO:") and not s.endswith("replacement") for s in p["seen_in"])
        seen_ro_repl = any(s == "cs.RO:replacement" for s in p["seen_in"])
        text_blob = p["title"] + " " + p["abstract"]
        kw_hits = len(set(m.group(0).lower() for m in kw_pat.finditer(text_blob)))
        p["_kw_hits"] = kw_hits
        if p["section"] in ("new", "cross"):
            if seen_ro_nc or kw_hits > 0 or has_unambiguous_pi(p):
                new_cross_cands.append(p)
        else:
            # Capture cs.RO replacements AND non-cs.RO embodied replacements!
            if seen_ro_repl or kw_hits >= 2 or (kw_hits >= 1 and has_unambiguous_pi(p)):
                repl_cands.append(p)
    return new_cross_cands, repl_cands


_EXCLUDED_LINK_DOMAINS = (
    "arxiv.org", "doi.org", "orcid.org", "openreview.net", "scholar.google.",
    "linkedin.com", "twitter.com", "x.com", "creativecommons.org",
    "ieee.org", "acm.org", "springer.com", "sciencedirect.com", "wiley.com",
    "youtube.com", "youtu.be", "bilibili.com", "zenodo.org", "figshare.com",
)


def is_valid_project_link(url: str, title: str, from_author_div: bool = False) -> bool:
    u = url.strip().rstrip(".,;)>]}")
    low = u.lower()
    if not low.startswith(("http://", "https://")):
        return False
    if any(dom in low for dom in _EXCLUDED_LINK_DOMAINS):
        return False
    try:
        parsed = urllib.parse.urlparse(u)
    except Exception:
        return False
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").strip("/")
    if not host:
        return False

    # GitHub repos (must have owner/repo, not just github.com/username profile)
    if host in ("github.com", "www.github.com"):
        parts = [x for x in path.split("/") if x]
        return len(parts) >= 2

    # HuggingFace models/datasets/spaces
    if host in ("huggingface.co", "www.huggingface.co"):
        parts = [x for x in path.split("/") if x]
        return len(parts) >= 2

    # Project pages on *.github.io or custom domains
    title_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", title)}
    host_stem = host.split(".")[0].replace("-", "").replace("_", "")
    stem_in_title = any(len(t) >= 3 and (t in host_stem or host_stem in t) for t in title_tokens)

    if host.endswith(".github.io"):
        # Reject nested personal mirrors like user.github.io/OtherName.github.io
        if ".github.io" in path.lower():
            return False
        # Subpath (user.github.io/project) is almost always a project page
        if path:
            return True
        # Bare user.github.io/ is only accepted if its subdomain matches the paper title (e.g., manicycle.github.io)
        return stem_in_title

    # Custom domain inside author block without subpath is usually a personal homepage (e.g. yifanl.com)
    if from_author_div and not path and not stem_in_title:
        return False
    return True


def extract_urls_from_text(text: str) -> List[str]:
    raw = re.findall(r"https?://[^\s<>\"'\]\)]+", text or "")
    return [u.rstrip(".,;:") for u in raw]


def extract_aff_html(pid: str, title: str, abstract: str, comments: str, max_bytes: int = 120000) -> Dict[str, Any]:
    url = f"https://arxiv.org/html/{pid}"
    abs_comm_links = [
        u for u in extract_urls_from_text(abstract + " " + comments)
        if is_valid_project_link(u, title, from_author_div=False)
    ]
    try:
        chunk = http_get_text(url, timeout=15, max_bytes=max_bytes, retries=1)
        m = re.search(
            r'<div class="ltx_authors">(.*?)</div>\s*(?:<div class="ltx_dates">|<div class="ltx_abstract">|<h6|<section|<div class="ltx_classification">)',
            chunk, flags=re.DOTALL,
        )
        if not m:
            m = re.search(r'<div class="ltx_authors">(.*?)</div>', chunk, flags=re.DOTALL)
        raw_auth = m.group(1) if m else ""
        auth_txt = clean_html_text(raw_auth)

        # Also capture header before Abstract if ltx_authors is short or lacks org keywords
        if len(auth_txt) < 60:
            cleaned_head = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", chunk, flags=re.DOTALL | re.I)
            am = re.search(r"<article[^>]*>(.*?)(?:<div class=\"ltx_abstract\"|Abstract|ABSTRACT)", cleaned_head, flags=re.DOTALL)
            if am:
                head_txt = clean_html_text(am.group(1))
                if len(head_txt) > len(auth_txt):
                    auth_txt = head_txt[:2800]

        # Extract footnote/affiliations block if present in frontmatter
        emails = sorted(set(re.findall(r"[\w.+-]+@([\w-]+\.[\w.-]+)", chunk[:60000])))
        emails = [e.rstrip(".").lower() for e in emails if "arxiv.org" not in e.lower() and "example." not in e.lower()]

        abs_m = re.search(r'<div class="ltx_abstract">(.*?)</div>', chunk, flags=re.DOTALL)
        auth_links = [
            u for u in re.findall(r'href="(https?://[^"]+)"', raw_auth)
            if is_valid_project_link(u, title, from_author_div=True)
        ]
        html_abs_links = [
            u for u in re.findall(r'href="(https?://[^"]+)"', abs_m.group(1) if abs_m else "")
            if is_valid_project_link(u, title, from_author_div=False)
        ]
        all_links = list(dict.fromkeys(abs_comm_links + html_abs_links + auth_links))[:3]
        return {
            "status": "ok",
            "authors_block": auth_txt[:2800],
            "email_domains": emails[:12],
            "links": all_links,
            "pdf_tried": False,
        }
    except urllib.error.HTTPError as e:
        return {
            "status": f"http_{e.code}",
            "authors_block": "",
            "email_domains": [],
            "links": list(dict.fromkeys(abs_comm_links))[:3],
            "pdf_tried": False,
        }
    except Exception as e:
        return {
            "status": f"err_{type(e).__name__}",
            "authors_block": "",
            "email_domains": [],
            "links": list(dict.fromkeys(abs_comm_links))[:3],
            "pdf_tried": False,
        }


def extract_aff_pdf_page1(pid: str, title: str, existing: Dict[str, Any]) -> Dict[str, Any]:
    if PdfReader is None:
        return existing
    url = f"https://arxiv.org/pdf/{pid}"
    out = dict(existing)
    out["pdf_tried"] = True
    try:
        # Must not truncate PDF before xref trailer; cap at 60 MB for safety
        pdf_bytes = http_get_bytes(url, timeout=35, max_bytes=60_000_000, retries=1)
        reader = PdfReader(io.BytesIO(pdf_bytes))
        if not reader.pages:
            return out
        p1_text = reader.pages[0].extract_text() or ""
        p1_text = re.sub(r"\s+", " ", p1_text).strip()
        if not p1_text:
            return out
        # Take text before "Abstract" (or first 2200 chars), plus footnotes at end of page 1
        am = re.search(r"\bAbstract\b", p1_text, re.I)
        header = p1_text[: am.start()] if am and am.start() > 40 else p1_text[:2000]
        # Sometimes affiliations sit in page-1 footnotes at the bottom of page 1
        tail_notes = p1_text[-900:] if len(p1_text) > 2200 else ""
        combined_block = (header[:2000] + " " + tail_notes).strip()
        emails = sorted(set(re.findall(r"[\w.+-]+@([\w-]+\.[\w.-]+)", p1_text)))
        emails = [e.rstrip(".").lower() for e in emails if "arxiv.org" not in e.lower() and "example." not in e.lower()]
        pdf_links = [
            u for u in extract_urls_from_text(p1_text)
            if is_valid_project_link(u, title, from_author_div=False)
        ]
        # Replace broken LaTeXML placeholder blocks or shorter blocks with PDF header
        if "Affiliation: [" in out.get("authors_block", "") or len(combined_block) > len(out.get("authors_block", "")):
            out["authors_block"] = combined_block[:2800]
        out["email_domains"] = sorted(set(out.get("email_domains", []) + emails))[:12]
        out["links"] = list(dict.fromkeys(out.get("links", []) + pdf_links))[:3]
        out["status"] = "pdf_ok"
        out.pop("pdf_error", None)
    except Exception as e:
        out["pdf_error"] = f"{type(e).__name__}"
    return out


def _html_aff_looks_broken(entry: Dict[str, Any]) -> bool:
    st = entry.get("status", "")
    blk = entry.get("authors_block", "") or ""
    if st not in ("ok", "pdf_ok"):
        return True
    if len(blk) < 55:
        return True
    if "Affiliation: [" in blk or "Affiliation: []" in blk:
        return True
    return False


def populate_affiliations(
    papers: List[Dict[str, Any]],
    cache_path: Path,
    delay: float = 0.25,
    max_bytes: int = 120000,
    pdf_fallback: bool = True,
    pdf_fallback_max: int = 80,
) -> Dict[str, Any]:
    cache: Dict[str, Any] = load_json(cache_path) if cache_path.exists() else {}
    by_id = {p["id"]: p for p in papers}
    missing = [pid for pid in by_id if pid not in cache]

    if missing:
        print(f"[aff] Fetching HTML5 affiliations for {len(missing)} papers (cached={len(cache)})...", flush=True)
        lock = threading.Lock()
        done_cnt = 0

        def _fetch_one(pid: str) -> Tuple[str, Dict[str, Any]]:
            p = by_id[pid]
            res = extract_aff_html(pid, p["title"], p["abstract"], p.get("comments", ""), max_bytes=max_bytes)
            time.sleep(delay)
            return pid, res

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(_fetch_one, pid) for pid in missing]
            for fut in concurrent.futures.as_completed(futs):
                pid, res = fut.result()
                with lock:
                    cache[pid] = res
                    done_cnt += 1
                    if done_cnt % 30 == 0 or done_cnt == len(missing):
                        save_json(cache_path, cache)
                        print(f"  [aff-html] {done_cnt}/{len(missing)}", flush=True)
    else:
        print(f"[aff] All {len(papers)} papers found in HTML cache ({cache_path.name}).", flush=True)

    # PDF page-1 fallback for missing/404/short/broken HTML5 author blocks
    if pdf_fallback and PdfReader is not None:
        need_pdf = [
            pid for pid in by_id
            if _html_aff_looks_broken(cache.get(pid, {}))
            and not cache.get(pid, {}).get("pdf_tried", False)
        ][:pdf_fallback_max]
        if need_pdf:
            print(f"[aff-pdf] Running PDF page-1 affiliation fallback for {len(need_pdf)} papers...", flush=True)
            lock = threading.Lock()
            done_cnt = 0

            def _pdf_one(pid: str) -> Tuple[str, Dict[str, Any]]:
                res = extract_aff_pdf_page1(pid, by_id[pid]["title"], cache.get(pid, {}))
                time.sleep(delay)
                return pid, res

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                futs = [ex.submit(_pdf_one, pid) for pid in need_pdf]
                for fut in concurrent.futures.as_completed(futs):
                    pid, res = fut.result()
                    with lock:
                        cache[pid] = res
                        done_cnt += 1
                        if done_cnt % 15 == 0 or done_cnt == len(need_pdf):
                            save_json(cache_path, cache)
                            print(f"  [aff-pdf] {done_cnt}/{len(need_pdf)}", flush=True)
    return cache


# -------------------- Stage 3: Canonical Prior Scoring (Bounded 0..5.0) --------------------

def _domain_matches(email_domain: str, target_domain: str) -> bool:
    e = email_domain.lower().strip(".")
    d = target_domain.lower().strip(".")
    return e == d or e.endswith("." + d)


def _match_canonical_orgs(org_entries: List[Dict[str, Any]], authors_block: str, emails: List[str]) -> Tuple[List[str], List[str]]:
    """Match canonical orgs strictly against authors_block + email_domains (NEVER comments/abstract)."""
    raw_block = authors_block or ""
    norm_lower_block = normalize_ascii(raw_block).lower()
    matched_names: List[str] = []
    matched_domains: List[str] = []

    for org in org_entries:
        hit = False
        for d in org.get("domains", []):
            if any(_domain_matches(e, d) for e in emails):
                hit = True
                matched_domains.append(d)
        if not hit:
            for alias in org.get("aliases", []):
                al = normalize_ascii(alias).lower()
                if re.search(r"(?<![a-z0-9])" + re.escape(al) + r"(?![a-z0-9])", norm_lower_block):
                    hit = True
                    break
        if not hit:
            for cs_alias in org.get("case_sensitive_aliases", []):
                if re.search(r"(?<![A-Za-z0-9])" + re.escape(cs_alias) + r"(?![A-Za-z0-9])", raw_block):
                    hit = True
                    break
        if hit:
            matched_names.append(org["name"])
    return list(dict.fromkeys(matched_names)), sorted(set(matched_domains))


def _detect_venue(comments: str, vt: Dict[str, Any]) -> Tuple[str, str]:
    """Return (venue_label, venue_tier) where venue_tier in ('flagship', 'top', 'secondary', '')."""
    if not comments:
        return "", ""
    excl_re = re.compile(vt["exclude_clause_regex"], re.I)
    hi_re = re.compile(vt["highlight_modifier_regex"], re.I)
    clauses = re.split(r"[;.\n]+|\s+--\s+", comments)

    best_tier = ""
    best_label = ""
    tier_rank = {"": 0, "secondary": 1, "top": 2, "flagship": 3}

    for clause in clauses:
        c = clause.strip()
        if not c or excl_re.search(c):
            continue
        is_hi = bool(hi_re.search(c))
        for tier_name in ("flagship", "top", "secondary"):
            for pat in vt.get(tier_name, []):
                vm = re.search(pat, c, re.I)
                if vm:
                    label = re.sub(r"\s+", " ", vm.group(0)).upper()
                    if "RA-L" in label:
                        label = "IEEE RA-L"
                    elif "TRANSACTIONS ON ROBOTICS" in label or "IEEE TRO" in label:
                        label = "IEEE T-RO"
                    eff_tier = "flagship" if (tier_name == "top" and is_hi) else tier_name
                    if is_hi and "ORAL" in c.upper():
                        label += " Oral"
                    elif is_hi and "SPOTLIGHT" in c.upper():
                        label += " Spotlight"
                    elif is_hi and "BEST PAPER" in c.upper():
                        label += " Best Paper"
                    if tier_rank[eff_tier] > tier_rank[best_tier]:
                        best_tier = eff_tier
                        best_label = label
                    break
    return best_label, best_tier


def score_paper_rules(p: Dict[str, Any], aff: Dict[str, Any], wl: Dict[str, Any]) -> Dict[str, Any]:
    authors_block = aff.get("authors_block", "") or ""
    emails = [e.lower() for e in aff.get("email_domains", [])]
    authors_norm = [normalize_ascii(a).lower() for a in p.get("authors", [])]

    t1_orgs, t1_mail = _match_canonical_orgs(wl["tier1_orgs"], authors_block, emails)
    t2_orgs, t2_mail = _match_canonical_orgs(wl["tier2_orgs"], authors_block, emails)

    # Org-verified PI matching with Unicode normalization and per-author deduplication
    org_context = normalize_ascii(authors_block + " " + " ".join(emails)).lower()
    has_aff_context = (aff.get("status") in ("ok", "pdf_ok")) and len(org_context.strip()) > 30
    matched_by_author_idx: Dict[int, str] = {}
    for entry in wl["prominent_pis"]:
        if isinstance(entry, dict):
            pi_name = entry["name"]
            org_hints = [normalize_ascii(h).lower() for h in entry.get("orgs", [])]
        else:
            pi_name = entry
            org_hints = []
        pl = normalize_ascii(pi_name).lower()
        pat = r"(?<![a-z])" + re.escape(pl) + r"(?![a-z])"
        hit_idx = [i for i, a in enumerate(authors_norm) if pl == a or re.search(pat, a)]
        if not hit_idx:
            continue
        if org_hints:
            if has_aff_context:
                if not any(h in org_context for h in org_hints):
                    continue
            else:
                # Without affiliation text, only credit ambiguous PI if they are lead or senior (first or last 3 authors) in cs.RO
                n_auth = len(authors_norm)
                is_cs_ro = "cs.RO" in p.get("source_cat", "") or any(s.startswith("cs.RO:") for s in p.get("seen_in", []))
                is_senior = any(idx == 0 or idx >= max(0, n_auth - 3) for idx in hit_idx)
                if not (is_cs_ro and is_senior):
                    continue
        for idx in hit_idx:
            # Keep the most specific (longest) matched name per author position
            if idx not in matched_by_author_idx or len(pi_name) > len(matched_by_author_idx[idx]):
                matched_by_author_idx[idx] = pi_name
    matched_pis = list(dict.fromkeys(matched_by_author_idx[i] for i in sorted(matched_by_author_idx)))

    comments = p.get("comments", "")
    venue, venue_tier = _detect_venue(comments, wl["venue_tiers"])

    # Bounded prior score (0.0 .. 5.0) — prevents org/PI stacking from drowning content quality
    org_score = 0.0
    if len(t1_orgs) >= 2:
        org_score = 2.0
    elif len(t1_orgs) == 1:
        org_score = 1.6
    elif len(t2_orgs) >= 2:
        org_score = 1.1
    elif len(t2_orgs) == 1:
        org_score = 0.9

    pi_score = 0.0
    if len(matched_pis) >= 2:
        pi_score = 1.5
    elif len(matched_pis) == 1:
        pi_score = 1.0

    venue_score = {"flagship": 1.2, "top": 0.8, "secondary": 0.3}.get(venue_tier, 0.0)
    link_score = 0.3 if aff.get("links") else 0.0
    prior_score = round(min(5.0, org_score + pi_score + venue_score + link_score), 2)

    # Fixed historical reprint check: don't kill new papers extending an older workshop paper
    has_old_pub = bool(re.search(r"\b(200\d|201\d|202[0-4])\b.*(published|proceedings|rss|icra|iros|cvpr|iclr|neurips|icml|corl)", comments, re.I))
    has_recent_year = bool(re.search(r"\b202[5-8]\b", comments))
    is_extension = bool(re.search(r"\b(extends|extended version|extension of|building on|follow-up|journal version)\b", comments, re.I))
    is_likely_old = has_old_pub and not has_recent_year and not is_extension

    return {
        "prior_score": prior_score,
        "matched_t1_orgs": t1_orgs[:5],
        "matched_t2_orgs": t2_orgs[:5],
        "matched_emails": sorted(set(t1_mail + t2_mail))[:5],
        "matched_pis": matched_pis[:6],
        "venue": venue,
        "venue_tier": venue_tier,
        "links": aff.get("links", []),
        "authors_block": authors_block,
        "aff_status": aff.get("status", "missing"),
        "is_likely_old": is_likely_old,
    }


# -------------------- Stage 4a: DeepSeek API Helpers & Stage A Screening --------------------

class UsageTracker:
    def __init__(self, fast_model: str):
        self.lock = threading.Lock()
        self.fast_model = fast_model
        self.calls = 0
        self.stage_a_calls = 0
        self.stage_b_calls = 0
        self.errors = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cache_hit_tokens = 0
        self.papers_with_num_warnings = 0

    def add(self, usage: Dict[str, Any], stage: str = "other"):
        with self.lock:
            self.calls += 1
            if stage == "stage_a":
                self.stage_a_calls += 1
            elif stage == "stage_b":
                self.stage_b_calls += 1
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
            "stage_a_calls": self.stage_a_calls,
            "stage_b_calls": self.stage_b_calls,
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
    timeout: int = 75,
    max_tokens: int = 700,
    disable_thinking: bool = True,
    tracker: Optional[UsageTracker] = None,
    stage: str = "other",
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
    last_err: Optional[Exception] = None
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
                tracker.add(data["usage"], stage=stage)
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
    "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30",
    "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
    "eighty": "80", "ninety": "90", "hundred": "100",
}


def verify_numbers_against_source(key_numbers: List[str], source_text: str) -> List[str]:
    norm_words = source_text.lower()
    for w, d in _WORD_TO_NUM.items():
        norm_words = re.sub(rf"\b{w}\b", d, norm_words)
    norm_src = (
        norm_words.replace(",", "")
        .replace(" ", "")
        .replace("–", "-")
        .replace("—", "-")
        .replace("×", "x")
    )
    # Extract all floating values in source for decimal <-> percentage cross-checks
    src_floats = set()
    for m in re.findall(r"\d+(?:\.\d+)?", norm_src):
        try:
            src_floats.add(round(float(m), 4))
        except ValueError:
            pass

    warnings = []
    for num in key_numbers or []:
        ns = str(num).strip()
        if not ns:
            continue
        cores = re.findall(r"\d+(?:\.\d+)?", ns)
        if not cores:
            continue
        ok = True
        for c in cores:
            if c in norm_src:
                continue
            try:
                val = float(c)
                # Accept 54.4% <-> 0.544 or 0.54 <-> 54% rounding within 0.002
                if "%" in ns and any(abs(sf * 100.0 - val) <= 0.15 for sf in src_floats):
                    continue
                if val < 1.0 and any(abs(sf / 100.0 - val) <= 0.002 for sf in src_floats):
                    continue
            except ValueError:
                pass
            ok = False
            break
        if not ok:
            warnings.append(ns)
    return warnings


def smart_aff_snippet(authors_block: str, limit: int = 1600) -> str:
    """Keep deduplicated affiliation spans + head/tail so 20+ author papers never drop later universities."""
    if not authors_block:
        return ""
    # Extract unique inline LaTeXML "Affiliation: ..." segments first
    affs = re.findall(r"Affiliation:\s*([^,\n;]{3,110}?)(?=\s+[A-Z][a-z]+\s+[A-Z]|Affiliation:|$)", authors_block)
    uniq_affs = list(dict.fromkeys(a.strip(" ,;[]") for a in affs if a.strip(" ,;[]")))
    if len(authors_block) <= limit:
        return authors_block
    prefix = f"UniqueAffiliations: {'; '.join(uniq_affs[:10])} | " if uniq_affs else ""
    rem = max(400, limit - len(prefix))
    head = rem // 3
    tail = rem - head - 10
    return prefix + authors_block[:head] + " ... " + authors_block[-tail:]


SCREEN_SYSTEM = f"""你是具身智能顶会(RSS/CoRL/ICLR)资深审稿人。请严格依据给定元数据与摘要进行客观评估与结构化提取，输出严格 JSON，严禁编造原文未出现的机构、会议或实验数字！

读者核心关注 6 大方向（sub_topic 必须从中选一）：
{", ".join(SUB_TOPICS)}

【核心范围过滤 is_core_embodied】
- true：属于上述 6 大方向的核心技术工作（包含具身操作、VLA、世界模型/WAM、灵巧手/触觉/力控、人形/足式全身控制、面向物理交互/操作/任务执行的具身 Agent 与规划、具身评测基准与安全/对齐诊断，以及具身/空间智能重磅全景综述）。
- false：纯自动驾驶/车路协同/交通调度、纯无人机/四旋翼自主避障飞行规划（UAV/drone flight）、纯农业/田间/果园视觉语义分割、纯 HRI 问卷调查/人机交互心理学/城市政策研究、纯抽象数学理论或通用 NLP/代码 Agent（未落到物理机器人操作/控制任务）、纯医疗影像/CT/MRI、纯 2D 视觉或硬件电路/FPGA 论文。

【严格防灌水分维度打分标准（拒绝趋中打分，请大胆拉开 1-5 分差距！）】
- relevance_score (1-5)：
  5 = 直击 6 大核心方向痛点（VLA/操作/世界模型/灵巧手触觉/人形足式/具身Agent/具身评测安全）；4 = 高度相关具身技术；3 = 边缘相关（如偏窄垂类如手术/特化工业但不泛化）；1-2 = 偏题/非核心。
- novelty_score (1-5)：
  5 = 范式级新思想、根本性机理发现或突破性架构/训练方法（极少数，约前 10%）；
  4 = 清晰且非平凡的技术创新，精准解决一个重要瓶颈；
  3 = 扎实工程或常规组合改进；
  2 = 轻微增量微调、简单套壳 VLM/Prompt 拼接、换皮应用；
  1 = 灌水/缺乏实质技术贡献。
- rigor_score (1-5)：
  5 = 有挑战性真机实验 + 强最新 SOTA 基线大幅超越 + 清晰消融/开源；
  4 = 有真机验证，或在多个主流具身基准上相对强基线有显著定量优势；
  3 = 仅在常规仿真基准评测且提升中等，未测真机；
  2 = 弱基线、小玩具仿真或缺少具体定量对比数字；
  1 = 缺乏有效实验支撑。
- fluff_flags (string[])：如实勾选存在的扣分特征，无则 []：
  "sim_only_minor_gain"（仅仿真且提升微弱）、"vlm_prompt_wrapper"（仅靠调现成 VLM/Prompt 拼接）、"weak_or_no_numbers"（摘要缺具体定量指标或强基线对比）、"incremental_tweak"（常规小改/增量套壳）、"narrow_niche_or_offtopic"（窄众场景或偏离核心具身）、"survey_or_position"（综述/观点文）。

JSON 输出字段：
- is_core_embodied: bool
- is_reprint: bool（注释明确标明往年旧文重投如 ICRA 2020/RSS 2018 才设 true）
- sub_topic: string（必须为 6 大方向之一）
- title_short: string（简短英文简称/标题，<=42 字符）
- affiliations_norm: string[]（规范化机构列表，最多 5 个，仅从 HTML/PDF 作者块或邮箱提取，缺失则 []，绝不猜测）
- relevance_score: int (1-5)
- novelty_score: int (1-5)
- rigor_score: int (1-5)
- fluff_flags: string[]
- has_real_robot: bool（摘要是否明确报告了真实机器人硬件实验）
- has_open_source: bool（摘要/注释是否明确提及开源代码/权重/数据集）
- uses_foundation_model: bool（是否深度结合大模型/VLM/LLM/视频生成基础模型/世界基础模型/前沿编码智能体，如 VLA、WAM、VLM-Agent、Video-DiT 等；纯传统控制、经典系统辨识或无基础模型的小网络低层控制设为 false）
- problem_short: string（1 句中文：解决什么问题 & 现有方法痛点是什么，<=55 字）
- method_short: string（1 句中文：核心方法机制是什么，避免只堆缩写，<=65 字）
- result_short: string（1 句中文：仿真/真机关键定量结果与相对基线提升，优先直接引用原文原始数字而非心算差值，<=65 字）
- limitation_cue: string（1 句简短客观提示：从摘要可见的局限或适用边界，如“仅仿真未测真机/依赖外部深度传感器”，<=40 字）
- key_numbers: string[]（在 result_short 中引用的原文原始数字原样列出，勿填心算差值，无则 []）"""


def compute_content_score(lm: Dict[str, Any]) -> float:
    rel = max(1, min(5, int(lm.get("relevance_score", 3) or 3)))
    nov = max(1, min(5, int(lm.get("novelty_score", 3) or 3)))
    rig = max(1, min(5, int(lm.get("rigor_score", 3) or 3)))
    flags = set(lm.get("fluff_flags") or [])

    base = 0.9 * nov + 0.8 * rig + 0.3 * rel  # 2.0 .. 10.0
    if lm.get("has_real_robot"):
        base += 0.4
    if lm.get("has_open_source"):
        base += 0.15

    penalty = 0.0
    for f in flags:
        if f in SERIOUS_FLUFF_FLAGS:
            penalty += 0.85
        elif f == "narrow_niche_or_offtopic":
            penalty += 1.2
        elif f == "survey_or_position":
            penalty += 0.25

    return round(max(0.0, min(10.0, base - penalty)), 2)


def run_stage_a_screening(
    papers: List[Dict[str, Any]],
    cfg: Dict[str, Any],
    api_key: str,
    tracker: UsageTracker,
) -> Dict[str, Dict[str, Any]]:
    results: Dict[str, Dict[str, Any]] = {}
    base_url = cfg["deepseek_base_url"]
    model = cfg["fast_model"]
    timeout = cfg.get("request_timeout_sec", 75)

    def worker(p: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        aff_hint = smart_aff_snippet(p.get("authors_block", ""), limit=1600)
        user_msg = (
            f"ID: {p['id']}\n"
            f"Category: {p['source_cat']} (seen: {', '.join(p.get('seen_in', [])[:4])})\n"
            f"Title: {p['title']}\n"
            f"Authors: {', '.join(p['authors'][:12])}{' ...' if len(p['authors'])>12 else ''}\n"
            f"Comments: {p.get('comments','')}\n"
            f"EmailDomains: {', '.join(p.get('matched_emails',[]) or p.get('email_domains',[]))}\n"
            f"HeaderSnippet: {aff_hint}\n"
            f"Abstract: {p['abstract'][:2200]}"
        )
        out = call_deepseek_json(
            base_url, api_key, model, SCREEN_SYSTEM, user_msg,
            timeout=timeout, max_tokens=650, tracker=tracker, stage="stage_a",
        )
        return p["id"], out

    print(f"[stage-A] Screening {len(papers)} papers via {model} (workers={cfg.get('max_workers', 10)})...", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=cfg.get("max_workers", 10)) as ex:
        futs = [ex.submit(worker, p) for p in papers]
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            done += 1
            try:
                pid, parsed = fut.result()
                results[pid] = parsed
            except Exception as e:
                print(f"  [stage-A] warn: {e}", flush=True)
            if done % 30 == 0 or done == len(papers):
                print(f"  [stage-A] {done}/{len(papers)} done", flush=True)
    return results


# -------------------- Stage 4c (Stage B): Full-Text Extraction + 5-Part Deep Read --------------------

def _bucket_section_title(heading: str) -> str:
    h = heading.lower().strip()
    if any(k in h for k in ("limitation", "broader impact", "failure", "weakness", "discussion", "conclusion", "future work", "closing", "summary")):
        return "limitations"
    if any(k in h for k in ("introduction", "overview", "motivation")):
        return "intro"
    if any(k in h for k in ("experiment", "evaluation", "result", "benchmark", "ablation", "empirical", "real-world", "real world", "validation")):
        return "experiments"
    if any(k in h for k in ("method", "approach", "framework", "architecture", "algorithm", "model", "formulation", "design", "system", "training", "preliminar")):
        return "method"
    return "other"


def extract_fulltext_sections_html(pid: str, max_bytes: int = 650000) -> Optional[Dict[str, Any]]:
    url = f"https://arxiv.org/html/{pid}"
    try:
        raw_html = http_get_text(url, timeout=25, max_bytes=max_bytes, retries=1)
    except Exception:
        return None

    # Remove bibliography/references to keep text clean
    raw_html = re.split(r'<section[^>]*class="[^"]*ltx_bibliography|<h2[^>]*>\s*References\s*</h2>', raw_html, maxsplit=1, flags=re.I)[0]

    # Split by top-level section headings (h2 / h3 with ltx_title_section)
    parts = re.split(r"(<h[23][^>]*class=\"[^\"]*ltx_title_section[^\"]*\"[^>]*>.*?</h[23]>)", raw_html, flags=re.DOTALL | re.I)
    if len(parts) < 3:
        parts = re.split(r"(<h2[^>]*>.*?</h2>)", raw_html, flags=re.DOTALL | re.I)

    buckets: Dict[str, List[str]] = {"intro": [], "method": [], "experiments": [], "limitations": [], "other": []}
    explicit_limitation_found = False

    for i in range(1, len(parts), 2):
        h_text = clean_html_text(parts[i])
        body = clean_html_text(parts[i + 1]) if i + 1 < len(parts) else ""
        if len(body) < 80:
            continue
        if any(k in h_text.lower() for k in ("limitation", "failure", "weakness", "discussion", "conclusion", "future")):
            explicit_limitation_found = True
        b = _bucket_section_title(h_text)
        buckets[b].append(f"[{h_text}] {body}")

    # Also scan paragraphs anywhere in the text for explicit "Limitation" bold lead-ins
    if not buckets["limitations"]:
        lim_matches = re.findall(r"(?:Limitations?[^<]{0,20}|Future Work[^<]{0,20})</[^>]+>(.*?)(?:</p>|</div>|</section>)", raw_html, flags=re.DOTALL | re.I)
        for lm in lim_matches[:2]:
            txt = clean_html_text(lm)
            if len(txt) > 60:
                buckets["limitations"].append(f"[Limitations] {txt}")
                explicit_limitation_found = True

    intro_txt = "\n".join(buckets["intro"])[:5200]
    method_txt = "\n".join(buckets["method"])[:4800]
    exp_txt = "\n".join(buckets["experiments"])[:3800]
    lim_txt = "\n".join(buckets["limitations"])[:3500]

    # If sections had unusual creative titles (e.g. "3. Drift-WAM"), assign remaining ordered sections to method/exp
    if not method_txt and buckets["other"]:
        method_txt = "\n".join(buckets["other"][:2])[:4500]
    if not exp_txt and len(buckets["other"]) >= 2:
        exp_txt = "\n".join(buckets["other"][-2:])[:3500]

    total_len = len(intro_txt) + len(method_txt) + len(exp_txt) + len(lim_txt)
    if total_len < 1200:
        return None
    return {
        "source": "html5",
        "has_limitations_section": explicit_limitation_found or bool(lim_txt),
        "intro": intro_txt,
        "method": method_txt,
        "experiments": exp_txt,
        "limitations": lim_txt,
    }


def extract_fulltext_sections_pdf(pid: str, max_pages: int = 14) -> Optional[Dict[str, Any]]:
    if PdfReader is None:
        return None
    url = f"https://arxiv.org/pdf/{pid}"
    try:
        # Never truncate PDF before xref trailer; cap at 60 MB
        pdf_bytes = http_get_bytes(url, timeout=40, max_bytes=60_000_000, retries=1)
        reader = PdfReader(io.BytesIO(pdf_bytes))
        n_pages = min(len(reader.pages), max_pages)
        pages_text = []
        for idx in range(n_pages):
            txt = re.sub(r"\s+", " ", (reader.pages[idx].extract_text() or "")).strip()
            pages_text.append(txt)
        full = "\n\n".join(pages_text)
        # Cut off References section
        ref_m = re.search(r"\b(References|REFERENCES)\b", full)
        if ref_m and ref_m.start() > 2500:
            full = full[: ref_m.start()]
        if len(full) < 1200:
            return None

        # Find major markers heuristically
        lim_m = re.search(r"\b(Limitations|Discussion|Conclusion|Conclusions|Future Work)\b", full[len(full) // 2 :], re.I)
        has_lim = bool(lim_m)
        lim_txt = ""
        if lim_m:
            pos = len(full) // 2 + lim_m.start()
            lim_txt = full[pos : pos + 3500]
        else:
            lim_txt = full[-2600:]

        intro_txt = full[:5000]
        mid_start = min(len(full), 5000)
        method_txt = full[mid_start : mid_start + 4500]
        exp_start = max(mid_start + 4500, len(full) - 6500)
        exp_txt = full[exp_start : exp_start + 3800]

        return {
            "source": "pdf",
            "has_limitations_section": has_lim,
            "intro": intro_txt,
            "method": method_txt,
            "experiments": exp_txt,
            "limitations": lim_txt,
        }
    except Exception:
        return None


def populate_fulltexts(
    papers: List[Dict[str, Any]],
    cache_path: Path,
    cfg: Dict[str, Any],
) -> Dict[str, Dict[str, Any]]:
    cache: Dict[str, Dict[str, Any]] = load_json(cache_path) if cache_path.exists() else {}
    missing = [p["id"] for p in papers if p["id"] not in cache]
    if not missing:
        print(f"[fulltext] All {len(papers)} Tier-1 papers found in fulltext cache.", flush=True)
        return cache

    print(f"[fulltext] Extracting structured full-text sections for {len(missing)} Tier-1 papers...", flush=True)
    lock = threading.Lock()
    max_html = cfg.get("deep_max_html_bytes", 650000)
    max_pdf_pages = cfg.get("deep_max_pdf_pages", 14)

    def _get_one(pid: str) -> Tuple[str, Dict[str, Any]]:
        sec = extract_fulltext_sections_html(pid, max_bytes=max_html)
        if sec is None:
            sec = extract_fulltext_sections_pdf(pid, max_pages=max_pdf_pages)
        if sec is None:
            sec = {"source": "abstract_only", "has_limitations_section": False, "intro": "", "method": "", "experiments": "", "limitations": ""}
        time.sleep(0.2)
        return pid, sec

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_get_one, pid) for pid in missing]
        for fut in concurrent.futures.as_completed(futs):
            pid, sec = fut.result()
            with lock:
                cache[pid] = sec
                print(f"  [fulltext] {pid}: {sec['source']} (lim_sec={sec['has_limitations_section']})", flush=True)
    save_json(cache_path, cache)
    return cache


DEEP_EXTRACT_SYSTEM = """你是具身智能领域首席研究员兼顶会 Area Chair。请基于提供的论文摘要与正文节选（Introduction / Method / Experiments / Limitations & Conclusion），为资深具身研究者撰写一份高信息密度、客观犀利的**五段式深度精读卡片**，输出严格 JSON。

铁律：
1. 绝不编造任何原文未出现的实验数字、基线名称、硬件平台或作者自述局限；对比基线时请优先直接写原文原始指标（如“82.5% 对比 OmniRetarget 的 43.1%”），不要自行心算差值写入 key_numbers。
2. 讲人话、讲机理：不要只堆砌新造的缩写词，要把“痛点为什么卡住→方法到底怎么改→凭什么有效”讲透。
3. 严格区分【作者自述局限】与【审稿批判视角】：如果正文节选中没有 Limitations/Conclusion 段落，author_stated 必须明确写“正文节选未单列局限（仅基于摘要与实验分析）”，严禁替作者编造自述。

JSON 字段定义：
- problem_and_motivation: string（2-3 句中文，<=155 字。必须清晰回答：①这篇论文解决什么具体问题？②现有方法卡在哪里、为什么这个问题对具身智能重要？）
- method_mechanism: string（2-3 句中文，<=175 字。讲明核心技术方案的运作机制：输入/关键表征/核心模块或损失设计/训练与推理流程，不要只报菜名）
- empirical_results: string（2 句中文，<=155 字。说明效果有多好：明确区分仿真与真机实验、列出与最强基线的原始定量对比、推理效率或泛化表现，并说明是否开源）
- core_contributions: string[]（2-3 条中文要点，每条 <=65 字，精准提炼最值得记住的方法/系统/认知增量）
- limitations_and_flaws: {
    "author_stated": string（<=110 字。提炼论文 Limitations/Discussion/Conclusion 中作者明确承认的不足与边界；若未提供则如实说明）,
    "critical_review": string（<=110 字。从顶会审稿人视角指出最关键的潜在短板，如未验证真机/仅限特定仿真、依赖特权信息或昂贵传感器、计算/数据成本、泛化边界等）
  }
- key_numbers: string[]（在 empirical_results 中引用的原文原始数字/百分比/倍率/耗时原样列出，勿填自行计算的差值）"""


def run_stage_b_deep_read(
    tier1: List[Dict[str, Any]],
    fulltext_cache: Dict[str, Dict[str, Any]],
    cfg: Dict[str, Any],
    api_key: str,
    tracker: UsageTracker,
) -> Dict[str, Dict[str, Any]]:
    results: Dict[str, Dict[str, Any]] = {}
    base_url = cfg["deepseek_base_url"]
    model = cfg["fast_model"]
    timeout = cfg.get("request_timeout_sec", 75)

    def worker(p: Dict[str, Any]) -> Tuple[str, Dict[str, Any], str]:
        ft = fulltext_cache.get(p["id"], {})
        ft_source = ft.get("source", "abstract_only")
        parts = [
            f"ID: {p['id']}",
            f"Title: {p['title']}",
            f"Affiliations: {', '.join(p.get('affiliations_norm') or [])}",
            f"Venue/Comments: {p.get('comments', '')}",
            f"Abstract:\n{p['abstract']}",
        ]
        if ft.get("intro"):
            parts.append(f"\n[Introduction Excerpt]\n{ft['intro']}")
        if ft.get("method"):
            parts.append(f"\n[Method Excerpt]\n{ft['method']}")
        if ft.get("experiments"):
            parts.append(f"\n[Experiments Excerpt]\n{ft['experiments']}")
        if ft.get("limitations"):
            parts.append(f"\n[Limitations & Conclusion Excerpt]\n{ft['limitations']}")
        user_msg = "\n".join(parts)
        out = call_deepseek_json(
            base_url, api_key, model, DEEP_EXTRACT_SYSTEM, user_msg,
            timeout=timeout, max_tokens=1200, tracker=tracker, stage="stage_b",
        )
        verify_corpus = " ".join([
            p["abstract"], p.get("comments", ""),
            ft.get("intro", ""), ft.get("method", ""),
            ft.get("experiments", ""), ft.get("limitations", ""),
        ])
        out["_verify_source"] = verify_corpus
        out["_fulltext_source"] = ft_source
        out["_has_limitations_section"] = bool(ft.get("has_limitations_section"))
        return p["id"], out, ft_source

    print(f"[stage-B] Running 5-part deep analysis on {len(tier1)} Tier-1 papers via {model}...", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=cfg.get("deep_max_workers", 6)) as ex:
        futs = [ex.submit(worker, p) for p in tier1]
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            done += 1
            try:
                pid, parsed, src = fut.result()
                results[pid] = parsed
                print(f"  [stage-B] {done}/{len(tier1)} {pid} ({src})", flush=True)
            except Exception as e:
                print(f"  [stage-B] warn: {e}", flush=True)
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
    for tag, grp in [("T1", tier1), ("T2", tier2[:15]), ("Repl", repl[:8])]:
        for p in grp:
            orgs = "/".join((p.get("affiliations_norm") or [])[:2])
            summary = p.get("problem_and_motivation") or p.get("problem_short") or ""
            method = p.get("method_mechanism") or p.get("method_short") or ""
            compact_lines.append(
                f"[{tag}|{p['id']}|{p.get('sub_topic','')}|{orgs}|score={p.get('final_score',0)}] "
                f"{p.get('title_short') or p['title'][:36]}: 问题={summary[:65]} | 方法={method[:65]}"
            )

    sys_p = """你是具身智能领域首席研究员。根据今日高质量精选论文清单（覆盖 VLA/通用操作、世界模型/WAM、灵巧手/触觉、人形/腿式控制、具身 Agent、具身评测与安全），输出严格 JSON：
{
  "trends": [
    {"title": "10字以内小标题", "detail": "70-105字洞察，指出共性痛点与技术转向，点出2-4个具体工作简称与arXiv ID"}
  ],
  "reading_route": [
    "**今日必读 Top 5**：...",
    "**VLA / 世界模型主线**：...",
    "**灵巧手 / 人形控制主线**：...",
    "**具身 Agent / 评测安全主线**：..."
  ]
}
要求 trends 恰好 4 条，reading_route 恰好 4 条，所有论文简称和 arXiv ID 必须严格来自输入清单，禁止编造。"""
    try:
        out = call_deepseek_json(
            cfg["deepseek_base_url"], api_key, model, sys_p, "\n".join(compact_lines),
            timeout=cfg.get("request_timeout_sec", 75), max_tokens=1100, tracker=tracker, stage="trends",
        )
        return out.get("trends", [])[:4], out.get("reading_route", [])[:4]
    except Exception as e:
        print(f"[llm] trend synthesis failed: {e}", flush=True)
        return [], []


# -------------------- Stage 5: Merge, Quality-First Tiering & Render --------------------

def fallback_subtopic(text: str) -> str:
    tl = text.lower()
    if any(k in tl for k in ("jailbreak", "safety", "harm", "refusal", "near-miss", "benchmark", "evaluation")):
        return "具身评测与安全"
    if any(k in tl for k in ("humanoid", "quadruped", "legged", "bipedal", "locomotion", "whole-body")):
        return "人形与腿式控制"
    if any(k in tl for k in ("tactile", "dexterous", "in-hand", "grasp", "force", "reorientation")):
        return "灵巧手与触觉"
    if any(k in tl for k in ("world model", "world-action", "wam", "jepa", "world simulator")):
        return "世界模型与 WAM"
    if any(k in tl for k in ("agent", "robot-use", "planning", "planner", "navigation", "vln")):
        return "具身 Agent 与规划"
    return "VLA 与通用操作"


def write_review_summary(digest: Dict[str, Any], out_txt: Path) -> None:
    """Compact ~6 KB QA audit file for rapid human/agent inspection."""
    st = digest["stats"]
    usage = digest.get("llm_usage", {})
    lines = [
        f"EmbodiedRadar QA Summary | {digest['listing_date']}",
        f"Stats: total={st['unique_total']} nc={st['unique_new_cross']} cands={st['candidates_new_cross']} "
        f"screened={st['screened_new_cross']} kept={st['llm_kept_new_cross']} "
        f"T1={st['tier1_count']} T2={st['tier2_count']} Repl={st['repl_count']}",
        f"LLM: model={usage.get('fast_model')} calls={usage.get('calls')} (A={usage.get('stage_a_calls',0)}, B={usage.get('stage_b_calls',0)}) "
        f"err={usage.get('errors')} num_warns={usage.get('papers_with_num_warnings')} elapsed={usage.get('elapsed_sec')}s",
        "",
        "=== TIER 1 (Deep 5-Part Read) ===",
    ]
    for i, p in enumerate(digest["tier1"], 1):
        orgs = ", ".join(p.get("affiliations_norm") or []) or "N/A"
        warn = f" WARN={p['hallucination_warnings']}" if p.get("hallucination_warnings") else ""
        lines.append(
            f"{i:2d}. [{p['id']}] [{p.get('sub_topic','')}] {p.get('title_short') or p['title'][:38]} | "
            f"final={p['final_score']} (content={p['content_score']} [R{p['relevance_score']}/N{p['novelty_score']}/E{p['rigor_score']}] + prior={p['prior_score']} + front={p.get('frontier_bonus',0)}) | "
            f"fm={p.get('uses_foundation_model')} real={p.get('has_real_robot')} | src={p.get('fulltext_source','abs')} | orgs={orgs}{warn}"
        )
    lines.append("\n=== TIER 2 (Quick Scan) ===")
    for i, p in enumerate(digest["tier2"], 1):
        orgs = ", ".join((p.get("affiliations_norm") or [])[:2]) or "N/A"
        warn = f" WARN={p['hallucination_warnings']}" if p.get("hallucination_warnings") else ""
        lines.append(
            f"{i:2d}. [{p['id']}] [{p.get('sub_topic','')}] {p.get('title_short') or p['title'][:38]} | "
            f"final={p['final_score']} (content={p['content_score']} + prior={p['prior_score']} + front={p.get('frontier_bonus',0)}) | fm={p.get('uses_foundation_model')} | orgs={orgs}{warn}"
        )
    out_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(BASE_DIR / "config.json"))
    ap.add_argument("--whitelist", default=str(BASE_DIR / "whitelist.json"))
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--recent", action="store_true", help="Fetch /recent (last 5 announcement days) for catch-up")
    ap.add_argument("--raw-json", default="")
    ap.add_argument("--aff-cache", default="")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--no-deep", action="store_true", help="Skip Stage B full-text extraction for Tier 1")
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--use-pro-trends", action="store_true")
    ap.add_argument("--send-email", action="store_true", help="Send HTML summary + PDF attachment via SMTP after rendering")
    ap.add_argument("--send-gmail", action="store_true", help="Send HTML summary + PDF attachment via connected Gmail plugin CLI")
    ap.add_argument("--email-to", default="", help="Recipient email override for --send-gmail")
    ap.add_argument("--force-email", action="store_true", help="Bypass duplicate listing-date email guard")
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
        raw_data = fetch_all_categories(cfg, recent_mode=args.recent)
        save_json(cache_dir / "arxiv_new_all.json", raw_data)

    meta = raw_data["meta"]
    listing_date = next((m["listing_date"] for m in meta.values() if m.get("listing_date") not in ("unknown", "error")), "unknown")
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

    # 2. Pre-filter candidates & populate HTML5 + PDF page-1 affiliations
    nc_cands, repl_cands = prefilter_candidates(raw_data, wl)
    aff_path = Path(args.aff_cache) if args.aff_cache else cache_dir / "affiliations_cache.json"
    aff_cache = populate_affiliations(
        nc_cands + repl_cands,
        aff_path,
        delay=cfg.get("fetch_delay_sec", 0.25),
        max_bytes=cfg.get("max_html_bytes", 120000),
        pdf_fallback=cfg.get("pdf_aff_fallback", True),
        pdf_fallback_max=cfg.get("pdf_aff_fallback_max", 80),
    )

    # 3. Deterministic canonical prior scoring (bounded 0..5.0)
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
        # Prioritize cs.RO + high prior + strong keyword hits so dark horses in cs.RO never get truncated
        def _pre_llm_key(x: Dict[str, Any]):
            in_ro = 1 if ("cs.RO" in x.get("source_cat", "") or any(s.startswith("cs.RO:") for s in x.get("seen_in", []))) else 0
            has_signal = 1 if (x["prior_score"] > 0 or in_ro) else 0
            return (-has_signal, -x["prior_score"], -in_ro, -x.get("_kw_hits", 0), x["id"])

        out.sort(key=_pre_llm_key)
        return out

    nc_scored = enrich(nc_cands)
    repl_scored = enrich(repl_cands)
    print(f"[score] Candidates new+cross={len(nc_scored)}, repl={len(repl_scored)}", flush=True)

    # 4a. DeepSeek Stage A: Broad multi-dimensional content screening
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    use_llm = (not args.no_llm) and bool(api_key)
    if not args.no_llm and not api_key:
        print("[warn] DEEPSEEK_API_KEY not set — falling back to rule-only mode (0 LLM tokens).", flush=True)

    max_nc_llm = cfg.get("max_new_cross_for_llm", 260)
    max_repl_llm = cfg.get("max_repl_for_llm", 35)
    nc_for_llm = nc_scored[:max_nc_llm]
    repl_for_llm = [p for p in repl_scored if p["prior_score"] >= 1.2 or p.get("venue")][:max_repl_llm]

    tracker = UsageTracker(cfg["fast_model"] if use_llm else "disabled")
    stage_a_map: Dict[str, Dict[str, Any]] = {}
    if use_llm:
        stage_a_map = run_stage_a_screening(nc_for_llm + repl_for_llm, cfg, api_key, tracker)

    topic_bonuses = cfg.get("topic_priority_bonus", {})
    fm_bonus_val = float(cfg.get("foundation_model_bonus", 0.50))

    # Merge Stage A results & compute quality-first + frontier-prioritized final_score
    def merge_stage_a(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        kept = []
        for p in items:
            lm = stage_a_map.get(p["id"])
            if lm:
                if lm.get("is_core_embodied") is False or lm.get("is_reprint") is True:
                    continue
                rel = int(lm.get("relevance_score", 3) or 3)
                if rel < 3:
                    continue
                p["sub_topic"] = lm.get("sub_topic") if lm.get("sub_topic") in SUB_TOPICS else fallback_subtopic(p["title"] + " " + p["abstract"])
                p["title_short"] = lm.get("title_short") or p["title"][:42]
                # Prefer canonical verified orgs merged cleanly with LLM-normalized orgs
                llm_orgs = lm.get("affiliations_norm") or []
                canon_orgs = p.get("matched_t1_orgs") or p.get("matched_t2_orgs") or []
                p["affiliations_norm"] = llm_orgs[:5] if llm_orgs else canon_orgs[:5]
                p["relevance_score"] = rel
                p["novelty_score"] = int(lm.get("novelty_score", 3) or 3)
                p["rigor_score"] = int(lm.get("rigor_score", 3) or 3)
                p["fluff_flags"] = lm.get("fluff_flags") or []
                p["has_real_robot"] = bool(lm.get("has_real_robot", False))
                p["has_open_source"] = bool(lm.get("has_open_source", False) or bool(p.get("links")))
                p["uses_foundation_model"] = bool(lm.get("uses_foundation_model", False))
                p["content_score"] = compute_content_score(lm)
                t_bonus = float(topic_bonuses.get(p["sub_topic"], 0.0))
                f_bonus = fm_bonus_val if p["uses_foundation_model"] else 0.0
                p["frontier_bonus"] = round(t_bonus + f_bonus, 2)
                p["problem_short"] = lm.get("problem_short") or ""
                p["method_short"] = lm.get("method_short") or ""
                p["result_short"] = lm.get("result_short") or ""
                p["limitation_cue"] = lm.get("limitation_cue") or ""
                p["key_numbers"] = lm.get("key_numbers") or []
                warns = verify_numbers_against_source(p["key_numbers"], p["abstract"] + " " + p.get("comments", ""))
                p["hallucination_warnings"] = warns
                p["final_score"] = round(p["content_score"] + 0.55 * p["prior_score"] + p["frontier_bonus"], 2)
            else:
                p["sub_topic"] = fallback_subtopic(p["title"] + " " + p["abstract"])
                p["title_short"] = p["title"][:42]
                p["affiliations_norm"] = (p.get("matched_t1_orgs") or []) + (p.get("matched_t2_orgs") or [])
                p["relevance_score"] = 3
                p["novelty_score"] = 3
                p["rigor_score"] = 3
                p["fluff_flags"] = []
                p["has_real_robot"] = False
                p["has_open_source"] = bool(p.get("links"))
                p["uses_foundation_model"] = False
                p["content_score"] = 0.0
                p["frontier_bonus"] = round(float(topic_bonuses.get(p["sub_topic"], 0.0)), 2)
                p["problem_short"] = p["abstract"][:140] + "..."
                p["method_short"] = ""
                p["result_short"] = ""
                p["limitation_cue"] = ""
                p["key_numbers"] = []
                p["hallucination_warnings"] = []
                p["final_score"] = round(p["prior_score"] + p["frontier_bonus"], 2)
            kept.append(p)
        kept.sort(key=lambda x: (-x["final_score"], -x["content_score"], -x["frontier_bonus"], -x["prior_score"], x["id"]))
        return kept

    nc_final = merge_stage_a(nc_for_llm)
    repl_final = merge_stage_a(repl_for_llm)

    # 4b. Quality-Gated Tier Selection (NO prestige lock, strict anti-fluff gate!)
    t1_min = cfg.get("tier1_target_min", 10)
    t1_max = cfg.get("tier1_target_max", 15)
    t2_max = cfg.get("tier2_target_max", 20)
    repl_max = cfg.get("repl_target_max", 10)

    tier1: List[Dict[str, Any]] = []
    tier1_ids = set()

    if use_llm:
        # Strict high-bar pass: genuinely strong core embodied papers regardless of lab tier
        for p in nc_final:
            if len(tier1) >= t1_max:
                break
            if (
                p["relevance_score"] >= 4
                and p["novelty_score"] >= 4
                and p["rigor_score"] >= 3
                and p["content_score"] >= 7.5
                and "narrow_niche_or_offtopic" not in p.get("fluff_flags", [])
            ):
                tier1.append(p)
                tier1_ids.add(p["id"])

        # Graceful fill up to tier1_target_min on quieter days (still strictly quality-gated)
        if len(tier1) < t1_min:
            for p in nc_final:
                if len(tier1) >= t1_min:
                    break
                if p["id"] in tier1_ids:
                    continue
                if p["relevance_score"] >= 4 and p["content_score"] >= 6.8 and "narrow_niche_or_offtopic" not in p.get("fluff_flags", []):
                    tier1.append(p)
                    tier1_ids.add(p["id"])

        tier2 = [
            p for p in nc_final
            if p["id"] not in tier1_ids and p["relevance_score"] >= 3 and p["content_score"] >= 5.8
        ][:t2_max]

        repl_top = [
            p for p in repl_final
            if p["relevance_score"] >= 4 and (p["content_score"] >= 6.8 or p.get("venue_tier") in ("flagship", "top"))
        ][:repl_max]
    else:
        tier1 = nc_final[:t1_max]
        tier2 = nc_final[t1_max : t1_max + t2_max]
        repl_top = repl_final[:repl_max]

    # 4c. Stage B: Full-Text Section Extraction + 5-Part Deep Read for Tier 1!
    if use_llm and tier1 and cfg.get("deep_extract_tier1", True) and not args.no_deep:
        ft_cache = populate_fulltexts(tier1, cache_dir / "fulltext_cache.json", cfg)
        deep_map = run_stage_b_deep_read(tier1, ft_cache, cfg, api_key, tracker)
        for p in tier1:
            dm = deep_map.get(p["id"])
            if not dm:
                continue
            p["fulltext_source"] = dm.get("_fulltext_source", "abstract_only")
            p["has_limitations_section"] = dm.get("_has_limitations_section", False)
            p["problem_and_motivation"] = dm.get("problem_and_motivation") or p.get("problem_short", "")
            p["method_mechanism"] = dm.get("method_mechanism") or p.get("method_short", "")
            p["empirical_results"] = dm.get("empirical_results") or p.get("result_short", "")
            contribs = dm.get("core_contributions") or []
            p["core_contributions"] = [str(c).strip() for c in contribs if str(c).strip()][:3]
            lims = dm.get("limitations_and_flaws") or {}
            if isinstance(lims, dict):
                p["limitations_author"] = lims.get("author_stated") or "正文未单独列出"
                p["limitations_critical"] = lims.get("critical_review") or p.get("limitation_cue", "")
            else:
                p["limitations_author"] = str(lims)
                p["limitations_critical"] = p.get("limitation_cue", "")
            deep_nums = dm.get("key_numbers") or p.get("key_numbers", [])
            p["key_numbers"] = deep_nums
            p["hallucination_warnings"] = verify_numbers_against_source(deep_nums, dm.get("_verify_source", p["abstract"]))

    # Count final hallucination warnings across selected digest papers
    tracker.papers_with_num_warnings = sum(
        1 for p in (tier1 + tier2 + repl_top) if p.get("hallucination_warnings")
    )

    # Trend & reading route synthesis
    trends, reading_route = ([], [])
    if use_llm and tier1:
        trends, reading_route = run_trend_synthesis(tier1, tier2, repl_top, cfg, api_key, tracker)

    usage_dict = (
        tracker.to_dict(time.time() - t0)
        if use_llm
        else {
            "fast_model": "disabled", "calls": 0, "stage_a_calls": 0, "stage_b_calls": 0,
            "errors": 0, "prompt_tokens": 0, "cache_hit_tokens": 0, "completion_tokens": 0,
            "papers_with_num_warnings": 0, "elapsed_sec": round(time.time() - t0, 2),
        }
    )

    def compact_paper(p: Dict[str, Any], is_tier1: bool = False) -> Dict[str, Any]:
        base = {
            "id": p["id"],
            "url": p["url"],
            "title": p["title"],
            "title_short": p.get("title_short", ""),
            "source_cat": p["source_cat"],
            "section": p["section"],
            "authors": p["authors"][:12],
            "affiliations_norm": p.get("affiliations_norm", []),
            "matched_t1_orgs": p.get("matched_t1_orgs", []),
            "matched_t2_orgs": p.get("matched_t2_orgs", []),
            "matched_pis": p.get("matched_pis", []),
            "venue": p.get("venue", ""),
            "venue_tier": p.get("venue_tier", ""),
            "links": p.get("links", []),
            "sub_topic": p.get("sub_topic", ""),
            "relevance_score": p.get("relevance_score", 0),
            "novelty_score": p.get("novelty_score", 0),
            "rigor_score": p.get("rigor_score", 0),
            "fluff_flags": p.get("fluff_flags", []),
            "has_real_robot": p.get("has_real_robot", False),
            "has_open_source": p.get("has_open_source", False),
            "uses_foundation_model": p.get("uses_foundation_model", False),
            "prior_score": p.get("prior_score", 0.0),
            "content_score": p.get("content_score", 0.0),
            "frontier_bonus": p.get("frontier_bonus", 0.0),
            "final_score": p.get("final_score", 0.0),
            "problem_short": p.get("problem_short", ""),
            "method_short": p.get("method_short", ""),
            "result_short": p.get("result_short", ""),
            "limitation_cue": p.get("limitation_cue", ""),
            "key_numbers": p.get("key_numbers", []),
            "hallucination_warnings": p.get("hallucination_warnings", []),
            "aff_status": p.get("aff_status", ""),
        }
        if is_tier1:
            base.update({
                "fulltext_source": p.get("fulltext_source", "abstract_only"),
                "has_limitations_section": p.get("has_limitations_section", False),
                "problem_and_motivation": p.get("problem_and_motivation") or p.get("problem_short", ""),
                "method_mechanism": p.get("method_mechanism") or p.get("method_short", ""),
                "empirical_results": p.get("empirical_results") or p.get("result_short", ""),
                "core_contributions": p.get("core_contributions", []),
                "limitations_author": p.get("limitations_author", ""),
                "limitations_critical": p.get("limitations_critical") or p.get("limitation_cue", ""),
            })
        return base

    digest = {
        "schema_version": "2.1",
        "listing_date": listing_date,
        "date_slug": date_slug,
        "categories": cfg["categories"],
        "topic_display_order": cfg.get("topic_display_order", SUB_TOPICS),
        "meta": meta,
        "stats": {
            "unique_total": len(raw_data["papers"]),
            "unique_new_cross": unique_nc,
            "unique_replacements": unique_repl,
            "candidates_new_cross": len(nc_scored),
            "screened_new_cross": len(nc_for_llm),
            "llm_kept_new_cross": len(nc_final),
            "candidates_repl": len(repl_scored),
            "tier1_count": len(tier1),
            "tier2_count": len(tier2),
            "repl_count": len(repl_top),
        },
        "trends": trends,
        "reading_route": reading_route,
        "tier1": [compact_paper(p, is_tier1=True) for p in tier1],
        "tier2": [compact_paper(p, is_tier1=False) for p in tier2],
        "replacements": [compact_paper(p, is_tier1=False) for p in repl_top],
        "llm_usage": usage_dict,
    }

    json_out = out_dir / f"digest_{date_slug}.json"
    md_out = out_dir / f"digest_{date_slug}.md"
    html_out = cache_dir / f"digest_{date_slug}.html"
    pdf_out = out_dir / f"digest_{date_slug}.pdf"
    usage_out = out_dir / f"usage_report_{date_slug}.json"
    qa_out = out_dir / f"review_summary_{date_slug}.txt"

    save_json(json_out, digest)
    save_json(usage_out, usage_dict)
    write_review_summary(digest, qa_out)
    render_report.render_markdown(digest, md_out)
    print(
        f"[out] Wrote {json_out.name} ({json_out.stat().st_size/1024:.1f} KB), "
        f"{md_out.name} ({md_out.stat().st_size/1024:.1f} KB), "
        f"{qa_out.name} ({qa_out.stat().st_size/1024:.1f} KB)",
        flush=True,
    )

    if not args.no_pdf:
        render_report.render_pdf(digest, html_out, pdf_out)
        print(f"[out] Wrote {pdf_out.name} ({pdf_out.stat().st_size/1024:.1f} KB)", flush=True)

    if args.send_email:
        import send_email  # noqa: E402
        send_email.send_digest_email(
            digest,
            pdf_path=pdf_out if pdf_out.exists() else None,
            state_file=cache_dir / "last_sent_date.txt",
            force=args.force_email,
        )

    if args.send_gmail:
        import send_email  # noqa: E402
        res = send_email.send_digest_via_gmail_cli(
            digest,
            pdf_path=pdf_out if pdf_out.exists() else None,
            to_addr=args.email_to,
            state_file=cache_dir / "last_sent_date.txt",
            cache_dir=cache_dir,
            force=args.force_email,
        )
        print(f"[gmail] result={res.get('status')}", flush=True)

    print(f"[done] stats={digest['stats']} | usage={usage_dict}", flush=True)


if __name__ == "__main__":
    main()
