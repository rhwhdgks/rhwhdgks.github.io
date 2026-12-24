export type CategoryType =
  | 'all'
  | 'intern'
  | 'hackathon'
  | 'contest'
  | 'activity'
  | 'kofia';

export interface OpportunityItem {
  id: string;
  aliases?: string[];
  title: string;
  organization: string;
  category: Exclude<CategoryType, 'all'>;
  source: string;
  sourceUrl: string;
  startDate?: string | null;
  deadline?: string | null;
  startAt?: string | null;
  deadlineAt?: string | null;
  officialUrl?: string | null;
  applicationUrl?: string | null;
  applicationPending?: boolean;
  verification?: '원문 확인' | '확인 필요';
  contestHighlights?: string[];
  firstSeen?: string | null;
  checkedAt?: string;
  eligibility?: string;
  studentEligible?: boolean;
  evidence?: string[];
  timeline?: string[];
  stale?: boolean;
  isAlwaysOpen?: boolean;
  tags: string[];
  location?: string;
  reward?: string;
  summary?: string;
  isFeatured?: boolean;
}

export interface OpportunitiesPayload {
  updatedAt: string;
  totalCount: number;
  contestUpdatedAt?: string;
  contestSourcesToReview?: string[];
  sourceCounts: Record<string, number>;
  items: OpportunityItem[];
}

export type SortOption = 'fit-desc' | 'deadline-asc' | 'latest' | 'deadline-desc';

export type ViewMode = 'list' | 'my-progress' | 'calendar' | 'cheatsheet';

export type ProgressStage = 'preparing' | 'applied' | 'ongoing';

export interface ProgressStageMeta {
  id: ProgressStage;
  label: string;
  badgeClass: string;
  dotClass: string;
}

export const PROGRESS_STAGE_META: Record<ProgressStage, ProgressStageMeta> = {
  preparing: {
    id: 'preparing',
    label: '준비 · 작성중',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-300',
    dotClass: 'bg-amber-500',
  },
  applied: {
    id: 'applied',
    label: '지원 · 제출완료',
    badgeClass: 'bg-blue-50 text-blue-700 border-blue-300',
    dotClass: 'bg-blue-600',
  },
  ongoing: {
    id: 'ongoing',
    label: '진행 · 참여중',
    badgeClass: 'bg-emerald-50 text-emerald-800 border-emerald-300',
    dotClass: 'bg-emerald-600',
  },
};

export interface UserProgressEntry {
  id: string;
  stage: ProgressStage;
  memo: string;
  updatedAt: string;
  /** 크롤링 목록에서 내려가더라도 내 진행 목록에서 계속 볼 수 있도록 스냅샷 보관 */
  snapshot: OpportunityItem;
}

export interface DismissedEntry {
  id: string;
  key: string; // normalized organization::title
  title: string;
  organization: string;
  dismissedAt: string;
}

export interface CategoryMeta {
  id: CategoryType;
  label: string;
  shortLabel: string;
  description: string;
  badgeClass: string;
  dotClass: string;
}

export const CATEGORY_META: Record<CategoryType, CategoryMeta> = {
  all: {
    id: 'all',
    label: '전체 공고',
    shortLabel: '전체',
    description: '주요 기업과 증권사 인턴·신입 채용, 공모전·해커톤',
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-200',
    dotClass: 'bg-slate-500',
  },
  intern: {
    id: 'intern',
    label: '대기업 · IT',
    shortLabel: '대기업·IT',
    description: '주요 그룹 및 IT 기업의 IT·데이터·금융 직무와 직무 통합 공채',
    badgeClass: 'bg-blue-50 text-blue-700 border-blue-200',
    dotClass: 'bg-blue-600',
  },
  hackathon: {
    id: 'hackathon',
    label: '해커톤 · AI 경진대회',
    shortLabel: '해커톤',
    description: '국내외 SW·AI·데이터 해커톤 및 개발 경진대회',
    badgeClass: 'bg-violet-50 text-violet-700 border-violet-200',
    dotClass: 'bg-violet-600',
  },
  contest: {
    id: 'contest',
    label: '공모전 · 해커톤',
    shortLabel: '공모전',
    description: '금융·투자, AI·데이터, SW 개발 실전 대회',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    dotClass: 'bg-emerald-600',
  },
  kofia: {
    id: 'kofia',
    label: '증권사',
    shortLabel: '증권사',
    description: '증권사 본사 인턴·신입 채용',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-200',
    dotClass: 'bg-amber-500',
  },
  activity: {
    id: 'activity',
    label: '대외활동 · 부트캠프',
    shortLabel: '대외활동',
    description: 'SW 교육, 부트캠프, 서포터즈, 멘토링 및 학회',
    badgeClass: 'bg-rose-50 text-rose-700 border-rose-200',
    dotClass: 'bg-rose-500',
  },
};

export const QUICK_PORTALS = [
  ['금융투자협회 채용', 'https://www.kofia.or.kr/brd/m_96/list.do'],
  ['삼성', 'https://www.samsungcareers.com/'],
  ['LG', 'https://careers.lg.com/'],
  ['네이버', 'https://recruit.navercorp.com/rcrt/list.do'],
  ['카카오', 'https://careers.kakao.com/jobs'],
  ['라인', 'https://careers.linecorp.com/ko/jobs/'],
  ['토스', 'https://toss.im/career'],
  ['자소설닷컴 채용달력', 'https://jasoseol.com/recruit'],
];

export const CONTEST_PORTALS = [
  ['DAKER', 'https://daker.ai/public/hackathons'],
  ['DACON', 'https://dacon.io/competitions'],
  ['위비티', 'https://www.wevity.com/'],
  ['씽굿', 'https://www.thinkcontest.com/thinkgood/user/contest/index.do'],
  ['링커리어', 'https://linkareer.com/list/contest'],
  ['콘테스트코리아', 'https://www.contestkorea.com/sub/list.php?int_gbn=1&Txt_bcode=030310001'],
  ['해커블', 'https://hackable.co.kr/project'],
  ['Luma 서울', 'https://luma.com/seoul'],
  ['더팀스', 'https://www.theteams.kr/activities/contest'],
  ['이벤터스', 'https://event-us.kr/'],
  ['Dev Event', 'https://devevent.app/events'],
  ['KoreaHackathons', 'https://koreahackathons.com/'],
  ['Kaggle', 'https://www.kaggle.com/competitions?listOption=active'],
  ['K-Startup', 'https://www.k-startup.go.kr/web/contents/bizpbanc-ongoing.do'],
  ['기업마당', 'https://www.bizinfo.go.kr/'],
  ['벤처스퀘어', 'https://www.venturesquare.net/'],
  ['D.CAMP', 'https://dcamp.kr/'],
  ['고려대 정보대학', 'https://info.korea.ac.kr/info/board/news.do'],
  ['고려대 기술사업화', 'https://tlo.korea.ac.kr/'],
  ['고려대 연구포탈', 'https://rms.korea.ac.kr/'],
  ['크림슨창업지원단', 'https://kustartup.korea.ac.kr/program/program.do'],
];
