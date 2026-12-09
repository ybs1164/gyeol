"""Coach that also records every self-play game's result and board extent."""
import json
from pathlib import Path
import uuid

import numpy as np

from Coach import Coach
from open_game import LIMIT, extent
from facing.rules import PASS_ACTION


class OpenBoardCoach(Coach):
    def __init__(self, game, nnet, args):
        super().__init__(game, nnet, args)
        self.session_id = uuid.uuid4().hex

    def executeEpisode(self, random_opponent=None):
        examples, actions = [], []
        board, player = self.game.getInitBoard(), 1
        while True:
            canonical = self.game.getCanonicalForm(board, player)
            pi = self.mcts.getActionProb(canonical, temp=1)
            for b, p in self.game.getSymmetries(canonical, pi):
                idx = np.flatnonzero(p)
                examples.append((b, player, (idx.astype(np.int16), p[idx].astype(np.float32))))
            if player == random_opponent:
                action = int(np.random.choice(np.flatnonzero(self.game.getValidMoves(board, player))))
            elif len(actions) + 1 < self.args.tempThreshold:
                action = int(np.random.choice(len(pi), p=pi))
            else:
                action = int(np.random.choice(np.flatnonzero(pi == pi.max())))
            actions.append(action)
            board, player = self.game.getNextState(board, player, action)
            result = self.game.getGameEnded(board, 1)
            if result:
                widest = extent(board)  # tiles never leave the board, so the last extent is the widest
                record = dict(session=self.session_id, random_opponent=random_opponent,
                              result=float(result), margin=int(np.sign(board).sum()),
                              moves=len(actions), passes=sum(a == PASS_ACTION for a in actions),
                              extent=widest, at_limit=widest >= LIMIT, actions=actions,
                              seed=self.args.seed)
                folder = Path(self.args.checkpoint)
                folder.mkdir(parents=True, exist_ok=True)
                with (folder / 'games.jsonl').open('a', encoding='utf-8') as f:
                    f.write(json.dumps(record) + '\n')
                return [(b, p, result if owner == 1 else -result) for b, owner, p in examples]
