"""The ways to finish a score: 40 -> D20, 121 -> T20 T11 D14 ..."""
import functools

# every field: (label, points, may it be the last dart with a double out?)
FIELDS = [f for n in range(20, 0, -1) for f in ((f"T{n}", 3 * n, False), (f"D{n}", 2 * n, True), (str(n), n, False))]
FIELDS += [("Bull", 50, True), ("25", 25, False)]
# how much players like a double at the end: 0 is the favourite
LIKED = {f"D{n}": k for k, n in enumerate((20, 16, 8, 10, 12, 18, 4, 6, 14, 2, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19))}
LIKED["Bull"] = LIKED["D3"]


@functools.lru_cache(maxsize=None)
def checkouts(rem, darts, double_out=True, limit=3):
    """The best ways to finish `rem` in at most `darts` darts, the shortest first. With a double out: a favourite double
    (D20, D16, D8 ...) and the big trebles before it. Without: single fields rather than rings."""
    if rem < (2 if double_out else 1) or rem > 60 * darts:
        return []
    found = []

    def search(left, k, seq):
        """All ways to finish with exactly k more darts (the darts before the last one from big to small)."""
        for label, pts, double in FIELDS:
            if k == 1:
                # (a double at the end, or else the smallest dart: then T20 20 is not shown as 20 T20 too)
                if pts == left and (double if double_out else not seq or pts <= seq[-1][1]):
                    found.append(seq + [label])
            elif pts < left and (not seq or pts <= seq[-1][1]):
                search(left - pts, k - 1, seq + [(label, pts)])

    def effort(way):
        if not double_out:
            return sum(label[0] in "TDB" for label in way)
        return LIKED[way[-1]] + 3 * sum(label not in ("T20", "T19", "T18") for label in way[:-1])

    for k in range(1, darts + 1):
        search(rem, k, [])
        if found:
            break
    ways = [[f if isinstance(f, str) else f[0] for f in way] for way in found]
    return sorted(ways, key=effort)[:limit]
