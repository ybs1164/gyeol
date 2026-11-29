import { useEffect, useMemo } from 'react';
import { PASS, decode, formatMove, resolveMoveCandidates, type Board, type Player, type RatedPuzzle } from '@gyeol/core';
import { advance, startPosition, type Position } from '../game/track';
import { boardAt, type AnswerLine, type answerLines } from '../lib/puzzle-answer';
import { sideName } from '../lib/skins';
import { MoveList, type MoveEntry } from './GameLayout';
import { t } from '../i18n';

type Lines = ReturnType<typeof answerLines>;
/** 보고 있는 갈래: 정답 수순, 오답 하나(lines.wrong 의 번호), 상대의 실수 대신 둘 수 있던 수 */
export type AnswerPick = { kind: 'main' } | { kind: 'wrong'; index: number } | { kind: 'mistake' };
export interface AnswerView { pick: AnswerPick; step: number; playing: boolean }

const pct = (v: number) => Math.round(v * 100);

/**
 * 수 이름. 짧은 표기(칸 + 놓는 쪽)에는 돌린 방향이 없어, 같은 표기의 합법 수가 여럿이면 돌린 뒤 방향 화살표를 붙인다
 * (정답 E2r 과 오답 E2r 이 서로 다른 수로 보이게).
 */
export function moveLabel(board: Board, player: Player, action: number): string {
  const code = formatMove(board, player, action);
  if (action === PASS || resolveMoveCandidates(board, player, code).length < 2) return code;
  return code + '↑→↓←'[decode(action)!.newDir];
}

/** 화면에 보일 갈래 하나: 시작 국면과 수들 */
interface Shown { start: Position; moves: number[]; line: AnswerLine | null }

function shownOf(p: RatedPuzzle, lines: Lines, pick: AnswerPick, puzzleStart: Position): Shown {
  if (pick.kind === 'mistake') {
    const m = p.mistake!;
    return { start: startPosition(m.board, -p.player as Player), moves: [m.best], line: null };
  }
  const line = pick.kind === 'main' ? lines.main : lines.wrong[pick.index];
  let start = puzzleStart;
  for (const a of lines.main.moves.slice(0, line.at)) start = advance(start, a);
  return { start: { ...start, animate: false }, moves: line.moves, line };
}

/** 갈래의 국면들: 0번은 시작, i번은 i수 둔 뒤 */
export function useAnswerPositions(p: RatedPuzzle, lines: Lines, pick: AnswerPick, puzzleStart: Position): Position[] {
  return useMemo(() => {
    const shown = shownOf(p, lines, pick, puzzleStart);
    const out = [shown.start];
    for (const a of shown.moves) out.push(advance(out[out.length - 1], a));
    return out;
  }, [p, lines, pick, puzzleStart]);
}

/** 갈래의 수 이름(좌표 표기)들 */
function codes(positions: Position[], moves: number[]): string[] {
  return moves.map((a, i) => moveLabel(positions[i].board, positions[i].player, a));
}

/** 수마다 붙는 짧은 표시: 정답·오답·최선 응수, AI 구간은 푸는 쪽 승률 */
function tagOf(p: RatedPuzzle, line: AnswerLine | null, i: number, mover: Player): string {
  if (!line) return t('answer.tag.better');
  if (i === 0) return t(line.kind === 'main' ? 'answer.tag.answer' : 'answer.tag.wrong');
  const v = line.values[i];
  if (i < line.exactFrom && Number.isFinite(v)) return t('answer.tag.rate', { p: pct(v) });
  return t(mover === p.player ? 'answer.tag.best' : 'answer.tag.reply');
}

/** 끝까지 계산한 결과 한 문장(푸는 쪽 기준 타일 차이) */
const outcome = (n: number) => t(n > 0 ? 'answer.result.win' : n < 0 ? 'answer.result.loss' : 'answer.result.draw', { n: Math.abs(n) });

/** 보고 있는 갈래의 설명 */
function summary(p: RatedPuzzle, lines: Lines, pick: AnswerPick, positions: Position[]): string[] {
  const exact = p.format !== 'move' || p.judge === 'exact';
  const evals = new Map(p.evals ?? []);
  if (pick.kind === 'mistake') {
    const m = p.mistake!;
    const opp = sideName(-p.player as Player);
    const move = moveLabel(m.board, -p.player as Player, m.action), best = moveLabel(m.board, -p.player as Player, m.best);
    return [m.judge === 'exact'
      ? t(m.before > 0 ? 'answer.mistake.win' : 'answer.mistake.draw', { opp, move, best })
      : t('answer.mistake.ai', { opp, move, best, before: pct(m.before), after: pct(m.after) })];
  }
  const line = pick.kind === 'main' ? lines.main : lines.wrong[pick.index];
  const [move, reply] = codes(positions, line.moves.slice(0, 2));
  const out: string[] = [];
  if (line.kind === 'main') {
    if (exact) out.push(t('answer.main.exact', { move }), line.margin !== undefined ? outcome(line.margin) : t('answer.main.exactKeep'));
    else {
      // 저장된 풀이에서 정답이 아닌 수(값 0 이하)의 가장 높은 AI 승률
      const wrong = new Set(p.proof[0][1].filter(([, v]) => v <= 0).map(([a]) => a));
      const rival = Math.max(...[...evals].filter(([a]) => wrong.has(a)).map(([, v]) => v));
      out.push(t('answer.main.ai', { move, p: pct(line.values[0]), q: pct(Number.isFinite(rival) ? rival : 0) }));
    }
  } else {
    out.push(reply ? t('answer.wrong.reply', { move, reply }) : t('answer.wrong.end', { move }));
    if (line.exactFrom === 0 && line.margin !== undefined) out.push(outcome(line.margin));
    else out.push(t('answer.wrong.ai', { p: pct(line.values[0]) }));
  }
  if (!exact || line.exactFrom > 0) {
    if (line.margin !== undefined && line.exactFrom > 0) out.push(t('answer.tail', { n: line.exactFrom + 1 }) + ' ' + outcome(line.margin));
    else if (line.cut) out.push(t('answer.cut'));
    else if (line.moves.length > 1) out.push(t('answer.aiLine'));
  }
  return out;
}

/** 해답 보기: 갈래 고르기, 설명, 한 수씩 넘기기. 판은 화면이 positions[view.step] 으로 그린다 */
export function AnswerPanel({ puzzle, lines, view, setView, positions, mine }: {
  puzzle: RatedPuzzle; lines: Lines; view: AnswerView; setView: (v: AnswerView) => void; positions: Position[];
  /** 내가 틀린 수의 반박(lines.wrong 의 번호) */
  mine: number | null;
}) {
  const last = positions.length - 1;
  useEffect(() => {
    if (!view.playing) return;
    if (view.step >= last) { setView({ ...view, playing: false }); return; }
    const id = setTimeout(() => setView({ ...view, step: view.step + 1 }), view.step === 0 ? 500 : 950);
    return () => clearTimeout(id);
  }, [view, last]);

  const pick = (p: AnswerPick) => setView({ pick: p, step: 0, playing: true });
  const go = (step: number) => setView({ ...view, step: Math.max(0, Math.min(last, step)), playing: false });
  const shown = view.pick.kind === 'mistake' ? null : view.pick.kind === 'main' ? lines.main : lines.wrong[view.pick.index];
  const moveCodes = codes(positions, positions.slice(1).map((q) => q.action!));
  const others = lines.wrong.map((w, i) => ({ w, i })).filter(({ i }) => i !== mine);
  const startOf = (w: AnswerLine) => boardAt(puzzle, lines.main, w.at);
  const otherCode = (w: AnswerLine) => { const s = startOf(w); return moveLabel(s.board, s.turn, w.moves[0]); };
  const multiAt = new Set(lines.wrong.map((w) => w.at)).size > 1;
  const current = view.step > 0 ? view.step - 1 : null;
  const isPick = (k: AnswerPick['kind'], index?: number) => view.pick.kind === k && (k !== 'wrong' || (view.pick as { index: number }).index === index);

  return (
    <section className="panel answer" aria-live="polite">
      <div className="seg answer-pick" role="group" aria-label={t('answer.title')}>
        <button aria-pressed={isPick('main')} onClick={() => pick({ kind: 'main' })}>{t('answer.pick.main')}</button>
        {mine !== null && <button aria-pressed={isPick('wrong', mine)} onClick={() => pick({ kind: 'wrong', index: mine })}>{t('answer.pick.mine')}</button>}
        {puzzle.mistake && <button aria-pressed={isPick('mistake')} onClick={() => pick({ kind: 'mistake' })}>{t('answer.pick.mistake')}</button>}
      </div>
      {summary(puzzle, lines, view.pick, positions).map((s, i) => <p key={i} className={i ? 'small muted' : 'small'}>{s}</p>)}
      <p className="answer-step small">
        {current === null ? t('answer.start') : <>
          <span className="move-code">{moveCodes[current]}</span> · {sideName(positions[current].player)} · {tagOf(puzzle, shown, current, positions[current].player)}
          <span className="muted"> ({view.step}/{last})</span>
        </>}
      </p>
      <div className="actions replay-controls">
        <button className="btn" onClick={() => go(0)} disabled={view.step === 0} aria-label={t('review.first')}>⏮</button>
        <button className="btn" onClick={() => go(view.step - 1)} disabled={view.step === 0} aria-label={t('review.prev')}>◀</button>
        <button className="btn" onClick={() => view.playing ? setView({ ...view, playing: false }) : setView({ ...view, step: view.step >= last ? 0 : view.step, playing: true })}
          aria-label={t(view.playing ? 'answer.pause' : 'answer.play')}>{view.playing ? '❚❚' : '▷'}</button>
        <button className="btn" onClick={() => go(view.step + 1)} disabled={view.step >= last} aria-label={t('review.next')}>▶</button>
        <button className="btn" onClick={() => go(last)} disabled={view.step >= last} aria-label={t('review.last')}>⏭</button>
      </div>
      {others.length > 0 && (
        <label className="answer-others small">
          <span>{t('answer.others', { n: others.length })}</span>
          <select value={view.pick.kind === 'wrong' && view.pick.index !== mine ? String(view.pick.index) : ''}
            onChange={(e) => e.target.value !== '' && pick({ kind: 'wrong', index: Number(e.target.value) })}>
            <option value="">{t('answer.othersPick')}</option>
            {others.map(({ w, i }) => (
              <option key={i} value={i}>
                {multiAt ? `${t('answer.atMove', { n: w.at + 1 })} ` : ''}{otherCode(w)}
                {w.exactFrom === 0 && w.margin !== undefined ? ` · ${w.margin < 0 ? t('answer.short.loss', { n: -w.margin }) : t('answer.short.draw')}` : ` · ${pct(w.values[0])}%`}
              </option>
            ))}
          </select>
        </label>
      )}
    </section>
  );
}

/** 넓은 화면 옆·좁은 화면 접기에 보이는 갈래의 수 목록 */
export function AnswerMoves({ puzzle, positions, view, setView, line }: {
  puzzle: RatedPuzzle; positions: Position[]; view: AnswerView; setView: (v: AnswerView) => void; line: AnswerLine | null;
}) {
  const moves: MoveEntry[] = positions.slice(1).map((q, i) => ({ player: positions[i].player, action: q.action!, notation: moveLabel(positions[i].board, positions[i].player, q.action!) }));
  return <MoveList moves={moves} selectedIndex={view.step - 1} onSelect={(i) => setView({ ...view, step: i + 1, playing: false })}
    renderDetail={(i) => tagOf(puzzle, line, i, positions[i].player)} />;
}
