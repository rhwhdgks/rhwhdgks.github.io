import { OpportunityItem } from '../types';
import { CONVERSION_RE, INTERN_TITLE_RE } from './studentFilter';

export type InternType = 'experience' | 'conversion' | 'unspecified';

const EXPERIENCE_RE = /체험형|체험\s*인턴/;
const TYPED_INTERN_RE = /채용\s*연계형\s*인턴|채용형\s*인턴|전환형\s*인턴|체험형\s*인턴/;

export const INTERN_TYPES: InternType[] = ['experience', 'conversion', 'unspecified'];

export const INTERN_TYPE_META: Record<InternType, { label: string; hint: string }> = {
  experience: {
    label: '체험형',
    hint: '정해진 기간 실무를 경험하는 인턴. 정규직 전환을 전제로 하지 않음',
  },
  conversion: {
    label: '채용연계형',
    hint: '인턴 평가 후 정규직 채용으로 이어지는 인턴. 대부분 졸업(예정)자 대상',
  },
  unspecified: {
    label: '유형 미표기',
    hint: '공고 제목·요약에 체험형·채용연계형 표기가 없는 인턴',
  },
};

/** 인턴 공고면 유형을, 인턴 공고가 아니면 null을 돌려준다. 제목 표기를 요약·태그보다 우선한다. */
export function getInternType(item: OpportunityItem): InternType | null {
  const title = item.title || '';
  const text = `${title} ${(item.tags || []).join(' ')} ${item.summary || ''}`;
  if (!INTERN_TITLE_RE.test(title) && !TYPED_INTERN_RE.test(text)) {
    return null;
  }
  if (CONVERSION_RE.test(title)) return 'conversion';
  if (EXPERIENCE_RE.test(title)) return 'experience';
  if (CONVERSION_RE.test(text)) return 'conversion';
  if (EXPERIENCE_RE.test(text)) return 'experience';
  return 'unspecified';
}

/** 채용 공고 구분: 신입·채용연계형(졸업 후 입사로 이어지는 채용) / 체험형 인턴(체험형·유형 미표기 인턴) */
export type JobTrack = 'entry' | 'trial';

export const JOB_TRACKS: JobTrack[] = ['entry', 'trial'];

export const JOB_TRACK_META: Record<JobTrack, { label: string; hint: string }> = {
  entry: {
    label: '신입·채용연계형',
    hint: '신입 채용과 채용연계형(정규직 전환) 인턴. 대부분 졸업(예정)자 대상',
  },
  trial: {
    label: '체험형 인턴',
    hint: '체험형 인턴과 유형 표기가 없는 인턴',
  },
};

const JOB_CATEGORIES = new Set(['intern', 'kofia']);
const ENTRY_RE = /신입|경력\s*무관|new\s*grad|entry|주니어|junior/i;
const TRAINING_RE = /아카데미|부트캠프|캠프|교육생|교육\s*과정|양성\s*과정|academy|bootcamp/i;

/** 채용 공고(인턴·신입, 금융권 탭)만 구분하고, 해커톤·공모전·대외활동과 인턴이 아닌 교육 과정은 null */
export function getJobTrack(item: OpportunityItem, internType: InternType | null): JobTrack | null {
  if (!JOB_CATEGORIES.has(item.category)) return null;
  if (internType === 'experience' || internType === 'unspecified') return 'trial';
  if (internType === null && TRAINING_RE.test(item.title || '')) return null;
  return 'entry';
}

/** 목록 배지: 인턴은 유형별, 인턴이 아닌 채용 공고는 신입 표기가 있을 때만 */
export function getPostingBadge(
  item: OpportunityItem,
  internType: InternType | null
): { kind: InternType | 'entry'; label: string; hint: string } | null {
  if (internType === 'conversion') return { kind: internType, label: '채용연계형 인턴', hint: INTERN_TYPE_META.conversion.hint };
  if (internType === 'experience') return { kind: internType, label: '체험형 인턴', hint: INTERN_TYPE_META.experience.hint };
  if (internType === 'unspecified') return { kind: internType, label: '인턴', hint: INTERN_TYPE_META.unspecified.hint };
  if (JOB_CATEGORIES.has(item.category) && ENTRY_RE.test(`${item.title} ${(item.tags || []).join(' ')}`)) {
    return { kind: 'entry', label: '신입', hint: '신입 채용 공고' };
  }
  return null;
}
