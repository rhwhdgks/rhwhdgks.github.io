"""여러 출처의 대회 공고를 합친 뒤 공개할 대회를 선별한다."""
import re

if __package__:
    from . import job_scope
else:
    import job_scope


# 총상금과 개별 최우수 상금은 별도로 비교한다. 크레딧과 현물의 가치는 합산하지 않는다.
MIN_TOTAL_KRW = 10_000_000
MIN_FIRST_KRW = 3_000_000
HOSTS = {job_scope.employer_key(name) for name in (
    "금융위원회", "금융감독원", "한국은행", "한국거래소", "KRX", "금융투자협회", "한국금융투자협회",
    "한국예탁결제원", "코스콤", "한국핀테크지원센터", "금융보안원", "금융결제원", "보험개발원",
    "DB김준기문화재단", "DB손해보험", "미래에셋자산운용", "삼성자산운용", "국민연금공단",
    "신한은행", "신한금융그룹", "KB국민은행", "KB금융그룹", "하나은행", "하나금융그룹",
    "우리은행", "우리금융그룹", "NH농협은행", "IBK기업은행", "카카오뱅크", "토스뱅크",
    "과학기술정보통신부", "과기정통부", "중소벤처기업부", "행정안전부", "교육부", "국토교통부",
    "한국지능정보사회진흥원", "한국인터넷진흥원", "정보통신산업진흥원", "한국데이터산업진흥원",
    "정보통신기획평가원", "한국전자통신연구원", "KISA", "IITP", "ETRI", "NIA", "NIPA", "K-DATA",
    "데이콘", "DACON", "데이콘(DACON)", "데이커", "DAKER", "Kaggle", "인공지능팩토리", "AI Factory",
    "Google", "구글코리아", "Google Korea", "Microsoft", "한국마이크로소프트", "AWS", "Amazon Web Services",
    "NVIDIA", "엔비디아", "OpenAI", "Meta", "GitHub", "IBM", "두나무", "업스테이지", "Upstage",
)}


def major_organizer(name):
    for host in re.split(r"[,·ㆍ/|×]|\s+[xX]\s+", name or ""):
        host = re.sub(r"^\s*(?:\(재\)|재단법인|사단법인|\(사\))\s*", "", host)
        if job_scope.job_category(host) or job_scope.employer_key(host) in HOSTS:
            return True
    return False


HIRING = re.compile(
    r"(?:채용|입사)(?:\s*(?:지원|전형|절차))?\s*(?:시\s*)?(?:연계|우대|가산점|특전|혜택|참여\s*기회)|"
    r"인턴(?:십)?\s*(?:채용|근무|참여|전형)?\s*(?:기회|제공|연계|우대|확약)|"
    r"서류\s*전형\s*면제|면접\s*기회\s*제공")
PRIZE = re.compile(
    r"(?P<label>총\s*상금|총\s*시상금|상금\s*총|상금|대상|1등|1위)"
    r"\s*(?:상금\s*)?(?:\(?\s*(?:전체\s*)?1\s*(?:팀|명)\s*\)?\s*)?[:：]?\s*"
    r"(?P<number>[0-9][0-9,]*)(?P<unit>\s*(?:천만|백만|만|억))?\s*원")
UNITS = {"": 1, "만": 10_000, "백만": 1_000_000, "천만": 10_000_000, "억": 100_000_000}
NEGATED = re.compile(r"\s*(?:은|는|이|가|[:：]|부여)?\s*(?:없|아님|미제공|미정|제외|불가|X\b)")
NON_CASH = re.compile(r"(?:[(（]\s*)?(?:(?:전액|클라우드|상당의?)\s*)*"
                      r"(?:크레딧|상품권|기프트\s*카드|구독권|바우처|포인트|현물|지원금)")


def benefits(text):
    """공고에서 혜택을 명시한 짧은 문구만 추출한다."""
    hiring = next((m[0] for m in HIRING.finditer(text) if not NEGATED.match(text[m.end():])), None)
    prizes = {}
    for m in PRIZE.finditer(text):
        before = text[max(0, m.start() - 10):m.start()]
        after = text[m.end():m.end() + 20]
        if (NEGATED.match(after) or re.match(r"\s*[~～]", after)
                or NON_CASH.match(after.lstrip()) or re.search(r"작년|전년도|누적|크레딧|지원금", before)):
            continue
        number = m["number"].replace(",", "")
        if len(number) > 12:
            continue
        value = int(number) * UNITS[(m["unit"] or "").strip()]
        first = m["label"] in ("대상", "1등", "1위")
        if value >= (MIN_FIRST_KRW if first else MIN_TOTAL_KRW):
            prizes.setdefault(first, m[0])
    return hiring, list(prizes.values())


def reward_excerpt(text):
    hiring, prizes = benefits(text)
    return " · ".join(prizes + ([hiring] if hiring else []))


def enterprise_only(item):
    title, target = item["title"], item.get("eligibility") or ""
    if (item.get("studentEligible") is False
            or re.search(r"(?:기업|법인|창업자)\s*(?:만\s*참|한정|전용)|사업자\s*등록\s*필수", title + " " + target)):
        return True
    if re.search(r"대학생|학부생|개인(?!\s*사업)|일반인|예비\s*창업|누구나", target + " " + title):
        return False
    return bool(re.search(r"(?:참가|참여|지원)\s*기업\s*모집", title)
                or re.search(r"기업|스타트업|법인|사업자", target))


def practical_topic(item):
    title = item["title"]
    tags = set(item["tags"])
    if re.search(r"축제|정책\s*아이디어|아이디어\s*정책|AI\s*창작|등단전|아이디어톤", title, re.I):
        return False
    if tags.intersection({"금융", "투자대회", "해커톤·SW 개발"}):
        return True
    if "기획" in tags and not re.search(r"데이터\s*분석|모델\s*개발", title):
        return False
    return bool(tags.intersection({"AI", "데이터"}))


def select(items, rejected):
    selected = []
    for item in items:
        if not practical_topic(item):
            why = "실전 대회 분야 외"
        else:
            hiring, prizes = benefits(f"{item.get('reward') or ''} {item['title']}")
            reasons = []
            if hiring:
                reasons.append("채용 혜택")
            if prizes:
                reasons.append("상금 재확인" if item.get("rewardNeedsReview") else prizes[0])
            if major_organizer(item["organization"]):
                reasons.append("주요 기관 주최")
            if reasons:
                selected.append({**item, "contestHighlights": reasons})
                continue
            why = "주최·채용 혜택·상금 기준 미충족"
        for key in [item["id"], *item.get("aliases", [])]:
            rejected[key] = why
    return selected
