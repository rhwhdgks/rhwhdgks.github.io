# CareerRadar

[CareerRadar](https://rhwhdgks.github.io)는 지원할 만한 인턴·신입 채용과 공모전·해커톤을 모아 보여줍니다. GitHub Actions가 09시·14시·20시(KST)에 전체 공고를, 정오에 공모전·해커톤을 갱신합니다.

## 채용 선별 기준

| 분야 | 포함하는 공고 |
|---|---|
| [대기업 · IT](https://rhwhdgks.github.io/#companies) | 주요 그룹 핵심 계열사와 IT 기업의 IT·데이터·금융 직무 및 직무 통합 공채 |
| [증권사](https://rhwhdgks.github.io/#securities) | 회사 규모와 관계없이 리서치·트레이딩·IB·IT·결제·경영지원 등 본사 직무 전반 |

- [기업 목록과 판정 규칙](scripts/job_scope.py)의 `EMPLOYERS`에서 삼성·SK·현대차·LG·포스코·한화·HD현대·롯데·GS·신세계·CJ·KT·두산·LS의 주요 계열사와 네이버·카카오·라인·쿠팡·배민·당근·토스 계열의 채용사명을 관리합니다. 관심 기업을 추가하려면 해당 그룹에 채용 사이트에 표시되는 한글·영문 회사명을 넣습니다.
- 채용사 기준으로 구분합니다. 예를 들어 토스 재무 직무는 대기업·IT, 토스증권 결제 직무는 증권사에 표시합니다. 은행·자산운용사·금융공기업과 협력사 공고는 제외합니다.
- 인턴, 신입, 신입·경력 동시 모집, 경력무관, 주니어 채용을 표시합니다. 지점·PB·창구·고객센터, 경력 전용, 아르바이트, 교육생·일반 대외활동은 제외합니다. 제목·직무 분류 등 공개된 정보에 기반해 선별하므로 세부 자격은 원문에서 확인하세요.
- 첫 화면에는 신입과 인턴이 모두 표시됩니다. 채용 구분, 키워드, 출처, 마감일로 좁혀 볼 수 있습니다. 캘린더에 같은 필터가 적용되며 과거 지원 기록과 직접 등록한 항목은 ‘내 지원’과 ‘내 진행 일정만 보기’에서 확인할 수 있습니다. 지원 기록·북마크·숨김 설정은 브라우저에 저장됩니다.

## [공모전 · 해커톤](https://rhwhdgks.github.io/#contests)

- 금융·투자, AI·데이터, SW 개발 분야의 대회에서 아래 세 조건 중 하나 이상을 만족하는 공고를 표시합니다. 목록과 상세 화면에 선별 이유가 표시됩니다. **채용 혜택만 보기**와 분야·검증 상태 필터를 함께 쓸 수 있습니다.
  - **주요 기관 주최** — 증권사, 주요 그룹·IT 기업, 지정 금융기관·공공기관·대회 플랫폼 등이 단독 또는 공동 주최합니다. [주최기관 목록과 선별 기준](scripts/contest_scope.py)은 채용사 목록도 함께 사용합니다.
  - **채용 혜택** — 인턴 기회, 채용 연계, 입사 가산점, 서류전형 면제 등 구체적인 혜택을 명시합니다. 대상과 조건은 각 공고에서 확인하세요.
  - **상금** — 원화 총상금 1,000만 원 이상 또는 대상·1등 상금 300만 원 이상입니다. 크레딧·구독권·투자지원금은 합산하지 않습니다.
- 지역 축제·일반 정책 아이디어·홍보물 제작·단순 창업 프로그램, 기업이나 청소년만 참가할 수 있는 대회, Devpost 공고는 제외합니다. 여러 경로로 들어온 공고를 합쳐 판정하며 신청 링크가 같은 개별 트랙은 구분합니다. 주최기관 표기나 혜택이 누락된 경우 자동 수집에서 빠질 수 있습니다.
- 기본 정렬은 접수 마감순입니다. KST 시각이 있는 공고는 마감 순간, 날짜만 있으면 다음 날 0시에 목록에서 사라집니다. 오늘 신규·접수 예정·검증 상태로 좁혀 볼 수 있습니다. 처음 본 날은 기존 공고 및 장부를 기준으로 계산합니다.
- **원문 확인**은 주최 측 페이지에서 일정·자격 근거를 재확인한 공고입니다. 목록에만 있거나 근거를 다시 확인하지 못하면 **확인 필요**로 표시합니다. 사이트별 수집 범위와 자동 분류에는 한계가 있습니다. 신청 전 원문을 확인하세요.
- [수집기](scripts/contest_sources.py)와 링커리어가 읽는 공개 목록 외에, 하단의 공모전 사이트 바로가기에서 DAKER, 씽굿, Luma, 이벤터스, KoreaHackathons, Kaggle, 벤처스퀘어, 고려대 기술사업화·연구포탈 등도 직접 확인할 수 있습니다.
- 직접 검토한 공고는 [manual.json](public/data/manual.json)에 원문 URL, 근거, 일정, 자격과 함께 보완합니다. 시각은 UTC 오프셋을 포함한 ISO 8601, 날짜만 확인한 경우 YYYY-MM-DD를 사용합니다. 신청 링크를 기다리는 경우 `applicationPending`을 지정합니다. 외부 신청이나 알림 전송은 하지 않습니다.
- `state/seen_contests.json`과 `state/contest_report_YYYYMMDD.md`는 배포에서 제외합니다. GitHub Actions는 장부만 캐시하고, 캐시가 없으면 기존 공개 데이터로 최초 발견일을 이어갑니다. 날짜별 보고서는 로컬 실행 시 보관됩니다.

## 수집 출처

수집기는 [scripts/crawler.py](scripts/crawler.py)이고 결과는 `public/data/opportunities.json`에 저장됩니다. 공개 목록·공고 상세 페이지와 API를 읽습니다.

| 구분 | 출처 | 기준 |
|---|---|---|
| 증권사 | 금융투자협회(KOFIA) 회원사 채용안내 | 국내 PC에서 상세 페이지를 조회하고 증권사 채용만 저장 |
| 증권사 | 증권사 채용사이트 및 토스증권 | 신입·인턴·주니어 채용 |
| 대기업 · IT | 네이버·카카오·라인·당근·쿠팡·토스 | 기업 채용 페이지와 공개 채용 API |
| 그룹사 | 삼성·LG·KT·CJ·두산·현대모비스 및 일부 계열사 | 통합 채용 페이지, recruiter.co.kr, 그리팅 |
| 채용 플랫폼 | 링커리어·점핏·사람인 | 링커리어에서 직무 통합 신입 공채와 인턴도 조회. 사람인은 `SARAMIN_ACCESS_KEY` 설정 시에만 수집 |
| 공모전 | 위비티, 콘테스트코리아, 더팀스, Dev Event, 해커블, DACON | 목록과 상세의 접수 일자, 대상, 관련 링크. 대회 종료일만 있는 경우 제외 |
| 창업·투자 | K-Startup, 기업마당, D.CAMP | 공모전·해커톤·경진대회 |
| 대학 | 고려대 정보대학, 크림슨창업지원단 | 공지와 프로그램 중 접수 기한이 있는 대회 |
| 직접 추가 | `public/data/manual.json` | 원문에서 검토한 공고를 수집 결과와 병합 |

아래 채용 사이트에서는 직접 수집이 제한됩니다. 대상 기업이 다른 플랫폼에 게시한 공고는 같은 선별 기준을 적용합니다.

| 사이트 | 이유 |
|---|---|
| SK | 세션 필요 |
| 현대차, 기아, 현대캐피탈 | 접속 대기열 |
| 한화 | 관리 서버 API |
| 롯데 | 봇 차단 |
| 포스코 | robots.txt 전체 금지 |
| 넥슨, NC, 크래프톤, 원티드 | 403 |
| 우아한형제들 | robots.txt가 목록 API 금지 |
| 자소설닷컴 | 이용약관상 자동 수집·재배포 금지. 하단 바로가기에 채용달력 링크만 둠 |

## 로컬 실행

```bash
npm install
npm run crawl   # public/data/opportunities.json 갱신
python3 scripts/crawler.py --contests-only  # 선별 기준에 맞는 기존 채용 데이터를 유지하고 공모전만 갱신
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
