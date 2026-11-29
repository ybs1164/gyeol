/**
 * 퍼즐 해답(정답 수순과 오답의 반박 수순). 서버 생성기가 만들어 은행에 넣고, 서버와 앱이 탐색 없이 모양과 기존 풀이(proof)와의
 * 일치를 다시 확인한다. 종국 계산 구간의 값은 생성기가 다른 탐색으로 한 번 더 확인한다(exactSolutionProblem).
 */
import { ExactEndgame, positionKey } from './endgame';
import { PASS, TOTAL_TILES, apply, legal, margin, result, tileCount, type Board, type Player } from './rules';
import type { PuzzleRefutation, PuzzleSolution, RecordPuzzleData, SolutionLine } from './record-types';

export const SOLUTION_VERSION = 1;

const sameBoard = (a: Board, b: Board) => a.every((v, i) => v === b[i]);
const isTerminal = (b: Board, turn: Player) => result(b, turn) !== 0;
/** 패스를 넣어도 수순은 이보다 길 수 없다 */
const maxLength = (b: Board) => 2 * (TOTAL_TILES - tileCount(b)) + 2;

/**
 * 종국까지 양쪽 최선(타일 차이) 수순. 같은 값의 수가 여럿이면 prefer 가 고른 수, 아니면 합법 수 순서로 먼저인 수.
 * 앱의 상대 응수(bestReply: 같은 값이면 먼저인 수)와 같은 수를 고른다. 계산 한도를 넘으면 예외.
 */
export function exactContinuation(
  board: Board, turn: Player, solverSide: Player, solver: ExactEndgame,
  prefer?: (state: Board, turn: Player, best: number[]) => number | undefined,
): { moves: number[]; values: number[]; margin: number } {
  const moves: number[] = [], values: number[] = [];
  let state = board, t = turn;
  while (!isTerminal(state, t)) {
    if (moves.length > maxLength(board)) throw new Error('Solution line too long');
    const vals = solver.values(state, t);
    const best = Math.max(...vals.map(([, v]) => v));
    const tied = vals.filter(([, v]) => v === best).map(([a]) => a);
    const chosen = prefer?.(state, t, tied);
    const a = chosen !== undefined && tied.includes(chosen) ? chosen : tied[0];
    moves.push(a);
    values.push(t === solverSide ? best : -best);
    state = apply(state, t, a).board;
    t = -t as Player;
  }
  return { moves, values, margin: margin(state) * solverSide };
}

/**
 * 종국 계산 문제(수순 문제, 종국 계산 한 수 문제)의 해답. 정답 수순은 실제 대국에서 둔 수를 먼저 따르고, 오답은 서로 다른 결과 판마다
 * 하나씩 상대의 최선 반박을 종국까지 둔다. 수순 문제는 정답 수순의 푸는 쪽 차례마다, 한 수 문제는 첫 국면에서만 오답을 모은다.
 */
export function exactSolution(p: RecordPuzzleData, solver: ExactEndgame): PuzzleSolution {
  const main = exactContinuation(p.board, p.player, p.player, solver,
    (state, _t, best) => state === p.board && best.includes(p.source.playedMove) ? p.source.playedMove : undefined);
  const refutations: PuzzleRefutation[] = [];
  let state = p.board, t = p.player;
  for (let at = 0; at < main.moves.length; at++) {
    if (t === p.player && (p.format !== 'move' || at === 0)) {
      const vals = solver.values(state, t);
      const right = apply(state, t, main.moves[at]).board;
      const seen = new Set<string>();
      for (const [a, v] of vals) {
        if (v > 0) continue;
        const child = apply(state, t, a).board;
        const key = child.join(',');
        if (seen.has(key) || sameBoard(child, right)) continue;
        seen.add(key);
        const rest = isTerminal(child, -t as Player)
          ? { moves: [], values: [], margin: margin(child) * p.player }
          : exactContinuation(child, -t as Player, p.player, solver);
        refutations.push({ at, moves: [a, ...rest.moves], values: [v, ...rest.values], exactFrom: 0, margin: rest.margin });
      }
    }
    state = apply(state, t, main.moves[at]).board;
    t = -t as Player;
  }
  return { version: SOLUTION_VERSION, main: { ...main, exactFrom: 0 }, refutations };
}

/** 한 갈래의 모양: 합법 수, 값의 범위, 종국 결과. 마지막 판과 차례를 돌려준다. */
function lineShape(start: Board, turn: Player, solverSide: Player, line: SolutionLine): string | { end: Board; turn: Player } {
  const { moves, values, exactFrom } = line;
  if (!Array.isArray(moves) || !Array.isArray(values) || !moves.length || values.length !== moves.length) return 'solution-bad-shape';
  if (!Number.isInteger(exactFrom) || exactFrom < 0 || exactFrom > moves.length) return 'solution-bad-exact-from';
  if (moves.length > maxLength(start)) return 'solution-too-long';
  let state = start, t = turn;
  for (let i = 0; i < moves.length; i++) {
    if (isTerminal(state, t)) return 'solution-past-end';
    if (!Number.isInteger(moves[i]) || !legal(state, t).includes(moves[i])) return 'solution-illegal';
    const v = values[i];
    if (i < exactFrom ? !(v >= 0 && v <= 1) : !(Number.isInteger(v) && Math.abs(v) <= TOTAL_TILES)) return 'solution-bad-value';
    state = apply(state, t, moves[i]).board;
    t = -t as Player;
  }
  const ended = isTerminal(state, t);
  if (ended !== (line.margin !== undefined)) return 'solution-bad-end';
  if (line.margin !== undefined) {
    if (line.margin !== margin(state) * solverSide) return 'solution-wrong-margin';
    // 양쪽 최선 수순 위의 정확 값은 최종 결과와 같다(반박 수순의 첫 수, 곧 오답 자체도 그 뒤 최선이면 같은 값)
    for (let i = exactFrom; i < moves.length; i++) if (values[i] !== line.margin) return 'solution-inconsistent';
  } else if (exactFrom < moves.length) return 'solution-bad-end';
  return { end: state, turn: t };
}

/**
 * 저장된 해답을 탐색 없이 확인한다. 문제가 있으면 이유, 없으면 null.
 * - 정답 수순의 첫 수는 저장된 풀이의 정답이고, 수순 문제는 수순 전체가 앱이 실제로 두는 수(정답·최선 응수)와 맞는다.
 * - 오답 반박은 정답 수순 위 푸는 쪽 차례에서 정답이 아닌 수로 시작한다.
 */
export function solutionProblem(p: RecordPuzzleData, s: PuzzleSolution | undefined = p.solution): string | null {
  if (!s || typeof s !== 'object') return 'missing-solution';
  if (s.version !== SOLUTION_VERSION) return 'solution-version';
  if (!s.main || !Array.isArray(s.refutations)) return 'solution-bad-shape';
  const exact = p.format !== 'move' || p.judge === 'exact';
  const proof = new Map(p.proof);
  const main = lineShape(p.board, p.player, p.player, s.main);
  if (typeof main === 'string') return main;
  if (exact && (s.main.exactFrom !== 0 || s.main.margin === undefined)) return 'solution-not-exact';
  if (exact && s.main.margin! <= 0) return 'solution-not-winning';
  if (p.format !== 'move' && s.main.margin !== p.guaranteedMargin) return 'solution-wrong-margin';

  // 정답 수순 위의 국면들(푸는 쪽 차례 여부와 함께)
  const states: { board: Board; turn: Player }[] = [];
  let state = p.board, t = p.player;
  for (const a of s.main.moves) {
    states.push({ board: state, turn: t });
    const values = proof.get(positionKey(state, t));
    if (values && (p.format !== 'move' || states.length === 1)) {
      const v = values.find(([x]) => x === a)?.[1];
      if (v === undefined) return 'solution-proof-mismatch';
      if (t === p.player ? v <= 0 : v !== Math.max(...values.map(([, w]) => w))) return 'solution-proof-mismatch';
    } else if (states.length === 1 || (p.format !== 'move' && t === p.player)) return 'solution-proof-missing';
    state = apply(state, t, a).board;
    t = -t as Player;
  }

  const seen = new Set<string>();
  for (const r of s.refutations) {
    if (!r || !Number.isInteger(r.at) || r.at < 0 || r.at >= states.length) return 'refutation-bad-at';
    const at = states[r.at];
    if (at.turn !== p.player) return 'refutation-not-solver-turn';
    if (p.format === 'move' && r.at !== 0) return 'refutation-bad-at';
    const shape = lineShape(at.board, at.turn, p.player, r);
    if (typeof shape === 'string') return shape;
    const child = apply(at.board, at.turn, r.moves[0]).board;
    if (sameBoard(child, apply(at.board, at.turn, s.main.moves[r.at]).board)) return 'refutation-is-solution';
    const key = `${r.at}:${child.join(',')}`;
    if (seen.has(key)) return 'refutation-duplicate';
    seen.add(key);
    const v = proof.get(positionKey(at.board, at.turn))?.find(([x]) => x === r.moves[0])?.[1];
    if (v !== undefined && v > 0) return 'refutation-is-solution';
    if (exact && (r.exactFrom !== 0 || r.margin === undefined || r.margin > 0)) return 'refutation-not-exact';
  }
  return null;
}

/** 해답이 없거나 맞으면 그대로, 어긋나면 해답만 뺀 문제. 서버가 내보낼 때와 앱이 받을 때 쓴다. */
export function withCheckedSolution<T extends RecordPuzzleData>(p: T): T {
  if (p.solution === undefined || !solutionProblem(p)) return p;
  const { solution: _drop, ...rest } = p;
  return rest as T;
}

/**
 * 종국 계산 구간(exactFrom 이후)의 모든 수가 정확 값과 맞는지 다른 탐색(valueOf: 둘 차례 기준 정확한 종국 타일 차이)으로 확인한다.
 * 반박 수순의 첫 수(오답)만 최선이 아니어도 되고, 나머지는 모두 그 국면의 최선이어야 한다.
 */
export function exactSolutionProblem(p: RecordPuzzleData, valueOf: (board: Board, turn: Player) => number): string | null {
  const s = p.solution;
  if (!s) return 'missing-solution';
  const exactValue = (board: Board, turn: Player) => isTerminal(board, turn) ? margin(board) * turn : valueOf(board, turn);
  const check = (start: Board, turn: Player, line: SolutionLine, firstMayBeWrong: boolean): string | null => {
    let state = start, t = turn;
    for (let i = 0; i < line.moves.length; i++) {
      if (i >= line.exactFrom) {
        const value = (a: number) => -exactValue(apply(state, t, a).board, -t as Player);
        const chosen = value(line.moves[i]);
        if ((t === p.player ? chosen : -chosen) !== line.values[i]) return `solution-wrong-value:${i}`;
        if (!(firstMayBeWrong && i === 0)) {
          const best = Math.max(...legal(state, t).map(value));
          if (chosen !== best) return `solution-not-best:${i}`;
        }
      }
      state = apply(state, t, line.moves[i]).board;
      t = -t as Player;
    }
    return null;
  };
  const bad = check(p.board, p.player, s.main, false);
  if (bad) return bad;
  let state = p.board, t = p.player;
  const states = s.main.moves.map((a) => { const here = { board: state, turn: t }; state = apply(state, t, a).board; t = -t as Player; return here; });
  for (const r of s.refutations) {
    const at = states[r.at];
    const wrong = check(at.board, at.turn, r, true);
    if (wrong) return `refutation-${r.at}-${r.moves[0]}:${wrong}`;
  }
  return null;
}

/** 가지치기·캐시 없이 모든 합법 수를 끝까지 열거하는 정확 값(둘 차례 기준). 노드 한도를 넘으면 'budget' 예외. */
export function exhaustiveValue(budget = 3_000_000): (board: Board, turn: Player) => number {
  const memo = new Map<string, number>();
  let nodes = 0;
  const exact = (board: Board, player: Player): number => {
    const key = `${player}:${board.join(',')}`;
    const cached = memo.get(key);
    if (cached !== undefined) return cached;
    if (++nodes > budget) throw new Error('budget');
    const value = result(board, player) ? margin(board) * player
      : Math.max(...legal(board, player).map((a) => -exact(apply(board, player, a).board, -player as Player)));
    memo.set(key, value);
    return value;
  };
  return exact;
}

/** 화면용: 정답 수순을 at 수까지 둔 국면에서 action 을 뒀을 때의 반박 수순(같은 결과 판이면 같은 반박). */
export function findRefutation(p: RecordPuzzleData, at: number, action: number): PuzzleRefutation | null {
  const s = p.solution;
  if (!s || action === PASS) return null;
  let state = p.board, t = p.player;
  for (let i = 0; i < at; i++) { state = apply(state, t, s.main.moves[i]).board; t = -t as Player; }
  const target = apply(state, t, action).board;
  return s.refutations.find((r) => r.at === at && sameBoard(apply(state, t, r.moves[0]).board, target)) ?? null;
}
