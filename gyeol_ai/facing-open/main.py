"""Self-play training for the open-board facing rule (no 5x5 limit, one Brown tile to start)."""
import argparse
from datetime import datetime, timezone
import importlib.util
import json
import logging
from pathlib import Path
import random
import secrets

from open_game import OpenBoardGame, ROOT, N, LIMIT  # first: sets the board size
from open_coach import OpenBoardCoach
from open_net import OpenBoardNet
from gyeol.pytorch.NNet import args as net_args
import numpy as np
import torch
from utils import dotdict

HERE = Path(__file__).resolve().parent
RULE = f'facing-open-{N}x{N}-limit{LIMIT}-one-brown-tile'


def settings(folder):
    spec = importlib.util.spec_from_file_location('open_board_training_settings', ROOT / 'main.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = dotdict(module.args.copy())
    config.update(checkpoint=str(folder), load_folder_file=(str(folder), 'best.pth.tar'))
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hours', type=float, default=5)
    parser.add_argument('--iterations', type=int, default=1000)
    parser.add_argument('--games', type=int, default=100)
    parser.add_argument('--sims', type=int, default=100)
    parser.add_argument('--seed', type=int, default=None,
                        help='Default: a new random seed per run (a fixed one replays the same games on every restart)')
    parser.add_argument('--checkpoint', type=Path, default=HERE / 'temp')
    parser.add_argument('--init-from', type=Path, help='Regular 7x7 facing weights for a new checkpoint folder')
    parser.add_argument('--from-scratch', action='store_true')
    parser.add_argument('--init-only', action='store_true', help='Initialize or validate checkpoint without training')
    parser.add_argument('--arena-games', type=int, default=None, help='Arena games per iteration (default 40)')
    parser.add_argument('--history', type=int, default=None, help='Self-play iterations kept for training (default 10)')
    parser.add_argument('--threads', type=int, default=None, help='Torch threads for training (default: all CPUs)')
    opts = parser.parse_args()
    if (not np.isfinite(opts.hours) or opts.hours < 0 or opts.iterations < 1
            or opts.games < 4 or opts.sims < 2):
        parser.error('finite hours >= 0, iterations >= 1, games >= 4, sims >= 2 required')
    if opts.arena_games is not None and (opts.arena_games < 4 or opts.arena_games % 2):
        parser.error('--arena-games must be even and at least 4')
    if opts.history is not None and opts.history < 1:
        parser.error('--history must be at least 1')
    if opts.threads is not None:
        if opts.threads < 1:
            parser.error('--threads must be at least 1')
        net_args['train_threads'] = opts.threads
    if opts.from_scratch and opts.init_from:
        parser.error('--from-scratch and --init-from are mutually exclusive')
    folder = opts.checkpoint.resolve()
    best = folder / 'best.pth.tar'
    if best.exists() and (opts.from_scratch or opts.init_from):
        parser.error('Checkpoint already exists; choose a new --checkpoint folder for initialization')
    source = opts.init_from or ROOT / 'facing/temp/best.pth.tar'
    if not best.exists() and not opts.from_scratch and not source.is_file():
        parser.error(f'Facing checkpoint missing: {source}; use --init-from or --from-scratch')
    if opts.seed is None:
        opts.seed = secrets.randbits(31)
    random.seed(opts.seed)
    np.random.seed(opts.seed)
    torch.manual_seed(opts.seed)
    game = OpenBoardGame()
    net = OpenBoardNet(game)
    folder.mkdir(parents=True, exist_ok=True)
    if best.exists():
        net.load_checkpoint(str(folder), best.name)
    else:
        metadata = dict(method='random initialization')
        if not opts.from_scratch:
            metadata = net.initialize_from_facing(source)
        metadata.update(created_utc=datetime.now(timezone.utc).isoformat(), rule=RULE,
                        board=N, limit=LIMIT, action_size=game.getActionSize(), seed=opts.seed)
        net.save_checkpoint(str(folder), best.name)
        (folder / 'initialization.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    if opts.init_only:
        print(f'Ready: {best} ({RULE}, actions={game.getActionSize()})')
        return
    config = settings(folder)
    config.update(timeLimitHours=opts.hours, numIters=opts.iterations,
                  numEps=opts.games, numMCTSSims=opts.sims, seed=opts.seed)
    if opts.arena_games is not None:
        config.arenaCompare = opts.arena_games
    if opts.history is not None:
        config.numItersForTrainExamplesHistory = opts.history
    config.fixedValGames = min(config.fixedValGames, max(0, opts.games - 4))
    coach = OpenBoardCoach(game, net, config)
    coach.loadTrainExamples()
    logging.info('Open-board facing training: %s (%s, actions=%d, seed=%d)', folder, RULE, game.getActionSize(), opts.seed)
    coach.learn()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    main()
