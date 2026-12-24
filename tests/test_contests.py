import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import contest_sources as sources, contests, crawler


NOW = dt.datetime(2026, 12, 18, 12, tzinfo=contests.KST)


def listing(key="a", title="금융 AI 해커톤", **values):
    return {**sources.candidate(key, title, "주최사", "목록", "https://example.org/list", None, "2027-01-01"), **values}


class ContestRules(unittest.TestCase):
    def test_fields(self):
        for title, tag in [("창업 아이디어 공모전", "창업"), ("BM 기획 공모전", "기획"),
                           ("AI 모델 개발", "AI"), ("IR 피칭 데모데이", "투자대회"),
                           ("핀테크 공모전", "금융"), ("SW 개발", "해커톤·SW 개발"),
                           ("영상 분석 AI 경진대회", "AI")]:
            with self.subTest(title=title):
                self.assertIsNone(contests.reason(listing(title=title)))
                self.assertIn(tag, contests.fields(title))
        self.assertNotIn("금융", contests.fields("Quantum Bridge Hackathon"))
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
        page = ('<div class="middle"><a onclick="go_view(1)"><p class="tit">창업경진대회</p></a>'
                '<span class="list">전국</span><span class="list">주최사</span><span class="list">대학생</span>'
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
        info = dict(id="demo", title="AI 공모전", recruitCloseAt=1826377199999,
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
