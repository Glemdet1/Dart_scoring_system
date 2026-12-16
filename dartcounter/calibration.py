"""Reading and writing calibration.json."""
import json, os

import numpy as np



from .config import CALIB_FILE


def load_calibration(shape):
    if not os.path.exists(CALIB_FILE):
        return None
    try:
        with open(CALIB_FILE) as f:
            d = json.load(f)
        if d["frame_size"] != [shape[1], shape[0]]:
            print("Saved calibration was made at a different resolution, recalibrate.")
            return None
        return np.array(d["H"], dtype=np.float64), d.get("mean_error_mm")
    except Exception as e:  # noqa: BLE001
        print("Could not load calibration:", e)
        return None


def save_calibration(H, err, img_pts, shape, source):
    with open(CALIB_FILE, "w") as f:
        json.dump({"frame_size": [shape[1], shape[0]], "H": H.tolist(),
                   "image_points": [list(map(float, p)) for p in img_pts],
                   "mean_error_mm": err, "source": str(source)}, f, indent=2)
    print(f"Saved {CALIB_FILE} (mean error {err:.2f} mm)")


def load_calibration_file():
    with open(CALIB_FILE) as f:
        d = json.load(f)
    return np.array(d["H"], dtype=np.float64), d["frame_size"], d.get("mean_error_mm")


