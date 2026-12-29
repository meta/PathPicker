# Copyright (c) Facebook, Inc. and its affiliates.
#
# This source code is licensed under the MIT license found in the
# LICENSE file in the root directory of this source tree.
import unittest
from typing import List, Tuple

import choose
import process_input
from pathpicker.line_format import LineMatch
from pathpicker.screen_flags import ScreenFlags
from tests.lib.curses_api import CursesForTest
from tests.lib.key_bindings import KEY_BINDINGS_FOR_TEST
from tests.lib.screen import ScreenForTest

WIDTH = 80
BEFORE_TEXT = "    "
SHORT_LINE = BEFORE_TEXT + "src/short.txt"
MAX_LINES_CLEARED_PER_FRAME = 20


class RedrawCountingScreen(ScreenForTest):
    """Fails the test, instead of hanging it, if a single frame keeps
    clearing and redrawing lines"""

    def __init__(self, char_inputs: List[str], max_x: int, max_y: int):
        super().__init__(char_inputs, max_x=max_x, max_y=max_y)
        self.chars_deleted_this_frame = 0
        self.most_lines_cleared_in_a_frame = 0

    def delch(self, y_pos: int, x_pos: int) -> None:
        super().delch(y_pos, x_pos)
        self.chars_deleted_this_frame += 1
        lines_cleared = self.chars_deleted_this_frame // self.max_x
        self.most_lines_cleared_in_a_frame = max(
            self.most_lines_cleared_in_a_frame, lines_cleared
        )
        if lines_cleared > MAX_LINES_CLEARED_PER_FRAME:
            raise AssertionError(f"{lines_cleared} lines redrawn in one frame")

    def refresh(self) -> None:
        super().refresh()
        self.chars_deleted_this_frame = 0


def make_line(length: int) -> str:
    """A line of exactly `length` characters: before text plus a path"""
    stem = "f" * (length - len(BEFORE_TEXT) - len("src/.txt"))
    return f"{BEFORE_TEXT}src/{stem}.txt"


class TestTruncatedSelection(unittest.TestCase):
    """Selecting a line that only overflows the screen because of the
    selection arrow used to loop forever while redrawing it"""

    def run_keys(
        self, line: str, keys: List[str]
    ) -> Tuple[RedrawCountingScreen, LineMatch, LineMatch]:
        line_objs = process_input.get_line_objs_from_lines(
            [line, SHORT_LINE], validate_file_exists=False
        )
        first, second = line_objs[0], line_objs[1]
        assert isinstance(first, LineMatch) and isinstance(second, LineMatch)
        self.assertEqual(
            len(str(first.before_text)) + len(first.get_match()), len(line)
        )

        screen = RedrawCountingScreen(keys + ["q"], max_x=WIDTH, max_y=20)
        with self.assertRaises(StopIteration):  # raised when "q" quits
            choose.do_program(
                screen,
                ScreenFlags.init_from_args([]),
                KEY_BINDINGS_FOR_TEST,
                CursesForTest(),
                line_objs,
            )
        return screen, first, second

    def test_select_near_right_edge(self) -> None:
        arrow = LineMatch.ARROW_DECORATOR
        for key in ["f", "F"]:
            for length in range(WIDTH - 6, WIDTH + 2):
                with self.subTest(key=key, length=length):
                    line = make_line(length)
                    screen, first, second = self.run_keys(line, [key])
                    row = screen.get_rows()[0].rstrip()

                    self.assertTrue(first.selected)
                    self.assertEqual(second.hovered, key == "F")
                    # "F" dirties the first line twice and the second once,
                    # and truncating dirties the first line once more
                    self.assertLessEqual(screen.most_lines_cleared_in_a_frame, 4)
                    if length + len(arrow) <= WIDTH:
                        # the arrow still fits, so nothing is truncated
                        self.assertFalse(first.is_truncated)
                        path = line[len(BEFORE_TEXT) :]
                        self.assertEqual(row, BEFORE_TEXT + arrow + path)
                    else:
                        self.assertTrue(first.is_truncated)
                        self.assertTrue(row.startswith(BEFORE_TEXT + arrow))
                        self.assertIn(LineMatch.TRUNCATE_DECORATOR, row)
                        self.assertTrue(row.endswith("f.txt"))
                        self.assertLessEqual(len(row), WIDTH)

    def test_deselect_expands_again(self) -> None:
        for length in range(WIDTH - 4, WIDTH):
            with self.subTest(length=length):
                line = make_line(length)
                screen, first, _second = self.run_keys(line, ["f", "f"])

                self.assertFalse(first.selected)
                self.assertFalse(first.is_truncated)
                self.assertEqual(screen.get_rows()[0].rstrip(), line)


if __name__ == "__main__":
    unittest.main()
