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
