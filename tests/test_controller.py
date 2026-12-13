import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from controller import Controller
from providers.mock import MockLimitProvider
from settings import Config
from widget import LimitWidget


class FakeEvents(QObject):
    stacking_changed = Signal()
    geometry_changed = Signal()
    buttons_changed = Signal()
    clock_changed = Signal()
    foreground_changed = Signal(int)

    def __init__(self, parent):
        super().__init__(parent)
        self.taskbar_hwnd = 0
        self.closed = False

    def close(self):
        self.closed = True


class SlowProvider:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.finished = False
        self.closed = False

    def get_state(self):
        self.started.set()
        self.release.wait(5)
        self.finished = True
        return MockLimitProvider().get_state()

    def close(self):
        assert self.finished, "provider closed while get_state was running"
        self.closed = True

    def stop_new_work(self):
        pass


class ControllerLifecycleTests(unittest.TestCase):
    def test_stop_waits_for_provider_and_prevents_new_work(self):
        app = QApplication.instance() or QApplication([])
        provider = SlowProvider()
        widget = LimitWidget(Config(), is_mock=False)
        with tempfile.TemporaryDirectory() as temp:
            watcher = type("Watcher", (), {"path": Path(temp) / "missing.db", "has_toasts": False,
                                           "check": lambda self: False, "reset": lambda self: None})()
            with patch("controller.ShellEvents", FakeEvents), \
                 patch("controller.CodexNotificationWatcher", return_value=watcher), \
                 patch("controller.ClaudeNotificationWatcher", return_value=watcher), \
                 patch("controller.discover", return_value=None), patch("controller.secondary_taskbars", return_value=()):
                controller = Controller(widget, provider, Config())
                try:
                    self.assertTrue(provider.started.wait(2))
                    stopped = []
                    controller.stop(lambda: stopped.append(True))
                    self.assertFalse(provider.closed)
                    worker_count = len(controller._workers)
                    controller.refresh()
                    controller.check_notifications()
                    self.assertEqual(len(controller._workers), worker_count)
                    provider.release.set()
                    deadline = time.monotonic() + 3
                    while not stopped and time.monotonic() < deadline:
                        app.processEvents()
                        time.sleep(.01)
                    self.assertEqual(stopped, [True])
                    self.assertTrue(provider.closed)
                    self.assertTrue(controller.events.closed)
                finally:
                    provider.release.set()
                    widget.close()


class NotificationPulseTests(unittest.TestCase):
    def make_controller(self, config, watcher, claude_watcher=None):
        widget = LimitWidget(config, is_mock=False)
        self.addCleanup(widget.close)
        # Keep shell discovery faked for the whole test; queued timers must not reach the real taskbar.
        for patcher in (patch("controller.ShellEvents", FakeEvents),
                        patch("controller.CodexNotificationWatcher", return_value=watcher),
                        patch("controller.ClaudeNotificationWatcher", return_value=claude_watcher or watcher),
                        patch("controller.discover", return_value=None),
                        patch("controller.secondary_taskbars", return_value=()),
                        patch.object(Controller, "refresh")):
            patcher.start()
            self.addCleanup(patcher.stop)
        controller = Controller(widget, MockLimitProvider(), config)
        self.addCleanup(controller.stop, lambda: None)
        return controller, widget

    def watcher(self, temp):
        return type("Watcher", (), {"path": Path(temp) / "missing.db", "has_toasts": True, "resets": 0,
                                    "check": lambda self: False,
                                    "reset": lambda self: setattr(self, "resets", self.resets + 1)})()

    def test_disabled_pulse_does_not_poll(self):
        QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as temp:
            codex, claude = self.watcher(temp), self.watcher(temp)
            off = Config(show_notification_pulse=False, show_claude_notification_pulse=False)
            controller, widget = self.make_controller(off, codex, claude)
            self.assertFalse(controller.notification_timer.isActive())
            controller.receive_notification({"codex": (True, True), "claude": (True, True)}, None)
            self.assertFalse(widget.notification_active)
            controller.apply_config(Config(show_notification_pulse=True, show_claude_notification_pulse=False))
            self.assertTrue(controller.notification_timer.isActive())
            self.assertEqual((codex.resets, claude.resets), (1, 0))  # Old toasts are not replayed.
            controller.apply_config(Config())
            self.assertEqual((codex.resets, claude.resets), (1, 1))

    def test_pulse_settles_blinks_again_and_clears_when_seen(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as temp:
            watcher = self.watcher(temp)
            controller, widget = self.make_controller(Config(), watcher)
            with patch.object(widget, "isVisible", return_value=True):  # No real taskbar window.
                controller.receive_notification({"codex": (True, True)}, None)
                self.assertTrue(widget.notification_active)
                self.assertEqual(widget.logo_animation.loopCount(), 3)
                widget.logo_animation.setCurrentTime(widget.logo_animation.totalDuration())
                app.processEvents()
                pulse = widget.pulses["codex"]
                self.assertGreater(widget.logo_glow, 0)  # Quiet steady halo between blinks.
                self.assertTrue(pulse.repeat.isActive())
                pulse.repeat.timeout.emit()  # "Now and then": one more blink.
                self.assertEqual(widget.logo_animation.loopCount(), 1)
                self.assertEqual(widget.logo_animation.state(), widget.logo_animation.State.Running)
            with patch("controller.is_app_window", return_value=True):
                controller.foreground_changed(1)
            self.assertFalse(widget.notification_active)
            self.assertEqual(widget.logo_glow, 0)
            self.assertFalse(widget.pulses["codex"].repeat.isActive())
            controller.receive_notification({"codex": (True, True)}, None)
            controller.receive_notification({"codex": (False, False)}, None)
            self.assertFalse(widget.notification_active)

    def test_claude_pulse_is_separate(self):
        QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as temp:
            controller, widget = self.make_controller(Config(), self.watcher(temp))
            with patch.object(widget, "isVisible", return_value=True):
                controller.receive_notification({"claude": (True, True)}, None)
            self.assertTrue(widget.pulses["claude"].active)
            self.assertFalse(widget.pulses["codex"].active)
            # Codex in front does not acknowledge a Claude notification; Claude does.
            with patch("controller.is_app_window", side_effect=lambda app, hwnd: app.name == "Codex"):
                controller.foreground_changed(1)
            self.assertTrue(widget.pulses["claude"].active)
            with patch("controller.is_app_window", side_effect=lambda app, hwnd: app.name == "Claude"):
                controller.foreground_changed(1)
            self.assertFalse(widget.pulses["claude"].active)


class FreeSlotTests(unittest.TestCase):
    def test_right_side_sits_next_to_the_tray(self):
        from windows.taskbar import Taskbar, free_slot
        bar = Taskbar(1, 0, 1032, 1920, 1080, 1.0, (0, 0, 1920, 1080))
        # Windows 10: buttons from the left edge, tray on the right.
        occupied = [(0, 48), (48, 400), (400, 900), (1700, 1920)]
        self.assertIsNone(free_slot(bar, occupied[:3] + [(900, 960)], 0, 320, minimum=240))
        x, width = free_slot(bar, occupied, 0, 320, minimum=240, side="right")
        self.assertEqual((x, width), (1692 - 320, 320))
        x, width = free_slot(bar, occupied, 10, 320, minimum=240, side="right")
        self.assertEqual(x + width, 1692)  # Offset counts from the right; the tray is still closer.
        self.assertIsNone(free_slot(bar, occupied + [(980, 1700)], 0, 320, minimum=240, side="right"))


if __name__ == "__main__":
    unittest.main()
