"""What is remembered about the camera and the board: calibration.json and the picture of the empty board."""
import json
import os

import cv2
import numpy as np

from .config import CALIB_FILE, EMPTY_FILE


def load_calibration():
    """(homography picture -> board, [width, height] of the pictures it is for, mean error in mm), or three times None."""
    try:
        with open(CALIB_FILE, encoding="utf-8") as f:
            d = json.load(f)
        H = np.array(d["H"], dtype=np.float64)
        if H.shape != (3, 3) or not np.isfinite(H).all() or abs(np.linalg.det(H)) < 1e-12:
            raise ValueError("no usable matrix in it")
        return H, d["frame_size"], d.get("mean_error_mm")
    except FileNotFoundError:
        print(f"{CALIB_FILE} not found.")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"Could not read {CALIB_FILE} ({e}).")
    return None, None, None


def save_calibration(H, err, img_pts, shape, source):
    # (written next to it first: when the power goes off in the middle, the old file is still there)
    with open(CALIB_FILE + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"frame_size": [shape[1], shape[0]], "H": H.tolist(),
                   "image_points": [list(map(float, p)) for p in img_pts],
                   "mean_error_mm": err, "source": str(source)}, f, indent=2)
    os.replace(CALIB_FILE + ".tmp", CALIB_FILE)
    print(f"Saved {CALIB_FILE} (mean error {err:.2f} mm)")


def load_empty_board(shape):
    """The last picture of the empty board, or None if there is none of this size."""
    img = cv2.imread(EMPTY_FILE) if os.path.exists(EMPTY_FILE) else None
    return img if img is not None and img.shape == shape else None


def save_empty_board(frame):
    tmp = EMPTY_FILE + ".tmp.png"
    if cv2.imwrite(tmp, frame):
        os.replace(tmp, EMPTY_FILE)


def forget_empty_board():
    """The camera or the board has moved."""
    try:
        os.remove(EMPTY_FILE)
    except OSError:
        pass
