"""Facing network on the 15x15 open board, warm-started from a 7x7 facing checkpoint."""
import hashlib
import io

import torch

from facing.network import FacingNet
from open_game import N

SOURCE_N = 7
# Fully connected heads read the value convolution per cell; every other layer is convolutional or pooled.
CELL_LAYERS = ('v_fc1.weight', 'm_fc1.weight')


def embed_cells(weight, channels):
    """(out, channels*7*7) -> (out, channels*15*15) with the 7x7 grid in the middle and zeros around it.

    Recentering puts a group of height h at row (n-h)//2, so a position that fits on 7x7 sits exactly
    4 rows and columns further in on 15x15 and reads the same weights.
    """
    out = weight.shape[0]
    grid = weight.reshape(out, channels, SOURCE_N, SOURCE_N)
    result = weight.new_zeros(out, channels, N, N)
    offset = (N - SOURCE_N) // 2
    result[:, :, offset:offset + SOURCE_N, offset:offset + SOURCE_N] = grid
    return result.reshape(out, channels * N * N)


class OpenBoardNet(FacingNet):
    def initialize_from_open(self, path):
        """Copy every weight of another open-board checkpoint (same board size, any start or tile total)."""
        snapshot = path.read_bytes()
        self.nnet.load_state_dict(torch.load(io.BytesIO(snapshot), map_location=self.device, weights_only=True)['state_dict'])
        self.nnet.eval()
        return dict(source=str(path.resolve()), sha256=hashlib.sha256(snapshot).hexdigest(),
                    method='all weights of an open-board checkpoint')

    def initialize_from_facing(self, path):
        snapshot = path.read_bytes()
        source = torch.load(io.BytesIO(snapshot), map_location=self.device, weights_only=True)['state_dict']
        target = self.nnet.state_dict()
        for key, value in source.items():
            if key not in target:
                raise ValueError(f'Unexpected key in facing checkpoint: {key}')
            if key in CELL_LAYERS:
                value = embed_cells(value, value.shape[1] // (SOURCE_N * SOURCE_N))
            if value.shape != target[key].shape:
                raise ValueError(f'{key}: {tuple(value.shape)} does not fit {tuple(target[key].shape)}')
            target[key] = value
        self.nnet.load_state_dict(target, strict=True)
        self.nnet.eval()
        missing = sorted(set(target) - set(source))
        return dict(source=str(path.resolve()), sha256=hashlib.sha256(snapshot).hexdigest(),
                    method=f'facing {SOURCE_N}x{SOURCE_N} weights; value/margin cell weights embedded in the '
                           f'middle of {N}x{N}, zero outside',
                    freshly_initialized=missing)
