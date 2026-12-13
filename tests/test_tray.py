import unittest

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from settings import Config
from tray import TrayControls


class FakeController(QObject):
    config_changed = Signal(object)

    def __init__(self):
        super().__init__()
        self.config = Config(language="en")
        self.refreshed = False

    def refresh(self):
        self.refreshed = True


class FakeSettings:
    def __init__(self):
        self.opened = False

    def show_settings(self):
        self.opened = True


class TrayTests(unittest.TestCase):
    def test_tray_action_reopens_real_dialog(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from settings_ui import SettingsControls

        app = QApplication.instance() or QApplication([])
        controller = FakeController()
        controller.config = Config(language="tr")
        with TemporaryDirectory() as root, patch("settings_ui.is_enabled", return_value=False):
            controls = SettingsControls(controller, Path(root) / "config.json")
            tray = TrayControls(app, controller, controls, lambda: None)
            try:
                dialog = controls.settings
                for _ in range(2):
                    tray.menu.show()
                    app.processEvents()
                    action = next(a for a in tray.menu.actions() if a.text() == "Ayarlar")
                    action.trigger()
                    self.assertFalse(tray.menu.isVisible())
                    app.processEvents()
                    self.assertTrue(dialog.isVisible())
                    self.assertFalse(dialog.isMinimized())
                    dialog.close()
            finally:
                tray.tray.hide()
                tray.menu.close()
                controls.settings.close()

    def test_menu_actions_and_translation(self):
        app = QApplication.instance() or QApplication([])
        controller, settings = FakeController(), FakeSettings()
        quit_requests = []
        tray = TrayControls(app, controller, settings, lambda: quit_requests.append(True))
        try:
            self.assertFalse(tray.tray.icon().isNull())
            self.assertTrue(tray.tray.isVisible())
            self.assertEqual([action.text() for action in tray.menu.actions()],
                             ["Settings", "Refresh now", "Website - arden.ws", "", "Quit"])
            tray.settings_action.trigger()
            app.processEvents()
            tray.refresh_action.trigger()
            self.assertTrue(settings.opened)
            self.assertTrue(controller.refreshed)
            tray.quit_action.trigger()
            self.assertEqual(quit_requests, [True])
            controller.config_changed.emit(Config(language="tr"))
            self.assertEqual([action.text() for action in tray.menu.actions()],
                             ["Ayarlar", "Şimdi yenile", "Website - arden.ws", "", "Çıkış Yap"])
        finally:
            tray.tray.hide()
            tray.menu.close()


if __name__ == "__main__":
    unittest.main()
