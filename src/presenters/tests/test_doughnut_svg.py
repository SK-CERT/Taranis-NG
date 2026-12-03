"""The doughnut chart of the OSINT report: a static SVG whose segments are coloured as its legend is.

The legend is written by the template, one entry per value, in the colour of the value's place
in the list. The chart is drawn by the ``doughnut_svg`` filter from the same list and the same
colours, so a segment has to take the colour of its value's place too.
"""

from __future__ import annotations

import re

import pytest
from presenters.jinja_filters import doughnut_svg

COLORS = ["#111111", "#222222", "#333333", "#444444"]


def _segment_colors(svg: object) -> list[str]:
    return re.findall(r'<path [^>]*fill="(#[0-9a-f]{6})"', str(svg))


def test_each_segment_takes_the_colour_of_its_place() -> None:
    assert _segment_colors(doughnut_svg([3, 2, 5], COLORS)) == ["#111111", "#222222", "#333333"]
    # A zero has no segment, and its colour is not handed to the next value.
    assert _segment_colors(doughnut_svg([3, 0, 5], COLORS)) == ["#111111", "#333333"]


@pytest.mark.parametrize("left_out", [-1, "many", float("nan"), float("inf"), [], object()])
def test_a_value_that_is_left_out_does_not_move_the_colours_after_it(left_out: object) -> None:
    # The legend shows the third value in the third colour: so must the chart.
    assert _segment_colors(doughnut_svg([3, left_out, 5, 1], COLORS)) == ["#111111", "#333333", "#444444"]


def test_colours_go_round_when_there_are_more_values_than_colours() -> None:
    assert _segment_colors(doughnut_svg([1, 1, 1], COLORS[:2])) == ["#111111", "#222222", "#111111"]


def test_nothing_to_show_draws_nothing() -> None:
    assert str(doughnut_svg([0, -1, "many"], COLORS)) == ""


@pytest.mark.parametrize("colors", [None, [], ()])
def test_a_chart_without_colours_says_what_is_missing(colors: object) -> None:
    with pytest.raises(ValueError, match="At least one chart color is required"):
        doughnut_svg([1, 2], colors)


def test_the_colours_may_be_left_out_of_the_call_and_are_then_asked_for() -> None:
    # `{{ values | doughnut_svg }}`: the documented default used to end in a TypeError.
    with pytest.raises(ValueError, match="At least one chart color is required"):
        doughnut_svg([1, 2])
