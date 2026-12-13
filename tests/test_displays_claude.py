import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPainter

from controller import Controller, Surface
from providers.claude import capture, claude_available, configure, read_limits
from providers.mock import MockLimitProvider
from settings import Config
from widget import LimitWidget, WIDGET_PALETTES
from windows.taskbar import Taskbar


class ClaudeTests(unittest.TestCase):
    def test_capture_filters_and_expires_independently(self):
        now = datetime.now(timezone.utc)
        ts = now.timestamp()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "limits.json"
            payload = {"session_id": "private", "rate_limits": {
                "five_hour": {"used_percentage": 20.5, "resets_at": ts + 60, "extra": "private"},
                "seven_day": {"used_percentage": 30, "resets_at": ts + 600}}}
            capture(payload, path, ts)
            self.assertNotIn("private", path.read_text())
            self.assertEqual(read_limits(path, now).five_hour_percent, 79.5)
            state = read_limits(path, now + timedelta(seconds=60))
            self.assertIsNone(state.five_hour_percent)
            self.assertEqual(state.weekly_percent, 70)
            self.assertIsNone(read_limits(path, now + timedelta(seconds=600)))
            path.write_text("{")
            self.assertIsNone(read_limits(path, now))

    def test_board_cache_without_claude_settings(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "limits.json"
            now = datetime.now(timezone.utc)
            path.write_text(json.dumps({"rateLimits": [
                {"kind": "five_hour", "percentUsed": 5, "resetsAt": "invalid"},
                {"kind": "seven_day", "percentUsed": 25,
                 "resetsAt": (now + timedelta(hours=1)).isoformat()}]}))
            with patch("providers.claude.board_path", return_value=path), patch(
                    "providers.claude.cache_path", return_value=path.with_name("missing")), patch(
                    "providers.claude.mod_path", return_value=path.with_name("missing-mod")):
                self.assertEqual(read_limits(now=now).weekly_percent, 75)
                self.assertIsNone(read_limits(now=now).five_hour_percent)
                self.assertIsNone(read_limits(now=now + timedelta(hours=2)))

    def test_preserve_user_settings(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "settings.json"
            cache = Path(root) / "claude-limits.json"
            path.write_text('{"other": true}')
            with patch("providers.claude.cache_path", return_value=cache):
                configure(True, path)
                self.assertIn("statusLine", json.loads(path.read_text()))
                cache.write_text("{}")
                configure(False, path)
                self.assertFalse(cache.exists())
            self.assertEqual(json.loads(path.read_text()), {"other": True})
            path.write_text('{"statusLine": {"command": "custom"}}')
            with self.assertRaises(SystemExit):
                configure(True, path)
            self.assertEqual(json.loads(path.read_text())["statusLine"]["command"], "custom")

    def test_stale_source_hides_claude_row(self):
        with tempfile.TemporaryDirectory() as root:
            cache = Path(root) / "claude-limits.json"
            cache.write_text("{}")
            now = datetime.now(timezone.utc)
            with patch("providers.claude.cache_path", return_value=cache), patch(
                    "providers.claude.board_path", return_value=Path(root) / "missing"), patch(
                    "providers.claude.mod_path", return_value=Path(root) / "missing-mod"):
                self.assertTrue(claude_available(now))
                self.assertFalse(claude_available(now + timedelta(days=8)))

    def test_limit_mod_weekly_only(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "latest.json"
            now = datetime.now(timezone.utc)
            reset = (now + timedelta(days=6)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            path.write_text(json.dumps({"at": 1, "limits": [
                {"kind": "seven_day", "percentUsed": 6, "resetsAt": reset},
                {"kind": "spend_limit", "percentUsed": 50, "resetsAt": reset}]}))
            missing = Path(root) / "missing"
            with patch("providers.claude.cache_path", return_value=missing), patch(
                    "providers.claude.board_path", return_value=missing), patch(
                    "providers.claude.mod_path", return_value=path):
                state = read_limits(now=now)
                self.assertEqual(state.weekly_percent, 94)
                self.assertIsNone(state.five_hour_percent)
                self.assertTrue(claude_available(now))

    def test_dual_display(self):
        app = QApplication.instance() or QApplication([])
        widget = LimitWidget(Config(), is_mock=False)
        try:
            widget.claude = MockLimitProvider(80, 90).get_state()
            widget.set_state(MockLimitProvider(10, 20).get_state())
            self.assertIn("HAFTA %90 kalan", widget.toolTip())
            self.assertIn("%10 kalan", widget.accessibleDescription())
            image = QImage(240, 48, QImage.Format.Format_ARGB32)
            widget.resize(240, 48)
            with QPainter(image) as painter:
                widget.paint_providers(painter, WIDGET_PALETTES["dark"])
            clicks = []
            widget.launch_requested.connect(lambda: clicks.append("codex"))
            widget.claude_launch_requested.connect(lambda: clicks.append("claude"))
            for y in (10, 38):
                QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=QPoint(20, y))
            self.assertEqual(clicks, ["codex", "claude"])
        finally:
            widget.close()


class DisplayTests(unittest.TestCase):
    def test_logical_height_and_physical_placement(self):
        ctrl = MagicMock(config=Config())
        for scale in (1, 1.25, 1.5, 2):
            height = round(48 * scale)
            bar = Taskbar(22, -1920, 1080-height, 0, 1080, scale, (-1920, 0, 0, 1080))
            widget = MagicMock()
            widget.minimum_width.return_value = 240
            widget.preferred_width.return_value = 600
            surface = Surface(widget, bar, occupied=[(-500, 0)], next_scan=float("inf"))
            with patch("controller.is_own_window", return_value=True), patch(
                    "controller.get_parent", return_value=22), patch("controller.place_on_taskbar") as place:
                Controller.position_surface(ctrl, surface, bar)
                widget.minimum_width.assert_called_once_with(48)
                widget.preferred_width.assert_called_once_with(48)
                self.assertEqual(place.call_args.args[2:], (-1920, 1080-height, min(int(600*scale), 960-round(12*scale)), height))
                with patch("controller.placement_matches", return_value=False):
                    Controller.position_surface(ctrl, surface, bar)
                    self.assertEqual(place.call_count, 2)

    def test_dual_widget_requests_only_its_content_width(self):
        ctrl = MagicMock(config=Config())
        bar = Taskbar(22, 0, 1032, 1920, 1080, 1, (0, 0, 1920, 1080))
        widget = MagicMock()
        widget.minimum_width.return_value = 240
        widget.preferred_width.return_value = 320
        surface = Surface(widget, bar, occupied=[(900, 1100)], next_scan=float("inf"))
        with patch("controller.is_own_window", return_value=True), patch(
                "controller.get_parent", return_value=22), patch("controller.place_on_taskbar") as place:
            Controller.position_surface(ctrl, surface, bar)
            self.assertEqual(place.call_args.args[4], 320)

    def test_secondary_disconnect_reconnect(self):
        ctrl = MagicMock(stopping=False, secondary={})
        ctrl.widget.state = MockLimitProvider().get_state()
        bar = Taskbar(22, 1920, 1020, 3840, 1080, 1.25, (1920, 0, 3840, 1080))
        with patch("controller.discover", return_value=None), patch(
                "controller.secondary_taskbars", side_effect=[(bar,), (), (bar,)]), patch(
                "controller.LimitWidget", side_effect=[MagicMock(), MagicMock()]):
            Controller.reposition(ctrl)
            old = ctrl.secondary[22]
            old.widget.set_state.assert_called_once_with(ctrl.widget.state)
            Controller.reposition(ctrl)
            self.assertFalse(ctrl.secondary)
            old.widget.deleteLater.assert_called_once()
            Controller.reposition(ctrl)
            self.assertIsNot(ctrl.secondary[22], old)
