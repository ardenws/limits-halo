import unittest
from base64 import b64decode
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.etree import ElementTree

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from models import LimitState
from providers.mock import MockLimitProvider
from settings import Config
import widget as widget_module
from widget import (LimitWidget, compact_layout, draw_mock_badge, codex_glyph, logo_image,
                    grid_layout, grid_fonts, shown_percent, CONTENT_LEFT, GRID_RIGHT, DUAL_ROW_HEIGHT)


class WidgetModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_compact_rows_share_a_left_aligned_label_column(self):
        state = MockLimitProvider().get_state()
        for language in ("en", "tr"):
            for reset_display in ("in", "at"):
                config = replace(Config(), compact_view=True, width=240, language=language,
                                 reset_display=reset_display, font_scale=115)
                widget = LimitWidget(config, is_mock=False)
                try:
                    widget.set_state(state)
                    self.assertEqual(widget.minimum_width(48), 240)
                    self.assertTrue(240 <= widget.preferred_width(48) <= 360)
                    blocks, right = compact_layout(240, 48, state, language=language,
                                                   reset_display=reset_display, font_scale=115)
                    self.assertLessEqual(right, widget.preferred_width(48))
                    self.assertEqual([block["row"] for block in blocks], [(0, 24), (24, 24)])
                    self.assertEqual({block["label"][0] for block in blocks}, {CONTENT_LEFT})
                    self.assertEqual(len({block["percent"][0] for block in blocks}), 1)
                    self.assertTrue(all("bar" not in block for block in blocks))
                finally:
                    widget.minute_timer.stop()
                    widget.close()

    def test_mock_badge_is_drawn_only_for_example_data(self):
        for language, label in (("en", "MOCK DATA"), ("tr", "ÖRNEK VERİ")):
            config = replace(Config(), compact_view=True, width=240, language=language)
            images = []
            for is_mock in (False, True):
                widget = LimitWidget(config, is_mock=is_mock)
                try:
                    widget.resize(240, 48)
                    image = QImage(240, 48, QImage.Format.Format_ARGB32_Premultiplied)
                    image.fill(0)
                    labels = []
                    def capture_badge(painter, rect, text, badge_font):
                        labels.append(text)
                        draw_mock_badge(painter, rect, text, badge_font)
                    widget_module.draw_mock_badge = capture_badge
                    try:
                        widget.render(image)
                    finally:
                        widget_module.draw_mock_badge = draw_mock_badge
                    self.assertEqual(labels, [label] if is_mock else [])
                    images.append(image)
                finally:
                    widget.minute_timer.stop()
                    widget.close()
            self.assertNotEqual(images[0].pixelColor(230, 40), images[1].pixelColor(230, 40), label)

    def test_codex_icon_is_white_with_unchanged_shape_and_glow_behind(self):
        icon = logo_image()
        self.assertEqual((icon.width(), icon.height()), (36, 36))
        root = ElementTree.parse(Path(__file__).resolve().parents[1] / "assets" / "codex-icon.svg")
        embedded = root.find(".//{http://www.w3.org/2000/svg}image")
        original = QImage.fromData(b64decode(embedded.get(
            "{http://www.w3.org/1999/xlink}href").split(",", 1)[1]), "PNG")
        self.assertTrue(all(icon.pixelColor(x, y).alpha() == original.pixelColor(x, y).alpha()
                            for y in range(36) for x in range(36)))
        self.assertTrue(all(icon.pixelColor(x, y).getRgb()[:3] == (255, 255, 255)
                            for y in range(36) for x in range(36)
                            if icon.pixelColor(x, y).alpha()))
        renders = []
        for glow in (0., 1.):
            image = QImage(48, 48, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            painter = QPainter(image)
            codex_glyph(painter, 10, 10, glow)
            painter.end()
            renders.append(image)
        plain, glowing = renders
        self.assertNotEqual(plain.pixelColor(8, 21), glowing.pixelColor(8, 21))

    def test_claude_icon_is_transparent_silhouette(self):
        for theme, color in (("dark", (255, 255, 255)), ("light", (0x20, 0x2b, 0x38))):
            icon = logo_image(theme, "claude")
            self.assertEqual((icon.width(), icon.height()), (36, 36))
            self.assertEqual(icon.pixelColor(0, 0).alpha(), 0)
            self.assertGreater(icon.pixelColor(18, 18).alpha(), 200)
            self.assertTrue(all(icon.pixelColor(x, y).getRgb()[:3] == color
                                for y in range(36) for x in range(36)
                                if icon.pixelColor(x, y).alpha() == 255))


def right_edge(layout):
    return max(sum(cell.get("caption", cell.get("bar", cell["percent"]))) for cell in layout["columns"])


class GridLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    @staticmethod
    def states(codex_five=64, claude_five=12):
        now = datetime.now(timezone.utc)
        week = now + timedelta(days=5)
        codex = LimitState(codex_five, now + timedelta(hours=2) if codex_five is not None else None, 41, week, now)
        claude = LimitState(claude_five, now + timedelta(hours=4) if claude_five is not None else None, 94, week, now)
        return codex, claude

    def make_widget(self, width, config=None, states=None, dual=True):
        codex, claude = states or self.states()
        widget = LimitWidget(config or Config(), is_mock=False)
        widget.resize(width, 48)
        if dual:
            widget.claude, widget.claude_available = claude, True
        widget.set_state(codex)
        self.addCleanup(widget.close)
        self.addCleanup(widget.minute_timer.stop)
        return widget

    @staticmethod
    def render(widget):
        image = QImage(widget.width(), 48, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        widget.render(image)
        return image

    def test_shown_percent_switches_between_remaining_and_used(self):
        self.assertEqual(shown_percent(89, "remaining"), 89)
        self.assertEqual(shown_percent(89, "used"), 11)
        self.assertIsNone(shown_percent(None, "used"))

    def test_weekly_only_accounts_share_one_column(self):
        layout = grid_layout(320, self.states(None, None))
        self.assertEqual([cell["index"] for cell in layout["columns"]], [1])
        self.assertTrue(layout["fits"])
        self.assertIn("bar", layout["columns"][0])

    def test_rows_degrade_without_overflow(self):
        for kind, states in (("row", self.states()), ("strip", self.states()[:1])):
            for language in ("tr", "en"):
                for scale in (85, 100, 115):
                    for width in (240, 300, 360, 480, 600):
                        for reset_display in ("in", "at"):
                            layout = grid_layout(width, states, kind, language=language, font_scale=scale,
                                                 reset_display=reset_display, limit_display="used")
                            if kind == "strip" and not layout["fits"]:
                                continue  # One row has a minimum width instead of shrinking type.
                            self.assertTrue(layout["fits"], (kind, language, scale, width, reset_display))
                            self.assertLessEqual(right_edge(layout), width - GRID_RIGHT + 1)
        wide = grid_layout(600, self.states())
        self.assertTrue(all("bar" in cell and "caption" in cell for cell in wide["columns"]))
        narrow = grid_layout(240, self.states())
        self.assertTrue(all("bar" not in cell for cell in narrow["columns"]))
        compact = grid_layout(600, self.states(), compact_view=True)
        self.assertTrue(all("bar" not in cell for cell in compact["columns"]))

    def test_detail_is_dropped_in_order_and_bars_never_shrink_when_wider(self):
        """Icon, then the bar, then the reset value, then extra "used" tags; bars only grow with width."""
        def rank(layout):
            cell = layout["columns"][0]
            return (layout["icon"], "bar" in cell, "caption" in cell,
                    sum(column["suffix"] for column in layout["columns"]))

        for kind, states in (("row", self.states()), ("row", self.states(None, None)), ("strip", self.states()[:1])):
            for language in ("tr", "en"):
                for scale in (85, 100, 115):
                    for limit_display in ("remaining", "used"):
                        previous_bar, previous_rank = -1, None
                        for width in range(200, 801, 2):
                            layout = grid_layout(width, states, kind, language=language, font_scale=scale,
                                                 limit_display=limit_display)
                            bar = max((cell["bar"][1] for cell in layout["columns"] if "bar" in cell), default=0)
                            context = (kind, language, scale, limit_display, width)
                            self.assertGreaterEqual(bar, previous_bar - .001, context)
                            if layout["scale"] == scale:
                                current = rank(layout)
                                if previous_rank is not None:
                                    # A wider widget never loses a detail it already showed.
                                    self.assertTrue(all(now >= before for now, before in zip(current, previous_rank))
                                                    or current == previous_rank, context)
                                previous_rank = current
                            previous_bar = bar
        # Two Turkish columns: the bar keeps growing from 400 to 480 px (was 48 → 38 → 58).
        bars = [grid_layout(width, self.states(), language="tr")["columns"][0].get("bar", (0, 0))[1]
                for width in (400, 440, 480)]
        self.assertEqual(bars, sorted(bars))

    def test_mixed_windows_keep_weekly_aligned(self):
        widget = self.make_widget(600, states=self.states(64, None))
        layout = grid_layout(600, (widget.state, widget.claude))
        self.assertEqual([cell["index"] for cell in layout["columns"]], [0, 1])
        self.assertNotIn((1, 0), layout["captions"])
        self.assertIn((1, 1), layout["captions"])
        image = self.render(widget)
        x = round(layout["columns"][0]["label"][0])
        dash = [image.pixelColor(px, y).alpha() for px in range(x, x + 12) for y in range(26, 46)]
        self.assertGreater(max(dash), 40)  # A faint dash marks the missing Claude 5-hour limit.

    def test_no_full_width_or_full_height_rules(self):
        for theme in ("dark", "light"):
            widget = self.make_widget(600, replace(Config(), taskbar_theme=theme), self.states(None, None))
            image = self.render(widget)
            middle = {image.pixelColor(x, 24).rgba() for x in range(60, 540)}
            self.assertEqual(len(middle), 1, theme)
            single = self.make_widget(600, replace(Config(), taskbar_theme=theme), dual=False)
            image = self.render(single)
            # The glass is a vertical gradient; a rule would make x=43 differ from its neighbour.
            self.assertTrue(all(image.pixelColor(43, y) == image.pixelColor(39, y) for y in range(4, 44)), theme)

    def test_preferred_width_hugs_content(self):
        weekly = self.make_widget(600, states=self.states(None, None))
        self.assertGreaterEqual(weekly.preferred_width(48), 240)
        self.assertLess(weekly.preferred_width(48), 400)
        self.assertEqual(weekly.preferred_width(48) % 20, 0)
        single_weekly = self.make_widget(600, states=self.states(None, None), dual=False)
        self.assertLess(single_weekly.preferred_width(48), 400)
        single_both = self.make_widget(600, dual=False)
        self.assertLessEqual(single_both.preferred_width(48), 600)
        self.assertLessEqual(single_both.minimum_width(48), single_both.preferred_width(48))
        compact = self.make_widget(600, replace(Config(), compact_view=True))
        width = compact.preferred_width(48)
        self.assertTrue(240 <= width <= 360)
        layout = grid_layout(width, (compact.state, compact.claude), compact_view=True)
        self.assertTrue(all("caption" in cell for cell in layout["columns"]))

    def test_used_mode_tooltip_and_accessibility(self):
        for language, phrase, spoken in (("tr", "%59 harcandı", "%59 harcandı"),
                                         ("en", "59% used", "59 percent used")):
            widget = self.make_widget(600, replace(Config(), language=language, limit_display="used"))
            self.assertIn(phrase, widget.toolTip())
            self.assertIn(spoken, widget.accessibleDescription())
            self.assertNotIn("%41" if language == "tr" else "41%", widget.toolTip())
        single = self.make_widget(600, replace(Config(), limit_display="used"), dual=False)
        self.assertIn("%36 harcandı", single.accessibleDescription())
        self.assertIn("Codex  5SA %36 harcandı · sıfırlanma", single.toolTip())

    def test_used_mode_bar_fill_follows_shown_value(self):
        images = []
        for mode in ("remaining", "used"):
            widget = self.make_widget(600, replace(Config(), limit_display=mode), self.states(None, None))
            image = self.render(widget)
            bar_x, bar_width = widget.grid(600)["columns"][0]["bar"]
            y = round(48 / 2 - DUAL_ROW_HEIGHT / 2)
            # Codex weekly is 41% left: the fill reaches ~41% in remaining mode, ~59% in used mode.
            images.append(image.pixelColor(round(bar_x + bar_width * .5), y).rgba())
        self.assertNotEqual(images[0], images[1])

    def test_single_row_used_mode_draws_the_used_tag(self):
        renders = {}
        for mode in ("remaining", "used"):
            widget = self.make_widget(600, replace(Config(), limit_display=mode), dual=False)
            widget.resize(widget.preferred_width(48), 48)
            layout = widget.grid(widget.width())
            self.assertEqual(bool(layout["suffix"]), mode == "used")
            self.assertTrue(all("bar" in cell for cell in layout["columns"]))
            renders[mode] = (self.render(widget), layout)
        image, layout = renders["used"]
        x, width = layout["columns"][0]["percent"]
        tag = [image.pixelColor(px, y).alpha() for px in range(round(x + width - 18), round(x + width))
               for y in range(14, 34)]
        self.assertGreater(max(tag), 40)

    def test_used_mode_always_marks_spent_values(self):
        """Down to the narrowest layout, a spent percentage never stands without its "used" tag."""
        cases = (("row", self.states()), ("row", self.states(None, None)), ("strip", self.states()[:1]),
                 ("strip", self.states(None, None)[:1]))
        for kind, states in cases:
            for language, tag in (("tr", "harc."), ("en", "used")):
                for scale in (85, 100, 115):
                    for compact in (False, True):
                        for width in range(200, 801, 4):
                            layout = grid_layout(width, states, kind, language=language, font_scale=scale,
                                                 limit_display="used", compact_view=compact)
                            context = (kind, language, scale, compact, width)
                            self.assertEqual(layout["suffix"], tag, context)
                            self.assertTrue(any(cell["suffix"] for cell in layout["columns"]), context)
                            if layout["fits"]:
                                self.assertLessEqual(right_edge(layout), width - GRID_RIGHT + 1, context)
        # The narrow two-row case that used to drop the tag now keeps one, after the last value.
        narrow = grid_layout(240, self.states(), language="tr", limit_display="used")
        self.assertEqual([cell["suffix"] for cell in narrow["columns"]], [False, True])
        for width in (240, 300):
            widget = self.make_widget(width, replace(Config(), limit_display="used"), self.states())
            image = self.render(widget)
            x, own = widget.grid(width)["columns"][-1]["percent"]
            ink = [image.pixelColor(px, y).alpha() for px in range(round(x + own - 16), round(x + own))
                   for y in range(2, 24)]
            self.assertGreater(max(ink), 40, width)

    def test_tooltip_does_not_repeat_resetting(self):
        now = datetime.now(timezone.utc)
        resetting = LimitState(None, None, 0, now - timedelta(seconds=5), now)
        for language, word, value in (("tr", "sıfırlanma", "Sıfırlanıyor…"), ("en", "resets", "Resetting…")):
            widget = self.make_widget(600, replace(Config(), language=language), (resetting, None), dual=False)
            self.assertIn(value, widget.toolTip())
            self.assertNotIn(f"{word} {value}", widget.toolTip())
            self.assertNotIn(f"{word} {value}", widget.accessibleDescription())
            fine = self.make_widget(600, replace(Config(), language=language), dual=False)
            self.assertIn(f"{word} ", fine.toolTip())

    def test_small_type_keeps_legible_floors(self):
        for kind in ("row", "strip"):
            for scale in (75, 85):
                fonts = grid_fonts(kind, scale)
                self.assertGreaterEqual(fonts["suffix"].pixelSize(), 9)
                self.assertGreaterEqual(fonts["caption"].pixelSize(), 10)
                self.assertGreaterEqual(fonts["label"].pixelSize(), 10)
                self.assertGreaterEqual(fonts["percent"].pixelSize(), 12)
        widget = self.make_widget(600, replace(Config(), font_scale=85))
        layout = widget.grid(600)
        self.assertEqual(layout["scale"], 85)
        image = self.render(widget)
        # Reset values are still drawn at 85 %: their area holds ink.
        x, width = layout["columns"][0]["caption"]
        ink = [image.pixelColor(px, y).alpha() for px in range(round(x), round(x + width)) for y in range(2, 24)]
        self.assertGreater(max(ink), 100)


if __name__ == "__main__":
    unittest.main()
