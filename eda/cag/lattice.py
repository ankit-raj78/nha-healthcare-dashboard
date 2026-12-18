"""Read a ruled PDF table into rows of cells, from its borders and characters.

The CAG reports are Word documents printed to PDF. Their tables are ruled, and
three things about them defeat a plain text dump:

- A district or block is written ONCE, in a cell merged down every row it covers.
  Text alone shows the label somewhere near the middle of that span and nothing
  about where the span ends. The borders do: the label's cell is bounded by the
  nearest horizontal border that actually crosses its column.
- That label is often rotated a quarter turn, so its characters come out stacked
  and in reverse.
- Borders are drawn as thin filled rectangles, cell by cell, and header cells
  carry shading rectangles of their own. Treating every rectangle edge as a
  border splits one column into three.

So this module works from geometry. `border_segments` keeps only what is a
border, `Grid` answers "which cell is this point in", and `grid_rows` walks the
finest row partition and reads each cell's text, repeating a merged cell on
every row it spans.

Only `page_rows` touches pdfplumber; everything else takes plain dicts and is
tested without a PDF.
"""

from collections import namedtuple

Seg = namedtuple(
    "Seg", "pos lo hi"
)  # h: pos=y, lo..hi = x extent; v: pos=x, lo..hi = y extent
Row = namedtuple("Row", "top bottom cells boxes")

THIN = 1.5  # a rectangle this thin is a border, not a shaded cell
MIN_LEN = 3.0  # shorter than this is a corner dot
POS_TOL = 1.5  # pieces within this of each other lie on one line
GAP_TOL = 2.5  # pieces of one line this close are joined


# ---------------------------------------------------------------- borders


def border_segments(rects, lines):
    """(horizontal, vertical) border pieces from a page's rectangles and lines."""
    h, v = [], []
    for r in rects:
        w, ht = r["x1"] - r["x0"], r["bottom"] - r["top"]
        if ht <= THIN and w > MIN_LEN:
            h.append(Seg((r["top"] + r["bottom"]) / 2, r["x0"], r["x1"]))
        elif w <= THIN and ht > MIN_LEN:
            v.append(Seg((r["x0"] + r["x1"]) / 2, r["top"], r["bottom"]))
        elif r.get("stroke") and w > MIN_LEN and ht > MIN_LEN:
            h += [Seg(r["top"], r["x0"], r["x1"]), Seg(r["bottom"], r["x0"], r["x1"])]
            v += [
                Seg(r["x0"], r["top"], r["bottom"]),
                Seg(r["x1"], r["top"], r["bottom"]),
            ]
    for ln in lines:
        w, ht = abs(ln["x1"] - ln["x0"]), abs(ln["bottom"] - ln["top"])
        if ht <= THIN and w > MIN_LEN:
            h.append(
                Seg(
                    (ln["top"] + ln["bottom"]) / 2,
                    min(ln["x0"], ln["x1"]),
                    max(ln["x0"], ln["x1"]),
                )
            )
        elif w <= THIN and ht > MIN_LEN:
            v.append(
                Seg(
                    (ln["x0"] + ln["x1"]) / 2,
                    min(ln["top"], ln["bottom"]),
                    max(ln["top"], ln["bottom"]),
                )
            )
    return h, v


def merge_segments(segs, pos_tol=POS_TOL, gap_tol=GAP_TOL):
    """Join pieces that lie on one line and touch, so a border drawn cell by
    cell becomes one segment. Pieces on one line with a real gap stay apart."""
    lines = []  # [[pos_sum, n, [(lo, hi), ...]]]
    for s in sorted(segs, key=lambda s: s.pos):
        if lines and abs(s.pos - lines[-1][0] / lines[-1][1]) <= pos_tol:
            lines[-1][0] += s.pos
            lines[-1][1] += 1
            lines[-1][2].append((s.lo, s.hi))
        else:
            lines.append([s.pos, 1, [(s.lo, s.hi)]])
    out = []
    for pos_sum, n, spans in lines:
        pos = pos_sum / n
        spans.sort()
        lo, hi = spans[0]
        for a, b in spans[1:]:
            if a <= hi + gap_tol:
                hi = max(hi, b)
            else:
                out.append(Seg(pos, lo, hi))
                lo, hi = a, b
        out.append(Seg(pos, lo, hi))
    return out


# ------------------------------------------------------------------- grid


class Grid:
    """Merged border lines, queried by point."""

    def __init__(self, h, v, tol=POS_TOL):
        self.h = merge_segments(h)
        self.v = merge_segments(v)
        self.tol = tol

    def h_at(self, x):
        """y of every horizontal border that crosses x, top to bottom."""
        return sorted(s.pos for s in self.h if s.lo - self.tol <= x <= s.hi + self.tol)

    def v_at(self, y):
        """x of every vertical border that crosses y, left to right."""
        return sorted(s.pos for s in self.v if s.lo - self.tol <= y <= s.hi + self.tol)

    def cell(self, x, y):
        """(x0, top, x1, bottom) of the cell holding the point, or None."""
        xs, ys = self.v_at(y), self.h_at(x)
        left = [p for p in xs if p <= x]
        right = [p for p in xs if p > x]
        above = [p for p in ys if p <= y]
        below = [p for p in ys if p > y]
        if not (left and right and above and below):
            return None
        return (_r(left[-1]), _r(above[-1]), _r(right[0]), _r(below[0]))

    def bands(self):
        """(top, bottom) of every row in the finest partition of the page: the
        gaps between consecutive distinct horizontal borders."""
        ys = []
        for s in self.h:
            if not ys or s.pos - ys[-1] > self.tol:
                ys.append(s.pos)
        return list(zip(ys, ys[1:]))

    def row_boxes(self, top, bottom):
        """Cell boxes crossed by the row's mid-line, left to right. A cell merged
        down several rows returns the same box on each of them."""
        y = (top + bottom) / 2
        xs = self.v_at(y)
        boxes = []
        for a, b in zip(xs, xs[1:]):
            if b - a <= self.tol:
                continue
            box = self.cell((a + b) / 2, y)
            if box is not None:
                boxes.append(box)
        return boxes


def _r(v):
    return round(v, 1)


def grid_rows(grid, chars):
    """Every row of every ruled table on the page, top to bottom."""
    rows = []
    for top, bottom in grid.bands():
        boxes = grid.row_boxes(top, bottom)
        if boxes:
            rows.append(
                Row(_r(top), _r(bottom), [cell_text(chars, b) for b in boxes], boxes)
            )
    return rows


# ------------------------------------------------------------------- text


def _rotation(c):
    """0 upright, +1 reads up the page, -1 reads down it."""
    m = c.get("matrix") or (1, 0, 0, 1, 0, 0)
    if abs(m[0]) > 1e-3 or abs(m[1]) < 1e-3:
        return 0
    return 1 if m[1] > 0 else -1


def _join(chars, start, end, gap):
    """Concatenate characters already in reading order, adding a space where the
    page leaves a gap that no space character fills."""
    out, prev = [], None
    for c in chars:
        if (
            prev is not None
            and start(c) - end(prev) > gap(c)
            and not prev["text"].isspace()
            and not c["text"].isspace()
        ):
            out.append(" ")
        out.append(c["text"])
        prev = c
    return "".join(out)


def _lines(chars, key, tol):
    """Group characters into lines by a coordinate, lines in ascending order."""
    lines = []
    for c in sorted(chars, key=key):
        if lines and abs(key(c) - key(lines[-1][0])) <= tol(c):
            lines[-1].append(c)
        else:
            lines.append([c])
    return lines


def cell_text(chars, box):
    """The text inside a cell box, in reading order, as one line."""
    x0, top, x1, bottom = box
    inside = [
        c
        for c in chars
        if x0 <= (c["x0"] + c["x1"]) / 2 <= x1
        and top <= (c["top"] + c["bottom"]) / 2 <= bottom
    ]
    parts = []

    upright = [c for c in inside if _rotation(c) == 0]
    for line in _lines(
        upright,
        lambda c: (c["top"] + c["bottom"]) / 2,
        lambda c: 0.5 * (c["bottom"] - c["top"]),
    ):
        line.sort(key=lambda c: c["x0"])
        parts.append(
            _join(
                line,
                lambda c: c["x0"],
                lambda c: c["x1"],
                lambda c: 0.3 * (c["bottom"] - c["top"]),
            )
        )

    for sign in (1, -1):
        turned = [c for c in inside if _rotation(c) == sign]
        # a rotated line is a column of characters; successive lines run left to
        # right for text that reads upwards, right to left for text that reads down
        cols = _lines(
            turned,
            lambda c: (c["x0"] + c["x1"]) / 2,
            lambda c: 0.5 * (c["x1"] - c["x0"]),
        )
        for col in (cols if sign == 1 else cols[::-1]):
            if sign == 1:
                col.sort(key=lambda c: -c["bottom"])
                parts.append(
                    _join(
                        col,
                        lambda c: -c["bottom"],
                        lambda c: -c["top"],
                        lambda c: 0.3 * (c["x1"] - c["x0"]),
                    )
                )
            else:
                col.sort(key=lambda c: c["top"])
                parts.append(
                    _join(
                        col,
                        lambda c: c["top"],
                        lambda c: c["bottom"],
                        lambda c: 0.3 * (c["x1"] - c["x0"]),
                    )
                )

    return " ".join(" ".join(p.split()) for p in parts if p.strip())


# -------------------------------------------------------------------- pdf


def page_rows(page):
    """Rows of every ruled table on a pdfplumber page."""
    h, v = border_segments(page.rects, page.lines)
    return grid_rows(Grid(h, v), page.chars)
