"""CareerRadar 공모전 공통 규칙. 공개 데이터와 로컬 조사 장부를 분리한다."""
import datetime as dt
import html
import json
import re
import urllib.parse
from pathlib import Path

if __package__:
    from . import contest_scope
else:
    import contest_scope

KST = dt.timezone(dt.timedelta(hours=9))
CATEGORIES = {"contest", "hackathon"}
FIELDS = {
    "AI": r"(?<![a-z])(?:AI|ML|LLM|RAG|GenAI|NLP|VLM)(?![a-z]|디어)|딥러닝|머신러닝|인공\s*지능|에이전트|machine learning",
    "데이터": r"데이터|데이타|data\s*(?:science|analytics|analysis)|datathon|통계\s*분석",
    "창업": r"창업|스타트업|start[ -]?up|[액엑]셀러레이|벤처기업|디캠프\s*배치|사업화\s*지원|투자\s*유치",
    "기획": r"아이디어|서비스\s*기획|기획\s*공모|사업\s*기획|비즈니스\s*모델|(?<![a-z])BM(?![a-z])",
    "금융": r"금융|핀테크|fintech|finance|financial|트레이딩|퀀트|quant(?:itative)?(?![a-z])|증권|파생상품|주식(?!회사)|"
           r"자산\s*운용|투자\s*(?:전략|분석|리서치)|기업\s*(?:가치|분석)|채권|보험계리|포트폴리오\s*운용|모의\s*투자|\bETF\b",
    "투자대회": r"(?:모의|실전)\s*투자|투자\s*(?:대회|경진|왕)|trading|investment\s*(?:challenge|competition)",
    "해커톤·SW 개발": r"해커톤|hackathon|소프트웨어|(?<![a-z])(?:SW|IT)(?![a-z])|알고리즘|코딩|프로그래밍|"
                  r"(?:앱|웹|게임|서비스)\s*개발|개발자|software|programming|coding",
}
EXCLUDED = re.compile(
    r"music|video|marketing|digital art|poster|film|브랜딩|필름|(?<![a-z])PR(?![a-z])|플레이 콘텐츠|"
    r"콘텐츠 (?:제작|공모)|시리즈 어워즈|아트 공모|디자인 고교|부트캠프|박람회|이벤트|갤러리|"
    r"공모전 준비 중|아이디어스테이션|숏[폼츠]|릴스|웹드라마|광고|CM\s*송|작곡|음악|캐롤|포스터|디지털\s*아트|마케팅|홍보|UCC|"
    r"영상(?!\s*(?:분석|처리|인식|분류|탐지|기반|데이터))|사진(?!\s*(?:분석|인식|분류))|"
    r"웹툰|웹소설|영화|무비|단편|로고|캐릭터|미술|일러스트|굿즈|네이밍|슬로건|수기|에세이|"
    r"독후감|서포터즈|기자단|체험단|캠페인|서평|카드뉴스|디자인\s*공모|그림\s*공모|"
    r"세미나|웨비나|단순\s*홍보|주관기관|운영기관|멘토기관|수행기관|심사위원|입주\s*(?:기업|공간)|"
    r"채용\s*설명회|창업자문|창업자를 찾습니다|참관객|관람객|연사\s*모집|결과\s*발표$|수상작\s*발표", re.I)
YOUTH = re.compile(r"초등|중학|중등|고교|고등학생|고등부|고등학교|중고생|중고등|어린이|청소년|초[·중]고|중[·/]고|children in stem", re.I)
GENERAL = re.compile(r"누구나|대학(?:생|교|\(원\))|학부생|일반인|제한\s*없|성인|예비창업")
COMPETITION = re.compile(r"공모|경진|해커톤|hackathon|챌린지|challenge|대회|올림피아드|콘테스트|competition|데모\s*데이|피칭|(?<![a-z])IR(?![a-z])|[액엑]셀러레이|배치\s*\d+기|투자\s*유치", re.I)
CONTEST_TITLE = re.compile(
    r"공모전|아이디어\s*공모|경진|해커톤|메이커톤|데이터톤|아이디어톤|톤\s*대회|챌린지|대회|올림피아드|"
    r"콘테스트|어워드|어워즈|등단전|hackathon|datathon|ideathon|challenge|competition|contest|awards?", re.I)
DEVPOST = re.compile(r"(?<![a-z0-9])devpost(?:\.com)?(?![a-z0-9])", re.I)


def clean(raw):
    raw = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", " ", raw or "", flags=re.S | re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def link(raw):
    raw = (raw or "").strip()
    try:
        url = urllib.parse.urlsplit(raw)
        if url.hostname == "accounts.google.com":
            return None
        if url.scheme in ("https", "http") and url.hostname and not url.username and not re.search(r"[\s<>\\]", raw) and not DEVPOST.search(urllib.parse.unquote(raw)):
            return raw
    except ValueError:
        pass
    return None


def fields(title):
    return [name for name, pattern in FIELDS.items() if re.search(pattern, title, re.I)]


def subject_tags(item):
    # '[키움증권] 동아리 공모전'처럼 기관명에만 있는 분야 단어를 제거한다.
    title = item["title"]
    host = item.get("organization")
    if host:
        title = re.sub(r"^\s*\[?" + re.escape(host) + r"(?:\]|\s+)", "", title, flags=re.I)
    return list(dict.fromkeys(fields(title) + [f for f in item.get("fields", []) if f in FIELDS]))


# 모집 요강의 대상이 특정 학교로 제한된 회차. 같은 행사의 다른 출처도 함께 거른다.
INELIGIBLE = {
    "linkareer-370690",  # https://bageljam-campus.bagelcode.ai/snu-2027 서울대 학생
    "wevity-112810",
    "linkareer-371391",  # https://career.jst.ac.kr/ko/extra/total/view/237 JST 참여대학 재학생
    "wevity-112927", "hackable-1784",
}


def reason(item):
    title = item.get("title", "")
    target = item.get("eligibility") or ""
    if any(DEVPOST.search(urllib.parse.unquote(str(item.get(k) or ""))) for k in
           ("source", "sourceUrl", "officialUrl", "applicationUrl", "title", "summary")):
        return "제외 출처"
    if not link(item.get("sourceUrl")):
        return "출처 확인 필요"
    if item["id"] == "devevent-3673":  # https://selectstar.ai/redteamchallenge/ 참가 신청 조기 마감
        return "조기 마감"
    if item["id"] in INELIGIBLE:
        return "대상 외"
    if ((YOUTH.search(title) or YOUTH.search(target)) and not GENERAL.search(title + " " + target)
            or re.search(r"선생님|대학원생\s*(?:만|전용)|석박사\s*전용|대상\s*외", target + " " + title)
            or item.get("eligible") is False or contest_scope.enterprise_only(item)):
        return "대상 외"
    if item.get("excludedFormat") or EXCLUDED.search(title) or not subject_tags(item):
        return "제외 분야"
    return None


def kst(value):
    """시간이 명시된 값만 변환한다. 날짜만 주어지면 날짜 정밀도를 보존한다."""
    if not value:
        return None
    if len(value) == 10:
        return dt.date.fromisoformat(value).isoformat()
    # 24:00은 다음 날 00:00
    midnight = re.search(r"[ T]24:00(?::00)?(?=Z|[+-]|$)", value)
    if midnight:
        value = (dt.date.fromisoformat(value[:10]) + dt.timedelta(days=1)).isoformat() + "T00:00" + value[midnight.end():]
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=KST)
    return stamp.astimezone(KST).isoformat(timespec="seconds")


def closed(item, now):
    end = item.get("deadlineAt")
    if end:
        return dt.datetime.fromisoformat(end) <= now
    return bool(item.get("deadline") and item["deadline"] < now.date().isoformat())


def normalize(item, now):
    x = dict(item)
    for key, date in (("startAt", "startDate"), ("deadlineAt", "deadline")):
        value = kst(x.get(key) or x.get(date))
        x[date] = value[:10] if value else None
        x[key] = value if value and len(value) > 10 else None
    for key in ("officialUrl", "applicationUrl"):
        x[key] = link(x.get(key))
    x["tags"] = subject_tags(x)
    if not x.get("reward") and (reward := contest_scope.reward_excerpt(x["title"])):
        x["reward"] = reward
    tech = re.search(r"해커톤|hackathon", x["title"], re.I) or (
        any(f in x["tags"] for f in ("AI", "데이터", "해커톤·SW 개발")) and
        not any(f in x["tags"] for f in ("창업", "기획", "투자대회")) and
        re.search(r"경진|챌린지|challenge|코딩|올림피아드|competition", x["title"], re.I))
    x["category"] = "hackathon" if tech else "contest"
    x["isAlwaysOpen"] = False
    if not x.get("stale"):
        x["checkedAt"] = now.isoformat(timespec="minutes")
    x["verification"] = "확인 필요"
    return x


def title_key(x):
    title = x["title"].lower().replace("hackathon", "해커톤").replace("챌린지", "challenge")
    title = re.sub(r"^\[(?!track|트랙)[^\]]+\]\s*|\(\s*~[^)]*\)|\(총상금[^)]*\)|\(ai 연구동료 경진대회\)", "", title)
    title = re.sub(r"\(총\s*상금[^)]*\)|공모요강|\(ask 20\d\d\)|^.*?\(주최\)\s*\||웹게임 (연말 시상|공모)", "", title)
    title = re.sub(r"참가[자팀]\s*모집|참가\s*신청|모집\s*공고|\s신규$|\s대회$", "", title)
    title = re.sub(r"^(?:[가-힣]+대학교\s+)?(20\d\d)년?\s*", r"\1", title)
    title = title.replace("한-eu", "eu-한")
    title = re.sub(r"^[가-힣]+대학교\s+(?=전국민)", "", title)
    title = re.sub(r"^20\d\d(?=전국민)", "", title)
    return re.sub(r"[^a-z가-힣0-9]", "", title)


def identities(x):
    return [x["id"], *x.get("aliases", [])]


def track(item):
    found = re.search(r"(?:track|트랙)\s*[-:#]?\s*(\d+|[A-Z](?![a-z]))", item["title"], re.I)
    return found[1].lower() if found else None


def same_event(a, b):
    if set(identities(a)) & set(identities(b)):
        return True
    if a.get("deadline") and b.get("deadline") and a["deadline"] != b["deadline"]:
        return False
    # 통합 안내 페이지가 특정 트랙의 신청 URL을 대표 링크로 쓸 수 있다.
    if track(a) != track(b):
        return False
    for url in (a.get("officialUrl"), a.get("applicationUrl")):
        if url and url in (b.get("officialUrl"), b.get("applicationUrl")):
            path = urllib.parse.urlsplit(url).path
            if len(path.strip("/")) >= 7 and not path.endswith("index.do"):
                return True
    ka, kb = title_key(a), title_key(b)
    if min(len(ka), len(kb)) >= 10 and (ka.startswith(kb) or kb.startswith(ka)):
        extra = (ka if len(ka) > len(kb) else kb)[min(len(ka), len(kb)):]
        return not re.search(r"track|트랙|부문|[0-9]기", extra)
    return ka == kb and (len(ka) >= 10 or a["organization"] == b["organization"])


def merge(a, b):
    def rank(x):
        return (x.get("verification") == "원문 확인", bool(x.get("evidence")), bool(x.get("deadlineAt")), bool(x.get("officialUrl")),
                bool(x.get("eligibility")), bool(x.get("startDate")))
    best, other = sorted((a, b), key=rank, reverse=True)
    out = dict(best)
    if out.get("verification") != "원문 확인":
        if contest_scope.major_organizer(other["organization"]) and not contest_scope.major_organizer(out["organization"]):
            out["organization"] = other["organization"]
        for key in ("officialUrl", "applicationUrl", "startDate", "eligibility", "reward", "timeline", "location"):
            if not out.get(key) and other.get(key):
                out[key] = other[key]
    out["aliases"] = sorted((set(identities(a)) | set(identities(b))) - {out["id"]})
    out["tags"] = list(dict.fromkeys(best["tags"] + other["tags"]))
    return out


def prepare(candidates, previous, now, fetch):
    accepted, rejected = [], {}
    blocked = []
    expired = set()
    for item in candidates:
        why = reason(item)
        if not why and not CONTEST_TITLE.search(item["title"]):
            why = "대회 외"
        if why:
            if why in ("대상 외", "제외 출처") or item.get("excludedFormat"):
                blocked.append(item)
            if why != "제외 출처":
                rejected[item["id"]] = why
            continue
        try:
            x = normalize(item, now)
        except (TypeError, ValueError):
            rejected[item["id"]] = "날짜 확인 필요"
            continue
        if closed(x, now) or not x["deadline"] and not x.get("applicationPending"):
            rejected[x["id"]] = "마감" if x["deadline"] else "접수일 미확인"
            # 접수 시각 또는 원문 근거가 있는 마감일은 다른 출처의 같은 공고에도 적용한다.
            if x["deadline"] and (x["deadlineAt"] or x.get("evidence")):
                expired.update(identities(x))
            continue
        # 수동 검토한 공식 공고에 한해 일정과 자격 문구가 여전히 있는지 확인한다.
        evidence = x.get("evidence", [])
        if x.get("officialUrl") and x.get("eligibility") and len(evidence) >= 2:
            try:
                body = clean(fetch(x["officialUrl"]))
                if all(quote and quote in body for quote in evidence):
                    x["verification"] = "원문 확인"
            except Exception as exc:
                print(f"  - {x['id']} 원문 확인 필요 ({type(exc).__name__})")
        accepted.append(x)

    # 자격·출품 형식이 확인된 경우 다른 플랫폼의 같은 모집도 제외한다.
    previous_ids = {key: v for v in previous if v["category"] in CATEGORIES for key in identities(v)}
    result = []
    for x in accepted:
        # 출처별 마감이 달라져도 이전에 한 공고였던 ID들은 병합 전에 연결한다.
        # 병합 후에만 대표 ID를 복원하면 여러 행이 같은 ID를 받을 수 있다.
        keys = set(identities(x))
        for key in identities(x):
            if key in previous_ids:
                keys.update(identities(previous_ids[key]))
        x["aliases"] = sorted(keys - {x["id"]})
        if expired.intersection(keys):
            rejected[x["id"]] = "마감"
            continue
        match = next((other for other in blocked if same_event(x, other)), None)
        if match:
            if match["id"] in rejected:
                rejected[x["id"]] = rejected[match["id"]]
            continue
        # 같은 공식 URL과 같은 제목으로 각각 발견된 행이 하나로 이어질 수도 있다.
        matches = [i for i, existing in enumerate(result) if same_event(existing, x)]
        for i in reversed(matches):
            x = merge(result.pop(i), x)
        result.append(x)
    # 트랙별 개별 접수 공고가 전부 있을 때만 통합 모집 공고를 생략한다.
    tracks = {"devevent-3691", "devevent-3692"}
    summaries = {"linkareer-371415", "linkareer-370965", "hackable-1766", "hackable-1799"}
    if tracks <= {key for x in result for key in identities(x)}:
        result = [x for x in result if tracks.intersection(identities(x)) or not summaries.intersection(identities(x))]
    for x in result:
        history = [previous_ids[k] for k in identities(x) if k in previous_ids]
        if not history:
            x["firstSeen"] = now.date().isoformat()
            continue
        dates = [old.get("firstSeen") for old in history]
        x["firstSeen"] = min(dates) if all(dates) else None
        canonical = history[0]["id"]
        x["aliases"] = sorted(set(identities(x)) - {canonical})
        x["id"] = canonical
    # 같은 대회의 주최 정보와 혜택이 다른 출처에 있을 수 있어 병합된 공고를 한 번만 판정한다.
    result = contest_scope.select(result, rejected)
    return sorted(result, key=lambda v: v.get("deadlineAt") or (v.get("deadline") or "9999-12-31") + "T23:59:59"), rejected


def save_report(directory: Path, items, rejected, now):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "seen_contests.json"
    seen = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    day = now.date().isoformat()
    for key, why in rejected.items():
        seen.setdefault(key, {"firstSeen": day})["status"] = why
    lines = [f"# {day} 공모전 조사", f"최근 수집 {now:%H:%M} KST · {len(items)}건"]
    for x in items:
        dates = [seen[k]["firstSeen"] for k in identities(x) if k in seen]
        if dates:
            x["firstSeen"] = min(dates) if all(dates) else None
        for key in identities(x):
            seen[key] = {"firstSeen": x["firstSeen"], "status": x["verification"]}
        lines.extend(["", f"## {x['title']}", f"{x['organization']} · {' / '.join(x['tags'])} · {x['verification']}",
                      f"발견 {x['sourceUrl']}", f"원문 {x.get('officialUrl') or '확인 필요'}",
                      f"접수 {x.get('startAt') or x['startDate'] or '미확인'} ~ {x.get('deadlineAt') or x['deadline'] or '미확인'} KST",
                      f"자격 {x.get('eligibility') or '미확인'} · 혜택 {x.get('reward') or '미확인'} · 장소 {x.get('location') or '미확인'}",
                      *x.get('timeline', []), *[f"> {quote}" for quote in x.get('evidence', [])]])
    path.write_text(json.dumps(seen, ensure_ascii=False, indent=2), encoding="utf-8")
    (directory / f"contest_report_{now:%Y%m%d}.md").write_text("\n\n".join(lines) + "\n", encoding="utf-8")
