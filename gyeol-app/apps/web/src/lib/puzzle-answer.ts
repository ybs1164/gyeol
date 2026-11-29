/**
 * 퍼즐 해답 화면용 수순. 은행의 해답(solution)을 쓰고, 없으면(이전 은행) 저장된 풀이(proof)로 정답 수순만 만든다.
 */
import {
  PASS, apply, bestReply, correctMoves, margin as tileMargin, puzzleValues, result, type Board, type Player, type RatedPuzzle, type SolutionLine,
} from '@gyeol/core';

export interface AnswerLine extends SolutionLine {
  /** 정답 수순(main)에서 몇 수를 둔 뒤 갈라지는가. 정답 수순은 0 */
  at: number;
  /** 'main' | 'wrong' */
  kind: 'main' | 'wrong';
  /** AI 수순 뒤의 종국 계산이 판정과 반대로 끝나 그 앞에서 끊었다 */
  cut?: boolean;
}

/** 정답 수순을 at 수까지 둔 국면 */
export function boardAt(p: RatedPuzzle, main: AnswerLine, at: number): { board: Board; turn: Player } {
  let board = p.board, turn = p.player;
  for (let i = 0; i < at; i++) { board = apply(board, turn, main.moves[i]).board; turn = -turn as Player; }
  return { board, turn };
}

/**
 * AI 판정 문제의 수순이 AI 추천 수 뒤 종국 계산에서 판정과 반대로 끝나면(정답이 지거나 오답이 이김) 종국 계산 앞에서 끊는다.
 * 앞의 AI 수가 최선이 아니었다는 뜻이라 그 결과는 정답·오답의 결과가 아니다. 바로 다음 수부터 종국 계산인 경우(생성기가 걸러냄)는 그대로 둔다.
 */
function trimmed(line: SolutionLine, wrong: boolean): SolutionLine & { cut?: boolean } {
  if (line.margin === undefined || line.exactFrom <= 1 || line.exactFrom >= line.moves.length) return line;
  if (wrong ? line.margin <= 0 : line.margin >= 0) return line;
  return { moves: line.moves.slice(0, line.exactFrom), values: line.values.slice(0, line.exactFrom), exactFrom: line.exactFrom, cut: true };
}

export function answerLines(p: RatedPuzzle): { main: AnswerLine; wrong: AnswerLine[] } {
  const s = p.solution;
  if (s) {
    const main = { ...trimmed(s.main, false), at: 0, kind: 'main' as const };
    return { main, wrong: s.refutations.map((r) => ({ ...trimmed(r, true), at: r.at, kind: 'wrong' as const })) };
  }
  // 이전 은행: 저장된 풀이만으로 정답과 상대 최선 응수를 둔다(한 수 문제는 정답 한 수)
  const moves: number[] = [];
  let board = p.board, turn = p.player;
  while (!result(board, turn) && moves.length < 60) {
    if (p.format === 'move' && moves.length > 0) break;
    const a = turn === p.player
      ? (() => { const win = correctMoves(p.kind, puzzleValues(p, board, turn)); return moves.length === 0 && win.includes(p.source.playedMove) ? p.source.playedMove : win[0]; })()
      : bestReply(p, board, turn);
    moves.push(a);
    board = apply(board, turn, a).board;
    turn = -turn as Player;
  }
  const ended = result(board, turn) !== 0;
  const exact = p.format !== 'move' || p.judge === 'exact';
  const margin = ended ? tileMargin(board) * p.player : undefined;
  if (exact && margin !== undefined) return { main: { moves, values: moves.map(() => margin), exactFrom: 0, margin, at: 0, kind: 'main' }, wrong: [] };
  // 끝나지 않은 한 수 문제: 값은 AI 승률(ai) 또는 승패(exact)로만 안다
  const evals = new Map(p.evals ?? []);
  return { main: { moves, values: moves.map((a) => evals.get(a) ?? NaN), exactFrom: moves.length, at: 0, kind: 'main' }, wrong: [] };
}

/** 정답 수순을 at 수까지 둔 국면에서 action 을 뒀을 때의 반박(같은 결과 판이면 같은 반박) */
export function wrongLine(p: RatedPuzzle, lines: ReturnType<typeof answerLines>, at: number, action: number): AnswerLine | null {
  if (action === PASS) return null;
  const { board, turn } = boardAt(p, lines.main, at);
  const target = apply(board, turn, action).board.join(',');
  return lines.wrong.find((r) => r.at === at && apply(board, turn, r.moves[0]).board.join(',') === target) ?? null;
}

/** 풀이 중 둔 수들(실수 뒤부터)이 정답 수순과 같은 판을 따라왔다면 그 수 수(at), 아니면 null */
export function attemptAt(p: RatedPuzzle, main: AnswerLine, played: number[]): number | null {
  let board = p.board, turn = p.player;
  for (let i = 0; i < played.length; i++) {
    if (i >= main.moves.length) return null;
    const mine = apply(board, turn, played[i]).board;
    const right = apply(board, turn, main.moves[i]).board;
    if (mine.join(',') !== right.join(',')) return null;
    board = right;
    turn = -turn as Player;
  }
  return played.length;
}
