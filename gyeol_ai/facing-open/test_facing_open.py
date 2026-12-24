"""Open-board facing variant: no 5x5 limit, one Brown tile to start (and the 29-tile pinwheel start).  python facing-open/test_facing_open.py"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from open_game import OpenBoardGame, N, LIMIT, ACTION_SIZE, start_board, extent  # first: sets the board size
from open_net import OpenBoardNet, SOURCE_N, embed_cells
from open_coach import OpenBoardCoach
from report_training import distinct_games
from facing import rules as F
from gyeol import GyeolLogic as L
from MCTS import MCTS
import numpy as np
import torch
from utils import dotdict

HERE = Path(__file__).resolve().parent
PINWHEEL = {'GYEOL_START': 'pinwheel', 'GYEOL_TOTAL_TILES': '29'}
ENV = {**os.environ, 'TQDM_DISABLE': '1', 'PYTHONDONTWRITEBYTECODE': '1'}


def play_line(game, length):
    """Grow a straight east-west line by always rotating the east end tile east and placing beyond it."""
    board, player = game.getInitBoard(), 1
    while L.tile_count(board) < length:
        r, c = max(zip(*np.nonzero(board)), key=lambda rc: rc[1])
        assert board[r, c] * player < 0
        action = F.encode_action(int(r) * N + int(c), 1, 1)
        board, player = game.getNextState(board, player, action)
    return board, player


class OpenBoardTests(unittest.TestCase):
    def test_start_and_first_moves(self):
        game = OpenBoardGame()
        self.assertEqual((N, LIMIT, ACTION_SIZE), (21, 19, 21 * 21 * 16 + 1))
        board = game.getInitBoard()
        self.assertEqual(L.tile_count(board), 1)
        self.assertEqual(board[N // 2, N // 2], -4)
        self.assertEqual(game.getGameEnded(board, 1), 0)
        valid = game.getValidMoves(board, 1)
        self.assertEqual(valid.sum(), 12)  # 3 new directions x 4 neighbours
        self.assertFalse(game.getValidMoves(board, -1)[:F.PASS_ACTION].any())  # Brown has nothing to rotate
        keys = {min(L.recenter(L.transform_board(game.getNextState(board, 1, int(a))[0], s)).tobytes()
                    for s in L.SYMMETRIES) for a in np.flatnonzero(valid)}
        self.assertEqual(len(keys), 3)

    def test_no_five_by_five_limit(self):
        game = OpenBoardGame()
        board, player = play_line(game, 12)
        self.assertEqual(extent(board), 12)
        r0, r1, c0, c1 = L.bbox(board)
        self.assertEqual((r0, r1 - r0), ((N - 1) // 2, 0))  # recentered, one row
        # The line can keep growing past 5 cells.
        widths = {extent(game.getNextState(board, player, int(a))[0])
                  for a in np.flatnonzero(game.getValidMoves(board, player))}
        self.assertEqual(widths, {12, 13})

    def test_technical_bound(self):
        game = OpenBoardGame()
        board, player = play_line(game, LIMIT)
        self.assertEqual(extent(board), LIMIT)
        r0, r1, c0, c1 = L.bbox(board)
        self.assertEqual((c0, N - 1 - c1), (1, 1))
        for action in np.flatnonzero(game.getValidMoves(board, player)):
            if action != F.PASS_ACTION:
                self.assertLessEqual(extent(game.getNextState(board, player, int(action))[0]), LIMIT)

    def test_symmetries_keep_legality(self):
        game = OpenBoardGame()
        rng = np.random.default_rng(3)
        board, player = game.getInitBoard(), 1
        for _ in range(9):
            board, player = game.getNextState(board, player, int(rng.choice(np.flatnonzero(game.getValidMoves(board, player)))))
        canonical = game.getCanonicalForm(board, player)
        valid = game.getValidMoves(canonical, 1).astype(float)
        for b, p in game.getSymmetries(canonical, valid / valid.sum()):
            np.testing.assert_array_equal(p > 0, game.getValidMoves(b, 1) > 0)

    def test_value_weights_embedded_in_the_middle(self):
        weight = torch.arange(2 * 3 * SOURCE_N * SOURCE_N, dtype=torch.float32).reshape(2, -1)
        out = embed_cells(weight, 3).reshape(2, 3, N, N)
        o = (N - SOURCE_N) // 2
        torch.testing.assert_close(out[:, :, o:o + SOURCE_N, o:o + SOURCE_N], weight.reshape(2, 3, SOURCE_N, SOURCE_N))
        self.assertEqual(float(out.abs().sum()), float(weight.abs().sum()))

    def test_initialize_train_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            source = tmp / 'facing.pth.tar'
            subprocess.run([sys.executable, '-c', (
                'import sys; sys.path.insert(0, sys.argv[1]);'
                'from facing.rules import FacingGame; from facing.network import FacingNet;'
                'FacingNet(FacingGame()).save_checkpoint(sys.argv[2], "facing.pth.tar")'),
                str(HERE.parent), str(tmp)], check=True,
                env={k: v for k, v in ENV.items() if k not in ('GYEOL_BOARD_N', 'GYEOL_LIMIT')})  # a regular 7x7 net
            run = tmp / 'run'
            command = [sys.executable, str(HERE / 'main.py'), '--checkpoint', str(run)]
            subprocess.run(command + ['--init-from', str(source), '--init-only'], check=True,
                           env=ENV)
            info = json.loads((run / 'initialization.json').read_text(encoding='utf-8'))
            self.assertEqual((info['board'], info['limit'], info['action_size']), (N, LIMIT, ACTION_SIZE))
            subprocess.run(command + ['--hours', '0', '--iterations', '1', '--games', '6', '--sims', '4',
                                      '--arena-games', '4', '--history', '2', '--threads', '1'],
                           check=True, env=ENV, capture_output=True)
            games = [json.loads(line) for line in (run / 'games.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertGreaterEqual(len(games), 6)
            for g in games:
                board, player = OpenBoardGame().getInitBoard(), 1
                for action in g['actions']:
                    board, player = OpenBoardGame().getNextState(board, player, action)
                self.assertEqual(OpenBoardGame().getGameEnded(board, 1), g['result'])
                self.assertEqual((int(np.sign(board).sum()), extent(board)), (g['margin'], g['extent']))
            out = tmp / 'report'
            subprocess.run([sys.executable, str(HERE / 'report_training.py'), '--checkpoint', str(run), '--out', str(out)],
                           check=True, env=ENV, capture_output=True)
            report = json.loads((out / 'report.json').read_text(encoding='utf-8'))
            self.assertEqual(report['iterations'], 1)
            self.assertEqual(len(report['first_moves']), 3)
            self.assertAlmostEqual(sum(m['policy'] for m in report['first_moves']), 1, places=4)
            text = (out / 'REPORT.md').read_text(encoding='utf-8')
            self.assertIn('백 1장 시작 · 총 25장', text)
            self.assertIn('흑(선공) 승률', text)
            self.assertNotIn('초록 승률', text)

    def test_pinwheel_with_29_tiles(self):
        env = {**ENV, **PINWHEEL}
        rules = subprocess.run([sys.executable, '-c', '''
import sys; sys.path.insert(0, sys.argv[1])
from open_game import OpenBoardGame, RULE, L, N
import numpy as np
game = OpenBoardGame()
start = game.getInitBoard()
r, _, c, _ = L.bbox(start)
assert RULE == 'facing-open-21x21-limit19-pinwheel-total29', RULE
assert start[r:r + 2, c:c + 2].tolist() == [[-1, -2], [-4, -3]] and L.tile_count(start) == 4
# Four-fold symmetric: 4 tiles x 2 open sides x 3 directions = 24 first moves, 6 up to rotation.
quarter_turns = L.SYMMETRIES[:4]
assert all((L.recenter(L.transform_board(start, s)) == start).all() for s in quarter_turns)
valid = np.flatnonzero(game.getValidMoves(start, 1))
keys = {min(L.recenter(L.transform_board(game.getNextState(start, 1, int(a))[0], s)).tobytes() for s in quarter_turns) for a in valid}
assert (len(valid), len(keys)) == (24, 6), (len(valid), len(keys))
rng = np.random.default_rng(5)
for _ in range(5):
    board, player = start, 1
    while not game.getGameEnded(board, 1):
        assert L.tile_count(board) < 29
        board, player = game.getNextState(board, player, int(rng.choice(np.flatnonzero(game.getValidMoves(board, player)))))
    assert L.tile_count(board) == 29
''', str(HERE)], env=env, capture_output=True, text=True)
        self.assertEqual(rules.returncode, 0, rules.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            main = [sys.executable, str(HERE / 'main.py'), '--checkpoint']
            subprocess.run(main + [str(tmp / 'old'), '--from-scratch', '--init-only'], check=True, env=ENV, capture_output=True)
            run = tmp / 'run'
            subprocess.run(main + [str(run), '--init-from-open', str(tmp / 'old/best.pth.tar'), '--init-only'],
                           check=True, env=env, capture_output=True)
            old, new = (torch.load(p / 'best.pth.tar', weights_only=True)['state_dict'] for p in (tmp / 'old', run))
            for key in old:
                torch.testing.assert_close(new[key], old[key], rtol=0, atol=0)
            info = json.loads((run / 'initialization.json').read_text(encoding='utf-8'))
            self.assertEqual((info['start'], info['total_tiles']), ('pinwheel', 29))
            # A folder never continues, or is reported, under another start or total.
            report = [sys.executable, str(HERE / 'report_training.py'), '--checkpoint', str(run), '--out', str(tmp / 'report')]
            for command in (main + [str(run), '--init-only'], report):
                self.assertNotEqual(subprocess.run(command, env=ENV, capture_output=True).returncode, 0)
            subprocess.run(main + [str(run), '--hours', '0', '--iterations', '1', '--games', '4', '--sims', '2',
                                   '--arena-games', '4', '--history', '2', '--threads', '1'],
                           check=True, env=env, capture_output=True)
            games = [json.loads(line) for line in (run / 'games.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertGreaterEqual(len(games), 4)
            self.assertTrue(all(g['moves'] - g['passes'] == 25 for g in games))  # 4 tiles + 25 placed = 29
            subprocess.run(report, check=True, env=env, capture_output=True)
            summary = json.loads((tmp / 'report/report.json').read_text(encoding='utf-8'))
            self.assertEqual((summary['start'], summary['total_tiles'], len(summary['first_moves'])), ('pinwheel', 29, 6))
            self.assertIn('총 29장', (tmp / 'report/REPORT.md').read_text(encoding='utf-8'))

    def test_default_seed_differs_between_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            seeds = []
            for name, extra in (('a', []), ('b', []), ('c', ['--seed', '7'])):
                run = Path(tmp) / name
                subprocess.run([sys.executable, str(HERE / 'main.py'), '--checkpoint', str(run), '--from-scratch',
                                '--init-only', *extra], check=True, env=ENV, capture_output=True)
                seeds.append(json.loads((run / 'initialization.json').read_text(encoding='utf-8'))['seed'])
        self.assertNotEqual(seeds[0], seeds[1])
        self.assertEqual(seeds[2], 7)

    def test_report_drops_replayed_games(self):
        records = [dict(id=i, actions=a) for i, a in enumerate(([1, 2], [3], [1, 2], [4], [3]))]
        self.assertEqual([r['id'] for r in distinct_games(records)], [0, 1, 3])

    def test_coach_episode_targets(self):
        game = OpenBoardGame()
        net = OpenBoardNet(game)
        with tempfile.TemporaryDirectory() as tmp:
            coach = OpenBoardCoach(game, net, dotdict(numMCTSSims=3, cpuct=1.5, dirichletAlpha=0.3, dirichletEps=0.25,
                                                      tempThreshold=8, seed=1, checkpoint=tmp))
            coach.mcts = MCTS(game, net, coach.args)
            examples = coach.executeEpisode()
            record = json.loads((Path(tmp) / 'games.jsonl').read_text(encoding='utf-8'))
        self.assertEqual(len(examples), record['moves'] * 8)
        # The first position is Green's (to move), so its target is Green's result.
        self.assertEqual(examples[0][2], record['result'])


if __name__ == '__main__':
    unittest.main()
