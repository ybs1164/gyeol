"""Summarize an open-board facing training folder: first-player balance, no 5x5 limit.
GYEOL_START and GYEOL_TOTAL_TILES must match the folder (see open_game).

Reads `best.pth.tar`, `games.jsonl` and `training_metrics.jsonl` in --checkpoint and writes `report.json` and
`REPORT.md` to --out. Read-only for the training folder; safe to run while training.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path

from open_game import OpenBoardGame, N, LIMIT, RULE, START, START_NAMES, TOTAL  # first: sets the board size
from open_net import OpenBoardNet
from gyeol import GyeolLogic as L
import numpy as np
import torch


def read_jsonl(path):
    rows = []
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass  # a run stopped mid-write can leave one partial last line
    return rows


def distinct_games(records):
    """Keep the first record of each move sequence: runs restarted with the same seed replay whole games."""
    first = {}
    for r in records:
        first.setdefault(tuple(r['actions']), r)
    return list(first.values())


def wilson(wins, n):
    if not n:
        return None
    p, z = wins / n, 1.96
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [center - half, center + half]


def game_stats(records):
    n = len(records)
    wins = sum(r['result'] == 1 for r in records)
    mean = (lambda k: float(np.mean([r[k] for r in records]))) if n else (lambda k: None)
    return dict(games=n, green_wins=wins, green_win_rate=wins / n if n else None, wilson_95=wilson(wins, n),
                mean_margin=mean('margin'), mean_moves=mean('moves'), mean_passes=mean('passes'),
                mean_extent=mean('extent'), at_limit=sum(bool(r['at_limit']) for r in records))


def symmetry_key(board):
    return min(L.recenter(L.transform_board(board, s)).tobytes() for s in L.SYMMETRIES)


@torch.no_grad()
def first_moves(game, net):
    """Network value of the start and of each distinct reply to it, all from Green's view."""
    start = game.getInitBoard()
    pi, value = net.predict(game.getCanonicalForm(start, 1))
    valid = game.getValidMoves(start, 1)
    pi = pi * valid  # the share among legal first moves, as MCTS uses it
    pi /= pi.sum()
    groups = defaultdict(lambda: dict(policy=0.0))
    for action in np.flatnonzero(valid):
        board, player = game.getNextState(start, 1, int(action))
        entry = groups[symmetry_key(board)]
        entry['policy'] += float(pi[action])
        if 'board' not in entry:
            _, v = net.predict(game.getCanonicalForm(board, player))
            entry.update(board=board.tolist(), value=-float(np.ravel(v)[0]), action=int(action))
    return float(np.ravel(value)[0]), sorted(groups.values(), key=lambda e: -e['policy'])


def build(folder, recent, block):
    game = OpenBoardGame()
    net = OpenBoardNet(game)
    data = (folder / 'best.pth.tar').read_bytes()
    net.nnet.load_compatible(torch.load(io.BytesIO(data), map_location=net.device, weights_only=True)['state_dict'])
    net.nnet.eval()
    start_value, replies = first_moves(game, net)
    recorded = [g for g in read_jsonl(folder / 'games.jsonl') if g.get('random_opponent') is None]
    games = distinct_games(recorded)
    windows = [dict(first=i + 1, last=min(i + block, len(games)), **game_stats(games[i:i + block]))
               for i in range(0, len(games), block)]
    metrics = read_jsonl(folder / 'training_metrics.jsonl')
    init = folder / 'initialization.json'
    trained = json.loads(init.read_text(encoding='utf-8')).get('rule') if init.exists() else RULE
    if trained != RULE:
        raise SystemExit(f'{folder} was trained with {trained}, not {RULE}')
    tail = games[-recent:]
    return dict(
        generated_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'), board=N, limit=LIMIT,
        rule=RULE, start=START, total_tiles=TOTAL,
        model_sha256=hashlib.sha256(data).hexdigest(),
        initialization=json.loads(init.read_text(encoding='utf-8')) if init.exists() else None,
        iterations=len(metrics), accepted=sum(bool(m.get('accepted')) for m in metrics),
        last_iterations=[dict(run_id=m.get('run_id'), iteration=m.get('iteration'), new_wins=m.get('new_wins'),
                              previous_wins=m.get('previous_wins'), accepted=m.get('accepted'),
                              new_first_wins=m.get('new_first_wins'), new_second_wins=m.get('new_second_wins'),
                              mean_moves=m.get('mean_moves')) for m in metrics[-8:]],
        selfplay_games=len(games), duplicate_games=len(recorded) - len(games), recent_window=len(tail), recent=game_stats(tail),
        recent_extent=dict(sorted(Counter(g['extent'] for g in tail).items())),
        blocks=windows, start_value=start_value, first_moves=replies)


def pct(x):
    return '—' if x is None else f'{x:.0%}'


def ci(s):
    return '—' if s['wilson_95'] is None else f"{s['wilson_95'][0]:.0%}–{s['wilson_95'][1]:.0%}"


def render(report):
    r = report['recent']
    lines = [f"# 5×5 제한 없음 · {START_NAMES[report['start']]} 시작 · 총 {report['total_tiles']}장 학습 현황", '',
             f"{report['generated_utc']} · 모델 `{report['model_sha256'][:16]}` · 학습 회차 {report['iterations']}"
             f"(채택 {report['accepted']}) · 자가대국 {report['selfplay_games']}판"
             f"(중복 기록 {report['duplicate_games']}판 제외)", '',
             f"판 가운데 {START_NAMES[report['start']]}에서 흑(선공, 게임의 초록)이 먼저 두고 백(후공, 갈색)이 뒤따른다. 범위 제한이 없고(기술적 상한 {report['limit']}칸, "
             f"{report['board']}×{report['board']} 판), 총 {report['total_tiles']}장을 놓으면 끝난다. 마주보기·포획은 정식 규칙과 같다. "
             '자가대국은 학습 중 모델이 바뀌며 둔 기록이라 참고치다.', '',
             f"## 최근 {report['recent_window']}판", '',
             '| 흑(선공) 승률 | 95% 구간 | 흑 평균 타일 차 | 평균 수 | 평균 패스 | 평균 최대 범위 | 상한 도달 |',
             '|---:|---:|---:|---:|---:|---:|---:|']
    if r['games']:
        lines.append(f"| {pct(r['green_win_rate'])} | {ci(r)} | {r['mean_margin']:+.2f} | {r['mean_moves']:.1f} | "
                     f"{r['mean_passes']:.2f} | {r['mean_extent']:.1f} | {r['at_limit']}판 |")
    lines += ['', '최대 범위(가로·세로 중 긴 쪽) 분포: ' +
              (', '.join(f'{k}칸 {v}판' for k, v in report['recent_extent'].items()) or '—'), '',
              '## 추이', '', '| 판 | 흑 승률 | 95% 구간 | 흑 평균 타일 차 | 평균 최대 범위 |', '|---|---:|---:|---:|---:|']
    for b in report['blocks']:
        lines.append(f"| {b['first']}–{b['last']} | {pct(b['green_win_rate'])} | {ci(b)} | {b['mean_margin']:+.2f} | "
                     f"{b['mean_extent']:.1f} |")
    lines += ['', '## 신경망 평가 (흑 관점, −1~+1)', '',
              f"시작 판 가치 {report['start_value']:+.3f}. 첫 수(대칭 제외)별 둔 직후 가치와 지금 모델이 고를 확률:", '',
              '| 첫 수 | 둔 직후 가치 | 정책 |', '|---|---:|---:|']
    for i, m in enumerate(report['first_moves'], 1):
        lines.append(f"| {i} | {m['value']:+.3f} | {m['policy']:.1%} |")
    lines += ['', '## 최근 학습 회차', '', '| 회차 | 새 모델 승 | 이전 모델 승 | 새 모델 선공 승 | 새 모델 후공 승 | 평균 수 | 채택 |',
              '|---|---:|---:|---:|---:|---:|---|']
    for m in report['last_iterations']:
        lines.append(f"| {m['run_id']}-{m['iteration']} | {m['new_wins']} | {m['previous_wins']} | {m['new_first_wins']} | "
                     f"{m['new_second_wins']} | {m['mean_moves']:.1f} | {'예' if m['accepted'] else '아니오'} |")
    for i, m in enumerate(report['first_moves'][:3], 1):
        board = np.array(m['board'], dtype=np.int8)
        r0, r1, c0, c1 = L.bbox(board)
        crop = board[max(r0 - 1, 0):r1 + 2, max(c0 - 1, 0):c1 + 2]
        lines += ['', f'### 첫 수 {i}', '', '```text',
                  '\n'.join(' '.join(' · ' if v == 0 else ('흑' if v > 0 else '백') + L.ARROWS[L.direction(v)]
                                     for v in row) for row in crop), '```']
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--recent', type=int, default=1000, help='Self-play games in the recent window')
    parser.add_argument('--block', type=int, default=500, help='Self-play games per trend row')
    opts = parser.parse_args()
    torch.set_num_threads(1)
    report = build(opts.checkpoint, opts.recent, opts.block)
    opts.out.mkdir(parents=True, exist_ok=True)
    for name, text in (('report.json', json.dumps(report, ensure_ascii=False, indent=1)), ('REPORT.md', render(report))):
        pending = opts.out / (name + '.pending')
        pending.write_text(text, encoding='utf-8')
        pending.replace(opts.out / name)
    r = report['recent']
    print('report', opts.out / 'REPORT.md', 'iterations', report['iterations'], 'games', report['selfplay_games'],
          'duplicates', report['duplicate_games'],
          'green', r['green_win_rate'], 'extent', r['mean_extent'], 'at_limit', r['at_limit'],
          'start value', round(report['start_value'], 3), flush=True)


if __name__ == '__main__':
    main()
