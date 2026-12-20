"""Regression tests for the local NCX server with image-bearing tool history."""

import copy
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from serve import frontend, nemochonk_kind, responses
from strata_control import nemochonk_family as family


def pic(tag):
    return {"type": "input_image", "image_url": "data:image/png;base64," + tag}


def txt(text):
    return {"type": "input_text", "text": text}


def call(tag):
    return {
        "type": "function_call",
        "name": "view_image",
        "call_id": tag,
        "arguments": "{}",
    }


def result(tag, *parts):
    return {"type": "function_call_output", "call_id": tag, "output": list(parts)}


class TestImageReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = frontend.ChatTemplate(
            Path(frontend.__file__).resolve().parents[1]
            / "data/nemochonk-chat_template.jinja"
        )

    def test_history(self):
        req = {
            "input": [
                {"role": "user", "content": [pic("FIRST"), txt("check")]},
                call("A"),
                call("B"),
                result("B", txt("second:"), pic("THIRD")),
                result("A", txt("first:"), pic("SECOND"), txt("end")),
                {"role": "assistant", "content": "Compared."},
                {"role": "user", "content": "Check the last one again."},
            ]
        }
        msgs = responses.input_messages(req)
        before = copy.deepcopy(msgs)
        for effort in ("none", "low", "high", "max"):
            p = self.t.render(msgs, reasoning_effort=effort)
            self.assertEqual(p.count("[IMG]"), 3)
            self.assertNotIn("data:image", p)
            self.assertIn(
                "[TOOL_RESULTS]first:[IMG]end[/TOOL_RESULTS][TOOL_RESULTS]second:[IMG][/TOOL_RESULTS]",
                p,
            )
            self.assertEqual(
                frontend.images_of(msgs),
                [pic(n)["image_url"] for n in ("FIRST", "SECOND", "THIRD")],
            )
            self.assertEqual(msgs, before)

    def test_repeated_tool_images(self):
        msgs = responses.input_messages(
            {
                "input": [
                    {"role": "user", "content": "check"},
                    call("A"),
                    result("A", pic("A"), txt("next"), pic("B"), pic("A")),
                ]
            }
        )
        p = self.t.render(msgs)
        self.assertIn("[TOOL_RESULTS][IMG]next[IMG][IMG][/TOOL_RESULTS]", p)
        self.assertNotIn("base64", p)
        self.assertEqual(frontend.images_of(msgs), [pic(k)["image_url"] for k in "ABA"])

    def test_literal_marker_and_chat_images(self):
        parts = [txt("a literal [IMG]"), pic("FOURTH")]
        msgs, _, _ = frontend.openai_to_messages(
            {
                "messages": [
                    {"role": "user", "content": "A"},
                    {"role": "assistant", "content": [pic("FIRST")]},
                    {"role": "assistant", "content": [pic("SECOND")]},
                    {"role": "user", "content": [pic("THIRD")]},
                    {"role": "tool", "content": parts},
                ]
            }
        )
        tags = frontend.literal_tags(family.TOKEN_TEXTS.values())
        marked, _, changed = frontend.mark_think_literals(msgs, None, tags)
        self.assertTrue(changed)
        p = self.t.render(marked)
        self.assertEqual(p.count("[IMG]"), 4)
        self.assertNotIn("base64", p)
        self.assertEqual(len(frontend.images_of(msgs)), 4)

    def test_no_media(self):
        p = self.t.render(
            [
                {"role": "user", "content": "Hi"},
                {"role": "tool", "content": "plain result"},
            ]
        )
        self.assertIn("[TOOL_RESULTS]plain result[/TOOL_RESULTS]", p)
        self.assertNotIn("[IMG]", p)


class TestImageGrid(unittest.TestCase):
    @staticmethod
    def mock_image(dimensions):
        image = MagicMock()
        image.__enter__.return_value.size = dimensions
        return image

    def test_patch_rows_and_boundaries(self):
        # Input dimensions, expected columns, expected rows after resizing and patch merging.
        cases = [
            ((1, 1), 1, 1),
            ((640, 488), 23, 18),
            ((2000, 1000), 55, 28),
            ((3079, 51), 55, 1),
            ((1540, 1540), 55, 55),
            ((28, 56), 1, 2),
            ((56, 28), 2, 1),
        ]
        ids = [1, 3, 77] + [family.IMG_ID] * len(cases) + [4]
        expected = [1, 3, 77]
        for _, cols, rows in cases:
            for row in range(rows):
                expected.extend([family.IMG_ID] * cols)
                expected.append(
                    family.IMG_END_ID if row == rows - 1 else family.IMG_BREAK_ID
                )
        images = [self.mock_image(size) for size, _, _ in cases]
        with patch("PIL.Image.open", side_effect=images):
            self.assertEqual(
                nemochonk_kind.ncx_image_prompt(ids, ["unused"] * len(cases)),
                expected + [4],
            )
        self.assertEqual(ids.count(family.IMG_ID), len(cases))

    def test_mismatch_in_either_direction(self):
        for count in (0, 2):
            with (
                self.subTest(files=count),
                self.assertRaisesRegex(ValueError, "Mismatch"),
            ):
                nemochonk_kind.ncx_image_prompt(
                    [1, family.IMG_ID, 4], ["unused"] * count
                )

    def test_unreadable_image(self):
        with (
            patch("PIL.Image.open", side_effect=OSError("unreadable")),
            self.assertRaisesRegex(ValueError, "dimensions"),
        ):
            nemochonk_kind.ncx_image_prompt([family.IMG_ID], ["unused"])
