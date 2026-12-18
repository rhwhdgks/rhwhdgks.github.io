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

    def test_registration_not_event_date(self):
        self.assertIsNone(sources.explicit_deadline("대회 종료 2027.01.17"))
        self.assertIsNone(sources.explicit_deadline("신청 기간 2026.12.10"))
        self.assertEqual(sources.explicit_deadline("접수 기간 2026.12.10 ~ 2027.01.05"), "2027-01-05")
        event = dict(id=1, event_time_type="DATE", title="AI 해커톤", tags=[])
        page = {"props": {"pageProps": {"fallbackData": [{"dev_event": [event]}]}}}
        with patch.object(sources, "fetch", return_value='<script id="__NEXT_DATA__">' + json.dumps(page) + '</script>'):
            self.assertEqual(list(sources.dev_event()), [])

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
            job = dict(id="job", title="인턴", category="intern", source="채용")
            old = listing(deadline="2099-01-01", checkedAt="2026-12-15T10:00:00+09:00")
            path = data / "opportunities.json"
            path.write_text(json.dumps(dict(items=[job, old], updatedAt="09:00")))
            with patch.object(crawler, "__file__", str(Path(root) / "scripts/crawler.py")), \
                    patch.object(sources, "collect", return_value=([], {"목록"})), \
                    patch.object(crawler, "crawl_linkareer", return_value=[]):
                crawler.main(True)
            result = json.loads(path.read_text())
            self.assertEqual(result["updatedAt"], "09:00")
            self.assertIn(job, result["items"])
            carry = next(x for x in result["items"] if x["id"] == "a")
            self.assertTrue(carry["stale"])
            self.assertEqual(carry["checkedAt"], old["checkedAt"])
