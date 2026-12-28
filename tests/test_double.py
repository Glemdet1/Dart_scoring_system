"""One dart must never count as two, and a board in the dark must not count at all.   python tests/test_double.py"""
import math, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
from dartcounter import Game, Scorer

H = np.array([[1, 0, -640], [0, 1, -360], [0, 0, 1]], dtype=np.float64)


def picture(*darts, light=120):
    """Darts as (x of the point, y of the point, with a gap?, half the width of the flight, how far it leans): a wide flight,
    a shaft (lost when there is a gap) and a barrel. Gap "pieces": of the barrel and the point only a few thin pieces can be
    seen. A dart leans around its hole, 15 pixels below the barrel: the back of its flight stands so many pixels to the side."""
    im = np.full((720, 1280, 3), light, np.uint8)
    for x, y, gap, *more in darts:
        w, lean = more + [14, 0][len(more):]
        at = lambda up, side=0: (int(round(x + side + lean * (up + 15) / 120)), y - up)
        cv2.fillPoly(im, [np.array([at(105, -w), at(105, w), at(68, w), at(68, -w)])], (15, 15, 15))
        if gap == "pieces":
            for a, b in ((58, 48), (38, 24), (14, 0)):
                cv2.rectangle(im, (x - 1, y - a), (x + 1, y - b), (15, 15, 15), -1)
        else:
            cv2.line(im, at(45 if gap else 68), at(0), (15, 15, 15), 9)
    return im


class Table:
    def __init__(self):
        self.game = Game("501", True, ["A", "B"])
        self.sc, self.t = Scorer(H, (720, 1280, 3), self.game, log=lambda m: None), 1.0
        self.sc.set_empty(picture())

    def show(self, *darts, light=120, frames=40):
        im = picture(*darts, light=light)
        for _ in range(frames):
            self.sc.process(im, self.t)
            self.t += 0.1


def test_flight_apart_from_its_dart_is_one_dart():
    for x, y in ((600, 300), (700, 420), (560, 360)):
        r = Table()
        r.show(); r.show((x, y, True))
        assert len(r.game.turn) == 1, (x, y, r.game.turn)


def test_flight_of_a_leaning_dart_is_a_part_of_it():
    """(23 Dec: the dart's direction was measured 15 degrees wrong, and its flight counted as a second dart)"""
    r = Table(); det, length = r.sc.det, r.sc.det.dart_length((600, 400))
    mask = np.zeros(det.roi.shape, bool)
    x, y = 600 + int(0.33 * length) - det.x0, 400 - int(0.95 * length) - det.y0
    mask[y - 10:y + 10, x - 8:x + 8] = True
    assert r.sc._part_of({"mask": mask}, (600, 400), (0.0, 1.0))
    mask[:] = False; mask[y - int(length):y + 10, x - 4:x + 4] = True      # a whole dart further up is not
    assert not r.sc._part_of({"mask": mask}, (600, 400), (0.0, 1.0))


def test_flight_that_comes_loose_later_is_not_a_new_dart():
    r = Table()
    r.show(); r.show((600, 300, False)); r.show((600, 300, True))
    assert len(r.game.turn) == 1, r.game.turn


def test_dart_in_the_air_does_not_count():
    """(27 Dec: the camera caught the next dart in the air, a streak in one single picture. It counted as a Miss, and the
    same dart counted once more when it landed)"""
    r = Table(); sc = r.sc
    r.show(); r.show((600, 300, False)); r.t += 1.6
    find, now = sc.det.find, picture((600, 300, False))
    air = now.copy(); cv2.line(air, (700, 60), (700, 170), (15, 15, 15), 7)
    # (the search takes the streak for a dart only when it looks at what is new, as it did in the recorded games)
    sc.det.find = lambda raw, known=None: [d for d in find(raw, known) if known is not None or d["tip"][0] < 650]
    still, sc.gate.update = sc.gate.update, lambda frame, t: True
    sc._time_to_read = lambda t: True
    sc.process(air, r.t); r.t += 0.26
    assert len(r.game.turn) == 1, r.game.turn
    sc.gate.update, sc.det.find = still, find
    del sc._time_to_read
    r.show((600, 300, False)); assert len(r.game.turn) == 1, r.game.turn
    r.show((600, 300, False), (700, 400, False)); assert len(r.game.turn) == 2, r.game.turn


def test_a_dart_whose_tip_jumps_does_not_wait():
    """(27 Dec: where darts touch, the camera's noise made the tip jump from reading to reading. The dart did not count
    before the next one landed, and then only one of the two was found)"""
    r = Table(); r.show(); r.show((600, 300, False)); find, n = r.sc.det.find, [0]
    def jumpy(raw, known=None):
        n[0] += 1
        return [d if d["tip"][0] < 650 else {**d, "tip": (d["tip"][0], d["tip"][1] + 7 * (n[0] % 2))} for d in find(raw, known)]
    r.sc.det.find = jumpy
    r.show((600, 300, False), (700, 400, False), frames=16)
    assert len(r.game.turn) == 2, r.game.turn


def test_nothing_new_in_a_picture_that_did_not_change():
    """Whatever the search comes up with when it looks at the same picture again, it is no new dart."""
    r, other = Table(), Table()
    other.show(); other.show((700, 400, False))
    r.show(); r.show((600, 300, False))
    find = r.sc.det.find
    r.sc.det.find = lambda raw, known=None: find(raw, known) + ([dict(other.sc.seen[0])] if known is not None else [])
    r.show((600, 300, False))
    assert len(r.game.turn) == 1, r.game.turn


def test_a_dart_found_alone_and_glued_to_its_neighbour_is_one_dart():
    """(28 Dec: a dart landed against a flight that looked different after it: both together came up as one more dart, with
    the same scored point. It counts once: not twice, and not never)"""
    r = Table(); det, length = r.sc.det, int(r.sc.det.dart_length((670, 253)))
    alone = np.zeros(det.roi.shape, bool); x, y = 670 - det.x0, 253 - det.y0
    alone[y - length:y - 12, x - 5:x + 5] = True
    glued = alone.copy(); glued[y - length:y - length + 45, x:x + 40] = True
    for lower in (252, 254):
        dart = {"mask": alone, "tip": (670, 252), "score_tip": (670, 253), "dir": (0.0, 1.0)}
        both = {"mask": glued, "tip": (653, 223), "score_tip": (671, lower), "dir": (0.0, 1.0)}
        for new in ([dart, both], [both, dart]):
            out = r.sc._drop_parts(new, None)
            assert len(out) == 1 and out[0] is dart, (lower, len(out))


def test_two_darts_side_by_side_are_two():
    r = Table()
    r.show(); r.show((600, 300, False)); r.show((600, 300, False), (650, 300, False))
    assert len(r.game.turn) == 2, r.game.turn
    r.show((600, 300, False), (650, 300, False), (700, 330, True))
    assert len(r.game.turn) == 3, r.game.turn


def test_two_darts_in_the_same_reading_are_two():
    r = Table()
    r.show(); r.show((600, 300, False), (680, 340, False))
    assert len(r.game.turn) == 2, r.game.turn


def test_three_darts_that_touch_are_not_an_empty_board():
    """(23 Dec: together they are one blob, too wide for a dart. The turn ended with the darts in the board, and the third
    dart was lost or counted for the next player)"""
    a, b, c = (560, 330, False, 20), (600, 330, False, 20), (641, 330, False, 20)
    r = Table()
    r.show(); r.show(a); r.show(a, b); r.show(a, b, c)
    assert r.game.cur == 0 and len(r.game.turn) == 3, r.game.turn
    r.show(b, c); assert r.game.cur == 0            # (pulled out one by one)
    r.show(); assert r.game.cur == 1 and not r.game.turn


def test_a_dart_whose_barrel_is_seen_in_pieces_is_read_at_its_point():
    """(24 Dec: only its flight was found, and the dart was read there: a Miss, or a field far above the right one)"""
    for x, y in ((600, 330), (700, 420), (570, 300)):
        r = Table()
        r.show(); r.show((x, y, "pieces"))
        assert len(r.game.turn) == 1 and math.dist(r.sc.darts[0]["score_tip"], (x, y)) < 6, (x, y, r.sc.darts[0]["score_tip"])
        r.show((x, y, "pieces"), (x + 90, y, "pieces"))                 # (and the same for a dart that joins it)
        assert len(r.game.turn) == 2 and math.dist(r.sc.darts[1]["score_tip"], (x + 90, y)) < 6, (x, y, r.sc.darts[1]["score_tip"])


def test_a_miss_right_above_a_dart_is_a_dart():
    """(24 Dec: it was taken for the loose flight of the dart below it)"""
    r = Table()
    r.show(); r.show((600, 225, False)); r.show((600, 225, False), (614, 160, False))
    assert [l for l, _ in r.game.turn] == ["5", "Miss"], r.game.turn


def test_a_piece_of_a_new_dart_never_gets_the_tip_of_a_counted_one():
    """(24 Dec) The new dart stands right above a counted one, and what is seen of both is one cluster: its lower end is the
    shaft of the counted dart (whose silver barrel is not seen)."""
    r = Table(); r.show(); r.show((600, 420, False)); sc, det = r.sc, r.sc.det
    def cluster(tip, top, *pictures):
        m = np.zeros(det.roi.shape, bool)
        for p in pictures:
            m |= det.crop(picture(p)) < 60
        return {"mask": m, "area": int(m.sum()), "tip": tip, "top": top, "dir": (0.0, 1.0), "end": tip}
    piece = cluster((604, 262), (604, 225), (604, 330, False))
    piece["mask"][262 - det.y0:] = False                                 # (only its flight changed since the last picture)
    both = cluster((602, 385), (604, 225), (604, 330, False), (600, 420, False))
    both["mask"][372 - det.y0:] = False
    assert sc._whole(piece, [both]) is piece
    right = cluster((640, 330), (640, 225), (640, 330, False))           # but the whole new dart, if it ends beside the old one
    left = dict(right, mask=right["mask"].copy(), area=900, tip=(640, 262)); left["mask"][262 - det.y0:] = False
    assert sc._whole(left, [right]) is right


def test_a_wire_behind_the_steel_point_is_not_the_point():
    """(24 Dec) In the picture of the camera at its full size the thin steel point was followed on along a wire of the board,
    up to 20 pixels too far. In the normal-size picture that wire is too faint, so it shows where the point ends."""
    big = lambda im: cv2.resize(im, (2560, 1440), interpolation=cv2.INTER_NEAREST)
    r = Table(); r.sc.set_empty(picture(), big(picture()))
    full = big(picture((600, 330, False)))
    cv2.line(full, (1200, 706), (1208, 806), (50, 50, 50), 2)                    # the wire (in the shadow of the dart)
    cv2.line(full, (1200, 660), (1200, 706), (15, 15, 15), 4)                    # the point: it ends at (600, 353)
    for _ in range(40):
        r.sc.process(cv2.resize(full, (1280, 720), interpolation=cv2.INTER_AREA), r.t, full); r.t += 0.1
    assert len(r.sc.darts) == 1 and math.dist(r.sc.darts[0]["score_tip"], (600, 353)) < 4, r.sc.darts


def test_a_counted_dart_that_moves_is_no_new_dart():
    """(24 Dec) The next dart touched a counted one, or bounced off it, and the counted dart leaned another way: it was
    counted once more, with nearly the same point."""
    for x, y in ((600, 330), (700, 420)):
        for lean in (-40, -24, -12, 12, 24, 40):
            for gap in (False, True):
                r, moved = Table(), (x, y, gap, 14, lean)
                for n, darts in ((1, [(x, y, gap)]), (1, [moved]), (2, [moved, (x - 90, y + 10, False)]),
                                 (3, [moved, (x - 90, y + 10, False, 14, 20), (x + 70, y, False)])):    # (hits the second one, and stays)
                    r.show(*darts, frames=16)
                    assert len(r.game.turn) == n, (x, y, lean, gap, darts, r.game.turn)


def test_a_dart_where_a_counted_one_fell_out_is_new():
    for lean in (-24, -12, 0, 12, 24):
        r = Table(); r.show(); r.show((600, 330, False)); r.show((600, 330, False), (700, 330, False))
        r.show((700, 330, False))                                                       # the first one falls out,
        assert len(r.game.turn) == 2, r.game.turn
        r.show((602, 332, False, 14, lean), (700, 330, False))                          # and the last one lands there
        assert len(r.game.turn) == 3, (lean, r.game.turn)


def test_two_darts_above_each_other_and_a_shaking_picture():
    r = Table(); r.show()
    for k in range(20):
        r.sc.process(picture((600 + k % 2, 250, False), (600, 420, False)), r.t); r.t += 0.1
    assert len(r.game.turn) == 2, r.game.turn


def test_light_off_counts_nothing():
    r = Table()
    r.show(); r.show(light=20)
    assert not r.game.turn and r.game.cur == 0
    r.show(); r.show((600, 300, False))
    assert len(r.game.turn) == 1


def test_nothing_counts_before_the_empty_picture_is_taken():
    from dartcounter.server import handle_action

    class Dbg:
        def log(self, m): pass
        def snap(self, *a): pass
    r, here = Table(), os.getcwd()
    r.sc.need_empty = True
    r.show(); r.show((600, 300, False))
    assert not r.game.turn
    tmp = tempfile.mkdtemp(); os.chdir(tmp)       # (the empty board picture is saved in the current folder)
    try:
        handle_action({"type": "reference"}, r.sc, r.game, picture(light=5), Dbg())
        assert r.sc.need_empty and not os.listdir(tmp)      # too dark: refused
        handle_action({"type": "reference"}, r.sc, r.game, picture(), Dbg())
        assert not r.sc.need_empty and os.listdir(tmp) == ["empty_board.png"]
        r.show(); r.show((600, 300, False))
        assert len(r.game.turn) == 1
        r.sc.need_empty = True
        handle_action({"type": "keep_reference"}, r.sc, r.game, picture(), Dbg())
        assert not r.sc.need_empty
    finally:
        os.chdir(here); shutil.rmtree(tmp)


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
