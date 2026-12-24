import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import contest_sources, contests, crawler, job_scope


def job(org, title, **more):
    return {"id": org + title, "title": title, "category": "intern", "organization": org,
            "source": "테스트", "tags": [], **more}


class JobScope(unittest.TestCase):
    def test_employer_not_client_or_similar_name(self):
        for employer in ("㈜삼성전자", "SK ON", "현대오토에버", "LG CNS", "NAVER LABS", "카카오",
                         "라인플러스", "우아한형제들", "쿠팡", "당근마켓", "비바리퍼블리카", "NAVER Cloud Corp."):
            with self.subTest(employer=employer):
                self.assertEqual(job_scope.in_scope(job(employer, "데이터 분석 인턴"))["category"], "intern")
        for employer in ("네이버 협력사", "삼성전자서비스 협력점", "스타트업", "토스뱅크", "미래에셋자산운용",
                         "삼성선물", "에프앤가이드", "한국증권금융", "한국은행", "신한캐피탈", ""):
            with self.subTest(employer=employer):
                self.assertIsNone(job_scope.in_scope(job(employer, "[삼성전자] 네이버·증권사 시스템 개발자 신입")))

    def test_corporate_roles_and_general_recruitment(self):
        for title in ("2027년 상반기 신입사원 공개채용", "직무 통합 공채", "AI Engineer Internship",
                      "재무 인턴", "백엔드 개발자 신입/경력", "Data Analyst (Junior)", "채용연계형 금융 IT 인턴"):
            with self.subTest(title=title):
                self.assertIsNotNone(job_scope.in_scope(job("삼성전자", title)))
        for title in ("생산직 신입 공채", "브랜드 마케팅 인턴", "UI 디자이너 신입", "AI 개발 경력직",
                      "데이터 엔지니어 경력 5년 이상", "AI 석사 신입", "Internal Audit", "AI 아카데미 교육생 모집",
                      "인사팀 채용", "물류센터 인턴", "출동 보안직 신입", "쇼핑몰 매장관리 공채",
                      "식품 QA 신입", "금융 클라우드 B2B 마케팅 인턴", "채용브랜딩 HR AX 인턴"):
            with self.subTest(title=title):
                self.assertIsNone(job_scope.in_scope(job("삼성전자", title)))
        self.assertIsNotNone(job_scope.in_scope(job("현대자동차", "신입사원 수시채용", jobFields=["IT/데이터"])))
        self.assertEqual(job_scope.in_scope(job("토스", "Treasury Manager (Junior)", category="kofia"))["category"], "intern")
        self.assertIsNone(job_scope.in_scope(job("네이버클라우드 주식회사", "[NAVER CLOUD] 인사 인턴")))

    def test_brokerage_headquarters_across_departments(self):
        for company in ("부국증권", "메리츠증권(주)", "토스증권", "NH투자증권", "Example Securities Korea"):
            for title in ("인사팀 신입", "준법감시부 인턴", "IB 본부 신입/경력", "IT 인턴", "리서치센터 RA 채용",
                          "법인영업부 인턴", "채권결제 주니어", "채용전환형 신입"):
                with self.subTest(company=company, title=title):
                    self.assertEqual(job_scope.in_scope(job(company, title))["category"], "kofia")
        for title in ("강남지점 신입", "PB 인턴", "창구 직원 신입", "고객센터 인턴", "영업점 신입 공채",
                      "부산금융센터업무팀 신입", "채권운용 경력직", "리서치센터 인턴 (마감)"):
            with self.subTest(title=title):
                self.assertIsNone(job_scope.in_scope(job("키움증권", title)))

    def test_kofia_and_linkareer_selection(self):
        self.assertTrue(crawler.is_valid_kofia_posting("[갑증권] 회계팀 인턴", ""))
        self.assertFalse(crawler.is_valid_kofia_posting("[갑증권] PB 인턴", ""))
        self.assertFalse(crawler.is_valid_kofia_posting("[갑증권] 리서치센터 RA", "RA AS(아르바이트) 모집"))
        def sample(query, page, size):
            if page > 1:
                return []
            if 'activityTypeID: "1"' in query:
                return [{"id": 1, "title": "AI 동아리"}, {"id": 2, "title": "대학생 금융 해커톤"}]
            if 'jobTypes: [NEW]' in query:
                return [{"id": 3, "title": "신입사원 공채", "organizationName": "삼성전자", "jobTypes": ["NEW"]},
                        {"id": 4, "title": "인사팀 신입", "organizationName": "서울증권", "jobTypes": ["NEW"]},
                        {"id": 5, "title": "신입 채용", "organizationName": "서울은행", "jobTypes": ["NEW"]}]
            return []
        with patch.object(crawler, "_linkareer_query", side_effect=sample):
            rows = crawler.crawl_linkareer()
        self.assertEqual({i["id"] for i in rows}, {"linkareer-2", "linkareer-3", "linkareer-4"})

    def test_full_refresh_reclassifies_before_deduplication(self):
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "public/data"
            data.mkdir(parents=True)
            bank = job("한국은행", "IT 인턴", category="kofia")
            securities = job("토스증권", "본사 회계팀 신입")
            corporate = job("카카오", "데이터 엔지니어 인턴", category="kofia")
            expired = job("삼성전자", "AI 인턴", deadline="2020-01-01")
            (data / "kofia.json").write_text(json.dumps(dict(items=[bank, securities])))
            with patch.dict(crawler.os.environ, KOFIA_FROM_FILE="1"), \
                    patch.object(crawler, "__file__", str(Path(root) / "scripts/crawler.py")), \
                    patch.object(crawler, "crawl_banks", return_value=[]), \
                    patch.object(crawler, "crawl_bigtech", return_value=[corporate, expired]), \
                    patch.object(crawler, "crawl_jumpit", return_value=[job("기타기업", "AI 인턴")]), \
                    patch.object(crawler, "crawl_saramin", return_value=[]), \
                    patch.object(contest_sources, "collect", return_value=([], set())), \
                    patch.object(crawler, "crawl_linkareer", return_value=[job("네이버", "AI 인턴", category="activity")]):
                crawler.main()
            payload = json.loads((data / "opportunities.json").read_text())
            self.assertEqual({x["organization"]: x["category"] for x in payload["items"]},
                             {"카카오": "intern", "토스증권": "kofia"})
            self.assertEqual(payload["totalCount"], 2)
            self.assertEqual(payload["sourceCounts"], {"테스트": 2})

    def test_contest_only_excludes_noncompetitive_programs(self):
        rows = [contest_sources.candidate(str(i), title, "기관", "출처", "https://example.org", None, "2099-01-01")
                for i, title in enumerate(["창업 경진대회", "대학생 AI 해커톤", "금융 아이디어 공모전",
                                           "창업기업 투자유치 지원사업", "디캠프 배치 11기", "AI 창업 포럼 참가 공모"])]
        records, _ = contests.prepare(rows, [], dt.datetime.now(contests.KST), None)
        self.assertEqual({r["id"] for r in records}, {"0", "1", "2"})
