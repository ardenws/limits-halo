import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint

from settings import Config
from settings_ui import SettingsControls
from widget import compact_layout, font, grid_layout
from providers.mock import MockLimitProvider
from i18n import tr


class FakeController:
    def __init__(self):
        self.config = Config()
        self.applied = []
        self.refreshed = False

    def apply_config(self, config):
        self.config = config
        self.applied.append(config)

    def refresh(self):
        self.refreshed = True


class SettingsUiTests(unittest.TestCase):
    def test_reopen_settings_with_unavailable_startup_key(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory:
            with patch("settings_ui.is_enabled", side_effect=PermissionError()), self.assertLogs(level="WARNING"):
                controls = SettingsControls(FakeController(), Path(directory) / "config.json")
                dialog = controls.settings
                dialog.move(-30000, -30000)
                controls.show_settings()
                self.assertTrue(dialog.isVisible())
                self.assertFalse(dialog.startup.isEnabled())
                self.assertTrue(dialog.screen().availableGeometry().intersects(dialog.frameGeometry()))
                dialog.close()
            with patch("settings_ui.is_enabled", return_value=True):
                controls.show_settings()
                self.assertTrue(dialog.isVisible())
                self.assertTrue(dialog.startup.isEnabled())
                self.assertTrue(dialog.startup.isChecked())
                dialog.close()

    def test_widget_settings_signal(self):
        from widget import LimitWidget
        from PySide6.QtCore import Qt
        from unittest.mock import Mock
        app = QApplication.instance() or QApplication([])
        for test_mode in (True, False):
            widget = LimitWidget(Config(), is_mock=False, test_mode=test_mode)
            opened = []
            widget.settings_requested.connect(lambda: opened.append(True))
            event = Mock()
            event.button.return_value = Qt.MouseButton.RightButton
            widget.mouseReleaseEvent(event)
            self.assertEqual(opened, [] if test_mode else [True])
            widget.close()

    def test_normal_widget_stays_on_one_row_and_hides_bars_when_narrow(self):
        QApplication.instance() or QApplication([])
        state = MockLimitProvider().get_state()
        for language in ("tr", "en"):
            for font_scale in (85, 100, 115):
                for reset_display in ("in", "at"):
                    for width in (240, 320, 400, 440, 500):
                        layout = grid_layout(width, (state,), "strip", reset_display=reset_display,
                                             clock_format=12, language=language, font_scale=font_scale)
                        self.assertEqual(len(layout["columns"]), 2)
                        if layout["fits"]:
                            ends = [cell.get("caption", cell.get("bar", cell["percent"])) for cell in layout["columns"]]
                            self.assertTrue(all(x + w <= width for x, w in ends))
        for reset_display in ("in", "at"):
            narrow = grid_layout(400, (state,), "strip", reset_display=reset_display, clock_format=12,
                                 language="tr")
            self.assertTrue(narrow["fits"])
            self.assertTrue(all("bar" not in cell and "caption" in cell for cell in narrow["columns"]))
            wide = grid_layout(560, (state,), "strip", reset_display=reset_display, clock_format=12,
                               language="tr")
            self.assertTrue(wide["fits"])
            self.assertTrue(all("bar" in cell and "caption" in cell for cell in wide["columns"]))

    def test_choice_columns_align_in_both_languages(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory:
            controls = SettingsControls(FakeController(), Path(directory) / "config.json")
            settings = controls.settings
            try:
                settings.show()
                settings.font_size.buttons[2].click()
                for language in ("tr", "en"):
                    if language == "en":
                        settings.language.buttons[1].click()
                    pages = (
                        [settings.style_choice.buttons[0], settings.palette_choice.buttons[0],
                         settings.arrangement.buttons[0], settings.view.buttons[0], settings.font_size.buttons[0]],
                        [settings.codex_box, settings.order.buttons[0], settings.position.buttons[0], settings.five,
                         settings.limit_display.buttons[0], settings.reset.buttons[0], settings.clock.buttons[0]],
                        [settings.color.buttons[0], settings.claude_color.buttons[0]])
                    seconds = ([settings.style_choice.buttons[1], settings.arrangement.buttons[1],
                                settings.view.buttons[1]],
                               [settings.claude_box, settings.order.buttons[1], settings.week,
                                settings.reset.buttons[1]], [])
                    for tab, (first, second) in enumerate(zip(pages, seconds)):
                        settings.tabs.setCurrentIndex(tab)
                        app.processEvents()
                        self.assertEqual(settings.width(), 760)
                        # Every page starts its choices on one edge, and nothing runs off the window.
                        self.assertEqual(len({button.mapTo(settings, QPoint()).x() for button in first}), 1, tab)
                        self.assertLessEqual(len({button.mapTo(settings, QPoint()).x() for button in second}), 1)
                        groups = ((settings.style_choice, settings.palette_choice, settings.arrangement,
                                   settings.view, settings.taskbar_theme, settings.font_size),
                                  (settings.order, settings.position, settings.limit_display, settings.reset,
                                   settings.clock),
                                  (settings.color, settings.claude_color))[tab]
                        buttons = first + second + [button for choices in groups for button in choices.buttons]
                        for button in buttons:
                            self.assertLessEqual(button.sizeHint().width(), button.width(), button.text())
                            self.assertLessEqual(button.mapTo(settings, QPoint(button.width(), 0)).x(),
                                                 settings.width() - 20, button.text())
                    # Codex and Claude notification rows have the same shape.
                    codex_x = [button.mapTo(settings, QPoint()).x() for button in settings.color.buttons]
                    claude_x = [button.mapTo(settings, QPoint()).x() for button in settings.claude_color.buttons]
                    self.assertEqual(codex_x, claude_x)
            finally:
                settings.close()

    def test_limit_display_choice_saves_and_validates(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            controller = FakeController()
            controls = SettingsControls(controller, path)
            settings = controls.settings
            try:
                self.assertEqual(Config().limit_display, "remaining")
                self.assertTrue(settings.limit_display.buttons[0].isChecked())
                self.assertEqual([button.text() for button in settings.limit_display.buttons],
                                 ["Kalan limit", "Dolu (harcanan)"])
                self.assertEqual(settings.limit_display_label.text(), "Gösterilen değer")
                settings.limit_display.buttons[1].click()
                self.assertEqual(controller.config.limit_display, "used")
                self.assertEqual(Config.load(path).limit_display, "used")
                settings.language.buttons[1].click()
                self.assertEqual([button.text() for button in settings.limit_display.buttons],
                                 ["Remaining", "Used so far"])
                self.assertTrue(settings.limit_display.buttons[1].isChecked())
                path.write_text('{"limit_display": "spent"}', encoding="utf-8")
                with self.assertRaises(ValueError):
                    Config.load(path)
            finally:
                settings.close()

    def test_look_apps_and_claude_alert_choices_save(self):
        QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            controller = FakeController()
            controls = SettingsControls(controller, path)
            settings = controls.settings
            try:
                self.assertTrue(all(not button.icon().isNull() for button in settings.style_choice.buttons))
                self.assertEqual([button.text() for button in settings.style_choice.buttons],
                                 ["Hale", "Kapsül", "Hücre", "Klasik"])
                settings.style_choice.buttons[2].click()
                settings.palette_choice.buttons[1].click()
                settings.arrangement.buttons[1].click()
                settings.order.buttons[1].click()
                settings.position.buttons[1].click()
                settings.claude_color.buttons[4].click()
                loaded = Config.load(path)
                self.assertEqual((loaded.style, loaded.palette, loaded.arrangement, loaded.provider_order,
                                  loaded.position, loaded.claude_notification_color),
                                 ("cells", "level", "inline", "claude_first", "right", "cyan"))
                settings.claude_color.buttons[6].click()
                self.assertFalse(controller.config.show_claude_notification_pulse)
                self.assertTrue(controller.config.show_notification_pulse)  # Codex is untouched.
                settings.codex_box.click()
                self.assertFalse(controller.config.show_codex)
                self.assertFalse(settings.order.buttons[0].isEnabled())  # Order needs both apps.
                settings.claude_box.click()  # Hiding both is refused; Claude stays.
                self.assertTrue(controller.config.show_claude)
                self.assertTrue(settings.claude_box.isChecked())
                path.write_text('{"style": "neon"}', encoding="utf-8")
                with self.assertRaises(ValueError):
                    Config.load(path)
            finally:
                settings.close()

    def test_display_choices_save_and_apply(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            controller = FakeController()
            controls = SettingsControls(controller, path)
            try:
                self.assertFalse(controls.settings.windowIcon().isNull())
                self.assertIn("background: #17191d", controls.settings.styleSheet().lower())
                self.assertIn("qradioButton::indicator:checked".lower(), controls.settings.styleSheet().lower())
                self.assertIn("bahnschrift", controls.settings.styleSheet().lower())
                self.assertEqual(controls.settings.color.buttons[3].property("choiceColor"), "violet")
                sheet = controls.settings.styleSheet().lower()
                self.assertIn('[choicecolor="violet"]::indicator:checked', sheet)
                self.assertIn("#a782ff", sheet)
                # Single choice is a round radio; multiple choice keeps a square box.
                self.assertIn("border-radius: 8px", sheet.split("qradiobutton::indicator {")[1].split("}")[0])
                self.assertIn("border-radius: 4px", sheet.split("qcheckbox::indicator {")[1].split("}")[0])
                self.assertEqual((controls.settings.color_label.text(), controls.settings.claude_color_label.text()),
                                 ("Codex", "Claude"))
                self.assertEqual(tr("five_short", "tr"), "5SA")
                self.assertEqual(tr("synced", "tr"), "Veriler güncel")
                self.assertEqual(tr("quit", "tr"), "Çıkış Yap")
                self.assertEqual((controls.settings.reset.buttons[0].text(),
                                  controls.settings.reset.buttons[1].text()),
                                 ("Kalan süre", "Gün / Saat"))
                controls.settings.color.buttons[3].click()
                controls.settings.reset.buttons[1].click()
                controls.settings.clock.buttons[0].click()
                controls.settings.view.buttons[1].click()
                controls.settings.font_size.buttons[2].click()
                self.assertIn("font-size: 16px", controls.settings.styleSheet())
                controls.settings.color.buttons[6].click()
                self.assertFalse(controller.config.show_notification_pulse)
                controls.settings.color.buttons[3].click()
                self.assertTrue(controller.config.show_notification_pulse)
                controls.settings.color.buttons[6].click()
                controls.settings.week.setChecked(False)
                self.assertTrue(controls.settings.five.isEnabled())
                self.assertTrue(controls.settings.five.isChecked())
                controls.settings.five.click()
                self.assertTrue(controls.settings.five.isChecked())
                controls.settings.language.buttons[1].click()
                self.assertEqual(controls.settings.windowTitle(), "LimitsHalo · Settings")
                self.assertEqual((controls.settings.reset.buttons[0].text(),
                                  controls.settings.reset.buttons[1].text()),
                                 ("Time left", "Day / Time"))
                self.assertEqual(len(controller.applied), 10)
                loaded = Config.load(path)
                self.assertFalse(loaded.show_notification_pulse)
                self.assertEqual((loaded.clock_format, loaded.reset_display, loaded.compact_view,
                                  loaded.notification_color, loaded.font_scale), (12, "at", True, "violet", 115))
                self.assertEqual([font(15, font_scale=scale).pixelSize() for scale in (85, 100, 115)],
                                 [13, 15, 17])
                self.assertEqual((loaded.show_five_hour, loaded.show_weekly, loaded.language),
                                 (True, False, "en"))
                state = MockLimitProvider().get_state()
                blocks, right = compact_layout(240, 48, state, True, reset_display="at", clock_format=12,
                                               font_scale=115)
                self.assertLessEqual(right, 360)
                self.assertEqual([block["row"] for block in blocks], [(0, 24), (24, 24)])
                self.assertTrue(all("bar" not in block for block in blocks))
                layout = grid_layout(600, (state,), "strip", reset_display="at", clock_format=12,
                                     language="en", font_scale=115)
                self.assertTrue(layout["fits"])
                self.assertTrue(all("bar" in cell for cell in layout["columns"]))
                self.assertNotIn("/", layout["captions"][0, 0])
                self.assertIn("/", layout["captions"][0, 1])
                layout = grid_layout(560, (state,), "strip", language="tr")
                self.assertTrue(layout["fits"])
                self.assertTrue(all("bar" in cell for cell in layout["columns"]))
                blocks, _ = compact_layout(240, 48, state, True, reset_display="in", language="tr")
                self.assertTrue(all(block["caption"].startswith("Reset: ") for block in blocks))
                self.assertEqual(len(blocks), 2)
                layout = grid_layout(340, (state,), "strip", reset_display="at", clock_format=12,
                                     show_weekly=False)
                self.assertTrue(layout["fits"])
                self.assertEqual([cell["index"] for cell in layout["columns"]], [0])
            finally:
                controls.settings.close()


if __name__ == "__main__":
    unittest.main()
