"""Shared constants."""
import cv2
import numpy as np

# files, next to the program
CALIB_FILE = "calibration.json"   # your camera/board setup (made on the /calibrate page)
EMPTY_FILE = "empty_board.png"
HIGHSCORE_FILE = "highscores.json"

R_SEARCH = 340          # mm from the bull: also looks at the black ring around the board
SAME_DART = 14          # pixels: a tip this close to a counted dart is that dart
LONE_AREA, LONE_EXTENT = 160, 20      # the smallest lone barrel that counts as a dart (pixels, and its length)
# shapes to clean up the difference picture with, and to glue the pieces of one dart together
K5 = np.ones((5, 5), np.uint8)
K7 = np.ones((7, 7), np.uint8)
K9 = np.ones((9, 9), np.uint8)
NARROW = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 29))
GLUE = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 29))
