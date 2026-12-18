"""The lattice reader turns border strips and characters into rows of cells.

Every case here is a shape seen in the CAG reports: borders drawn as thin filled
rectangles, shaded header cells that are not borders, a district label written
once in a cell merged down several rows, and that label rotated a quarter turn.
"""

from cag import lattice as L


def rect(x0, top, x1, bottom, stroke=False):
    return {
        "x0": x0,
        "x1": x1,
        "top": top,
        "bottom": bottom,
        "width": x1 - x0,
        "height": bottom - top,
        "stroke": stroke,
        "fill": not stroke,
    }


def ch(text, x0, top, w=4.0, h=8.0, matrix=(1, 0, 0, 1, 0, 0)):
    return {
        "text": text,
        "x0": x0,
        "x1": x0 + w,
        "top": top,
        "bottom": top + h,
        "matrix": matrix,
    }


def word(text, x0, top):
    return [ch(c, x0 + 4.0 * i, top) for i, c in enumerate(text)]


# ---------------------------------------------------------------- borders


def test_a_thin_filled_rectangle_is_a_border():
    h, v = L.border_segments([rect(10, 20, 110, 20.5), rect(10, 20, 10.5, 80)], [])
    assert [(round(s.pos), s.lo, s.hi) for s in h] == [(20, 10, 110)]
    assert [(round(s.pos), s.lo, s.hi) for s in v] == [(10, 20, 80)]


def test_a_shaded_cell_is_not_a_border():
    assert L.border_segments([rect(10, 20, 110, 60)], []) == ([], [])


def test_a_stroked_box_gives_its_four_sides():
    h, v = L.border_segments([rect(10, 20, 110, 60, stroke=True)], [])
    assert sorted(round(s.pos) for s in h) == [20, 60]
    assert sorted(round(s.pos) for s in v) == [10, 110]


def test_a_drawn_line_is_a_border():
    line = {"x0": 10, "x1": 110, "top": 20, "bottom": 20}
    h, v = L.border_segments([], [line])
    assert [(s.pos, s.lo, s.hi) for s in h] == [(20, 10, 110)]
    assert v == []


def test_border_pieces_drawn_cell_by_cell_join_into_one_line():
    pieces = [L.Seg(20.0, 10, 50), L.Seg(20.3, 50.5, 90), L.Seg(40.0, 10, 50)]
    merged = L.merge_segments(pieces)
    assert [(round(s.pos), s.lo, s.hi) for s in merged] == [(20, 10, 90), (40, 10, 50)]


def test_pieces_on_one_line_with_a_real_gap_stay_apart():
    merged = L.merge_segments([L.Seg(20.0, 10, 50), L.Seg(20.0, 70, 90)])
    assert [(s.lo, s.hi) for s in merged] == [(10, 50), (70, 90)]


# ------------------------------------------------------------------- grid


def merged_district_grid():
    """Three columns, two data rows; the first column is one cell merged down both.

         x=0    40     80     120
    y=0   +------+------+------+
          |      |  a   |  1   |
    y=20  | Dist +------+------+
          |      |  b   |  2   |
    y=40  +------+------+------+
    """
    h = [L.Seg(0, 0, 120), L.Seg(20, 40, 120), L.Seg(40, 0, 120)]
    v = [L.Seg(0, 0, 40), L.Seg(40, 0, 40), L.Seg(80, 0, 40), L.Seg(120, 0, 40)]
    return L.Grid(h, v)


def test_a_merged_cell_has_one_box_for_every_row_it_spans():
    g = merged_district_grid()
    assert g.cell(20, 10) == g.cell(20, 30) == (0, 0, 40, 40)
    assert g.cell(60, 10) == (40, 0, 80, 20)
    assert g.cell(60, 30) == (40, 20, 80, 40)


def test_a_point_outside_every_border_has_no_cell():
    assert merged_district_grid().cell(200, 10) is None


def test_rows_follow_the_finest_column_and_repeat_the_merged_cell():
    g = merged_district_grid()
    chars = (
        word("Dist", 10, 16)
        + word("a", 58, 6)
        + word("1", 98, 6)
        + word("b", 58, 26)
        + word("2", 98, 26)
    )
    rows = L.grid_rows(g, chars)
    assert [r.cells for r in rows] == [["Dist", "a", "1"], ["Dist", "b", "2"]]


def test_a_gap_between_two_tables_is_not_a_row():
    h = [L.Seg(0, 0, 40), L.Seg(20, 0, 40), L.Seg(100, 0, 40), L.Seg(120, 0, 40)]
    v = [L.Seg(0, 0, 20), L.Seg(40, 0, 20), L.Seg(0, 100, 120), L.Seg(40, 100, 120)]
    rows = L.grid_rows(L.Grid(h, v), word("x", 10, 6) + word("y", 10, 106))
    assert [r.cells for r in rows] == [["x"], ["y"]]


# ------------------------------------------------------------------- text


def test_cell_text_reads_left_to_right_then_down():
    chars = word("Baloda", 10, 10) + word("Bazar", 10, 20)
    assert L.cell_text(chars, (0, 0, 100, 40)) == "Baloda Bazar"


def test_cell_text_keeps_only_characters_inside_the_box():
    chars = word("in", 10, 10) + word("out", 210, 10)
    assert L.cell_text(chars, (0, 0, 100, 40)) == "in"


def test_a_gap_between_characters_is_a_space():
    chars = word("Dondi", 10, 10) + word("lohara", 36, 10)
    assert L.cell_text(chars, (0, 0, 100, 40)) == "Dondi lohara"


def test_text_rotated_to_read_upwards_is_read_bottom_to_top():
    up = (0, 1, -1, 0, 0, 0)
    # 'B' is lowest on the page, 'd' highest — as the CHC roster draws "Balod"
    chars = [ch(c, 70, 270 - 4 * i, w=8, h=4, matrix=up) for i, c in enumerate("Balod")]
    assert L.cell_text(chars, (54, 217, 94, 310)) == "Balod"


def test_two_rotated_lines_are_read_left_to_right():
    up = (0, 1, -1, 0, 0, 0)
    first = [
        ch(c, 60, 290 - 4 * i, w=8, h=4, matrix=up) for i, c in enumerate("Baloda")
    ]
    second = [
        ch(c, 72, 290 - 4 * i, w=8, h=4, matrix=up) for i, c in enumerate("Bazar")
    ]
    assert L.cell_text(second + first, (54, 217, 94, 310)) == "Baloda Bazar"


def test_text_rotated_to_read_downwards_is_read_top_to_bottom():
    down = (0, -1, 1, 0, 0, 0)
    chars = [
        ch(c, 70, 220 + 4 * i, w=8, h=4, matrix=down) for i, c in enumerate("Sukma")
    ]
    assert L.cell_text(chars, (54, 217, 94, 310)) == "Sukma"
