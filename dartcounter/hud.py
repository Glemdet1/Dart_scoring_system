"""Small status panel drawn in the camera window."""
import cv2
import numpy as np

from .board import draw_overlay, put_text


def _panel(img, x, y, w, h, alpha=0.55):
    sub = img[y:y + h, x:x + w]
    img[y:y + h, x:x + w] = (sub * (1 - alpha)).astype(np.uint8)


def draw_hud(img, scorer, still, show_overlay, H, fps=None, url=None):
    """Small status panel in the camera window. The real scoreboard is the web page."""
    if H is None:
        put_text(img, "NOT CALIBRATED - open the scoreboard page in a browser and calibrate there",
                 (15, 30), 0.7, (0, 0, 255), 2)
        return
    if show_overlay:
        draw_overlay(img, H)
    for tip, label in scorer.tips:
        p = (int(tip[0]), int(tip[1]))
        cv2.circle(img, p, 6, (0, 255, 0), 2, cv2.LINE_AA)
        put_text(img, label, (p[0] + 8, p[1] + 5), 0.6, (0, 255, 0), 2)
    g = scorer.game
    if scorer.det.ref is None:
        put_text(img, "Empty the board, then press B to take the reference picture",
                 (15, 30), 0.7, (0, 255, 255), 2)
        return
    n = len(g.names)
    _panel(img, 0, 0, 300, 50 + 34 * n + 120)
    x, y = 15, 30
    put_text(img, ("Cricket" if g.cricket else f"{g.start} " + ("double out" if g.double_out else "straight out")),
             (x, y), 0.6, (180, 180, 180), 1)
    y += 30
    for i, name in enumerate(g.names):
        cur = (i == g.cur) and not g.finished
        col = (0, 255, 255) if cur else (255, 255, 255)
        put_text(img, f"{'>' if cur else ' '} {name}", (x, y), 0.7, col, 2)
        put_text(img, f"{g.scores[i]}", (x + 215, y), 0.8, col, 2)
        y += 34
    y += 6
    for i in range(3):
        txt = f"{i + 1}: {g.turn[i][0]} = {g.turn[i][1]}" if i < len(g.turn) else f"{i + 1}: -"
        put_text(img, txt, (x, y), 0.65, (255, 255, 255) if i < len(g.turn) else (120, 120, 120))
        y += 26
    if len(g.turn) >= 3 and not g.finished:
        put_text(img, "Remove the darts", (x, y + 4), 0.65, (0, 200, 255), 2)
    if g.finished:
        put_text(img, f"{g.names[g.winner]} wins!", (x, y + 4), 0.8, (0, 255, 0), 2)
    status = ("waiting..." if not still else "ready") + (f"   {fps:.0f} fps" if fps else "")
    if url:
        status += f"   scoreboard: {url}"
    put_text(img, status, (15, img.shape[0] - 15), 0.5, (180, 180, 180))


