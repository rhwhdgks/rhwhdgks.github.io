# CareerRadar

IT·금융 직무의 신입·인턴 채용, 해커톤, 공모전, 대외활동 공고를 자동으로 모아 보여주는 정적 사이트입니다. GitHub Actions가 09시·14시·20시(KST)에 전체 공고를, 정오에는 공모전·해커톤만 수집해 GitHub Pages에 배포합니다.

사이트: https://rhwhdgks.github.io

## 화면

- 공고 탐색: 분야 탭(인턴·신입 채용, 공모전·해커톤, 금융권 채용, 대외활동·부트캠프), 출처 필터, 키워드 검색, 마감 임박순·최신순 정렬, D-Day 표시. 금융권 탭은 증권·운용 / 은행 / 금융공기업 / 금융IT·데이터로 세분
- 진행 현황: 준비·작성중 / 지원·제출완료 / 진행·참여중 단계별 관리
- 캘린더: 마감일 기준 월별 보기
- 자소서·면접: 프로젝트별 소개, 지원서 경험란, 예상 질문
- 북마크·숨김: 브라우저 `localStorage`에 저장 (로그인 없음)

## [공모전 · 해커톤](https://rhwhdgks.github.io/#contests)

- AI, 창업, 기획, 금융, 투자대회, 해커톤·SW 개발 중 여러 분야를 한 공고에 표시할 수 있습니다. 영상·음악·포스터 등 제작과 단순 홍보·마케팅, Devpost, 명시적으로 대상이 맞지 않는 공고는 제외합니다. 재학 필터를 끄면 기업 대상 프로그램도 볼 수 있습니다.
- 기본 정렬은 접수 마감순입니다. KST 시각이 있는 공고는 마감 순간, 날짜만 있으면 다음 날 0시에 목록에서 사라집니다. 오늘 신규·접수 예정·검증 상태로 좁혀 볼 수 있습니다. 처음 본 날은 기존 공고 및 장부를 기준으로 계산합니다.
- **원문 확인**은 주최 측 페이지에서 일정·자격 근거를 재확인한 공고입니다. 목록에만 있거나 근거를 다시 확인하지 못하면 **확인 필요**로 표시합니다. 사이트별 수집 범위와 자동 분류에는 한계가 있습니다. 신청 전 원문을 확인하세요.
- [수집기](scripts/contest_sources.py)와 링커리어가 읽는 공개 목록 외에, 하단의 공모전 사이트 바로가기에서 DAKER, 씽굿, Luma, 이벤터스, KoreaHackathons, Kaggle, 벤처스퀘어, 고려대 기술사업화·연구포탈 등도 직접 확인할 수 있습니다.
- 직접 검토한 공고는 [manual.json](public/data/manual.json)에 원문 URL, 근거, 일정, 자격과 함께 보완합니다. 시각은 UTC 오프셋을 포함한 ISO 8601, 날짜만 확인한 경우 YYYY-MM-DD를 사용합니다. 신청 링크를 기다리는 경우 `applicationPending`을 지정합니다. 외부 신청이나 알림 전송은 하지 않습니다.
- `state/seen_contests.json`과 `state/contest_report_YYYYMMDD.md`는 배포에서 제외합니다. GitHub Actions는 장부만 캐시하고, 캐시가 없으면 기존 공개 데이터로 최초 발견일을 이어갑니다. 날짜별 보고서는 로컬 실행 시 보관됩니다.

## 수집 출처

수집기는 [scripts/crawler.py](scripts/crawler.py)이고 결과는 `public/data/opportunities.json`에 저장됩니다. 공개 목록·공고 상세 페이지와 API를 읽습니다.

| 구분 | 출처 | 기준 |
|---|---|---|
| 금융권 | 금융투자협회(KOFIA) 회원사 채용안내 | 증권·운용·금융IT 신입·인턴. 목록 응답이 잘려 와서 최신 글 번호부터 상세 페이지를 역순 조회. GitHub 서버에서는 접속이 막혀 로컬 PC에서 수집(아래 참고) |
| 금융권 | 은행 11곳, 증권사 8곳 채용사이트 (recruiter.co.kr) | 접수 중인 신입·인턴 |
| 금융권 | ALIO 공공기관 채용정보 | 국책은행, 금융공기업 |
| 금융권 | 토스 채용 | 개발 직무는 인턴·신입 탭, 토스뱅크·토스증권·Treasury·리스크 직무는 금융권 탭 |
| 대기업 IT | 네이버, 카카오, 라인, 당근·쿠팡(Greenhouse API) | 국내 신입·인턴·주니어. 인턴은 디자인·마케팅 제외, 그 외는 개발·데이터 직무만 |
| 그룹사 | 삼성, LG, KT, CJ, 넷마블, 두산, 현대모비스 | 신입·인턴 중 개발·데이터 직무와 IT 계열사 공채 |
| 그룹사 | recruiter.co.kr 사용 계열사 약 40곳 (HD현대, GS, LS, LX, DL이앤씨, S-OIL, 한국타이어, 현대글로비스, KT&G, 대한항공, LIG D&A, 안랩, 셀트리온, 효성 등) | 같은 기준. 금융 계열사 신입 공채는 금융권 탭 |
| 그룹사 | 그리팅(greetinghr) 사용 기업 (현대오토에버, 카카오페이, 카카오모빌리티, 11번가, SSG.COM, 무신사, 컬리, 야놀자, 여기어때, 하이브, 한컴) | 같은 기준 |
| 채용 플랫폼 | 사람인 Open API | IT개발·데이터, 금융·보험 직무 신입·인턴·경력무관. `SARAMIN_ACCESS_KEY`가 있을 때만, 회당 150건 이내 |
| 채용 플랫폼 | 점핏 | IT 신입·인턴 개발자 공고와 기술스택 |
| 채용 플랫폼 | 링커리어 | IT·금융 인턴·신입, AI·데이터·금융 공모전·대외활동 |
| 공모전 | 위비티, 콘테스트코리아, 더팀스, Dev Event, 해커블, DACON | 목록과 상세의 접수 일자, 대상, 관련 링크. 대회 종료일만 있는 경우 제외 |
| 창업·투자 | K-Startup, 기업마당, D.CAMP | 경진대회, 투자유치·피칭 및 배치 프로그램 |
| 대학 | 고려대 정보대학, 크림슨창업지원단 | 공지와 프로그램 중 접수 기한이 있는 대회 |
| 직접 추가 | `public/data/manual.json` | 원문에서 검토한 공고를 수집 결과와 병합 |

공통으로 계약직, 외국인·석박사 전형, 인재풀 등록, 생산·현장직, 창구·상담 직무는 제외합니다.

수집하지 않는 곳

| 사이트 | 이유 |
|---|---|
| SK | 세션 필요 |
| 현대차, 기아, 현대캐피탈 | 접속 대기열 |
| 한화 | 관리 서버 API |
| 롯데 | 봇 차단 |
| 포스코 | robots.txt 전체 금지 |
| 넥슨, NC, 크래프톤, 원티드 | 403 |
| 우아한형제들 | robots.txt가 목록 API 금지 |
| 자소설닷컴 | 이용약관상 자동 수집·재배포 금지. 상단 바로가기에 채용달력 링크만 둠 |

## 로컬 실행

```bash
npm install
npm run crawl   # public/data/opportunities.json 갱신
python3 scripts/crawler.py --contests-only  # 기존 채용 데이터를 유지하고 공모전만 갱신
python3 -m unittest discover -s tests
npm run dev
```

## 배포

`.github/workflows/deploy.yml`이 일정(전체 세 번, 공모전 추가 한 번)과 `main` 푸시 때마다 수집 → 빌드 → GitHub Pages 배포를 실행하고, 갱신된 데이터를 커밋합니다. 처음 설정할 때는 저장소 Settings → Pages → Source를 `GitHub Actions`로 바꿉니다.

KOFIA는 2026-11-27부터 GitHub Actions 서버에서 접속이 되지 않아, 국내 회선 PC에서 하루 세 번(08:30·13:30·19:30 KST) KOFIA만 수집해 `public/data/kofia.json`을 푸시하고 자동 수집은 이 파일을 읽습니다(`KOFIA_FROM_FILE=1`). PC 설정:

```bash
mkdir -p ~/.local/share/careerradar ~/.config/systemd/user
cp scripts/run_kofia_local.sh ~/.local/share/careerradar/
cp deploy/systemd/careerradar-kofia.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now careerradar-kofia.timer
```

수동 실행은 `systemctl --user start careerradar-kofia.service`, 기록은 `journalctl --user -u careerradar-kofia.service`로 봅니다. 스크립트는 전용 클론(`~/.local/share/careerradar/kofia-runner`)에서만 작업합니다.

사람인 공고를 받으려면 [사람인 Open API](https://oapi.saramin.co.kr)에서 access-key를 발급받아 저장소 Secret `SARAMIN_ACCESS_KEY`로 등록합니다 (`gh secret set SARAMIN_ACCESS_KEY`).

## 기술

React, TypeScript, Vite, Tailwind CSS, Python(표준 라이브러리 수집기), GitHub Actions, GitHub Pages
