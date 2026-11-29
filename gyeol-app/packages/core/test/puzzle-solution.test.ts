import { describe, expect, test } from 'vitest';
import { readFileSync } from 'node:fs';
import {
  ExactEndgame, PASS, apply, exactContinuation, bestReply, correctMoves, exactSolution, exactSolutionProblem, exhaustiveValue, findRefutation, legal, loadPuzzleBank,
  loadedPuzzles, puzzleValues, result, solutionProblem, withCheckedSolution, type Player, type PuzzleBankFile, type RecordPuzzleData,
} from '../src';

const fixture = JSON.parse(readFileSync(new URL('./puzzle-bank.fixture.json', import.meta.url), 'utf8')) as PuzzleBankFile;
const solved = fixture.puzzles.map((p) => ({ ...p, solution: exactSolution(p, new ExactEndgame(5_000_000)) }));
const line = solved.find((p) => p.format !== 'move' && p.solution.main.moves.length >= 3)!;
const move = solved.find((p) => p.format === 'move')!;

describe('퍼즐 해답(종국 계산)', () => {
  test('모든 문제의 해답이 저장된 풀이와 맞고, 전수 탐색으로 다시 계산해도 같다', () => {
    for (const p of solved) {
      expect(solutionProblem(p), p.id).toBeNull();
      expect(exactSolutionProblem(p, exhaustiveValue()), p.id).toBeNull();
      expect(p.solution.main.margin!, p.id).toBeGreaterThan(0);
      for (const r of p.solution.refutations) expect(r.margin!, p.id).toBeLessThanOrEqual(0);
    }
  });

  test('수순 문제의 정답 수순은 앱이 두는 수(정답과 상대 최선 응수)와 같고, 보장된 타일 차이로 끝난다', () => {
    for (const p of solved.filter((q) => q.format !== 'move')) {
      let board = p.board, turn = p.player;
      for (const a of p.solution.main.moves) {
        const values = puzzleValues(p, board, turn);
        if (turn === p.player) expect(correctMoves(p.kind, values)).toContain(a);
        else expect(a).toBe(bestReply(p, board, turn));
        board = apply(board, turn, a).board;
        turn = -turn as Player;
      }
      expect(result(board, turn)).not.toBe(0);
      expect(p.solution.main.margin).toBe(p.guaranteedMargin);
    }
  });

  test('푸는 쪽 차례마다 서로 다른 오답 판 하나하나에 반박이 있다', () => {
    for (const p of solved) {
      let board = p.board, turn = p.player;
      p.solution.main.moves.forEach((right, at) => {
        if (turn === p.player && (p.format !== 'move' || at === 0)) {
          const rightBoard = apply(board, turn, right).board.join(',');
          const wrong = new Set(legal(board, turn).map((a) => apply(board, turn, a).board.join(',')).filter((b) => b !== rightBoard));
          expect(p.solution.refutations.filter((r) => r.at === at).length, p.id).toBe(wrong.size);
          for (const a of legal(board, turn)) {
            if (apply(board, turn, a).board.join(',') === rightBoard) expect(findRefutation(p, at, a)).toBeNull();
            else expect(findRefutation(p, at, a), `${p.id}/${at}/${a}`).not.toBeNull();
          }
        }
        board = apply(board, turn, right).board;
        turn = -turn as Player;
      });
    }
  });

  test('한 수 문제도 정답 뒤로 종국까지 이어지는 수순을 보여준다', () => {
    expect(move.solution.main.moves.length).toBeGreaterThan(1);
    expect(move.solution.refutations.every((r) => r.at === 0)).toBe(true);
  });

  test('어긋난 해답은 거부하고, 은행에서는 문제를 두고 해답만 뺀다', () => {
    const s = line.solution;
    const broken = (patch: object) => solutionProblem({ ...line, solution: { ...s, ...patch } });
    const mainWith = (patch: object) => broken({ main: { ...s.main, ...patch } });
    expect(broken({ version: 99 })).toBe('solution-version');
    expect(mainWith({ moves: [PASS, ...s.main.moves.slice(1)] })).toBe('solution-illegal');
    expect(mainWith({ margin: s.main.margin! + 1 })).toBe('solution-wrong-margin');
    expect(mainWith({ moves: s.main.moves.slice(0, -1), values: s.main.values.slice(0, -1) })).toBe('solution-bad-end');
    expect(mainWith({ values: s.main.values.map((v, i) => i === 1 ? v + 1 : v) })).toBe('solution-inconsistent');
    const r = s.refutations[0];
    expect(broken({ refutations: [{ ...r, at: 1 }] })).toBe('refutation-not-solver-turn');
    expect(broken({ refutations: [r, r] })).toBe('refutation-duplicate');
    expect(broken({ refutations: [{ ...s.main, at: 0 }] })).toBe('refutation-is-solution');
    // 모양은 맞지만 최선이 아닌 응수는 다른 탐색에서 걸린다
    const alt = refutationWithWeakReply(line);
    expect(alt).not.toBeNull();
    if (alt) expect(exactSolutionProblem(alt, exhaustiveValue())).toMatch(/solution-(not-best|wrong-value)/);

    const bad = { ...line, solution: { ...s, version: 99 } };
    expect(withCheckedSolution(bad).solution).toBeUndefined();
    expect(withCheckedSolution(line)).toBe(line);
    loadPuzzleBank({ ...fixture, puzzles: [bad, move] });
    expect(loadedPuzzles().map((p) => [p.id, p.solution !== undefined])).toEqual([[line.id, false], [move.id, true]]);
  });
});

/** 반박 수순 중 상대 응수 하나를 최선이 아닌 수로 바꾸고, 뒤는 값만 맞춘다(모양 검사를 통과하는 가짜) */
function refutationWithWeakReply(p: RecordPuzzleData & { solution: NonNullable<RecordPuzzleData['solution']> }) {
  const value = exhaustiveValue();
  for (const [i, r] of p.solution.refutations.entries()) {
    if (r.moves.length < 2 || r.at !== 0) continue;
    const after = apply(p.board, p.player, r.moves[0]).board;
    const opp = -p.player as Player;
    const weak = legal(after, opp).find((a) => a !== r.moves[1] && -value(apply(after, opp, a).board, p.player) < -value(apply(after, opp, r.moves[1]).board, p.player));
    if (weak === undefined) continue;
    const child = apply(after, opp, weak).board;
    if (result(child, p.player)) continue;
    const rest = exactContinuation(child, p.player, p.player, new ExactEndgame(5_000_000));
    const end = rest.margin;
    const fake = { ...r, moves: [r.moves[0], weak, ...rest.moves], values: [end, end, ...rest.moves.map(() => end)], margin: end };
    const refutations = p.solution.refutations.map((x, j) => j === i ? fake : x);
    return { ...p, solution: { ...p.solution, refutations } };
  }
  return null;
}
