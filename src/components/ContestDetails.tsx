import { OpportunityItem } from '../types';
import { registrationDate } from '../utils/date';

export function ContestDetails({ item }: { item: OpportunityItem }) {
  const verified = item.verification === '원문 확인';
  return (
    <section className="space-y-4 text-sm leading-relaxed text-slate-700" aria-label="공모전 상세">
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className={verified ? 'intern-badge is-experience' : 'intern-badge is-unspecified'}>
            {item.verification || '확인 필요'}
          </span>
          {item.checkedAt && <span className="text-xs text-slate-500">{item.stale ? '이전 수집' : '확인 시각'} {registrationDate(null, item.checkedAt)} KST</span>}
        </div>
        <h3 className="font-bold">접수 기간 · 한국 시간(KST)</h3>
        <p className="tabular-nums">{registrationDate(item.startDate, item.startAt)} ~ {registrationDate(item.deadline, item.deadlineAt)}</p>
        {item.applicationPending && <p className="text-amber-800">신청 링크 공개 대기 중</p>}
        {!verified && <p className="text-xs text-amber-800">주최 측 공지에서 접수 기한과 참가 자격을 다시 확인하세요.</p>}
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2">
        {!!item.contestHighlights?.length && <>
          <dt className="font-semibold">선별 이유</dt><dd>{item.contestHighlights.join(' · ')}</dd>
        </>}
        <dt className="font-semibold">참가 자격</dt><dd>{item.eligibility || '확인 필요'}</dd>
        <dt className="font-semibold">혜택</dt><dd>{item.reward || '미확인'}</dd>
        <dt className="font-semibold">장소</dt><dd>{item.location || '미확인'}</dd>
      </dl>
      <div>
        <h3 className="font-bold mb-1.5">전체 일정</h3>
        {item.timeline?.length ? (
          <ol className="list-disc pl-5 space-y-1 marker:text-indigo-500">
            {item.timeline.map(step => <li key={step}>{step}</li>)}
          </ol>
        ) : <p className="text-slate-500">세부 일정 미확인</p>}
      </div>
      {!!item.evidence?.length && (
        <div>
          <h3 className="font-bold mb-1.5">{verified ? '원문 근거' : '재확인이 필요한 근거'}</h3>
          <blockquote className="border-l-2 pl-3 text-slate-600">
            {item.evidence.map(quote => <p key={quote}>{quote}</p>)}
          </blockquote>
        </div>
      )}
      <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs font-semibold text-indigo-700 underline underline-offset-4">
        <a href={item.sourceUrl} target="_blank" rel="noopener noreferrer">발견 출처 · {item.source}</a>
        {item.officialUrl && <a href={item.officialUrl} target="_blank" rel="noopener noreferrer">{verified ? '주최 측 원문' : '관련 홈페이지'}</a>}
        {!item.applicationPending && item.applicationUrl && item.applicationUrl !== item.officialUrl && (
          <a href={item.applicationUrl} target="_blank" rel="noopener noreferrer">신청 안내</a>
        )}
      </div>
    </section>
  );
}
