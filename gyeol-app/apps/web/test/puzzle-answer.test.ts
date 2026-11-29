import { describe, expect, test } from 'vitest';
import { readFileSync } from 'node:fs';
import { ExactEndgame, apply, exactSolution, legal, type Player, type PuzzleBankFile, type RatedPuzzle } from '@gyeol/core';
import { answerLines, attemptAt, wrongLine } from '../src/lib/puzzle-answer';
import { moveLabel } from '../src/components/PuzzleAnswer';

const fixture = JSON.parse(readFileSync(new URL('../../../packages/core/test/puzzle-bank.fixture.json', import.meta.url), 'utf8')) as PuzzleBankFile;
const withSolution = (p: RatedPuzzle) => ({ ...p, solution: exactSolution(p, new ExactEndgame(5_000_000)) });
const line = withSolution(fixture.puzzles.find((p) => p.format !== 'move' && withSolution(p).solution.main.moves.length >= 3)!);

describe('퍼즐 해답 화면의 수순', () => {
  test('정답을 따라오다 틀린 수에서 그 자리의 반박을 찾는다', () => {
    const lines = answerLines(line);
    const main = lines.main.moves;
    expect(attemptAt(line, lines.main, [])).toBe(0);
    expect(attemptAt(line, lines.main, main.slice(0, 2))).toBe(2);
    // 두 수 뒤(다시 푸는 쪽 차례)에서 정답이 아닌 수
    let board = line.board, turn = line.player;
    for (const a of main.slice(0, 2)) { board = apply(board, turn, a).board; turn = -turn as Player; }
    const right = apply(board, turn, main[2]).board.join(',');
    const wrong = legal(board, turn).find((a) => apply(board, turn, a).board.join(',') !== right)!;
    const r = wrongLine(line, lines, 2, wrong);
    expect(r?.at).toBe(2);
    expect(r!.margin!).toBeLessThanOrEqual(0);
    // 정답 수순을 벗어난 시도는 자리를 정할 수 없다
    const first = legal(line.board, line.player).find((a) => apply(line.board, line.player, a).board.join(',') !== apply(line.board, line.player, main[0]).board.join(','))!;
    expect(attemptAt(line, lines.main, [first])).toBeNull();
  });

  test('해답이 없는 이전 은행은 저장된 풀이로 정답 수순만 만든다', () => {
    const { solution: _s, ...old } = line;
    const lines = answerLines(old);
    expect(lines.wrong).toEqual([]);
    expect(lines.main.moves).toEqual(line.solution.main.moves);
    expect(lines.main.margin).toBe(line.solution.main.margin);
  });

  test('AI 수순 뒤 종국 계산이 판정과 반대로 끝나면 종국 계산 앞에서 끊는다', () => {
    const s = line.solution;
    // 가짜: 앞 두 수는 AI 승률, 그 뒤는 종국 계산인데 정답 수순이 지는 것으로 끝난다
    const fake = { ...line, format: 'move' as const, judge: 'ai' as const, solution: { ...s, main: { ...s.main, exactFrom: 2, values: s.main.values.map((v, i) => i < 2 ? 0.6 : -1), margin: -1 } } };
    const lines = answerLines(fake);
    expect(lines.main.cut).toBe(true);
    expect(lines.main.moves).toEqual(s.main.moves.slice(0, 2));
    expect(lines.main.margin).toBeUndefined();
  });

  test('짧은 표기가 겹치는 수에는 돌린 방향 화살표를 붙인다', () => {
    let found = false;
    for (const p of fixture.puzzles) {
      const labels = legal(p.board, p.player).map((a) => moveLabel(p.board, p.player, a));
      const boards = new Map<string, string>();
      legal(p.board, p.player).forEach((a, i) => {
        const b = apply(p.board, p.player, a).board.join(',');
        // 서로 다른 판을 만드는 수는 이름도 달라야 한다
        if (boards.has(labels[i])) expect(boards.get(labels[i])).toBe(b);
        boards.set(labels[i], b);
        if (/[↑→↓←]$/.test(labels[i])) found = true;
      });
    }
    expect(found).toBe(true);
  });
});
