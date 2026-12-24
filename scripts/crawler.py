#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CareerRadar 맞춤형 공고 수집기
주요 기업 IT·데이터·금융·통합 공채, 증권사 본사 채용, 공모전·해커톤을 수집합니다.
"""

import datetime
import html
import http.client
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

if __package__:
    from . import contests, contest_sources, job_scope
else:
    import contests, contest_sources, job_scope
from typing import Any, Dict, List, Optional, Tuple

KST = datetime.timezone(datetime.timedelta(hours=9))
NOW = datetime.datetime.now(KST)
TODAY_STR = NOW.strftime("%Y-%m-%d")

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)

# ==============================================================================
# 도메인 필터링 규칙 (컴퓨터공학 · 퀀트 · 금융데이터 · AI/데이터 · 백엔드 SW 신입/인턴 특화)
# ==============================================================================

def _match_kw(text_upper: str, kw: str) -> bool:
    """짧은 영문 약어(AI, ML, SW, CS, PR, PE, IB 등)가 다른 영단어 내부에 부분 매칭되는 오탐 방지"""
    kw_u = kw.upper()
    if re.match(r"^[A-Z]{2,3}$", kw_u):
        return bool(re.search(rf"(?<![A-Z]){re.escape(kw_u)}(?![A-Z])", text_upper))
    return kw_u in text_upper


def has_any_kw(text_upper: str, keywords: List[str]) -> bool:
    return any(_match_kw(text_upper, k) for k in keywords)


def fetch_text(url: str, timeout: int = 10, headers: Optional[Dict[str, str]] = None) -> str:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=timeout) as resp:
            raw = resp.read()
            return raw.decode("utf-8", errors="ignore")
    except http.client.IncompleteRead as e:
        return e.partial.decode("utf-8", errors="ignore")


def fetch_complete(url: str, marker: str = "</html>", tries: int = 3, timeout: int = 12) -> Tuple[str, bool]:
    """응답이 중간에 끊겨 오는 서버(KOFIA 등) 대응: marker가 나올 때까지 재시도하고 (본문, 완결 여부) 반환"""
    last = ""
    for attempt in range(tries):
        try:
            last = fetch_text(url, timeout=timeout)
            if marker in last:
                return last, True
        except Exception:
            pass
        if attempt < tries - 1:
            time.sleep(0.6 * (attempt + 1))
    return last, False


def clean_html_text(raw_html: str) -> str:
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip()


KOFIA_LIST_URL = "https://www.kofia.or.kr/brd/m_96/list.do"
KOFIA_VIEW_URL = "https://www.kofia.or.kr/brd/m_96/view.do?seq={seq}"
KOFIA_SCAN_WINDOW = 120    # 최신 글 번호부터 거꾸로 확인할 최대 개수 (하루 3~5건 기준 약 4주)
KOFIA_MAX_AGE_DAYS = 30    # 등록일이 이보다 오래된 공고가 연속으로 나오면 스캔 종료
KOFIA_FAIL_STREAK_LIMIT = 6  # 상세 조회가 연속으로 이만큼 실패하면 접속이 막힌 것으로 보고 중단 (건당 최대 30초 대기 방지)

KOFIA_ENTRY_TITLE_KW = [
    "인턴", "INTERN", "신입", "채용연계", "채용전환", "전환형", "공채", "RA", "주니어", "JUNIOR",
    "졸업예정", "체험형",
]
KOFIA_EXP_TITLE_KW = [
    "경력", "과장", "차장", "부장", "팀장", "본부장", "SR.", "SENIOR", "시니어", "임원", "CIO",
]
# 제목에 연차 표기가 없을 때 본문으로 판단 ("인턴경력" 같은 우대사항 표현은 신입 신호로 보지 않음)
KOFIA_BODY_ENTRY_RE = re.compile(r"신입|인턴(?!\s*(?:경력|경험))|경력\s*무관|졸업\s*예정|채용\s*연계|채용\s*전환")
KOFIA_BODY_EXP_RE = re.compile(
    r"경력\s*\d+\s*년\s*(?:이상|↑)|\d+\s*년\s*이상\s*(?:의\s*)?(?:관련\s*)?(?:업무\s*)?경력|경력직"
)


def _kofia_title_core(title: str) -> str:
    """'[회사명] 직무 ...' 형태에서 회사명 괄호를 떼어 직무 부분만 남김 (예: '[DS투자증권]'의 '투자' 오탐 방지)"""
    return re.sub(r"^\s*(?:\[마감\]\s*)?\[[^\]]*\]\s*", "", title).strip()


def is_valid_kofia_posting(title: str, body: str) -> bool:
    """증권사 본사 직무 전반. 직무명으로 제한하지 않고 신입 지원 가능 여부를 확인한다."""
    core_upper = _kofia_title_core(title).upper()
    if job_scope.EXCLUDE.search(title) or job_scope.BRANCH.search(core_upper) or job_scope.PART_TIME.search(body[:220]):
        return False
    title_entry = has_any_kw(core_upper, KOFIA_ENTRY_TITLE_KW)
    title_exp = has_any_kw(core_upper, KOFIA_EXP_TITLE_KW)
    if title_entry or job_scope.ENTRY.search(core_upper):
        return True
    if title_exp:
        return False

    body_entry = bool(KOFIA_BODY_ENTRY_RE.search(body))
    body_exp = bool(KOFIA_BODY_EXP_RE.search(body))
    return body_entry and not body_exp


def infer_kofia_tags(title: str, content: str) -> List[str]:
    tags: List[str] = ["금융권"]
    core_upper = _kofia_title_core(title).upper()
    body_upper = content.upper()

    if has_any_kw(core_upper, ["인턴", "INTERN", "체험형"]):
        tags.append("인턴")
    if has_any_kw(core_upper, ["신입", "공채", "채용연계", "채용전환", "전환형"]):
        tags.append("신입")
    if not any(t in tags for t in ["인턴", "신입"]) and KOFIA_BODY_ENTRY_RE.search(content):
        tags.append("신입 가능")
    if has_any_kw(core_upper, ["퀀트", "QUANT", "파생", "패시브", "ETF", "알고리즘", "금융공학"]):
        tags.append("퀀트/파생")
    if has_any_kw(core_upper, ["운용", "주식", "채권", "리서치", "애널리스트", "RA", "평가", "자산배분", "멀티에셋", "PE"]):
        tags.append("운용/리서치")
    if has_any_kw(core_upper, ["IT", "전산", "개발", "SW", "시스템", "보안", "정보보호"]):
        tags.append("금융IT/보안")
    if has_any_kw(core_upper, ["AI", "인공지능", "데이터", "디지털"]) or has_any_kw(body_upper, ["머신러닝", "데이터 분석"]):
        tags.append("AI/데이터")

    return tags[:5]


def _kofia_field(page_html: str, label: str) -> str:
    m = re.search(rf"<th[^>]*>\s*{label}\s*</th>\s*<td[^>]*>(.*?)</td>", page_html, re.S)
    return clean_html_text(m.group(1)) if m else ""


def _kofia_detail(seq: int) -> Optional[Dict[str, Any]]:
    """상세 페이지 1건 파싱. 글이 없거나(삭제·다른 게시판) 제목을 못 읽으면 None"""
    page_html, complete = fetch_complete(KOFIA_VIEW_URL.format(seq=seq), tries=3, timeout=10)
    if "서비스 중단 안내" in page_html or "Scheduled maintenance" in page_html:
        return None  # 사이트 점검 공지 페이지 (조회 실패로 셈)
    title = _kofia_field(page_html, "제목")
    if not title:
        return {"_missing": True, "_complete": complete} if page_html else None
    reg = _kofia_field(page_html, "등록일")
    period = _kofia_field(page_html, "접수기간")
    body_match = re.search(r'<div id="write"[^>]*>(.*?)</div>', page_html, re.S)
    body = clean_html_text(body_match.group(1)) if body_match else ""
    return {
        "seq": seq,
        "title": re.sub(r"\s*new$", "", title, flags=re.I).strip(),
        "company": _kofia_field(page_html, "회원사명"),
        "reg_date": reg[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", reg) else "",
        "period": period,
        "body": body,
        "_complete": complete,
    }


def _kofia_seed_seq(prev_items: List[Dict[str, Any]]) -> Optional[int]:
    """목록 페이지(일부가 잘려도 남은 부분)와 이전 수집 결과에서 가장 큰 글 번호를 찾음"""
    seqs: List[int] = []
    urls = [f"{KOFIA_LIST_URL}?page={p}" for p in (1, 2, 3)] + [
        f"{KOFIA_LIST_URL}?srchTp=0&srchWord={urllib.parse.quote(w)}" for w in ["신입", "인턴", "증권"]
    ]
    empty = 0
    for url in urls:
        page_html, _ = fetch_complete(url, tries=2, timeout=10)
        seqs.extend(int(s) for s in re.findall(r"view\.do\?seq=(\d+)", page_html))
        empty = 0 if page_html else empty + 1
        if empty >= 2:  # 목록이 연속으로 비면 접속이 막힌 것으로 보고 나머지 목록 요청 생략
            break
    for item in prev_items:
        m = re.match(r"^kofia-(\d+)$", str(item.get("id", "")))
        if m:
            seqs.append(int(m.group(1)))
    return max(seqs) if seqs else None


# 마지막 KOFIA 수집이 실제로 상세 페이지를 읽었는지 (--kofia-only 모드에서 파일 갱신 여부 판단)
KOFIA_STATUS: Dict[str, Any] = {"ok": False}
KOFIA_FILE_NAME = "kofia.json"
KOFIA_FILE_STALE_HOURS = 48


def crawl_kofia(prev_items: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """
    금융투자협회 회원사 채용안내 (https://www.kofia.or.kr/brd/m_96/list.do) 수집
    - 목록 페이지는 특정 공고가 포함되면 서버가 HTML을 중간에 끊어 보내는 문제가 있어(목록 표가 통째로 누락),
      최신 글 번호를 찾은 뒤 상세 페이지(view.do?seq=)를 번호 역순으로 직접 훑는다.
    - 상세 페이지도 가끔 잘려 오므로 완결될 때까지 재시도한다.
    - 수집이 대부분 실패하면 이전 결과 중 마감 전 공고를 유지한다.
    """
    print("[1/7] 금융투자협회(KOFIA) 증권사 본사 신입/인턴 공고 수집 중...")
    KOFIA_STATUS["ok"] = False
    prev_kofia = [i for i in (prev_items or []) if i.get("source") == "금융투자협회(KOFIA)"]
    results: List[Dict[str, Any]] = []

    seed = _kofia_seed_seq(prev_kofia)
    if seed is None:
        print("  - KOFIA 최신 글 번호를 찾지 못했습니다. 이전 수집 결과를 유지합니다.")
        return _kofia_carry_over(prev_kofia)

    # 시드보다 새 글이 있는지 위로 확인 (빈 번호 5개 연속이면 중단)
    top, misses, probe, probe_failed = seed, 0, seed + 1, 0
    while misses < 5 and probe <= seed + 60:
        d = _kofia_detail(probe)
        if d and not d.get("_missing"):
            top, misses = probe, 0
        else:
            misses += 1
            probe_failed += d is None
        probe += 1
        time.sleep(0.15)
    if probe_failed >= 5:
        print("  - KOFIA 상세 페이지를 열 수 없습니다(사이트 점검 또는 접속 차단). 이전 수집 결과를 유지합니다.")
        return _kofia_carry_over(prev_kofia)

    fetched = truncated = failed = 0
    old_streak = fail_streak = 0
    for seq in range(top, top - KOFIA_SCAN_WINDOW, -1):
        d = _kofia_detail(seq)
        time.sleep(0.15)
        if d is None:
            failed += 1
            fail_streak += 1
            if fail_streak >= KOFIA_FAIL_STREAK_LIMIT:
                print(f"  - KOFIA 상세 조회가 {fail_streak}건 연속 실패해 스캔을 중단합니다.")
                break
            continue
        fail_streak = 0
        if d.get("_missing"):
            continue
        fetched += 1
        if not d["_complete"]:
            truncated += 1

        reg_date = d["reg_date"] or TODAY_STR
        try:
            age = (NOW.date() - datetime.date.fromisoformat(reg_date)).days
        except ValueError:
            age = 0
        if age > KOFIA_MAX_AGE_DAYS:
            old_streak += 1
            if old_streak >= 3:
                break
            continue
        old_streak = 0

        title, company, body = d["title"], d["company"], d["body"]
        if not job_scope.is_brokerage(company) or not is_valid_kofia_posting(title, body):
            continue

        start_date = reg_date
        deadline: Optional[str] = None
        is_always_open = any(k in f"{title} {d['period']}" for k in ["상시", "수시", "채용 시", "채용시"])
        period_match = re.search(r"(\d{8})\s*~\s*(\d{8})", d["period"])
        if period_match:
            s_raw, e_raw = period_match.group(1), period_match.group(2)
            start_date = f"{s_raw[:4]}-{s_raw[4:6]}-{s_raw[6:8]}"
            deadline = f"{e_raw[:4]}-{e_raw[4:6]}-{e_raw[6:8]}"
            try:
                if datetime.date.fromisoformat(deadline) < NOW.date():
                    continue
            except ValueError:
                deadline = None
        if not deadline and not is_always_open:
            # 접수기간이 없으면 등록일 기준 2주를 임시 마감으로 표시
            try:
                guess = datetime.date.fromisoformat(reg_date) + datetime.timedelta(days=14)
                if guess < NOW.date():
                    continue
                deadline = guess.isoformat()
            except ValueError:
                is_always_open = True

        summary_text = body[:220] + ("..." if len(body) > 220 else "") if len(body) > 15 else f"{company} 채용 공고 ({title})"
        tags = infer_kofia_tags(title, body)
        results.append({
            "id": f"kofia-{d['seq']}",
            "title": title,
            "organization": company or "금융투자협회 회원사",
            "category": "kofia",
            "source": "금융투자협회(KOFIA)",
            "sourceUrl": KOFIA_VIEW_URL.format(seq=d["seq"]),
            "startDate": start_date,
            "deadline": deadline,
            "isAlwaysOpen": is_always_open,
            "tags": tags,
            "location": "서울",
            "reward": "인턴십" if "인턴" in tags else "신입/인턴 채용",
            "summary": summary_text,
            "isFeatured": True,
        })

    print(
        f"  -> 글 번호 {top}부터 상세 {fetched}건 확인 (잘린 응답 {truncated}건, 조회 실패 {failed}건) "
        f"→ 신입/인턴 공고 {len(results)}건 선별"
    )
    KOFIA_STATUS["ok"] = fetched > 0 and failed <= fetched
    if fetched == 0 or failed > fetched:
        print("  - KOFIA 조회 실패가 많아 이전 수집 결과 중 마감 전 공고를 함께 유지합니다.")
        kept_ids = {r["id"] for r in results}
        results.extend(i for i in _kofia_carry_over(prev_kofia) if i["id"] not in kept_ids)
    return results


def _kofia_carry_over(prev_kofia: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    kept = []
    for item in prev_kofia:
        dl = item.get("deadline")
        try:
            if dl and datetime.date.fromisoformat(dl[:10]) < NOW.date():
                continue
        except ValueError:
            pass
        if job_scope.in_scope(item) and is_valid_kofia_posting(item.get("title", ""), item.get("summary", "")):
            kept.append(item)
    return kept


# ==============================================================================
# 증권사 채용사이트 및 토스 통합 채용
# ==============================================================================

BANK_RECRUITER_SITES = {
    "nhqv": "NH투자증권",
    "kbsec": "KB증권",
    "miraeasset": "미래에셋",
    "daishin": "대신증권",
    "hmsec": "현대차증권",
    "iprovest": "교보증권",
    "ls-sec": "LS증권",
    "sks": "SK증권",
}
RECRUITER_JOBFLEX_API = "https://api-recruiter.recruiter.co.kr/position/v1/jobflex"
TOSS_JOBS_API = "https://api-public.toss.im/api/v3/ipd-eggnog/career/jobs"
BANK_SOURCE = "금융사 채용사이트"


def has_entry_signal(text: str) -> bool:
    return bool(job_scope.ENTRY.search(text) or re.search("공채|공개채용", text))


# recruiter.co.kr 신버전 careerType → 표시용 라벨 (CAREER는 제목에 신입·인턴 표시가 있을 때만 허용)
RECRUITER_CAREER_LABELS = {
    "NEW": "신입",
    "INTERNSHIP": "인턴",
    "NEW_CAREER": "신입/경력",
    "ANY": "경력무관",
    "FIELD_DIFFERENCE": "분야별 상이",
    "CAREER": "경력",
    "NONE": "",
}


def _bank_item(item_id: str, title: str, bank: str, source: str, url: str, start: str,
               deadline: Optional[str], always_open: bool, career_label: str) -> Dict[str, Any]:
    # 그룹 공용 채용 페이지에서는 증권사가 명시된 공고만 인정한다.
    if bank == "미래에셋" and "미래에셋증권" in title.replace(" ", ""):
        bank = "미래에셋증권"
    tags = ["금융권", "증권"]
    if career_label:
        tags.append(career_label)
    for kw, tag in [("인턴", "인턴"), ("체험형", "체험형"), ("채용연계", "채용연계형"), ("IT", "금융IT"), ("디지털", "디지털"),
                    ("데이터", "AI/데이터"), ("AI", "AI/데이터"), ("투자", "투자/IB"), ("IB", "투자/IB")]:
        if has_any_kw(title.upper(), [kw]) and tag not in tags:
            tags.append(tag)
    return {
        "id": item_id,
        "title": title if bank in title else f"[{bank}] {title}",
        "organization": bank,
        "category": "kofia",
        "source": source,
        "sourceUrl": url,
        "startDate": start or TODAY_STR,
        "deadline": deadline,
        "isAlwaysOpen": always_open,
        "tags": tags[:5],
        "location": "국내",
        "reward": "증권사 채용",
        "summary": f"{bank} | {title}" + (f" | {career_label}" if career_label else ""),
        "isFeatured": True,
    }


def _recruiter_jobflex(sub: str, bank: str) -> Optional[List[Dict[str, Any]]]:
    """신버전 채용 사이트 API. 해당 증권사가 신버전을 쓰지 않으면 None"""
    body = json.dumps({"pageableRq": {"page": 1, "size": 100}, "filter": {}}).encode("utf-8")
    req = urllib.request.Request(
        RECRUITER_JOBFLEX_API,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, "prefix": f"{sub}.recruiter.co.kr"},
    )
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return None
    if "list" not in payload:
        return None

    items = []
    for pos in payload.get("list") or []:
        title = (pos.get("title") or "").strip()
        sn = pos.get("positionSn")
        if not title or not sn or pos.get("submissionStatus") == "POST_SUBMISSION":
            continue
        end = (pos.get("endDateTime") or "")[:10]
        if end:
            try:
                if datetime.date.fromisoformat(end) < NOW.date():
                    continue
            except ValueError:
                end = ""
        career = pos.get("careerType") or "NONE"
        title_entry = has_entry_signal(title)
        if career == "CAREER" and not title_entry:
            continue
        if career == "NONE" and not title_entry:
            continue
        items.append(_bank_item(
            f"recruiter-{sub}-{sn}", title, bank, BANK_SOURCE,
            f"https://{sub}.recruiter.co.kr/career/jobs/{sn}",
            (pos.get("startDateTime") or "")[:10], end or None, not end,
            RECRUITER_CAREER_LABELS.get(career, ""),
        ))
    return items


def _recruiter_appsite(sub: str, bank: str) -> List[Dict[str, Any]]:
    """구버전 채용 사이트 API (신입/경력 구분이 없어 제목의 신입·인턴 신호로만 판단)"""
    req = urllib.request.Request(
        f"https://{sub}.recruiter.co.kr/app/jobnotice/list.json",
        data=b"pageSize=100&currentPage=1&jobnoticeStateCode=10",
        headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(req, context=SSL_CTX, timeout=15) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="ignore"))

    items = []
    for notice in payload.get("list") or []:
        title = (notice.get("jobnoticeName") or "").strip()
        sn = notice.get("jobnoticeSn")
        if not title or not sn or notice.get("receiptState") not in ("접수중", "접수예정"):
            continue
        if not has_entry_signal(title):
            continue

        def ms_to_date(v: Any) -> str:
            try:
                return datetime.datetime.fromtimestamp(int(v["time"]) / 1000.0, tz=KST).strftime("%Y-%m-%d")
            except Exception:
                return ""

        end = ms_to_date(notice.get("applyEndDate"))
        always = notice.get("recruitTypeCode") == "PERMANENT" or not end
        items.append(_bank_item(
            f"recruiter-{sub}-{sn}", title, bank, BANK_SOURCE,
            f"https://{sub}.recruiter.co.kr/app/jobnotice/view?systemKindCode={notice.get('systemKindCode') or 'MRS2'}&jobnoticeSn={sn}",
            ms_to_date(notice.get("applyStartDate")), None if always else end, always, "",
        ))
    return items


TOSS_SOURCE = "토스 채용"


def _toss_jobs() -> List[Dict[str, Any]]:
    """토스와 토스증권의 공개 채용 목록."""
    payload = json.loads(fetch_text(TOSS_JOBS_API, timeout=20))
    sub_key = "포지션의 소속 자회사를 선택해 주세요."
    items = []
    for job in payload.get("success") or []:
        meta = {m.get("name"): m.get("value") for m in job.get("metadata") or []}
        company = str(meta.get(sub_key) or "토스")
        title = (job.get("title") or "").strip()
        emp = str(meta.get("Employment_Type") or "")
        if not job_scope.job_category(company) or not has_entry_signal(f"{title} {emp}"):
            continue
        deadline = (job.get("application_deadline") or "")[:10] or None
        url = job.get("absolute_url") or "https://toss.im/career"
        start = (job.get("first_published") or "")[:10]
        label = "인턴" if "인턴" in emp or re.search(r"인턴|\bINTERN", title, re.I) else (
            "주니어" if has_entry_signal(title) and re.search(r"주니어|JUNIOR", title, re.I) else "신입")
        item_id = f"toss-{job.get('id')}"
        if job_scope.is_brokerage(company):
            items.append(_bank_item(item_id, title, company, BANK_SOURCE, url, start, deadline, deadline is None, label))
        else:
            items.append(_dev_item(item_id, title, company, TOSS_SOURCE, url, deadline, label, "판교/서울"))
    return items


def crawl_banks() -> List[Dict[str, Any]]:
    print("[2/7] 증권사 및 토스 신입/인턴 공고 수집 중...")
    results: List[Dict[str, Any]] = []
    per_bank: Dict[str, int] = {}

    for sub, bank in BANK_RECRUITER_SITES.items():
        try:
            items = _recruiter_jobflex(sub, bank)
            if items is None:
                items = _recruiter_appsite(sub, bank)
        except Exception as e:
            print(f"  - {bank} 채용사이트 조회 오류: {e}")
            continue
        results.extend(items)
        per_bank[bank] = len(items)
        time.sleep(0.2)

    try:
        items = _toss_jobs()
        results.extend(items)
        per_bank["토스"] = len(items)
    except Exception as e:
        print(f"  - 토스 조회 오류: {e}")

    found = ", ".join(f"{k} {v}" for k, v in per_bank.items() if v)
    print(f"  -> 증권사·토스 신입/인턴 공고 {len(results)}건 선별 완료" + (f" ({found})" if found else ""))
    return results


# ==============================================================================
# 대기업·IT 기업 공고 형식
# ==============================================================================

def _dev_item(item_id: str, title: str, company: str, source: str, url: str, deadline: Optional[str],
              entry_label: str, location: str, extra_tags: Optional[List[str]] = None) -> Dict[str, Any]:
    t_upper = title.upper()
    tags = [entry_label] if entry_label else []
    for kw_list, tag in [
        (["AI", "ML", "머신러닝", "딥러닝", "LLM", "데이터", "DATA"], "AI/데이터"),
        (["백엔드", "BACKEND", "BACK-END", "서버", "SERVER"], "백엔드"),
        (["플랫폼", "PLATFORM", "인프라", "INFRA", "DEVOPS", "클라우드", "CLOUD", "SRE"], "인프라/플랫폼"),
        (["보안", "SECURITY"], "보안"),
    ]:
        if has_any_kw(t_upper, kw_list) and tag not in tags:
            tags.append(tag)
    for tag in extra_tags or []:
        if tag and tag not in tags:
            tags.append(tag)
    return {
        "id": item_id,
        "title": title,
        "organization": company,
        "category": "intern",
        "source": source,
        "sourceUrl": url,
        "startDate": TODAY_STR,
        "deadline": deadline,
        "isAlwaysOpen": deadline is None,
        "tags": tags[:5],
        "location": location or "국내",
        "reward": "인턴/신입",
        "summary": f"{company} | {title}" + (f" | {entry_label}" if entry_label else ""),
        "isFeatured": True,
    }


# ==============================================================================
# 대기업 IT 자체 채용사이트: 네이버·카카오(공동체)·라인·당근·쿠팡
# - 각 채용 페이지가 쓰는 공개 목록 데이터만 읽음 (robots.txt 제한 없음 확인, 막히면 건너뜀)
# - 당근·쿠팡은 Greenhouse 공식 공개 채용 API 사용
# - 배민(우아한형제들)은 robots.txt가 목록 API(/w1/)를 금지해 제외
# ==============================================================================
BIGTECH_SOURCE = "기업 채용사이트"
NAVER_JOB_LIST_API = "https://recruit.navercorp.com/rcrt/loadJobList.do"
KAKAO_JOB_LIST_API = "https://careers.kakao.com/public/api/job-list"
KAKAO_PARTS = ["TECHNOLOGY", "BUSINESS_SERVICES"]
LINE_JOBS_DATA = "https://careers.linecorp.com/page-data/ko/jobs/page-data.json"
GREENHOUSE_BOARDS = {"daangn": "당근", "coupang": "쿠팡"}
KOREA_LOCATION_RE = re.compile(r"korea|seoul|서울|한국|판교|pangyo|bundang|분당|gwacheon|과천|성남", re.I)


def _kr_location(raw: str) -> str:
    low = raw.lower()
    names = [ko for en, ko in [("seoul", "서울"), ("bundang", "분당"), ("pangyo", "판교"), ("gwacheon", "과천")] if en in low]
    return "·".join(names) or raw


def _naver_jobs() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for first in range(0, 400, 10):
        params = urllib.parse.urlencode({
            "annoId": "", "sw": "", "subJobCdArr": "", "sysCompanyCdArr": "", "empTypeCdArr": "",
            "entTypeCdArr": "", "workAreaCdArr": "", "firstIndex": first,
        })
        payload = json.loads(fetch_text(f"{NAVER_JOB_LIST_API}?{params}", timeout=15, headers={"Accept": "application/json"}))
        rows = payload.get("list") or []
        if not rows:
            break
        for row in rows:
            title = html.unescape(str(row.get("annoSubject") or "")).strip()
            anno_id = row.get("annoId")
            end = str(row.get("endYmd") or "")
            deadline = f"{end[:4]}-{end[4:6]}-{end[6:8]}" if re.match(r"^\d{8}$", end) else None
            if not title or not anno_id or (deadline and deadline < TODAY_STR):
                continue
            ent, emp = str(row.get("entTypeCdNm") or ""), str(row.get("empTypeCdNm") or "")
            intern = "인턴" in emp or "인턴" in title or bool(re.search(r"\bINTERN", title, re.I))
            if not (intern or ent in ("신입", "무관") or has_entry_signal(title)):
                continue
            if "계약" in emp and not (intern or "전환" in title):
                continue
            company = str(row.get("sysCompanyCdNm") or "NAVER")
            label = "인턴" if intern else ("신입" if ent == "신입" else "경력무관")
            items.append(_dev_item(
                f"naver-{anno_id}", title, company, BIGTECH_SOURCE,
                f"https://recruit.navercorp.com/rcrt/view.do?annoId={anno_id}", deadline, label, "성남·서울",
                ["대기업"] + (["전환형"] if "전환" in title else []),
            ))
        time.sleep(0.2)
    return items


def _kakao_jobs() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    seen = set()
    for part in KAKAO_PARTS:
        for page in range(1, 11):
            params = urllib.parse.urlencode({"part": part, "company": "ALL", "page": page})
            payload = json.loads(fetch_text(f"{KAKAO_JOB_LIST_API}?{params}", timeout=15, headers={"Accept": "application/json"}))
            rows = payload.get("jobList") or []
            for row in rows:
                real_id = row.get("realId")
                title = html.unescape(str(row.get("jobOfferTitle") or "")).strip()
                if not real_id or not title or real_id in seen or row.get("closeFlag") or row.get("privateFlag"):
                    continue
                seen.add(real_id)
                emp = str(row.get("employeeTypeName") or "")
                intern = "인턴" in emp or "인턴" in title or bool(re.search(r"\bINTERN", title, re.I))
                open_recruit = bool(row.get("openRecruiting"))
                if not (intern or open_recruit or has_entry_signal(title)):
                    continue
                deadline = (str(row.get("endDate") or "")[:10]) or None
                if deadline and deadline < TODAY_STR:
                    continue
                label = "인턴" if intern else ("공채" if open_recruit else "신입")
                items.append(_dev_item(
                    f"kakao-{real_id}", title, str(row.get("companyName") or "카카오"), BIGTECH_SOURCE,
                    f"https://careers.kakao.com/jobs/{real_id}", deadline, label,
                    str(row.get("locationName") or "판교"), ["대기업"],
                ))
            if page >= int(payload.get("totalPage") or 1):
                break
            time.sleep(0.2)
    return items


def _line_jobs() -> List[Dict[str, Any]]:
    payload = json.loads(fetch_text(LINE_JOBS_DATA, timeout=20, headers={"Accept": "application/json"}))
    items: List[Dict[str, Any]] = []
    edges = (((payload.get("result") or {}).get("data") or {}).get("allStrapiJobs") or {}).get("edges") or []
    for edge in edges:
        job = edge.get("node") or {}
        title = str(job.get("title") or "").strip()
        cities = " ".join(c.get("name", "") for c in job.get("cities") or [])
        types = " ".join(t.get("name", "") for t in job.get("employment_type") or [])
        if not title or not job.get("is_public", True) or not KOREA_LOCATION_RE.search(cities):
            continue
        intern = "Intern" in types or "인턴" in title
        if not (intern or "Entry" in types or has_entry_signal(title)):
            continue
        end = str(job.get("end_date") or "")[:10]
        deadline = None if job.get("until_filled") or not end else end
        if deadline and deadline < TODAY_STR:
            continue
        companies = ", ".join(c.get("name", "") for c in job.get("companies") or []) or "LINE"
        items.append(_dev_item(
            f"line-{job.get('strapiId')}", title, companies, BIGTECH_SOURCE,
            f"https://careers.linecorp.com/ko/jobs/{job.get('strapiId')}", deadline,
            "인턴" if intern else "신입", _kr_location(cities), ["대기업"],
        ))
    return items


def _greenhouse_jobs(board: str, company: str) -> List[Dict[str, Any]]:
    payload = json.loads(fetch_text(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", timeout=25))
    items: List[Dict[str, Any]] = []
    for job in payload.get("jobs") or []:
        title = str(job.get("title") or "").strip()
        location = str((job.get("location") or {}).get("name") or "")
        if not title or not KOREA_LOCATION_RE.search(location) or not has_entry_signal(title):
            continue
        intern = bool(re.search(r"인턴|\bINTERN", title, re.I))
        label = "인턴" if intern else ("주니어" if re.search(r"주니어|JUNIOR", title, re.I) else "신입")
        items.append(_dev_item(
            f"gh-{board}-{job.get('id')}", title, company, BIGTECH_SOURCE,
            job.get("absolute_url") or f"https://boards.greenhouse.io/{board}", None, label, _kr_location(location),
            ["대기업"],
        ))
    return items


# ------------------------------------------------------------------------------
# 그룹사 통합 채용사이트: 삼성·LG·KT·CJ (각 채용 페이지가 쓰는 공개 목록 데이터)
# - SK(세션 필요), 현대차(NetFunnel 대기열), 한화(대기열), 롯데(봇 차단), 넥슨·NC·크래프톤(403)은 제외
# ------------------------------------------------------------------------------
SAMSUNG_LIST_URL = "https://www.samsungcareers.com/hr/list.data"
LG_LIST_API = "https://api.careers.lg.com/rmk/job/retrieveJobNoticesList"
KT_LIST_API = "https://recruit.kt.com/api/recruit"
CJ_LIST_URL = "https://recruit.cj.net/recruit/ko/recruit/recruit/searchNewGonggoList.fo"
GROUP_EXCLUDE_KW = [
    "외국인", "석박사", "석·박사", "박사", "인재등록", "인재 등록", "DB 등록", "인재DB", "인재 DB", "POOL", "인재풀", "장애인", "보훈",
    "생산직", "생산기술직", "기능직", "택배", "장학생", "서비스엔지니어", "서비스 엔지니어", "현장", "HVAC", "설비", "시공", "에어컨",
    "기간제", "생산전문", "조종사",
]


def _group_deadline(raw: str) -> Optional[str]:
    """'2026.11.24', '2026-11-24 23:59:59' 등 → ISO 날짜. 2999년 같은 상시 표시는 None"""
    m = re.search(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", raw or "")
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y > NOW.year + 1:
        return None
    return f"{y:04d}-{mo:02d}-{d:02d}"


# 제목 앞 [..]가 회사명이 아니라 전형·고용 형태인 경우 (예: "[인턴] 2027년 안랩 상반기 체험형 인턴 모집")
GENERIC_BRACKET_RE = re.compile(
    r"^(인턴|인턴십|신입|신입사원|경력|경력직|신입/경력|공채|공개채용|수시|수시채용|상시|상시채용|채용|모집|체험형|채용연계형|"
    r"전환형|정규직|계약직|마감임박|긴급|채용중|NEW|HOT)$",
    re.I,
)


def _bracket_company(title: str, default_company: str) -> str:
    m = re.match(r"^\s*\[([^\]]+)\]", title)
    if not m or GENERIC_BRACKET_RE.match(m.group(1).strip()) or m.group(1).strip().upper() in {"IT", "AI", "SW", "데이터", "재무"}:
        return default_company
    return m.group(1).strip()


def _group_item(item_id: str, title: str, company: str, url: str, deadline: Optional[str], career: str,
                fields: List[str], location: str = "") -> Optional[Dict[str, Any]]:
    """통합 채용사이트에 별도로 제공되는 직무 정보도 선별에 사용한다."""
    title = re.sub(r"\s+", " ", html.unescape(title or "")).strip()
    company = re.sub(r"\(주\)|㈜|주식회사", "", company or "").strip()
    if not title or (deadline and deadline < TODAY_STR):
        return None
    core = re.sub(r"^\s*\[[^\]]*\]\s*", "", title)  # 앞쪽 [회사명]은 직무 판정에서 제외 ('kt cs'의 CS 등)
    t_upper = core.upper()
    intern = "인턴" in career or "인턴" in title or bool(re.search(r"\bINTERN", title, re.I))
    if not (intern or any(k in career for k in ["신입", "무관", "공통"]) or has_entry_signal(title)):
        return None
    if has_any_kw(t_upper, GROUP_EXCLUDE_KW) or ("계약" in core + career and "전환" not in title and not intern):
        return None
    if intern:
        label = "인턴"
    elif "신입" in career and "경력" not in career:
        label = "신입"
    elif "신입" in career:
        label = "신입/경력"
    else:
        label = "신입" if has_entry_signal(title) else "경력무관"
    if job_scope.is_brokerage(company):
        return _bank_item(item_id, title, company, BIGTECH_SOURCE, url, TODAY_STR, deadline, deadline is None, label)
    item = _dev_item(item_id, title, company, BIGTECH_SOURCE, url, deadline, label, location or "국내", ["대기업"])
    if any(fields):
        item["jobFields"] = [f for f in fields if f]
    return job_scope.in_scope(item)


def _samsung_jobs() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    page, max_page = 1, 1
    while page <= min(max_page, 10):
        body = urllib.parse.urlencode({
            "currentPageNo": page, "intNo": 0, "strVal": "", "strTxt": "", "strKey": "", "strCompany": "",
            "strType": "", "strOrderBy": "", "strEntity": "",
        }).encode()
        req = urllib.request.Request(SAMSUNG_LIST_URL, data=body, method="POST", headers={
            "User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded;charset=utf-8",
        })
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=20) as resp:
            fragment = resp.read().decode("utf-8", errors="ignore")
        m = re.search(r'class="divCnt"[^>]*data-max="(\d+)"', fragment)
        max_page = int(m.group(1)) if m else 1
        for block in re.findall(r"<li[^>]*>(.*?)</li>", fragment, re.S):
            def grab(pattern: str) -> str:
                found = re.search(pattern, block, re.S)
                return clean_html_text(found.group(1)) if found else ""
            no = grab(r'class="btnShare"\s+data-value="([\d,]+)"').replace(",", "")
            if not no:
                continue
            period = grab(r'class="period">(.*?)</span>')
            fields = [clean_html_text(f) for f in re.findall(r'class="flag grey">(.*?)</span>', block, re.S)]
            item = _group_item(
                f"samsung-{no}", grab(r'class="title">(.*?)</h3>'), grab(r'class="company">(.*?)</p>'),
                f"https://www.samsungcareers.com/hr/?no={no}", _group_deadline(period.split("~")[-1]),
                grab(r'class="info">\s*<span>(.*?)</span>'), fields,
            )
            if item:
                items.append(item)
        page += 1
        time.sleep(0.2)
    return items


def _lg_jobs() -> List[Dict[str, Any]]:
    body = json.dumps({
        "lnbSearch": "", "hashTagText": "", "recDate": "CREATION_DATE", "order": "DESC",
        "careerList": [], "companyCodeList": [], "desireLocList": [], "jobGroupList": [],
    }).encode()
    req = urllib.request.Request(LG_LIST_API, data=body, method="POST", headers={
        "User-Agent": USER_AGENT, "Content-Type": "application/json", "Accept": "application/json",
    })
    with urllib.request.urlopen(req, context=SSL_CTX, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    items: List[Dict[str, Any]] = []
    for row in ((payload.get("data") or {}).get("jobNoticeList") or []):
        if row.get("noticeStatus") not in (None, "POSTING"):
            continue
        group = str(row.get("jobGroupName") or "")
        item = _group_item(
            f"lg-{row.get('jobNoticeId')}", str(row.get("jobNoticeName") or ""), str(row.get("companyName") or "LG"),
            f"https://careers.lg.com/apply/detail?id={row.get('jobNoticeId')}",
            _group_deadline(str(row.get("recEndDateTime") or "")), str(row.get("careerTypeName") or ""),
            [group] if "IT" in group else [],  # '연구/개발'은 화학·배터리 R&D까지 포함해 IT서비스만 직무 근거로 사용
            str(row.get("workLocationName") or ""),
        )
        if item:
            items.append(item)
    return items


def _kt_jobs() -> List[Dict[str, Any]]:
    params = urllib.parse.urlencode({"currentPage": 1, "pageSize": 100, "isInProgress": "true", "isContainsContents": "false"})
    payload = json.loads(fetch_text(f"{KT_LIST_API}?{params}", timeout=20, headers={"Accept": "application/json"}))
    items: List[Dict[str, Any]] = []
    for row in payload.get("data") or []:
        title = str(row.get("recruitNoticeName") or "")
        company = _bracket_company(title, "KT")
        item = _group_item(
            f"kt-{row.get('recruitNoticeSn')}", title, company, str(row.get("recruitNoticeUrl") or "https://recruit.kt.com/careers"),
            _group_deadline(str(row.get("receiveEndDatetime") or "")), str(row.get("recruitClassName") or ""),
            [str(s.get("recruitSectorName") or "") for s in row.get("recruitSectorList") or []],
        )
        if item:
            items.append(item)
    return items


def _cj_jobs() -> List[Dict[str, Any]]:
    body = urllib.parse.urlencode({
        "pageVal": 1, "pageIndex": 300, "orderDesc": 1, "sch_title": "", "arrGubun": "", "arrRecBu": "",
        "arrRecJob": "", "arrRecArea": "", "schArea": "N",
    }).encode()
    req = urllib.request.Request(CJ_LIST_URL, data=body, method="POST", headers={
        "User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    })
    with urllib.request.urlopen(req, context=SSL_CTX, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    career_names = {"A": "신입", "B": "경력", "C": "인턴", "E": "신입/경력"}
    items: List[Dict[str, Any]] = []
    for row in payload.get("ds_newRecruitList") or []:
        if row.get("zz_close_yn") == "Y":
            continue
        num = row.get("zz_jo_num")
        page = "detail.fo?zz_jo_num=" if row.get("zz_mthr_yn") == "Y" else "bestDetail.fo?direct=N&zz_jo_num="
        deadline = None if row.get("zz_till_hire") == "Y" else _group_deadline(str(row.get("zz_end_dt_str") or ""))
        item = _group_item(
            f"cj-{num}", str(row.get("zz_title") or ""), str(row.get("compnm") or "CJ"),
            f"https://recruit.cj.net/recruit/ko/recruit/recruit/{page}{num}", deadline,
            career_names.get(str(row.get("zz_target_1") or ""), ""), [str(row.get("job_cd_nm") or "")],
            str(row.get("location_cd_nm") or ""),
        )
        if item:
            items.append(item)
    return items


# 그룹별 채용사이트. 개별 공고에 명시된 계열사명으로 한 번 더 판별한다.
RECRUITER_GROUP_SITES = {
    "hd": "HD현대", "gsretail": "GS리테일", "gsenc": "GS건설", "lselectric": "LS ELECTRIC",
    "lsitc": "LS ITC", "glovis": "현대글로비스",
}
RECRUITER_GROUP_CAREER = {
    "NEW": "신입", "INTERNSHIP": "인턴", "NEW_CAREER": "신입/경력", "ANY": "경력무관", "CAREER": "경력",
    "FIELD_DIFFERENCE": "신입/경력",  # 분야별 상이 (신입 분야가 섞인 수시·상시 채용)
}
DOOSAN_LIST_URL = "https://career.doosan.com/dsp/sa/RecList.jsp"


def _recruiter_group_jobs(sub: str, default_company: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    page, total_pages = 1, 1
    while page <= min(total_pages, 10):
        body = json.dumps({"pageableRq": {"page": page, "size": 100}, "filter": {}}).encode("utf-8")
        req = urllib.request.Request(RECRUITER_JOBFLEX_API, data=body, headers={
            "Content-Type": "application/json", "User-Agent": USER_AGENT, "prefix": f"{sub}.recruiter.co.kr",
        })
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        total_pages = int((payload.get("pagination") or {}).get("totalPages") or 1)
        for pos in payload.get("list") or []:
            if pos.get("submissionStatus") == "POST_SUBMISSION":
                continue
            title = str(pos.get("title") or "")
            classification = str(pos.get("classificationCode") or "")
            if re.search(r"기간제|생산|계약", classification):
                continue
            item = _group_item(
                f"recruiter-{sub}-{pos.get('positionSn')}", title, _bracket_company(title, default_company),
                f"https://{sub}.recruiter.co.kr/career/jobs/{pos.get('positionSn')}",
                _group_deadline(str(pos.get("endDateTime") or "")),
                RECRUITER_GROUP_CAREER.get(str(pos.get("careerType") or ""), "") + f" {classification}",
                [t.get("tagName", "") for t in pos.get("tagList") or []],
            )
            if item:
                items.append(item)
        page += 1
        time.sleep(0.2)
    return items


def _recruiter_groups() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for sub, company in RECRUITER_GROUP_SITES.items():
        try:
            items.extend(_recruiter_group_jobs(sub, company))
        except Exception as e:
            print(f"  - {company}(recruiter.co.kr) 조회 오류: {e}")
        time.sleep(0.2)
    return items


def _doosan_jobs() -> List[Dict[str, Any]]:
    """두산 채용공고 목록은 서버 렌더링 HTML. 상세는 폼 전송 방식이라 링크는 목록 페이지로 연결"""
    page = fetch_text(DOOSAN_LIST_URL, timeout=20)
    career_names = {"C_REC_TYPE_01": "신입", "C_REC_TYPE_02": "경력", "C_REC_TYPE_05": "계약직"}  # 01=신입/인턴십 (인턴은 제목으로 판정)
    items: List[Dict[str, Any]] = []
    seen = set()
    pattern = (r"<a[^>]*goDetail\('(\d+)',\s*'[^']*',\s*'([^']*)',\s*'[^']*'\)[^>]*class=\"list-tit\">"
               r".*?class=\"company\">(.*?)<span.*?<strong>(.*?)</strong>.*?(\d{4}-\d{2}-\d{2})\s*~\s*(\d{4}-\d{2}-\d{2})?")
    for rec_id, rec_type, company, title, _start, end in re.findall(pattern, page, re.S):
        if rec_id in seen:
            continue
        seen.add(rec_id)
        item = _group_item(
            f"doosan-{rec_id}", clean_html_text(title), clean_html_text(company), DOOSAN_LIST_URL,
            end or None, career_names.get(rec_type, ""), [],
        )
        if item:
            items.append(item)
    return items


# 현대모비스 채용사이트: 공고 목록 조각(HTML)을 반환하는 공개 목록 요청 (endYn=N: 진행 중 공고만)
MOBIS_LIST_URL = "https://careers.mobis.com/job/jobList"


def _mobis_jobs() -> List[Dict[str, Any]]:
    params = urllib.parse.urlencode({
        "search": "", "business": "", "division": "", "area": "", "duty": "", "duty2": "",
        "endYn": "N", "orderGb": "", "relative": "", "searchTitle": "",
    })
    page = fetch_text(f"{MOBIS_LIST_URL}?{params}", timeout=20)
    grouped: Dict[str, Dict[str, Any]] = {}  # 같은 공고(통합 공고명)의 직무별 항목은 한 건으로 묶음
    counts: Dict[str, int] = {}
    for seq, cls, block in re.findall(r'<a href="/jobs-view\?seq=(\d+)" class="job-item([^"]*)">(.*?)</a>', page, re.S):
        if "end" in cls.split():
            continue
        def grab(pattern: str) -> str:
            found = re.search(pattern, block, re.S)
            return clean_html_text(found.group(1)) if found else ""
        integrated, position = grab(r'class="integrated">(.*?)</p>'), grab(r'class="tit">(.*?)</p>')
        title = f"{integrated} - {position}" if integrated and position and position not in integrated else (integrated or position)
        info = re.search(r'class="info-wrap02">(.*?)</div>', block, re.S)
        fields = [clean_html_text(f) for f in re.findall(r"<p>(.*?)</p>", info.group(1), re.S)] if info else []
        # 직무 분류(사업부 / 직군 / 세부직무 / 근무지)가 정돈돼 있어 'SW/로직'·'IT/데이터사이언스' 직군만 개발 직무로 봄
        if not ({"SW/로직", "IT/데이터사이언스"} & set(fields)) or any(f.startswith(("QA", "PM")) for f in fields):
            continue
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", grab(r'class="date">(.*?)</p>'))
        item = _group_item(
            f"mobis-{seq}", title, "현대모비스", f"https://careers.mobis.com/jobs-view?seq={seq}",
            dates[-1] if len(dates) > 1 else None, grab(r'class="career">(.*?)</p>'), fields,
            fields[-1] if fields else "",
        )
        if item:
            key = integrated or item["id"]
            counts[key] = counts.get(key, 0) + 1
            grouped.setdefault(key, item)
    for key, item in grouped.items():
        if counts[key] > 1:
            item["title"] = f"{item['title']} 외 {counts[key] - 1}개 직무"
    return list(grouped.values())


# 그리팅(greetinghr) 채용 페이지: 페이지에 함께 내려오는 공개 공고 목록(Next.js 데이터) 사용.
# robots.txt가 일반 수집을 허용(search=yes)하고, 공고 상세(/ko/o/{id})로 링크
GREETING_SITES = {
    "career.hyundai-autoever.com": "현대오토에버",
    "kakaopay.career.greetinghr.com": "카카오페이",
    "kakaomobility.career.greetinghr.com": "카카오모빌리티",
}
GREETING_CAREER = {"NEW_COMER": "신입", "NOT_MATTER": "무관", "EXPERIENCED": "경력"}


def _greeting_jobs(host: str, company: str) -> List[Dict[str, Any]]:
    page = fetch_text(f"https://{host}/", timeout=25)
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    if not m:
        return []
    queries = ((((json.loads(m.group(1)).get("props") or {}).get("pageProps") or {}).get("dehydratedState") or {})
               .get("queries") or [])
    openings = next((q.get("state", {}).get("data") for q in queries if q.get("queryKey") == ["openings"]), None) or []
    items: List[Dict[str, Any]] = []
    for op in openings:
        if not op.get("deploy", True) or not op.get("openingId"):
            continue
        positions = (op.get("openingJobPosition") or {}).get("openingJobPositions") or []
        careers = {GREETING_CAREER.get(str((p.get("jobPositionCareer") or {}).get("careerType"))) for p in positions} - {None}
        emps = {str((p.get("jobPositionEmployment") or {}).get("employmentType")) for p in positions} - {"None"}
        career = " ".join(sorted(careers)) + (" 인턴" if "INTERN_WORKER" in emps else "")
        if emps and emps <= {"CONTRACT_WORKER"}:
            career += " 계약"
        fields = [str((op.get("workspaceDivision") or {}).get("division") or "")]
        for p in positions:
            for key, name in (("workspaceField", "field"), ("workspaceOccupation", "occupation"), ("workspaceJob", "job")):
                fields.append(str((p.get(key) or {}).get(name) or ""))
        deadline = None
        due = str(op.get("dueDate") or "")
        if due:
            try:
                deadline = (datetime.datetime.strptime(due[:19], "%Y-%m-%dT%H:%M:%S")
                            .replace(tzinfo=datetime.timezone.utc).astimezone(KST).strftime("%Y-%m-%d"))
            except ValueError:
                pass
        place = next((str((p.get("workspacePlace") or {}).get("location") or "") for p in positions if p.get("workspacePlace")), "")
        item = _group_item(
            f"greeting-{host.split('.')[0]}-{op['openingId']}", str(op.get("title") or ""), company,
            f"https://{host}/ko/o/{op['openingId']}", deadline, career, fields, place,
        )
        if item:
            items.append(item)
    return items


def _greeting_all() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for host, company in GREETING_SITES.items():
        try:
            items.extend(_greeting_jobs(host, company))
        except Exception as e:
            print(f"  - {company}(그리팅) 조회 오류: {e}")
        time.sleep(0.3)
    return items


def crawl_bigtech() -> List[Dict[str, Any]]:
    print("[3/7] 대기업·그룹사 자체 채용사이트(네이버·카카오·삼성·LG·KT·CJ·HD현대·GS·LS·두산·현대모비스 등) 신입·인턴 공고 수집 중...")
    results: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    sources = [("네이버", _naver_jobs), ("카카오", _kakao_jobs), ("라인", _line_jobs)] + [
        (name, (lambda b=board, n=name: _greenhouse_jobs(b, n))) for board, name in GREENHOUSE_BOARDS.items()
    ] + [("삼성", _samsung_jobs), ("LG", _lg_jobs), ("KT", _kt_jobs), ("CJ", _cj_jobs),
         ("recruiter.co.kr 그룹사", _recruiter_groups), ("두산", _doosan_jobs), ("현대모비스", _mobis_jobs),
         ("그리팅(현대오토에버·카카오페이 등)", _greeting_all)]
    for name, fn in sources:
        try:
            items = fn()
        except Exception as e:
            print(f"  - {name} 채용사이트 조회 오류: {e}")
            continue
        results.extend(items)
        counts[name] = len(items)
    print("  -> 대기업 채용사이트 신입·인턴 공고 " + f"{len(results)}건 선별 완료 (" + ", ".join(f"{k} {v}" for k, v in counts.items()) + ")")
    return results


def crawl_jumpit() -> List[Dict[str, Any]]:
    """점핏 (Jumpit) 백엔드·AI·데이터·금융IT 신입/인턴 포지션만 엄선 수집"""
    print("[4/7] 점핏(Jumpit) AI·데이터·백엔드 신입/인턴 채용 공고 수집 중...")
    results: List[Dict[str, Any]] = []
    try:
        for page in [1, 2, 3, 4]:
            url = f"https://api.jumpit.co.kr/api/positions?page={page}&sort=reg_dt&career=0"
            raw = fetch_text(url, timeout=10)
            data = json.loads(raw)
            positions = data.get("result", {}).get("positions", [])
            for pos in positions:
                pos_id = pos.get("id")
                title = pos.get("title", "").strip()
                company = pos.get("companyName", "").strip()
                if not pos_id or not title:
                    continue

                tech_stacks = pos.get("techStacks") or []
                job_cat = [c.strip() for c in (pos.get("jobCategory") or "").split(",") if c.strip()]
                if not job_scope.job_category(company):
                    continue

                closed_at = pos.get("closedAt") or ""
                deadline = closed_at[:10] if len(closed_at) >= 10 else None
                always_open = bool(pos.get("alwaysOpen", False))

                # 접수 기한이 오늘 이전이면 이미 마감된 공고
                if deadline and not always_open:
                    try:
                        if datetime.date.fromisoformat(deadline) < NOW.date():
                            continue
                    except ValueError:
                        pass
                locations = pos.get("locations") or ["서울"]

                tags = ["신입/인턴"] + job_cat[:2] + tech_stacks[:3]
                dedup_tags = []
                for t in tags:
                    if t and t not in dedup_tags:
                        dedup_tags.append(t)

                results.append({
                    "id": f"jumpit-{pos_id}",
                    "title": title,
                    "organization": company,
                    "category": "intern",
                    "source": "점핏(Jumpit)",
                    "sourceUrl": f"https://jumpit.saramin.co.kr/position/{pos_id}",
                    "startDate": TODAY_STR,
                    "deadline": deadline,
                    "isAlwaysOpen": always_open,
                    "tags": dedup_tags[:5],
                    "jobFields": job_cat,
                    "location": ", ".join(locations[:2]),
                    "reward": "IT 신입/인턴",
                    "summary": f"{company} | {title} | 기술스택: {', '.join(tech_stacks) if tech_stacks else 'Python/AI/백엔드'}",
                    "isFeatured": True,
                })
    except Exception as e:
        print(f"  - Jumpit 수집 오류: {e}")

    print(f"  -> Jumpit 맞춤형 공고 {len(results)}건 선별 완료")
    return results


# 링커리어 직무 카테고리 ID (list/recruit 페이지 Apollo State에서 확인)
LINKAREER_CAT_IT = "100003"       # IT/개발
LINKAREER_CAT_FINANCE = "100008"  # 금융 (자산운용/펀드, 재무 등)


def _linkareer_query(filter_by: str, page: int, page_size: int) -> List[Dict[str, Any]]:
    query = """
    {
      activities(
        filterBy: %s,
        orderBy: { direction: DESC, field: RECENT },
        pagination: { pageSize: %d, page: %d }
      ) {
        nodes {
          id
          title
          organizationName
          categories { name }
          jobTypes
          recruitCloseAt
          %s
        }
      }
    }
    """ % (filter_by, page_size, page,
           'recruitStartAt homepageURL applyDetail targets { name } detailText { text }' if 'activityTypeID: "5"' not in filter_by else '')
    req = urllib.request.Request(
        "https://api.linkareer.com/graphql",
        data=json.dumps({"query": query}).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(req, context=SSL_CTX, timeout=15) as resp:
        payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    if payload.get("errors"):
        raise RuntimeError("링커리어 응답 형식 확인 필요")
    return payload["data"]["activities"]["nodes"] or []


def _linkareer_deadline(close_ts: Any) -> Optional[str]:
    """링커리어의 모집/신청 마감일(recruitCloseAt)을 YYYY-MM-DD로 반환 (이미 지난 날짜는 제외)"""
    if not close_ts:
        return None
    try:
        dt = datetime.datetime.fromtimestamp(int(close_ts) / 1000.0, tz=KST)
        # 대회 종료일이 아닌 '신청/접수 기한' 기준이므로 오늘 이전 마감은 제외
        if dt.date() < NOW.date():
            return None
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return None


def crawl_linkareer(contests_only=False, failed=None) -> List[Dict[str, Any]]:
    """
    링커리어 (Linkareer) GraphQL API 수집 (메인 수집원)
    - 채용: 전체 직군 인턴과 신입을 각각 조회하고 IT·금융 분류에서 보완
    - 공모전과 대외활동 목록에서 대회 공고만 선별
    """
    print("[6/7] 링커리어(Linkareer) 인턴·신입·공모전·해커톤 수집 중...")
    results: List[Dict[str, Any]] = []
    seen_ids = set()

    def add_item(node: Dict[str, Any], category: str, badge: str, lead_tag: Optional[str] = None) -> None:
        node_id = node.get("id")
        title = (node.get("title") or "").strip()
        if not node_id or not title or node_id in seen_ids:
            return
        seen_ids.add(node_id)
        org = (node.get("organizationName") or "주최기관").strip()
        cats = [c.get("name", "") for c in (node.get("categories") or []) if c.get("name") and c.get("name") != "전체"]
        job_types = node.get("jobTypes") or []
        close_ts = node.get("recruitCloseAt")
        deadline = _linkareer_deadline(close_ts)
        # 마감 타임스탬프가 명시되어 있는데 이미 지난 날짜인 경우 제외
        if close_ts and not deadline:
            return
        tags: List[str] = []
        if "INTERN" in job_types or "인턴" in title:
            tags.append("인턴")
        if "NEW" in job_types or "신입" in title:
            tags.append("신입")
        if not tags and not has_entry_signal(title):
            return
        if lead_tag:
            tags.insert(0, lead_tag)
        for c in cats:
            if c not in tags:
                tags.append(c)

        results.append({
            "id": f"linkareer-{node_id}",
            "title": title,
            "organization": org,
            "category": category,
            "source": "링커리어",
            "jobFields": cats,
            "sourceUrl": f"https://linkareer.com/activity/{node_id}",
            "startDate": TODAY_STR,
            "deadline": deadline,
            "isAlwaysOpen": deadline is None,
            "tags": tags[:5],
            "location": "국내",
            "reward": badge,
            "summary": f"{org} | {title}" + (f" | 직무: {', '.join(cats)}" if cats else ""),
            "isFeatured": True,
        })

    # 1) 채용 (activityTypeID 5):
    #    - 전체 직군 인턴과 신입 각 1~6페이지
    #    - IT/개발 + 금융 카테고리 [INTERN, NEW](1~4페이지): 신입 및 핵심 직군 포착
    recruit_queries = [
        ('{ status: OPEN, activityTypeID: "5", jobTypes: [INTERN] }', [1, 2, 3, 4, 5, 6]),
        # 본사 지원 직군과 직무 통합 신입 공채는 IT·금융 카테고리 밖에도 게재된다.
        ('{ status: OPEN, activityTypeID: "5", jobTypes: [NEW] }', [1, 2, 3, 4, 5, 6]),
        (
            '{ status: OPEN, activityTypeID: "5", '
            f'categoryIDs: ["{LINKAREER_CAT_IT}", "{LINKAREER_CAT_FINANCE}"], '
            "jobTypes: [INTERN, NEW] }",
            [1, 2, 3, 4],
        ),
    ]
    recruit_count = 0
    finance_count = 0
    for recruit_filter, pages in ([] if contests_only else recruit_queries):
        for page in pages:
            try:
                nodes = _linkareer_query(recruit_filter, page, 50)
            except Exception as e:
                print(f"  - Linkareer 채용 수집 오류 (page={page}): {e}")
                break
            if not nodes:
                break
            for node in nodes:
                category = job_scope.job_category(node.get("organizationName"))
                if not category:
                    continue
                before = len(results)
                if category == "kofia":
                    add_item(node, category, "증권사 채용", lead_tag="증권")
                    finance_count += len(results) - before
                else:
                    add_item(node, category, "인턴/신입")
                recruit_count += len(results) - before

    # 일반 대외활동 탭에도 올라온 공모전·해커톤은 유지한다.
    contest_count = 0
    for act_type_id in ("3", "1"):
        type_filter = f'{{ status: OPEN, activityTypeID: "{act_type_id}" }}'
        for page in range(1, 51 if act_type_id == "3" else 4):
            try:
                nodes = _linkareer_query(type_filter, page, 100)
            except Exception as e:
                print(f"  - Linkareer 수집 오류 (type={act_type_id}, page={page}): {e}")
                if failed is not None:
                    failed.add("링커리어")
                break
            for node in nodes:
                title = (node.get("title") or "").strip()
                if not title or not node.get("id") or node["id"] in seen_ids:
                    continue
                if act_type_id == "3" or contests.COMPETITION.search(title):
                    seen_ids.add(node["id"])
                    results.append(contest_sources.linkareer(node))
                    contest_count += 1
            if len(nodes) < 100:
                break

    print(f"  -> Linkareer 채용 {recruit_count}건(증권사 {finance_count}건) · 공모전 후보 {contest_count}건 선별 완료")
    return results


# ==============================================================================
# 사람인(Saramin) 공식 Open API: IT개발·데이터 / 금융·보험 직무의 신입·인턴 공고
# - access-key가 필요 (https://oapi.saramin.co.kr 에서 무료 발급) → 환경변수 SARAMIN_ACCESS_KEY
# - 하루 공고 호출 최대 500건, 재판매·유료화 금지. 하루 3회 실행 기준으로 회당 150건 이내만 요청
# ==============================================================================
SARAMIN_API = "https://oapi.saramin.co.kr/job-search"
SARAMIN_QUERIES = [  # (상위직무 코드, 직무명, 요청 건수)
    ("2", "IT개발·데이터", 100),
    ("17", "금융·보험", 50),
]


def _saramin_text(value: Any) -> str:
    return html.unescape(str(value or "")).replace("&gt;", ">").strip()


def _saramin_ts_to_date(value: Any) -> Optional[str]:
    try:
        return datetime.datetime.fromtimestamp(int(value), tz=KST).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError):
        return None


def _saramin_request(key: str, job_mid_cd: str, count: int, with_exp: bool) -> Dict[str, Any]:
    params = {"access-key": key, "job_mid_cd": job_mid_cd, "count": count, "sort": "pd", "fields": "posting-date,expiration-date"}
    if with_exp:
        params["exp_cd"] = 1  # 신입 (미지원이면 아래에서 경력 조건 없이 재요청하고 응답의 경력 정보로 거름)
    raw = fetch_text(f"{SARAMIN_API}?{urllib.parse.urlencode(params)}", timeout=20, headers={"Accept": "application/json"})
    return json.loads(raw)


def _saramin_is_entry(job: Dict[str, Any], title: str) -> Tuple[bool, str]:
    exp = (job.get("position") or {}).get("experience-level") or {}
    exp_name = _saramin_text(exp.get("name"))
    try:
        exp_min = int(exp.get("min")) if exp.get("min") not in (None, "") else None
        exp_max = int(exp.get("max")) if exp.get("max") not in (None, "") else None
    except (TypeError, ValueError):
        exp_min = exp_max = None
    job_type = _saramin_text(((job.get("position") or {}).get("job-type") or {}).get("name"))
    if "인턴" in job_type or re.search(r"인턴|\bINTERN", title, re.I):
        return True, "인턴"
    if "신입" in exp_name or has_entry_signal(title):
        return True, "신입"
    if "무관" in exp_name:
        return True, "경력무관"
    if exp_min == 0 and exp_max is not None and exp_max <= 2:
        return True, "신입"
    return False, ""


def crawl_saramin() -> List[Dict[str, Any]]:
    print("[5/7] 사람인(Saramin) Open API IT·금융 신입/인턴 공고 수집 중...")
    key = os.environ.get("SARAMIN_ACCESS_KEY", "").strip()
    if not key:
        print("  - SARAMIN_ACCESS_KEY가 없어 건너뜁니다 (oapi.saramin.co.kr에서 발급 후 GitHub Actions secret으로 등록)")
        # 키 등록 전에 이 실행 환경에서 API 서버에 접속되는지만 확인 (키 없는 요청 1회, 호출 한도와 무관)
        try:
            req = urllib.request.Request(f"{SARAMIN_API}?count=1", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, context=SSL_CTX, timeout=10) as resp:
                print(f"  - 사람인 API 서버 접속 확인: HTTP {resp.status}")
        except urllib.error.HTTPError as e:
            print(f"  - 사람인 API 서버 접속 확인: HTTP {e.code}")
        except Exception as e:
            print(f"  - 사람인 API 서버 접속 실패: {type(e).__name__}")
        return []

    results: List[Dict[str, Any]] = []
    for job_mid_cd, mid_name, count in SARAMIN_QUERIES:
        payload: Dict[str, Any] = {}
        for with_exp in (True, False):
            try:
                payload = _saramin_request(key, job_mid_cd, count, with_exp)
            except Exception as e:
                # 키가 URL에 들어가므로 예외 메시지 전체를 출력하지 않음
                print(f"  - 사람인 {mid_name} 조회 오류: {type(e).__name__}")
                payload = {}
                break
            if "jobs" in payload:
                break
            print(f"  - 사람인 {mid_name} 응답 오류 code={payload.get('code')} {payload.get('message', '')}".rstrip())
            if str(payload.get("code")) in ("1", "2", "4"):  # 키 누락·잘못된 키·호출 한도 초과는 재시도해도 같음
                break

        jobs = ((payload.get("jobs") or {}).get("job")) or []
        picked = 0
        for job in jobs:
            if str(job.get("active", "1")) != "1":
                continue
            position = job.get("position") or {}
            title = _saramin_text(position.get("title"))
            company = _saramin_text(((job.get("company") or {}).get("detail") or {}).get("name"))
            job_id = job.get("id")
            if not title or not job_id:
                continue
            is_entry, label = _saramin_is_entry(job, title)
            if not is_entry:
                continue

            close_name = _saramin_text((job.get("close-type") or {}).get("name"))
            deadline = None if any(k in close_name for k in ["상시", "수시", "채용시"]) else _saramin_ts_to_date(job.get("expiration-timestamp"))
            if deadline and deadline < TODAY_STR:
                continue
            url = job.get("url") or f"https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx={job_id}"
            location = _saramin_text((position.get("location") or {}).get("name")).split(",")[0]
            item_id = f"saramin-{job_id}"
            if not job_scope.job_category(company):
                continue
            if job_scope.is_brokerage(company):
                item = _bank_item(item_id, title, company, "사람인", url, TODAY_STR, deadline, deadline is None, label)
                item["location"] = location or "국내"
            else:
                item = _dev_item(item_id, title, company, "사람인", url, deadline, label, location)
            results.append(item)
            picked += 1
        print(f"  -> 사람인 {mid_name} {len(jobs)}건 중 {picked}건 선별")
        time.sleep(0.3)
    return results


ENG_KOR_MAP = {
    "nice": "나이스",
    "nexon": "넥슨",
    "kakao": "카카오",
    "naver": "네이버",
    "labs": "랩스",
    "webtoon": "웹툰",
    "cloud": "클라우드",
    "financial": "파이낸셜",
    "pay": "페이",
    "bank": "뱅크",
    "line": "라인",
    "toss": "토스",
    "daangn": "당근",
    "mobis": "모비스",
    "netmarble": "넷마블",
    "krafton": "크래프톤",
    "hyundai": "현대",
    "samsung": "삼성",
    "hanwha": "한화",
    "shinhan": "신한",
    "woori": "우리",
    "hana": "하나",
    "sk": "에스케이",
    "kt": "케이티",
    "lg": "엘지",
}

ORG_ALIASES = {
    "당근마켓": "당근",
}

DEDUP_STOPWORDS = {
    "채용", "모집", "공고", "인턴", "인턴십", "신입", "초급", "사원", "정규직",
    "전환형", "채용연계형", "채용전환형", "체험형", "부문", "분야", "상시", "수시",
    "영입", "참가자", "지원자", "안내", "공모", "모집안내",
}

_BRACKET_BOILERPLATE = (
    "마감", "접수", "서류", "신입", "경력", "초급", "인턴", "채용", "모집",
    "전환", "체험", "상시", "수시", "상반기", "하반기", "정규직", "계약직",
    "병특", "전문연구", "서울", "판교", "강남", "분당", "수원", "청주",
    "대전", "부산", "제주", "미국", "개월", "무관",
)


def clean_org_for_dedup(name: str) -> str:
    t = name.lower()
    for eng, kor in ENG_KOR_MAP.items():
        t = t.replace(eng, kor)
    t = re.sub(r"\[.*?\]|\(.*?\)", "", t)
    t = re.sub(r"\(주\)|주식회사|\(유\)|유한회사|주\)", "", t)
    t = re.sub(r"코리아|한국|그룹", "", t)
    t = re.sub(r"[^a-zA-Z0-9가-힣]", "", t).strip()
    return ORG_ALIASES.get(t, t)


def _is_boilerplate_bracket(inner: str, org_clean: str) -> bool:
    low = inner.lower().strip()
    if not low:
        return True
    if re.match(r"^\s*(주|유)\s*$", low):
        return True
    if org_clean and len(org_clean) >= 2 and org_clean in clean_org_for_dedup(low):
        return True
    if "~" in low or re.search(r"\d{1,2}\s*/\s*\d{1,2}|\d{1,2}월|\d{4}[.\-/]\d{1,2}", low):
        return True
    return any(bw in low for bw in _BRACKET_BOILERPLATE)


def _strip_boilerplate_brackets(title: str, org_clean: str) -> str:
    def _repl(m: re.Match) -> str:
        inner = m.group(0)[1:-1]
        return " " if _is_boilerplate_bracket(inner, org_clean) else f" {inner} "

    return re.sub(r"\[[^\]]*\]|\([^)]*\)", _repl, title)


def clean_title_for_dedup(title: str, org_clean: str) -> str:
    t = _strip_boilerplate_brackets(title.lower().replace("년도", "년"), org_clean)
    if org_clean and len(org_clean) >= 2:
        t = t.replace(org_clean, " ")
    for sw in sorted(DEDUP_STOPWORDS, key=len, reverse=True):
        t = t.replace(sw, " ")
    t = re.sub(r"[^a-zA-Z0-9가-힣]", "", t)
    return t.strip()


def _title_core_tokens(title: str, org_clean: str) -> set:
    t = _strip_boilerplate_brackets(title.lower().replace("년도", "년"), org_clean)
    tokens = set(re.findall(r"[a-z0-9가-힣]{2,}", t))
    out = set()
    for tok in tokens:
        if tok in DEDUP_STOPWORDS:
            continue
        if org_clean and len(org_clean) >= 2 and tok == org_clean:
            continue
        out.add(tok)
    return out


def _same_source_title(title: str) -> str:
    return re.sub(r"\s+", "", re.sub(r"^\s*\[[^\]]*\]", "", title)).lower()


def merge_duplicate_items(primary: Dict[str, Any], secondary: Dict[str, Any]) -> Dict[str, Any]:
    """플랫폼 간 중복 공고 발생 시 더 공신력 있거나 상세한 정보로 병합 (흡수된 ID를 aliases로 보존)"""
    source_priority = {
        "금융투자협회(KOFIA)": 4,
        "금융사 채용사이트": 4,
        "점핏(Jumpit)": 3,
        "원티드": 3,
        "토스 채용": 3,
        "기업 채용사이트": 4,
        "프로그래머스": 3,
        "링커리어": 2,
        "사람인": 2,
        "위비티(Wevity)": 1,
    }
    p_score = source_priority.get(primary.get("source", ""), 0)
    s_score = source_priority.get(secondary.get("source", ""), 0)

    base = dict(primary if p_score >= s_score else secondary)
    other = secondary if p_score >= s_score else primary

    # 태그 병합 (흡수된 공고의 전환/채용연계 성격도 잃지 않도록 보존)
    merged_tags = list(base.get("tags", []))
    for tag in other.get("tags", []):
        if tag not in merged_tags:
            merged_tags.append(tag)
    other_text = f"{other.get('title', '')} {other.get('summary', '')} {' '.join(other.get('tags', []))}"
    if any(k in other_text for k in ("채용연계", "채용전환", "전환형", "채용형 인턴", "정규직 전환")) and not any(
        "전환" in t or "연계" in t for t in merged_tags
    ):
        merged_tags.insert(min(1, len(merged_tags)), "채용전환형")
    base["tags"] = merged_tags[:5]

    # 더 정확하거나 구체적인 마감일 유지
    if not base.get("deadline") and other.get("deadline"):
        base["deadline"] = other["deadline"]
        base["isAlwaysOpen"] = False

    # 흡수된 보조 ID 보존 (프론트엔드 숨김 상태 유지용)
    aliases: List[str] = []
    for cand in list(base.get("aliases") or []) + [other.get("id")] + list(other.get("aliases") or []):
        if cand and cand != base.get("id") and cand not in aliases:
            aliases.append(cand)
    if aliases:
        base["aliases"] = aliases

    return base


def load_kofia_file(data_dir: str) -> Optional[List[Dict[str, Any]]]:
    """로컬 PC에서 수집해 올린 kofia.json의 마감 전 공고 (파일이 없으면 None)"""
    path = os.path.join(data_dir, KOFIA_FILE_NAME)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)
    try:
        updated = datetime.datetime.fromisoformat(str(payload.get("updatedAtUtc")))
        age_h = (datetime.datetime.now(datetime.timezone.utc) - updated).total_seconds() / 3600
    except (TypeError, ValueError):
        age_h = None
    items = [i for i in payload.get("items") or [] if i.get("isAlwaysOpen") or not i.get("deadline") or i["deadline"][:10] >= TODAY_STR]
    age_text = f"{age_h:.0f}시간 전" if age_h is not None else "시각 불명"
    print(f"  -> 로컬 수집 kofia.json ({payload.get('updatedAt', '?')}, {age_text}) 마감 전 공고 {len(items)}건 사용")
    if age_h is None or age_h > KOFIA_FILE_STALE_HOURS:
        print(f"  - 경고: kofia.json이 {KOFIA_FILE_STALE_HOURS}시간 넘게 갱신되지 않았습니다. 로컬 수집 타이머를 확인하세요.")
    return items


def run_kofia_only() -> None:
    """국내 회선(로컬 PC)에서 KOFIA만 수집해 public/data/kofia.json을 갱신. 상세 조회에 실패하면 파일을 그대로 둔다"""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_dir = os.path.join(base_dir, "public", "data")
    prev: List[Dict[str, Any]] = []
    for name in (KOFIA_FILE_NAME, "opportunities.json"):
        path = os.path.join(data_dir, name)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    prev.extend(json.load(f).get("items", []) or [])
            except Exception as e:
                print(f"{name} 로드 오류: {e}")
    items = [job for item in crawl_kofia(prev) if (job := job_scope.in_scope(item))]
    if not KOFIA_STATUS["ok"]:
        print("KOFIA 상세 조회에 실패해 kofia.json을 갱신하지 않습니다.")
        sys.exit(1)
    payload = {
        "updatedAt": NOW.strftime("%Y-%m-%d %H:%M KST"),
        "updatedAtUtc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "items": items,
    }
    with open(os.path.join(data_dir, KOFIA_FILE_NAME), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"✅ KOFIA 공고 {len(items)}건을 {KOFIA_FILE_NAME}에 저장했습니다.")


def main(contests_only=False) -> None:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_dir = os.path.join(base_dir, "public", "data")
    os.makedirs(data_dir, exist_ok=True)

    manual_path = os.path.join(data_dir, "manual.json")
    output_path = os.path.join(data_dir, "opportunities.json")

    all_items: List[Dict[str, Any]] = []

    # 이전 수집 결과: KOFIA 최신 글 번호 시드 및 조회 실패 시 마감 전 공고 유지용
    prev_items: List[Dict[str, Any]] = []
    previous = {}
    if os.path.exists(output_path):
        try:
            with open(output_path, "r", encoding="utf-8") as f:
                previous = json.load(f)
                prev_items = previous.get("items", []) or []
        except Exception as e:
            print(f"이전 opportunities.json 로드 오류: {e}")

    if os.path.exists(manual_path):
        try:
            with open(manual_path, "r", encoding="utf-8") as f:
                manual_items = json.load(f)
                if isinstance(manual_items, list):
                    all_items.extend(manual_items)
                    print(f"[0/7] 맞춤형 핵심 공고(manual.json) {len(manual_items)}건 로드 완료")
        except Exception as e:
            print(f"manual.json 로드 오류: {e}")

    if contests_only:
        if not prev_items:
            raise RuntimeError("기존 채용 데이터가 없어 공모전 단독 갱신을 중단합니다.")
        all_items = [x for x in all_items if x["category"] in contests.CATEGORIES]
    else:
        if os.getenv("KOFIA_FROM_FILE") == "1":
            # GitHub Actions 서버에서는 KOFIA 접속이 막혀(2026-11-27~) 로컬 PC가 수집해 올린 파일을 사용
            print("[1/7] 금융투자협회(KOFIA) 공고: 로컬 PC 수집 파일 사용")
            file_items = load_kofia_file(data_dir)
            if file_items is None:
                print("  - kofia.json이 없어 이전 수집 결과 중 마감 전 공고를 유지합니다.")
                file_items = _kofia_carry_over([i for i in prev_items if i.get("source") == "금융투자협회(KOFIA)"])
            all_items.extend(file_items)
        else:
            all_items.extend(crawl_kofia(prev_items))
        all_items.extend(crawl_banks())
        all_items.extend(crawl_bigtech())
        all_items.extend(crawl_jumpit())
        all_items.extend(crawl_saramin())

    extra, failed = contest_sources.collect(NOW)
    all_items.extend(crawl_linkareer(contests_only, failed))
    candidates = [x for x in all_items if x["category"] in contests.CATEGORIES] + extra
    all_items = [x for x in all_items if x["category"] not in contests.CATEGORIES]
    current_ids = {x["id"] for x in candidates}
    for old in prev_items:
        if (old["category"] in contests.CATEGORIES and old["source"] in failed
                and not current_ids.intersection(contests.identities(old)) and not contests.closed(old, NOW)):
            candidates.append({**old, "stale": True})
    current, rejected = contests.prepare(candidates, prev_items, NOW, contest_sources.fetch)
    id_counts = Counter(key for item in current for key in contests.identities(item))
    duplicates = sorted(key for key, count in id_counts.items() if count > 1)
    if duplicates:
        raise RuntimeError(f"공모전 ID 중복으로 저장을 중단합니다. 중복 ID {', '.join(duplicates)}")
    contests.save_report(Path(base_dir) / "state", current, rejected, NOW)
    print(f"  -> 공모전·해커톤 {len(current)}건, 장부에만 기록 {len(rejected)}건")
    # 1단계: 모든 출처에 같은 채용사·직무·기한 기준을 적용한다.
    valid_items: List[Dict[str, Any]] = []
    for raw in all_items:
        item = job_scope.in_scope(raw)
        if not item:
            continue
        dl = item.get("deadline")
        if dl and not item.get("isAlwaysOpen"):
            try:
                if datetime.date.fromisoformat(dl[:10]) < NOW.date():
                    continue
            except ValueError:
                pass

        combined_text = f"{item.get('title', '')} {item.get('summary', '')}"
        if any(m in combined_text for m in ["접수마감", "접수 마감", "신청마감", "신청 마감", "모집마감", "모집 마감", "접수종료", "신청종료"]):
            continue

        valid_items.append(item)

    # 2단계: 같은 분류 안에서만 여러 출처의 중복 채용을 합친다.
    deduped: List[Dict[str, Any]] = []
    seen_indices = set()

    for i in range(len(valid_items)):
        if i in seen_indices:
            continue
        item_a = valid_items[i]
        org_a = clean_org_for_dedup(item_a.get("organization", ""))
        title_a = clean_title_for_dedup(item_a.get("title", ""), org_a)
        tok_a = _title_core_tokens(item_a.get("title", ""), org_a)
        dl_a = item_a.get("deadline")

        merged_item = item_a
        for j in range(i + 1, len(valid_items)):
            if j in seen_indices:
                continue
            item_b = valid_items[j]
            if item_a["category"] != item_b["category"]:
                continue
            org_b = clean_org_for_dedup(item_b.get("organization", ""))
            title_b = clean_title_for_dedup(item_b.get("title", ""), org_b)
            tok_b = _title_core_tokens(item_b.get("title", ""), org_b)
            dl_b = item_b.get("deadline")

            org_match = False
            if org_a == org_b:
                org_match = True
            elif org_a and org_b and (org_a in org_b or org_b in org_a):
                org_match = True

            if not org_match:
                continue

            is_dup = False
            if item_a.get("source") == item_b.get("source"):
                # 같은 기관·같은 출처에서는 앞쪽 [회사명]을 뺀 제목이 같거나, 마감일이 같고 핵심 토큰이 100% 일치할 때만 병합
                if _same_source_title(item_a.get("title", "")) == _same_source_title(item_b.get("title", "")):
                    is_dup = True
                elif dl_a and dl_a == dl_b and len(tok_a) >= 3 and tok_a == tok_b:
                    is_dup = True
            else:
                if title_a == title_b and len(title_a) >= 2:
                    is_dup = True
                elif title_a and title_b and len(title_a) >= 4 and len(title_b) >= 4:
                    if title_a in title_b or title_b in title_a:
                        is_dup = True
                if not is_dup and tok_a and tok_b:
                    inter = tok_a & tok_b
                    if len(inter) >= 3 and (len(inter) / len(tok_a | tok_b)) >= 0.75:
                        is_dup = True

            if is_dup:
                seen_indices.add(j)
                merged_item = merge_duplicate_items(merged_item, item_b)

        deduped.append(merged_item)

    if contests_only:
        deduped = [job for item in prev_items if (job := job_scope.in_scope(item))]
    deduped.extend(current)

    def sort_key(x: Dict[str, Any]):
        dl = x.get("deadline")
        if not dl or x.get("isAlwaysOpen"):
            return (1, "9999-12-31")
        try:
            d = datetime.date.fromisoformat(dl)
            if d < NOW.date():
                return (2, dl)
            return (0, dl)
        except ValueError:
            return (1, "9999-12-31")

    deduped.sort(key=sort_key)

    source_counts: Dict[str, int] = {}
    for item in deduped:
        src = item.get("source", "기타")
        source_counts[src] = source_counts.get(src, 0) + 1

    output_payload = {
        "updatedAt": previous["updatedAt"] if contests_only else NOW.strftime("%Y-%m-%d %H:%M KST"),
        "contestUpdatedAt": NOW.strftime("%Y-%m-%d %H:%M KST"),
        "totalCount": len(deduped),
        "contestSourcesToReview": sorted(failed),
        "sourceCounts": source_counts,
        "items": deduped,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    print(f"[7/7] 대기업·IT {sum(x['category'] == 'intern' for x in deduped)}건, "
          f"증권사 {sum(x['category'] == 'kofia' for x in deduped)}건, 공모전·해커톤 {len(current)}건")
    print(f"\n✅ 총 {len(deduped)}건의 맞춤형 공고 데이터가 {output_path} 에 저장되었습니다.")


if __name__ == "__main__":
    if "--kofia-only" in sys.argv:
        run_kofia_only()
    else:
        main(contests_only="--contests-only" in sys.argv)
