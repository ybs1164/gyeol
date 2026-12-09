"""Facing rule without the 5x5 extent limit, starting from one Brown tile (Green moves first).

Import this module before anything from `gyeol` or `facing`: it sets the board size for the whole process.
The 25-tile total, the facing placement rule, capture and the end of the game are unchanged.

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

import numpy as np  # noqa: E402

from facing.rules import FacingGame, ACTION_SIZE, PASS_ACTION  # noqa: E402,F401
from gyeol import GyeolLogic as L  # noqa: E402

assert L.N == N and L.LIMIT == LIMIT


def start_board():
    """One Brown tile in the middle. Its direction does not matter: all four are rotations of each other."""
    board = np.zeros((N, N), dtype=np.int8)
    board[N // 2, N // 2] = -1 * (3 + 1)
    return board


def extent(board):
    r0, r1, c0, c1 = L.bbox(board)
    return int(max(r1 - r0, c1 - c0) + 1)


class OpenBoardGame(FacingGame):
    def getInitBoard(self):
        return start_board()
