"""Turns saved debug pictures into a labelled picture set for training a dart detector.

The classic detector finds the darts; its boxes become the labels (YOLO text format), so check the result by eye
before training. Pictures are cropped around the board.

Usage (project root):
  python tools/build_detector_dataset.py --debug debug --calibration calibration.json --out dataset
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
import dartcounter as ds

ap = argparse.ArgumentParser()
ap.add_argument("--debug", default="debug")
ap.add_argument("--calibration", default="calibration.json")
ap.add_argument("--out", default="dataset")
ap.add_argument("--val-from", default="220000", help="debug pictures with a time stamp (HHMMSS) from this on go to the validation set")
ap.add_argument("--crop", default="330,60,960,560", help="x0,y0,x1,y1 of the crop in the 1280-wide picture")
a = ap.parse_args()

H = np.array(json.load(open(a.calibration))["H"])
X0, Y0, X1, Y1 = map(int, a.crop.split(","))
w, h = X1 - X0, Y1 - Y0
for sp in ("train", "val"):
    os.makedirs(os.path.join(a.out, sp, "images"), exist_ok=True)
    os.makedirs(os.path.join(a.out, sp, "labels"), exist_ok=True)


def to1280(im):
    return cv2.resize(im, (1280, 720)) if im.shape[1] != 1280 else im


def seconds(f):
    return int(f[:2]) * 3600 + int(f[2:4]) * 60 + int(f[4:6])


files = sorted(f for f in os.listdir(a.debug) if f.endswith(".jpg") and not f.endswith("_full.jpg"))
det, prev, n = None, None, {"train": 0, "val": 0}
for f in files:
    tag = f.split("_")[2].split(".")[0]
    im = to1280(cv2.imread(os.path.join(a.debug, f)))
    if prev is not None and seconds(f) - prev > 600:
        det = None          # a long pause: the empty board picture is probably out of date
    prev = seconds(f)
    if tag == "empty":
        det = ds.DartDetector(H, im.shape)
        det.set_empty(im)
        continue
    if det is None:
        continue
    found = det.find(det.look(im))
    split = "val" if f[:6] >= a.val_from else "train"
    name = f[:-4]
    cv2.imwrite(os.path.join(a.out, split, "images", name + ".jpg"), im[Y0:Y1, X0:X1])
    lines = []
    for d in found:
        ys, xs = np.where(d["mask"])
        x0, x1 = xs.min() + det.x0 - X0 - 6, xs.max() + det.x0 - X0 + 6
        y0, y1 = ys.min() + det.y0 - Y0 - 6, ys.max() + det.y0 - Y0 + 6
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        lines.append(f"0 {(x0+x1)/2/w:.5f} {(y0+y1)/2/h:.5f} {(x1-x0)/w:.5f} {(y1-y0)/h:.5f}")
    with open(os.path.join(a.out, split, "labels", name + ".txt"), "w") as fh:
        fh.write("\n".join(lines))
    n[split] += 1
print(n)
