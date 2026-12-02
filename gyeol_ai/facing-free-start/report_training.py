"""Summarize a facing free-start training folder: which two-tile layouts look balanced right now.

Reads `best.pth.tar`, `opening_games.jsonl` and `training_metrics.jsonl` in --checkpoint and writes
`report.json` and `REPORT.md` to --out. Read-only for the training folder; safe to run while training.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
import math
from pathlib import Path

from facing_free_game import FacingFreeStartGame, placement
from facing_free_net import FacingFreeStartNet
from find_fair_opening import key
from gyeol import GyeolLogic as L
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('facing_free_evaluation', HERE / 'evaluate.py')
evaluation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluation)


def read_jsonl(path):
    rows = []
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass  # a run stopped mid-write can leave one partial last line
    return rows


def wilson(wins, n):
    if not n:
        return None
    p, z = wins / n, 1.96
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [center - half, center + half]


@torch.no_grad()
def setup_policy(game, net):
    """Probability that the current network's Brown picks each layout (summed over equivalent placements)."""
    first, player = game.getNextState(game.getInitBoard(), 1, placement(0, 0, 0))
    pi, _ = net.predict(game.getCanonicalForm(first, player))
    valid = game.getValidMoves(first, player)
    pi = pi * valid
    pi /= pi.sum()
    shares = defaultdict(float)
    for action in np.flatnonzero(valid):
        board, _ = game.getNextState(first, player, int(action))
        shares[key(board).hex()] += float(pi[action])
    return shares


def game_stats(records):
    n = len(records)
    wins = sum(r['result'] == 1 for r in records)
    return dict(games=n, green_wins=wins, green_win_rate=wins / n if n else None, wilson_95=wilson(wins, n),
                mean_margin=float(np.mean([r['margin'] for r in records])) if n else None)


def build(folder, recent):
    game = FacingFreeStartGame()
    net = FacingFreeStartNet(game)
    data = (folder / 'best.pth.tar').read_bytes()
    net.nnet.load_compatible(torch.load(io.BytesIO(data), map_location=net.device, weights_only=True)['state_dict'])
    net.nnet.eval()
    entries = evaluation.screen(game, net)
    shares = setup_policy(game, net)
    games = [g for g in read_jsonl(folder / 'opening_games.jsonl') if g.get('random_opponent') is None]
    windows = {'all': games, 'recent': games[-recent:]}
    by_key = {name: defaultdict(list) for name in windows}
    for name, rows in windows.items():
        for g in rows:
            by_key[name][g['opening_key']].append(g)
    for e in entries:
        e['brown_choice_share'] = shares.get(e['key'], 0.0)
        for name in windows:
            rows = by_key[name].get(e['key'], [])
            e[f'selfplay_{name}'] = game_stats(rows)
            e[f'selfplay_{name}_random_setup'] = game_stats([g for g in rows if g.get('setup_random')])
    metrics = read_jsonl(folder / 'training_metrics.jsonl')
    init = folder / 'initialization.json'
    return dict(
        generated_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'),
        model_sha256=hashlib.sha256(data).hexdigest(),
        initialization=json.loads(init.read_text(encoding='utf-8')) if init.exists() else None,
        iterations=len(metrics), accepted=sum(bool(m.get('accepted')) for m in metrics),
        last_iterations=[dict(run_id=m.get('run_id'), iteration=m.get('iteration'), new_wins=m.get('new_wins'),
                              previous_wins=m.get('previous_wins'), accepted=m.get('accepted')) for m in metrics[-5:]],
        selfplay_games=len(games), random_setup_games=sum(bool(g.get('setup_random')) for g in games),
        recent_window=len(windows['recent']), layouts=entries)


def pct(x):
    return '—' if x is None else f'{x:.0%}'


def render(report, limit=15):
    ranked = sorted(report['layouts'], key=lambda e: (e['balance_score'], e['id']))
    picked = sorted(report['layouts'], key=lambda e: -e['brown_choice_share'])[:5]
    original = next(e for e in report['layouts'] if e['original'])
    shown = ranked[:limit] + [e for e in picked + [original] if e not in ranked[:limit]]
    lines = ['# 1장 시작 · 2장 배치 학습 현황', '',
             f"{report['generated_utc']} · 모델 `{report['model_sha256'][:16]}` · 학습 회차 {report['iterations']}(채택 {report['accepted']}) · "
             f"자가대국 {report['selfplay_games']}판(그중 갈색 무작위 배치 {report['random_setup_games']}판)", '',
             '초록이 판 가운데에 1장을 놓고, 갈색이 두 번째 타일의 위치·방향을 고른 뒤 초록부터 정규 진행한다. '
             '가치는 두 장이 놓인 판에서 둘 차례(초록) 관점의 신경망 평가(−1~+1)이고, 0에 가까울수록 선후공이 비슷하다. '
             '방향별 범위는 같은 배치를 회전·반사한 8가지 평가의 최솟값~최댓값이다. 갈색 선택은 지금 모델이 그 배치를 고를 확률이다. '
             f"자가대국은 학습 중 모델이 바뀌며 둔 기록이라 참고치다(최근 {report['recent_window']}판 기준).", '',
             '| 배치 | 평균 가치 | 방향별 범위 | 갈색 선택 | 자가대국 판수 | 초록 승률 | 95% 구간 |',
             '|---|---:|---:|---:|---:|---:|---:|']
    for e in shown:
        s = e['selfplay_recent']
        lo, hi = e['value_range']
        ci = '—' if s['wilson_95'] is None else f"{s['wilson_95'][0]:.0%}–{s['wilson_95'][1]:.0%}"
        label = f"{e['id']} (지금 배치)" if e['original'] else str(e['id'])
        lines.append(f"| {label} | {e['value_mean']:+.3f} | {lo:+.2f}~{hi:+.2f} | {e['brown_choice_share']:.1%} | "
                     f"{s['games']} | {pct(s['green_win_rate'])} | {ci} |")
    lines += ['', '순서: 방향별 가치 절댓값의 최댓값이 작은 배치부터. 그 아래는 갈색이 가장 많이 고르는 배치와 지금 배치다.',
              '', '## 최근 학습 회차', '', '| 회차 | 새 모델 승 | 이전 모델 승 | 채택 |', '|---|---:|---:|---|']
    for m in report['last_iterations']:
        lines.append(f"| {m['run_id']}-{m['iteration']} | {m['new_wins']} | {m['previous_wins']} | {'예' if m['accepted'] else '아니오'} |")
    for e in shown[:5] + ([original] if original not in shown[:5] else []):
        lines += ['', f"## 배치 {e['id']}", '', '```text', L.board_to_str(np.array(e['board'], dtype=np.int8)), '```']
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--recent', type=int, default=2000, help='Self-play games in the recent window')
    opts = parser.parse_args()
    torch.set_num_threads(1)
    report = build(opts.checkpoint, opts.recent)
    opts.out.mkdir(parents=True, exist_ok=True)
    for name, text in (('report.json', json.dumps(report, ensure_ascii=False, indent=1)), ('REPORT.md', render(report))):
        pending = opts.out / (name + '.pending')
        pending.write_text(text, encoding='utf-8')
        pending.replace(opts.out / name)
    best = sorted(report['layouts'], key=lambda e: e['balance_score'])[:5]
    print('report', opts.out / 'REPORT.md', 'iterations', report['iterations'], 'games', report['selfplay_games'],
          'closest', [(e['id'], round(e['value_mean'], 3)) for e in best], flush=True)


if __name__ == '__main__':
    main()
