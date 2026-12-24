"""Optional helper detector: a small YOLOX-tiny model (Apache-2.0) run with onnxruntime.

Needs `py -m pip install onnxruntime` and models/dart_yolox.onnx. YOLOX: https://github.com/Megvii-BaseDetection/YOLOX.
The model finds darts in the board area (also darts that hang at the top edge or stand close together). It only gives a box
around each: the program then finds the point itself (Scorer._helper_extra).
"""
import os

import cv2
import numpy as np

CROP = (330 / 1280, 60 / 720, 960 / 1280, 560 / 720)   # board area the model was trained on (630 x 500 px)
SIZE = (512, 640)                                       # model input (height, width)
CONF, NMS = 0.3, 0.45
THREADS = 2                                             # processor cores it may use


def _model_path(name):
    """The model file: models/ folder next to helpers/ (or next to this file)."""
    here = os.path.dirname(os.path.abspath(__file__))
    for d in (os.path.join(os.path.dirname(here), "models"), here):
        if os.path.exists(os.path.join(d, name)):
            return os.path.join(d, name)
    return os.path.join(os.path.dirname(here), "models", name)


class _Onnx:
    def __init__(self, path):
        import onnxruntime as ort
        # Without these settings it takes every core, and its threads keep spinning between two pictures: with darts in
        # the board the whole computer stood at 100 % (23 Dec 2026).
        o = ort.SessionOptions()
        o.intra_op_num_threads, o.inter_op_num_threads = THREADS, 1
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.sess = ort.InferenceSession(path, sess_options=o, providers=["CPUExecutionProvider"])
        grids, strides = [], []
        for s in (8, 16, 32):
            h, w = SIZE[0] // s, SIZE[1] // s
            xv, yv = np.meshgrid(np.arange(w), np.arange(h))
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((h * w, 1), s))
        self.grid, self.stride = np.concatenate(grids), np.concatenate(strides)

    def boxes(self, frame):
        H, W = frame.shape[:2]
        x0, y0, x1, y1 = int(CROP[0] * W), int(CROP[1] * H), int(CROP[2] * W), int(CROP[3] * H)
        crop = cv2.resize(frame[y0:y1, x0:x1], (630, 500))
        r = min(SIZE[0] / 500, SIZE[1] / 630)
        img = cv2.resize(crop, (int(630 * r), int(500 * r)))
        pad = np.full((SIZE[0], SIZE[1], 3), 114, np.uint8)
        pad[:img.shape[0], :img.shape[1]] = img
        inp = pad.transpose(2, 0, 1)[None].astype(np.float32)
        out = self.sess.run(None, {self.sess.get_inputs()[0].name: inp})[0][0]
        xy = (out[:, :2] + self.grid) * self.stride
        wh = np.exp(out[:, 2:4]) * self.stride
        score = out[:, 4] * out[:, 5:].max(1)
        keep = score > CONF
        if not keep.any():
            return []
        xy, wh, score = xy[keep], wh[keep], score[keep]
        boxes = np.concatenate((xy - wh / 2, wh), 1)
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), score.tolist(), CONF, NMS)
        res = []
        sx, sy = (x1 - x0) / 630.0, (y1 - y0) / 500.0
        for i in np.array(idx).reshape(-1):
            bx, by, bw, bh = boxes[i] / r
            res.append((x0 + bx * sx, y0 + by * sy, x0 + (bx + bw) * sx, y0 + (by + bh) * sy))
        return res


def load():
    return _Onnx(_model_path("dart_yolox.onnx"))
