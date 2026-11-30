"""8.5 Overlap generation: where a back part may grow, and how far.

A reconstructed pixel of part P may only exist where an occluding part (higher z) has an
ORIGINAL, near-opaque pixel in the Idle pose. This is what guarantees that Idle compositing
still shows the source image, and that nothing is added outside the character silhouette.

Overlap length is not a fixed pixel count: tube targets use `overlap_ratio * measured joint width`
clamped to [overlap_min_px, overlap_max_px] (see contour_reconstructor); far-arm hidden width comes
from the near-arm reference widths. All numbers live in reconstruction_config.json.
"""
from __future__ import annotations

import numpy as np

from common import Module01, ReconError


def allowed_region(m01: Module01, part: str, occluders: list[str], min_alpha: int) -> np.ndarray:
    allowed = np.zeros(m01.owner.shape, bool)
    for o in occluders:
        if m01.z(o) <= m01.z(part):
            raise ReconError(f"'{o}' cannot occlude '{part}': its z-index is not higher")
        allowed |= m01.masks[o] & (m01.alpha >= min_alpha)
    return allowed & ~m01.masks[part]
