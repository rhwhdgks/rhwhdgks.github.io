import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import contest_sources as sources, contests, crawler


NOW = dt.datetime(2026, 12, 18, 12, tzinfo=contests.KST)


def listing(key="a", title="금융 AI 해커톤", **values):
    return {**sources.candidate(key, title, "키움증권", "목록", "https://example.org/list", None, "2027-01-01"), **values}


class ContestRules(unittest.TestCase):
    def test_fields(self):
        for title, tag in [("창업 아이디어 공모전", "창업"), ("BM 기획 공모전", "기획"),
                           ("AI 모델 개발", "AI"), ("모의 투자대회", "투자대회"),
                           ("게임개발 공모전", "해커톤·SW 개발"), ("데이터 분석 경진대회", "데이터"),
                           ("핀테크 공모전", "금융"), ("SW 개발", "해커톤·SW 개발"),
                           ("영상 분석 AI 경진대회", "AI")]:
            with self.subTest(title=title):
                self.assertIsNone(contests.reason(listing(title=title)))
                self.assertIn(tag, contests.fields(title))
        self.assertNotIn("금융", contests.fields("Quantum Bridge Hackathon"))
        self.assertNotIn("투자대회", contests.fields("IR 피칭 데모데이"))
        self.assertNotIn("AI", contests.fields("게임 AI디어 어워즈"))
        self.assertEqual(contests.fields("FIRST FAIR"), [])

    def test_exclusions(self):
        for word in ("음악", "숏폼", "영상", "디지털 아트", "포스터", "마케팅", "CM송", "홍보", "작곡", "광고", "웹드라마"):
            self.assertEqual(contests.reason(listing(title=f"AI {word} 공모전")), "제외 분야")
        for key in ("sourceUrl", "officialUrl", "applicationUrl"):
            self.assertEqual(contests.reason(listing(**{key: "https://event.devpost.com/"})), "제외 출처")
        self.assertIsNone(contests.link("javascript:alert(0)"))
        self.assertIsNone(contests.link("https://accounts.google.com/signin"))
        self.assertEqual(contests.reason(listing(eligibility="중학생, 고등학생")), "대상 외")
        self.assertIsNone(contests.reason(listing(eligibility="청소년, 대학생")))

    def test_competition_requires_both_field_and_benefit_or_host(self):
        for title, host in [
            ("DB보험금융공모전", "DB김준기문화재단"), ("AI 트레이딩 에이전트 해커톤", "키움증권"),
            ("월간 해커톤", "데이콘(주)"), ("AI 연구 경진대회", "과학기술정보통신부 · 학교"),
            ("실전투자대회", "한국거래소"), ("데이터 분석 경진대회", "삼성전자"),
        ]:
            with self.subTest(title=title):
                row, = contests.prepare([listing(title=title, organization=host)], [], NOW, None)[0]
                self.assertEqual(row["contestHighlights"], ["주요 기관 주최"])
                self.assertEqual(row["verification"], "확인 필요")
        for title in ("대표축제 아이디어 공모전", "금융 정책 아이디어 공모전", "지역 AI 아이디어 경진대회",
                      "스타트업 피칭 대회", "투자유치 IR 경진대회", "AI 숏폼 챌린지", "AI 창작 등단전",
                      "창업 경진대회", "금융 홍보 공모전", "[키움증권] 동아리 아이디어 공모전"):
            with self.subTest(title=title):
                self.assertEqual(contests.prepare([listing(title=title, reward="총상금 1억 원")], [], NOW, None)[0], [])

    def test_non_cash_small_prizes_and_negative_benefits_do_not_qualify(self):
        for reward in ("", "크레딧 2,000만 원", "총상금 999만원", "대상 299만 원", "대상 300만원 상당 상품권",
                       "총상금 2,000만 원 (전액 클라우드 크레딧)", "총상금 5천만원~3백만원", "창업지원금 2억원",
                       "멘토링, 수료증", "가산점 없는 모의 면접", "채용 우대 없음", "채용 혜택 미정", "인턴 경험 우대"):
            with self.subTest(reward=reward):
                item = listing(organization="데이콘 이용자 모임", reward=reward)
                self.assertEqual(contests.prepare([item], [], NOW, None)[0], [])

    def test_prize_and_recruiting_thresholds(self):
        for reward in ("총 상금 1,000만 원", "상금 총 10,000,000원", "총상금 1천만원", "1등 상금 300만원",
                       "대상(1팀) : 300만 원", "대상 3백만 원", "총상금 1억원"):
            with self.subTest(reward=reward):
                item = listing(organization="개발자 모임", reward=reward)
                row, = contests.prepare([item], [], NOW, None)[0]
                self.assertEqual(row["contestHighlights"], [reward])
        item = listing(organization="기술기업", reward="총상금 1,000만 원", rewardNeedsReview=True)
        row, = contests.prepare([item], [], NOW, None)[0]
        self.assertEqual(row["contestHighlights"], ["상금 재확인"])
        for reward in ("우수자 인턴 기회", "입사 지원 시 가산점", "서류전형 면제", "채용 전형 참여 기회",
                       "수상자 채용 연계", "입사지원 시 우대"):
            item = listing(organization="기술기업", reward=reward)
            row, = contests.prepare([item], [], NOW, None)[0]
            self.assertEqual(row["contestHighlights"], ["채용 혜택"])

    def test_ineligible_companies_and_indirect_devpost_excluded_across_sources(self):
        other = listing("b")
        for restricted in (listing(studentEligible=False), listing(eligibility="업력 7년 이내 창업기업"),
                           listing(eligibility="사업자등록 필수, 개인 참가 불가"), listing(eligibility="고등학생"),
                           listing(applicationUrl="https://event.devpost.com/")):
            with self.subTest(restricted=restricted):
                self.assertEqual(contests.prepare([other, restricted], [], NOW, None)[0], [])
        x = listing(eligibility="대학생, 예비창업자 및 창업기업")
        self.assertEqual(len(contests.prepare([x], [], NOW, None)[0]), 1)

    def test_combined_notice_linking_to_first_track(self):
        url = "https://example.org/competition/123"
        a = listing("devevent-3691", "[Track 1] AI 연구 경진대회", officialUrl=url)
        b = listing("devevent-3692", "[Track 2] AI 연구 경진대회", officialUrl=url)
        combined = listing("hackable-1766", "AI 연구 경진대회", applicationUrl=url)
        for rows in ([combined, a, b], [a, b, combined]):
            result, _ = contests.prepare(rows, [], NOW, None)
            self.assertCountEqual([x["id"] for x in result], [a["id"], b["id"]])

    def test_live_sources_extract_short_reward_evidence(self):
        info = dict(id="demo", title="게임개발 공모전", recruitCloseAt=1826377199999,
                    detailText={"text": "소개 내용 · 총 상금 4,000만 원. 수상자 입사 지원 시 가산점 부여"})
        x = sources.linkareer(info)
        self.assertEqual(x["reward"], "총 상금 4,000만 원 · 입사 지원 시 가산점")
        listing_page = '<a href="/project/ai/123-hack">게임개발 공모전</a>'
        detail = ('팀빌딩 클립 게임개발 공모전 예시 | 접수기간 : 2026.12.12 ~ 2027.01.01 '
                  '참가 대상 대학생 상금·혜택 총 1,000만 원 참가비 무료 '
                  '<a href="https://event.devpost.com/">공식 페이지에서 신청하기</a>')
        with patch.object(sources, "fetch", side_effect=[listing_page, detail]):
            entry, = sources.hackable()
        self.assertEqual(entry["reward"], "총상금 1,000만 원")
        self.assertEqual(entry["eligibility"], "대학생")
        self.assertEqual(contests.reason(entry), "제외 출처")

    def test_selection_runs_after_merge_and_saves_rejection_reason(self):
        a = listing(organization="개발 모임", officialUrl="https://example.org/contest")
        b = listing("b", organization="개발 모임", reward="총상금 1천만원")
        row, = contests.prepare([a, b], [], NOW, None)[0]
        self.assertEqual(row["contestHighlights"], ["총상금 1천만원"])
        b["reward"] = "총상금 140만원"
        rows, rejected = contests.prepare([a, b], [], NOW, None)
        self.assertEqual(rows, [])
        self.assertEqual(rejected["a"], rejected["b"])

    def test_kst_precision(self):
        self.assertEqual(contests.kst("2027-01-04T24:00+08:00"), "2027-01-05T01:00:00+09:00")
        self.assertEqual(contests.kst("2026-12-31T19:00:00Z"), "2027-01-01T04:00:00+09:00")
        self.assertEqual(contests.kst("2027-01-01"), "2027-01-01")
        self.assertTrue(contests.closed(listing(deadlineAt=NOW.isoformat()), NOW))
        self.assertFalse(contests.closed(listing(deadline="2026-12-18"), NOW))

    def test_expired_detail_cannot_reappear_as_date_only(self):
        xs = [listing(deadlineAt=NOW.isoformat(), aliases=["b"]), listing("b", deadline="2026-12-18")]
        self.assertEqual(contests.prepare(xs, [], NOW, None)[0], [])

    def test_review_requires_evidence(self):
        x = listing(officialUrl="https://example.org/notice", eligibility="학생",
                    evidence=["1월 1일 마감", "학생 대상"], verification="원문 확인")
        for body, status in [("1월 1일 마감 · 학생 대상", "원문 확인"), ("내용 변경 · 학생 대상", "확인 필요")]:
            result = contests.prepare([x], [], NOW, lambda url: body)[0][0]
            self.assertEqual(result["verification"], status)
            self.assertIsNone(result["startDate"])

    def test_deduplication_preserves_id_and_independent_tracks(self):
        a = listing("a", "제1회 금융 데이터 AI 해커톤")
        b = listing("b", "제1회 금융 데이터 AI Hackathon", deadlineAt="2027-01-01T16:00+09:00")
        items = contests.prepare([a, b], [a], NOW, None)[0]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "a")
        self.assertEqual(items[0]["aliases"], ["b"])
        self.assertIsNotNone(items[0]["deadlineAt"])
        self.assertIsNone(items[0]["firstSeen"])
        self.assertFalse(contests.same_event(listing("1", "[Track 1] AI Challenge Korea"),
                                             listing("2", "[Track 2] AI Challenge Korea")))

    def test_previous_aliases_with_conflicting_deadlines(self):
        previous = [listing("a", aliases=["b", "c"], firstSeen="2026-12-10")]
        directory = listing("a", deadline="2027-01-08")
        official = listing("b", deadlineAt="2027-01-10T23:59+09:00", aliases=["d"],
                           officialUrl="https://example.org/notice", eligibility="학생",
                           evidence=["1월 10일 마감", "학생 대상"])
        for candidates in ([directory, official], [official, directory], [listing("c"), official]):
            with self.subTest(ids=[x["id"] for x in candidates]):
                items, _ = contests.prepare(candidates, previous, NOW, lambda url: "1월 10일 마감 · 학생 대상")
                self.assertEqual(len(items), 1)
                self.assertEqual(items[0]["id"], "a")
                self.assertEqual(items[0]["aliases"], ["b", "c", "d"])
                self.assertEqual(items[0]["firstSeen"], "2026-12-10")
                self.assertEqual(items[0]["deadlineAt"], "2027-01-10T23:59:00+09:00")
                self.assertEqual(items[0]["verification"], "원문 확인")
        # 과거에 같은 대회로 확인된 적이 없는 동명 모집은 마감이 다르면 분리한다.
        self.assertEqual(len(contests.prepare([directory, listing("b")], [], NOW, None)[0]), 2)

    def test_previous_aliases_linked_by_a_new_source(self):
        previous = [listing("a", aliases=["b"], firstSeen="2026-12-13"),
                    listing("c", aliases=["d"], firstSeen="2026-12-10")]
        candidates = [listing("a"), listing("c", deadline="2027-01-08"),
                      listing("e", aliases=["b", "d"], deadline="2027-01-10")]
        items, _ = contests.prepare(candidates, previous, NOW, None)
        self.assertEqual(len(items), 1)
        self.assertCountEqual(contests.identities(items[0]), ["a", "b", "c", "d", "e"])
        self.assertEqual(items[0]["firstSeen"], "2026-12-10")

    def test_closed_deadline_covers_previous_aliases(self):
        previous = [listing("a", aliases=["b"])]
        candidates = [listing("a", deadlineAt=NOW.isoformat()), listing("b")]
        self.assertEqual(contests.prepare(candidates, previous, NOW, None)[0], [])
        dated = listing("a", deadline="2026-12-17", aliases=["b"], evidence=["12월 17일 마감", "학생 대상"])
        self.assertEqual(contests.prepare([dated, listing("b")], [], NOW, None)[0], [])

    def test_registration_not_event_date(self):
        self.assertIsNone(sources.explicit_deadline("대회 종료 2027.01.17"))
        self.assertIsNone(sources.explicit_deadline("신청 기간 2026.12.10"))
        self.assertEqual(sources.explicit_deadline("접수 기간 2026.12.10 ~ 2027.01.05"), "2027-01-05")
        event = dict(id=1, event_time_type="DATE", title="AI 해커톤", tags=[])
        page = {"props": {"pageProps": {"fallbackData": [{"dev_event": [event]}]}}}
        with patch.object(sources, "fetch", return_value='<script id="__NEXT_DATA__">' + json.dumps(page) + '</script>'):
            self.assertEqual(list(sources.dev_event()), [])

    def test_kstartup_deadline_with_separate_exclusions(self):
        page = ('<div class="middle"><a onclick="go_view(1)"><p class="tit">핀테크 경진대회</p></a>'
                '<span class="list">전국</span><span class="list">금융위원회</span><span class="list">대학생</span>'
                '<span class="list">시작일자 2026-12-14</span><span class="list">마감일자 2027-01-10</span></div>')
        detail = ("신청기간 2026.12.14(월) 11:00 ~ 2027.01.10(일) 23:59 까지 "
                  "신청대상 대학생 및 휴학생 제외대상 직장인 신청 시 요청하는 정보")
        with patch.object(sources, "fetch", side_effect=[page, detail]):
            candidates = list(sources.k_startup())
        item, = contests.prepare(candidates, [], NOW, lambda url: detail)[0]
        self.assertEqual(item["eligibility"], "대학생 및 휴학생")
        self.assertEqual(item["deadlineAt"], "2027-01-10T23:59:00+09:00")
        self.assertEqual(item["verification"], "원문 확인")

    def test_duplicate_guard_runs_before_writing_history(self):
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "public/data"
            data.mkdir(parents=True)
            path = data / "opportunities.json"
            before = json.dumps(dict(items=[listing()], updatedAt="09:00"))
            path.write_text(before)
            bad = [listing("a", aliases=["shared"]), listing("b", aliases=["shared"])]
            with patch.object(crawler, "__file__", str(Path(root) / "scripts/crawler.py")), \
                    patch.object(sources, "collect", return_value=([], set())), \
                    patch.object(crawler, "crawl_linkareer", return_value=[]), \
                    patch.object(contests, "prepare", return_value=(bad, {})):
                with self.assertRaisesRegex(RuntimeError, "shared"):
                    crawler.main(True)
            self.assertEqual(path.read_text(), before)
            self.assertFalse((Path(root) / "state").exists())

    def test_linkareer_detail(self):
        info = dict(id="demo", title="AI 공모전", organizationName="데이콘", recruitCloseAt=1826377199999,
                    detailText={"text": "숏폼 영상 콘텐츠 제작"})
        self.assertEqual(contests.reason(sources.linkareer(info)), "제외 분야")
        info.update(recruitCloseAt=None, detailText={"text": "신청 링크 추후 공개"})
        x = contests.prepare([sources.linkareer(info)], [], NOW, None)[0][0]
        self.assertTrue(x["applicationPending"])
        self.assertFalse(x["isAlwaysOpen"])

    def test_ledger_and_relisting(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            for day in [NOW, NOW + dt.timedelta(days=1)]:
                items, rejected = contests.prepare([listing(), listing("b", "AI 음악 공모전")], [], day, None)
                contests.save_report(directory, items, rejected, day)
                self.assertEqual(items[0]["firstSeen"], "2026-12-18")
            seen = json.loads((directory / "seen_contests.json").read_text())
            self.assertEqual(seen["b"]["status"], "제외 분야")
            self.assertNotIn("음악 공모전", (directory / "contest_report_20261219.md").read_text())

    def test_noon_keeps_jobs_and_marks_outage(self):
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "public/data"
            data.mkdir(parents=True)
            job = dict(id="job", organization="삼성전자", title="IT 인턴", category="intern", source="채용")
            old_job = dict(job, id="bank", organization="일반은행", category="kofia")
            old = listing(deadline="2099-01-01", checkedAt="2026-12-15T10:00:00+09:00")
            path = data / "opportunities.json"
            path.write_text(json.dumps(dict(items=[job, old_job, old], updatedAt="09:00")))
            with patch.object(crawler, "__file__", str(Path(root) / "scripts/crawler.py")), \
                    patch.object(sources, "collect", return_value=([], {"목록"})), \
                    patch.object(crawler, "crawl_linkareer", return_value=[]):
                crawler.main(True)
            result = json.loads(path.read_text())
            self.assertEqual(result["updatedAt"], "09:00")
            self.assertIn(job, result["items"])
            self.assertNotIn(old_job, result["items"])
            carry = next(x for x in result["items"] if x["id"] == "a")
            self.assertTrue(carry["stale"])
            self.assertEqual(carry["checkedAt"], old["checkedAt"])
