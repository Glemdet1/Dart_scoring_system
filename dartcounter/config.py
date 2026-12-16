"""Shared constants."""
import cv2
import numpy as np

CALIB_FILE = "calibration.json"   # your camera/board setup (made on the /calibrate page)
EMPTY_FILE = "empty_board.png"
DEBUG_DIR = "debug"
WIN = "Dart scorer"
R_SEARCH = 340          # mm from the bull: also looks at the black ring around the board
SAME_DART = 14          # pixels: a tip this close to a counted dart is that dart
K5 = np.ones((5, 5), np.uint8)
K7 = np.ones((7, 7), np.uint8)
K9 = np.ones((9, 9), np.uint8)
LONE_AREA, LONE_EXTENT = 160, 20
NARROW = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 29))
GLUE = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 29))


