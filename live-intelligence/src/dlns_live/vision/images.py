"""Image files that come with the program."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def read_image(path: Path, flags: int = cv2.IMREAD_COLOR) -> np.ndarray | None:
    """`cv2.imread`, also for a path with accents: on Windows that one cannot open
    C:\\Users\\<name with é> (Claude r7 #2). None if there is no such file or it is no image."""
    try:
        data = np.frombuffer(path.read_bytes(), np.uint8)
    except FileNotFoundError:
        return None
    return cv2.imdecode(data, flags) if data.size else None
