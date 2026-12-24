"""Facing rule without the 5x5 extent limit (Green moves first).

Import this module before anything from `gyeol` or `facing`: it sets the board size for the whole process.
The facing placement rule, capture and the end of the game are unchanged.

Two settings are read from the environment when this module is imported:
  GYEOL_START        one-brown (default): one Brown tile; pinwheel: four Brown tiles, 2x2, up-right / left-down
  GYEOL_TOTAL_TILES  tiles in a full game (default 25)

The board is 21x21, so the tile group may grow up to 19 cells in either direction (N-2: recentering must
leave an empty ring so every tile has room beside it). That is a technical bound, not a rule: random play
never went past 12 in 2,000 games, but 100-simulation self-play stretches into lines (13 was reached in 4 of
12 games on 15x15; on 21x21 the widest of 18 games was 18). A board wide enough for any game (27x27) costs
about 15x the 7x7 training time, too slow for the server. Reports count how often a game reaches the bound.
"""
import os
from pathlib import Path
import sys

N = 21
LIMIT = N - 2

ROOT = Path(__file__).resolve().parent.parent
if 'gyeol.GyeolLogic' in sys.modules and sys.modules['gyeol.GyeolLogic'].N != N:
    raise RuntimeError('Import open_game before gyeol: the board size is fixed when GyeolLogic is imported')
os.environ['GYEOL_BOARD_N'] = str(N)
os.environ['GYEOL_LIMIT'] = str(LIMIT)
sys.path.insert(0, str(ROOT))

TOTAL = int(os.environ.setdefault('GYEOL_TOTAL_TILES', '25'))
START = os.environ.setdefault('GYEOL_START', 'one-brown')

import numpy as np  # noqa: E402

from facing.rules import FacingGame, ACTION_SIZE, PASS_ACTION  # noqa: E402,F401
from gyeol import GyeolLogic as L  # noqa: E402

assert L.N == N and L.LIMIT == LIMIT and L.TOTAL_TILES == TOTAL

# Brown tiles as (row, column, direction) from the top left; 0-3 = up, right, down, left.
STARTS = {
    'one-brown': [(0, 0, 3)],  # the direction does not matter: all four are rotations of each other
    'pinwheel': [(0, 0, 0), (0, 1, 1), (1, 1, 2), (1, 0, 3)],
}
# Reports call the first player (Green, +1) 흑 and the second (Brown, -1) 백.
START_NAMES = {'one-brown': '백 1장', 'pinwheel': '백 4장 바람개비(↑→ / ←↓)'}
if START not in STARTS:
    raise ValueError(f'GYEOL_START must be one of {sorted(STARTS)} (got {START!r})')
if TOTAL <= len(STARTS[START]):
    raise ValueError(f'GYEOL_TOTAL_TILES={TOTAL} leaves nothing to place after {START}')
RULE = f'facing-open-{N}x{N}-limit{LIMIT}-' + (
    'one-brown-tile' if (START, TOTAL) == ('one-brown', 25) else f'{START}-total{TOTAL}')


def start_board():
    board = np.zeros((N, N), dtype=np.int8)
    for r, c, d in STARTS[START]:
        board[N // 2 + r, N // 2 + c] = -(d + 1)
    return L.recenter(board)


def extent(board):
    r0, r1, c0, c1 = L.bbox(board)
    return int(max(r1 - r0, c1 - c0) + 1)


class OpenBoardGame(FacingGame):
    def getInitBoard(self):
        return start_board()
