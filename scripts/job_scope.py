"""채용사, 전형, 직무에 따른 CareerRadar 공개 목록 선별 기준."""
import re
import unicodedata


def employer_key(name):
    name = unicodedata.normalize("NFKC", name or "").casefold()
    name = re.sub(r"주식회사|\(주\)|유한회사|\(유\)|\b(?:co\.?[,]?\s*ltd|inc|corp(?:oration)?|ltd)\.?$", "", name)
    name = re.sub(r"[\s.,·_-]+", "", name)
    return re.sub("^엘지", "lg", re.sub("^에스케이", "sk", name))


# 채용사명 전체가 일치해야 한다. 고객사·프로젝트명이나 그룹명 일부로 통과시키지 않는다.
EMPLOYERS = {
    "삼성": ["삼성", "삼성그룹", "삼성전자", "삼성전자DS부문", "삼성전자DX부문", "Samsung Electronics",
           "삼성SDS", "삼성에스디에스", "Samsung SDS", "삼성SDI", "삼성에스디아이", "삼성전기", "삼성디스플레이",
           "삼성물산", "삼성바이오로직스", "삼성생명", "삼성화재", "삼성카드"],
    "SK": ["SK", "SK그룹", "SK하이닉스", "SK hynix", "에스케이하이닉스", "SK텔레콤", "SK Telecom", "SKT",
           "SK AX", "SK C&C", "SK이노베이션", "SK온", "SK ON", "SK스퀘어", "SK브로드밴드", "SK에너지"],
    "현대차": ["현대자동차그룹", "현대차그룹", "현대자동차", "현대차", "Hyundai Motor", "기아", "기아자동차", "Kia",
             "현대모비스", "Hyundai Mobis", "현대오토에버", "Hyundai AutoEver", "현대글로비스", "현대로템",
             "현대제철", "현대건설", "현대카드", "현대캐피탈", "포티투닷", "42dot"],
    "LG": ["LG", "LG그룹", "LG전자", "LG Electronics", "LG CNS", "엘지씨엔에스", "LG디스플레이", "LG화학",
           "LG에너지솔루션", "LG Energy Solution", "LG이노텍", "LG유플러스", "LG U+", "LG경영개발원", "LG AI연구원", "LG AI Research"],
    "포스코": ["포스코", "포스코그룹", "포스코홀딩스", "포스코DX", "포스코퓨처엠", "포스코인터내셔널", "POSCO", "POSCO DX"],
    "한화": ["한화", "한화그룹", "한화시스템", "한화시스템 ICT부문", "한화에어로스페이스", "한화오션", "한화솔루션", "한화생명"],
    "HD현대": ["HD현대", "HD현대그룹", "HD현대중공업", "HD한국조선해양", "HD현대일렉트릭", "HD현대오일뱅크"],
    "롯데": ["롯데", "롯데그룹", "롯데지주", "롯데이노베이트", "롯데정보통신", "롯데쇼핑", "롯데케미칼"],
    "GS": ["GS", "GS그룹", "GS칼텍스", "GS리테일", "GS건설", "GS에너지"],
    "신세계": ["신세계", "신세계그룹", "이마트", "신세계아이앤씨", "신세계I&C"],
    "CJ": ["CJ", "CJ그룹", "CJ올리브네트웍스", "CJ올리브영", "CJ제일제당", "CJ대한통운", "CJ ENM"],
    "KT": ["KT", "케이티", "KT그룹", "KT DS", "KT Cloud", "케이티클라우드"],
    "두산": ["두산", "두산그룹", "두산에너빌리티", "두산밥캣", "두산로보틱스"],
    "LS": ["LS", "LS그룹", "LS ELECTRIC", "LS일렉트릭", "LS전선", "LS ITC"],
    "네이버": ["네이버", "NAVER", "네이버랩스", "NAVER LABS", "네이버클라우드", "NAVER Cloud", "네이버웹툰",
             "NAVER Webtoon", "네이버파이낸셜", "NAVER Financial", "네이버페이", "NAVER Pay"],
    "카카오": ["카카오", "Kakao", "카카오페이", "Kakao Pay", "카카오모빌리티", "Kakao Mobility",
             "카카오엔터프라이즈", "Kakao Enterprise", "카카오엔터테인먼트", "카카오게임즈"],
    "라인": ["라인", "LINE", "라인플러스", "LINE Plus", "라인넥스트", "LINE NEXT", "라인파이낸셜플러스",
           "LINE Financial Plus", "LINE Investment Technologies", "라인인베스트먼트테크놀로지스"],
    "쿠팡": ["쿠팡", "Coupang", "쿠팡페이", "Coupang Pay"],
    "배민": ["배민", "배달의민족", "우아한형제들", "Woowa Brothers"],
    "당근": ["당근", "당근마켓", "Daangn", "Karrot", "당근페이"],
    "토스": ["토스", "Toss", "비바리퍼블리카", "Viva Republica", "토스페이먼츠", "Toss Payments"],
}
COMPANIES = {employer_key(name) for names in EMPLOYERS.values() for name in names}


def is_brokerage(name):
    # 외국 증권사 국내 지점명과 영문 법인명도 인식한다.
    key = re.sub(r"(?:한국지점|서울지점|한국지사|코리아|korea|seoulbranch)$", "", employer_key(name))
    return bool(re.fullmatch(r".+(?:증권|securities)", key)) or key in {"신한금융투자", "하나금융투자"}


def job_category(name):
    if is_brokerage(name):
        return "kofia"
    if employer_key(name) in COMPANIES:
        return "intern"
    return None


ENTRY = re.compile(
    r"신입|인턴|체험형|채용\s*(?:연계|전환)|졸업\s*예정|주니어|경력\s*무관|경력\s*없음|"
    r"(?<![a-z])(?:intern(?:ship)?|junior|new\s*grad(?:uate)?|entry[- ]level)(?![a-z])", re.I)
EXPERIENCED = re.compile(
    r"경력(?!\s*무관)|[1-9]\d*\s*년\s*이상|과장급|차장급|팀장급|부장급|시니어|\bsenior\b|\bsr\.", re.I)
EXCLUDE = re.compile(
    r"접수\s*(?:종료|마감)\s*$|[\[(【]\s*(?:채용\s*)?마감\s*[\])】]|채용\s*(?:종료|설명회)|"
    r"대외활동|부트캠프|아카데미|교육생|서포터즈|체험단|펠로우십|fellowship|파견직|"
    r"인재\s*(?:풀|등록|DB)|talent\s*pool|전문연구요원|산업기능요원|석사|박사|외국인\s*전형|보훈\s*전형", re.I)
BRANCH = re.compile(
    r"지점|지사\s*근무|영업점|영업부점|영업직|지점영업|창구|텔러|콜센터|고객\s*(?:센터|상담)|리테일\s*영업|"
    r"(?:금융|자산관리|WM|PB)\s*센터\s*(?:업무|영업|직원|근무|채용)|"
    r"(?<![a-z])(?:PB|FP|branch|teller)(?![a-z])|프라이빗\s*뱅커|투자권유대행인", re.I)
TECH_FINANCE = re.compile(
    r"(?<![a-z])(?:it|ict|sw|s/w|ai|genai|ml|dl|llm|nlp|mlops|devops|sre|dx|ax|sql|"
    r"ib|fp&a|m&a|ir|fx|etf|ficc|s&t|pe)(?![a-z])|"
    r"소프트웨어|프로그래밍|개발자|백엔드|프론트엔드|풀스택|서버|클라우드|전산|정보보호|정보보안|보안관제|"
    r"데이터|인공지능|머신러닝|딥러닝|알고리즘|블록체인|(?:웹|앱|플랫폼|시스템|서비스|게임)\s*개발|"
    r"software|developer|back[- ]?end|front[- ]?end|full[- ]?stack|(?<![a-z])data(?![a-z])|cloud|security|machine learning|"
    r"research (?:engineer|scientist)|language model|site reliability|python|"
    r"금융|핀테크|재무|자금|투자|운용|리스크|기업가치|파생|채권|트레이딩|퀀트|보험계리|"
    r"quant(?:itative)?|trad(?:ing|er)|finance|financial|treasury|investment|risk management", re.I)
OTHER_ROLE = re.compile(
    r"생산직|생산기술|기능직|현장직|물류센터|배송|고객상담|출동\s*보안|매장|영업직|영업사원|"
    r"마케팅|마케터|marketing|marketer|채용\s*브랜딩|크리에이터|콘텐츠\s*제작|디자이너|통번역|보안요원|"
    r"영업\s*(?:지원|관리|담당)|기술영업|AI\s*강사|식품\s*QA", re.I)
GENERAL_HIRING = re.compile(
    r"직무\s*통합|전\s*직군|전\s*직무|그룹\s*공채|통합\s*(?:채용|공채)|"
    r"^[\s\[\]()년월도상하반기급0-9.~-]*(?:대졸\s*)?(?:신입|대학생|채용연계형)\s*(?:사원|인턴십?|직원)?\s*"
    r"(?:공개\s*채용|공채|정기\s*채용|채용|모집)(?:\s*공고)?$|"
    r"global internship|open recruitment", re.I)

PART_TIME = re.compile(r"아르바이트|알바|part[- ]time", re.I)


def in_scope(item):
    """입력 어댑터의 분류와 무관하게 실제 채용사 기준으로 분류한다."""
    if item.get("category") not in ("intern", "kofia"):
        return None
    company = item.get("organization") or ""
    category = job_category(company)
    if not category:
        return None
    title = item.get("title", "")
    # 회사명에 포함된 '금융', '투자' 등은 직무의 근거가 아니다.
    role = title.strip()
    bracket = re.match(r"^\[([^\]]+)\]", role)
    if bracket and job_category(bracket[1]):
        role = role[bracket.end():].strip()
    role = role.replace(company, "").strip()
    if not title or EXCLUDE.search(title) or PART_TIME.search(f"{title} {item.get('summary') or ''}"):
        return None
    if EXPERIENCED.search(role) and not ENTRY.search(role):
        return None
    tags = " ".join(item.get("tags", []))
    if not ENTRY.search(f"{role} {tags}") and not re.search(r"공채|공개\s*채용|\bRA\b", role, re.I):
        return None
    if category == "kofia":
        if BRANCH.search(role):
            return None
    else:
        if OTHER_ROLE.search(role):
            return None
        if not (TECH_FINANCE.search(role) or GENERAL_HIRING.search(role)
                or any(TECH_FINANCE.search(f) for f in item.get("jobFields", []))):
            return None
    return {**item, "category": category}
