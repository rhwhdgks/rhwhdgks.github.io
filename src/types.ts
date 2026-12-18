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
    description: '인턴, 신입 채용, 해커톤, 공모전, 금융권 채용 전체',
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-200',
    dotClass: 'bg-slate-500',
  },
  intern: {
    id: 'intern',
    label: '인턴 · 신입 채용',
    shortLabel: '인턴/채용',
    description: 'IT·SW 개발자 인턴십 및 신입 채용 공고 (네이버·카카오·삼성·LG·KT·CJ·HD현대·GS·LS·LX·두산·현대모비스·현대오토에버 등 자체 채용사이트 포함)',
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
    description: 'AI, 창업, 기획, 금융, 투자대회, 해커톤·SW 개발',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    dotClass: 'bg-emerald-600',
  },
  kofia: {
    id: 'kofia',
    label: '금융권 채용',
    shortLabel: '금융권',
    description: '증권·자산운용·은행·외국환중개 등 금융권 인턴/신입 공고 (금융투자협회 회원사·은행 채용사이트·ALIO·링커리어)',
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

export interface QuickPortal {
  name: string;
  category: string;
  url: string;
  color: string;
}

export const QUICK_PORTALS: QuickPortal[] = [
  {
    name: '금융투자협회 채용',
    category: '금융권(KOFIA)',
    url: 'https://www.kofia.or.kr/brd/m_96/list.do',
    color: 'hover:border-amber-400 hover:bg-amber-50/60 text-amber-900',
  },
  {
    name: '네이버 채용',
    category: '대기업 IT',
    url: 'https://recruit.navercorp.com/rcrt/list.do',
    color: 'hover:border-green-400 hover:bg-green-50/60 text-green-900',
  },
  {
    name: '카카오 채용',
    category: '대기업 IT',
    url: 'https://careers.kakao.com/jobs',
    color: 'hover:border-yellow-400 hover:bg-yellow-50/60 text-yellow-900',
  },
  {
    name: '자소설닷컴 채용달력',
    category: '대기업 공채',
    url: 'https://jasoseol.com/recruit',
    color: 'hover:border-cyan-400 hover:bg-cyan-50/60 text-cyan-900',
  },
  {
    name: '점핏 (Jumpit)',
    category: 'IT 신입/인턴',
    url: 'https://www.jumpit.co.kr/',
    color: 'hover:border-blue-400 hover:bg-blue-50/60 text-blue-900',
  },
  {
    name: '링커리어',
    category: '인턴/공모전',
    url: 'https://linkareer.com/',
    color: 'hover:border-indigo-400 hover:bg-indigo-50/60 text-indigo-900',
  },
  {
    name: '데이콘 (DACON)',
    category: 'AI 해커톤',
    url: 'https://dacon.io/competitions',
    color: 'hover:border-violet-400 hover:bg-violet-50/60 text-violet-900',
  },
  {
    name: '위비티 (Wevity)',
    category: 'IT 공모전',
    url: 'https://www.wevity.com/?c=find&s=1&gub=1&cidx=20',
    color: 'hover:border-emerald-400 hover:bg-emerald-50/60 text-emerald-900',
  },
  {
    name: '원티드 (Wanted)',
    category: 'IT 채용',
    url: 'https://www.wanted.co.kr/wdlist/518?country=kr&job_sort=job.latest_order&years=0',
    color: 'hover:border-sky-400 hover:bg-sky-50/60 text-sky-900',
  },
  {
    name: '프로그래머스',
    category: 'SW 채용',
    url: 'https://career.programmers.co.kr/job_positions?min_career=0&order=recent',
    color: 'hover:border-slate-400 hover:bg-slate-100 text-slate-900',
  },
  {
    name: '캠퍼스픽',
    category: '대외활동/공모전',
    url: 'https://www.campuspick.com/',
    color: 'hover:border-rose-400 hover:bg-rose-50/60 text-rose-900',
  },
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
