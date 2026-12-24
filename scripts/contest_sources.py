"""Read-only adapters. A discovery listing never counts as organizer verification."""
import datetime as dt
import html
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .contests import KST, COMPETITION, clean, reason
    from .contest_scope import reward_excerpt
else:
    from contests import KST, COMPETITION, clean, reason
    from contest_scope import reward_excerpt


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "CareerRadar/1.0 (+https://rhwhdgks.github.io)"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read().decode("utf-8", errors="replace")


def field(pattern, body):
    m = re.search(pattern, body, re.S)
    return clean(m[1]) if m else ""


def candidate(key, title, org, source, url, start, end, **details):
    return dict(id=key, title=title, organization=org or "주최 확인 필요", category="contest",
                source=source, sourceUrl=url, startDate=start, deadline=end, **details)


def set_reward(item, text):
    reward = reward_excerpt(text)
    if reward:
        item["reward"] = reward


def epoch(value):
    if value:
        t = dt.datetime.fromtimestamp(int(value) / 1000, KST)
        # 링커리어가 날짜만 있는 공고에 넣는 자정/하루 끝 기본값은 시각으로 표시하지 않는다.
        if (t.hour, t.minute, t.second) in ((0, 0, 0), (23, 59, 59)):
            return t.date().isoformat()
        return t.isoformat()


def linkareer(node):
    key = str(node["id"])
    org = (node.get("organizationName") or "").strip()
    target = ", ".join(t["name"] for t in node.get("targets") or [] if t.get("name") and t["name"] != "전체")
    homepage = node.get("homepageURL") or ""
    application = node.get("applyDetail") or ""
    detail = clean((node.get("detailText") or {}).get("text"))
    x = candidate("linkareer-" + key, node["title"].strip(), org, "링커리어", "https://linkareer.com/activity/" + key,
                     epoch(node.get("recruitStartAt")), epoch(node.get("recruitCloseAt")),
                     officialUrl=homepage, applicationUrl=application, eligibility=target)
    set_reward(x, detail)
    if not application and re.search(r"(?:신청|접수|지원)\s*링크.{0,8}(?:추후|예정|미공개)", detail):
        x["applicationPending"] = True
    if re.search(r"숏폼\s*영상|이미지나 영상을 만들어|영상\s*콘텐츠\s*제작|뮤직비디오\s*제작|CM송\s*제작", detail):
        x["excludedFormat"] = True
    # 상세 모집 기간과 목록의 마감 연도가 충돌하는 경우 (동일 월·일) 노출을 보류한다.
    period = re.search(r"(?:신청|접수|모집)\s*기간\s*[:：]?\s*(20\d\d)\.\s*(\d{1,2})\.\s*\d{1,2}[^~]{0,20}~\s*(\d{1,2})\.\s*(\d{1,2})", detail)
    if period and x["deadline"]:
        year, month, end_month, end_day = map(int, period.groups())
        end = f"{year + int(month > end_month)}-{end_month:02}-{end_day:02}"
        if end[5:] == x["deadline"][5:10] and end[:4] != x["deadline"][:4]:
            x["deadline"] = None
    return x


def dev_event():
    url = "https://devevent.app/events"
    script = re.search(r'<script [^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', fetch(url), re.S)
    if not script:
        raise ValueError("Dev Event 목록 없음")
    for month in json.loads(script[1])["props"]["pageProps"]["fallbackData"]:
        for event in month["dev_event"]:
            tags = [t["tag_name"] for t in event["tags"]]
            if "대회" not in tags and not COMPETITION.search(event["title"]):
                continue
            # DATE는 행사일이다. 참가 접수 마감으로 대체하지 않는다.
            if event.get("event_time_type") != "RECRUIT":
                continue
            start, end = event.get("start_date_time"), event.get("end_date_time")
            timeline = [d for d in [event.get("event_start_date_time"), event.get("event_end_date_time")] if d]
            yield candidate(f"devevent-{event['id']}", event["title"], event["organizer"], "Dev Event",
                            f"https://devevent.app/event/detail/{event['id']}",
                            start[:10] if start and start.endswith("T00:00") else start,
                            end[:10] if end and end.endswith("T23:59") else end,
                            officialUrl=event["event_link"], location=" · ".join(t for t in tags if "라인" in t),
                            timeline=["행사 " + " ~ ".join(timeline)] if timeline else [])


def wevity():
    seen = set()
    for cidx in (20, 21, 1, 22, 88):
        url = f"https://www.wevity.com/?c=find&s=1&gub=1&cidx={cidx}"
        listing = re.search(r'<ul class="list"[^>]*>(.*?)</ul>', fetch(url), re.S)
        if not listing:
            raise ValueError("위비티 목록 없음")
        for row in re.findall(r"<li[^>]*>(.*?)</li>", listing[1], re.S):
            m = re.search(r'<a href="(\?c=find[^"]*ix=(\d+)[^"]*)"[^>]*>(.*?)</a>', row, re.S)
            if not m or m[2] in seen or re.search("접수마감|종료|결과발표", row):
                continue
            seen.add(m[2])
            title = clean(re.sub(r"<span[^>]*>.*?</span>", "", m[3], flags=re.S))
            org = field(r'<div class="organ"[^>]*>(.*?)</div>', row)
            x = candidate("wevity-" + m[2], title, org, "위비티(Wevity)",
                          "https://www.wevity.com/" + html.unescape(m[1]), None, None)
            if not reason(x):
                try:
                    detail = fetch(x["sourceUrl"])
                    dates = re.search(r"접수기간</span>\s*(\d{4}-\d\d-\d\d)\s*~\s*(\d{4}-\d\d-\d\d)", detail)
                    if dates:
                        x["startDate"], x["deadline"] = dates.groups()
                    x["eligibility"] = field(r"응모대상</span>(.*?)</li>", detail)
                    x["officialUrl"] = field(r'홈페이지</span>\s*<a href="([^"]+)"', detail)
                    # 목록의 총상금은 범위일 수 있어 단일 액수와 실제 1등 상금만 비교한다.
                    total = field(r"총\s*상금</span>(.*?)</li>", detail)
                    first = field(r"1등\s*상금</span>(.*?)</li>", detail)
                    set_reward(x, f"총상금 {total} 1등 상금 {first}")
                except Exception as exc:
                    print(f"  - {x['id']} 상세 확인 필요 ({type(exc).__name__})")
            yield x


def contestkorea(now):
    for code in ("030310001", "031410001"):
        body = fetch(f"https://www.contestkorea.com/sub/list.php?int_gbn=1&Txt_bcode={code}")
        for row in body.split('<div class="title">')[1:]:
            m = re.search(r'href="(/sub/view.php\?int_gbn=1[^"]*str_no=(\d+))"', row)
            dates = re.search(r"접수</em>\s*(\d\d\.\d\d)~(\d\d\.\d\d)", row)
            if not m or not dates or not re.search(r'class="condition"[^>]*>(접수중|마감임박|접수예정)', row):
                continue
            # 연도 없는 목록은 D-day와 월·일이 함께 일치할 때만 사용
            days = re.search(r'class="day"[^>]*>D-(\d+|day)', row, re.I)
            if not days:
                continue
            end = now.date() + dt.timedelta(days=int(days[1]) if days[1].isdigit() else 0)
            if end.strftime("%m.%d") != dates[2]:
                end -= dt.timedelta(days=1)
                if end.strftime("%m.%d") != dates[2]:
                    continue
            start = str(end.year - int(dates[1] > dates[2])) + "-" + dates[1].replace(".", "-")
            title = field(r'<span class="txt">(.*?)</span>', row)
            org = field(r'주최</strong>\s*\.\s*(.*?)</li>', row)
            target = field(r'대상</strong>\s*\.\s*(.*?)</li>', row)
            yield candidate("contestkorea-" + m[2], title, org, "콘테스트코리아",
                            "https://www.contestkorea.com" + html.unescape(m[1]), start, end.isoformat(), eligibility=target)


def hackable():
    host = "https://hackable.co.kr"
    page = 1
    while page <= 12:
        body = fetch(f"{host}/project?page={page}")
        for path, key, title in re.findall(r'href="(/project/[\w-]+/(\d+)-[^"]+)">([^<]+)</a>', body):
            title = clean(title).removesuffix(" 신규")
            x = candidate("hackable-" + key, title, "", "해커블", host + path, None, None)
            if not reason(x):
                try:
                    raw = fetch(x["sourceUrl"])
                    detail = clean(raw)
                    x["applicationUrl"] = field(r'<a [^>]*?href="([^"]+)"[^>]*>\s*공식 페이지에서 신청하기', raw)
                    x["eligibility"] = field(r"참가 대상 (.{2,240}?) (?:상금·혜택|참가비|진행 방식)", detail)
                    award = field(r"상금·혜택 (.{2,300}?) (?:참가비|진행 방식|신청 방법)", detail)
                    set_reward(x, re.sub(r"^총\s*(?=\d)", "총상금 ", award))
                    dates = re.search(r"접수기간\s*:\s*(\d{4}\.\d\d\.\d\d)\s*~\s*(\d{4}\.\d\d\.\d\d)", detail)
                    if dates:
                        x["startDate"], x["deadline"] = (d.replace(".", "-") for d in dates.groups())
                    org = detail.partition("팀빌딩 클립")[2].split(" | ")[0].split(title)[-1].removeprefix(" 신규").strip()
                    if 0 < len(org) < 70 and "무료구독" not in org:
                        x["organization"] = org
                except Exception as exc:
                    print(f"  - {x['id']} 상세 확인 필요 ({type(exc).__name__})")
            yield x
        page += 1
        if f'href="/project?page={page}"' not in body:
            break


def ku_startup():
    base = "https://kustartup.korea.ac.kr/program/"
    for row in fetch(base + "program.do").split('class="postTitle-box"')[1:]:
        key = field(r'programView.do\?seq=(\d+)', row)
        title = field(r'class="postTitle"[^>]*>\s*<span>(.*?)</span>', row)
        dates = re.findall(r"\d{4}\.\d\d\.\d\d", field(r'class="addDay">(.*?)</span>', row))
        if key and len(dates) == 2 and COMPETITION.search(title):
            org = field(r'<li class="type\d+">(.*?)</li>', row)
            url = base + "programView.do?seq=" + key
            yield candidate("kustartup-" + key, title, org, "고려대 창업종합포털", url,
                            *(d.replace(".", "-") for d in dates), officialUrl=url)


def k_startup():
    base = "https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do"
    for page in range(1, 31):
        body = fetch(f"{base}?page={page}")
        for row in body.split('<div class="middle">')[1:]:
            key = field(r"go_view\((\d+)\)", row)
            title = field(r'<p class="tit">(.*?)</p>', row)
            columns = [clean(s) for s in re.findall(r'<span class="list">(.*?)</span>', row, re.S)]
            if key and len(columns) >= 5 and COMPETITION.search(title):
                url = base + "?schM=view&pbancSn=" + key
                x = candidate("kstartup-" + key, title, columns[1], "K-Startup", url,
                                field(r"시작일자 (\d{4}-\d\d-\d\d)", columns[3]),
                                field(r"마감일자 (\d{4}-\d\d-\d\d)", columns[4]), officialUrl=url)
                if not reason(x):
                    detail = clean(fetch(url))
                    period = re.search(r"신청기간 (\d{4}\.\d\d\.\d\d)\(.\) (\d\d:\d\d) ~ (\d{4}\.\d\d\.\d\d)\(.\) (\d\d:\d\d)", detail)
                    target = field(r"신청대상 (.{2,300}?) (?:제외대상|신청 시 요청)", detail)
                    if target:
                        x["eligibility"] = target
                    set_reward(x, detail)
                    if period and target and period[3].replace(".", "-") == x["deadline"]:
                        x["startAt"] = period[1].replace(".", "-") + "T" + period[2]
                        x["deadlineAt"] = x["deadline"] + "T" + period[4]
                        x["evidence"] = [period[0], target[:36]]
                yield x
        if f"fn_egov_link_page({page + 1})" not in body:
            break


def bizinfo():
    base = "https://www.bizinfo.go.kr/sii/siia/"
    body = fetch(base + "selectSIIA200View.do?rows=100&schEndAt=N")
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S):
        key = field(r"pblancId=(PBLN_\d+)", row)
        columns = [clean(s) for s in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if key and len(columns) >= 6 and COMPETITION.search(columns[2]):
            dates = re.findall(r"\d{4}-\d\d-\d\d", columns[3])
            if len(dates) == 2:
                yield candidate("bizinfo-" + key, columns[2], columns[4], "기업마당",
                                base + "selectSIIA200Detail.do?pblancId=" + key, *dates)


def dcamp():
    for url, row in re.findall(r'<a [^>]*href="(https://dcamp.kr/program/[^"]+)"[^>]*>(.*?)</a>', fetch("https://dcamp.kr/"), re.S):
        dates = re.search(r"(\d{4}-\d\d-\d\d) ~ (\d{4}-\d\d-\d\d)", clean(row))
        title = field(r'alt="([^"]+)"', row)
        if dates and title and re.search(r"배치|데모데이|d\.day|투자", title, re.I):
            yield candidate("dcamp-" + url.split("/")[-1] + "-" + dates[1], title, "디캠프", "D.CAMP", url,
                            *dates.groups(), officialUrl=url, fields=["창업"])


def theteams():
    host = "https://www.theteams.kr"
    body = fetch(host + "/activities/contest")
    for row in body.split('class="thumbnail card_recruit"')[1:]:
        key = field(r'href="/activities/page/(\d+)/lc"', row)
        title = field(r'<h4 class="ellipsis-2 prime_section_title">(.*?)</h4>', row)
        org = field(r'class="t_activi_company">(.*?)</div>', row)
        end = field(r'class="category">~ (\d\d\.\d\d\.\d\d)', row)
        if key and end and COMPETITION.search(title):
            yield candidate("theteams-" + key, title, org, "더팀스", host + f"/activities/page/{key}/lc",
                            None, "20" + end.replace(".", "-"), aliases=["linkareer-" + key])


def explicit_deadline(body):
    """Ignore the event date, submission deadline and leaderboard deadline."""
    m = re.search(r"(?:참가\s*신청|참가\s*접수|참가\s*등록|신청|접수)\s*(?:기간|마감)\s*[:：]?\s*"
                  r"(?:\d{4}[./-]\s*\d{1,2}[./-]\s*\d{1,2}[^~]{0,24}~\s*)?"
                  r"~?\s*(20\d\d)[./-]\s*(\d{1,2})[./-]\s*(\d{1,2})(?!\d)", body)
    if not m or ("기간" in m[0] and "~" not in m[0]):
        return None
    return dt.date(*map(int, m.groups())).isoformat()


def ku_info():
    base = "https://info.korea.ac.kr/info/board/"
    for board in ("news.do", "notice_under.do"):
        body = fetch(base + board)
        for key, raw in re.findall(r'<a class="article-title [^"]*" href="\?mode=view&amp;articleNo=(\d+)[^"]*">(.*?)</a>', body, re.S):
            title = clean(raw)
            if COMPETITION.search(title):
                url = base + board + "?mode=view&articleNo=" + key
                yield candidate("kuinfo-" + key, title, "", "고려대 정보대학", url, None,
                                explicit_deadline(clean(fetch(url))))


def dacon():
    host = "https://dacon.io"
    body = fetch(host + "/competitions")
    for key, row in re.findall(r'<a href="/competitions/official/(\d+)/overview/"[^>]*>(.*?)</a>', body, re.S):
        status = field(r'class="dday"[^>]*>(.*?)</div>', row)
        if not status or re.search("마감|종료|연습", status):
            continue
        title = field(r'class="name ellipsis"[^>]*>(.*?)</p>', row)
        if title:
            url = f"{host}/competitions/official/{key}/overview/description"
            detail = clean(fetch(url))
            yield candidate("dacon-" + key, title, field(r"주최\s*[:：]\s*(.{2,40}?) 주관", detail),
                            "DACON", url, None, explicit_deadline(detail), officialUrl=url, fields=["AI"])


def collect(now):
    sources = {"Dev Event": dev_event, "위비티(Wevity)": wevity, "콘테스트코리아": lambda: contestkorea(now),
               "해커블": hackable, "고려대 창업종합포털": ku_startup, "K-Startup": k_startup,
               "기업마당": bizinfo, "D.CAMP": dcamp, "더팀스": theteams,
               "고려대 정보대학": ku_info, "DACON": dacon}
    failed = set()

    def run(pair):
        name, reader = pair
        items = []
        try:
            items.extend(reader())
        except Exception as exc:
            print(f"  - {name} 확인 필요 ({type(exc).__name__})")
            failed.add(name)
        print(f"  - {name} 후보 {len(items)}건")
        return items

    with ThreadPoolExecutor(max_workers=5) as pool:
        return [item for group in pool.map(run, sources.items()) for item in group], failed
