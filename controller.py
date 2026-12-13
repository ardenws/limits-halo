"""Low-frequency shell checks and non-blocking provider/accessibility work."""
import logging
import threading
import time
from dataclasses import dataclass
from PySide6.QtCore import QObject, Signal, QTimer, QFileSystemWatcher
from PySide6.QtGui import QGuiApplication, QWindow
from providers.claude import read_limits, claude_available
from widget import LimitWidget
from windows.taskbar import (discover, secondary_taskbars, free_slot, is_own_window, placement_matches, tray_bounds,
                             apply_overlay_style, get_parent, place_on_taskbar)
from windows.accessibility import button_bounds
from windows.codex_launcher import CLAUDE, CODEX, is_app_window
from windows.events import ShellEvents
from windows.notifications import ClaudeNotificationWatcher, CodexNotificationWatcher


@dataclass(eq=False)
class Surface:
    widget: LimitWidget
    taskbar: object = None
    parent: object = None
    occupied: list | None = None
    next_scan: float = 0
    busy: bool = False


class Controller(QObject):
    data_ready = Signal(object, object)
    bounds_ready = Signal(object, object)
    notification_ready = Signal(object, object)
    config_changed = Signal(object)

    def __init__(self, widget, provider, config):
        super().__init__(widget)
        self.widget, self.provider, self.config = widget, provider, config
        self.stopping = False
        self._workers = []
        self._stopped_callback = None
        self._stop_timer = QTimer(self)
        self._stop_timer.setInterval(50)
        self._stop_timer.timeout.connect(self._finish_stop)
        self.primary = Surface(widget)
        self.secondary = {}
        self.provider_busy = False
        self.notification_busy = False
        self.notification_error_reported = False
        self.notification_watchers = {"codex": CodexNotificationWatcher(), "claude": ClaudeNotificationWatcher()}
        self.notification_watcher = self.notification_watchers["codex"]  # Same store; its path is watched.
        self.watching = set()
        self.events = ShellEvents(self)
        self.stack_timer = QTimer(self)
        self.stack_timer.setSingleShot(True)
        self.stack_timer.timeout.connect(self.ensure_stacking)
        self.geometry_timer = QTimer(self)
        self.geometry_timer.setSingleShot(True)
        self.geometry_timer.timeout.connect(self.reposition)
        self.buttons_timer = QTimer(self)
        self.buttons_timer.setSingleShot(True)
        self.buttons_timer.timeout.connect(self.refresh_bounds)
        self.events.stacking_changed.connect(self.schedule_stacking)
        self.events.geometry_changed.connect(self.display_changed)
        self.settle_timer = QTimer(self)
        self.settle_timer.setSingleShot(True)
        self.settle_timer.timeout.connect(self.rescan)
        app = QGuiApplication.instance()
        app.screenAdded.connect(self.watch_screen)
        app.screenRemoved.connect(self.display_changed)
        app.primaryScreenChanged.connect(self.display_changed)
        for screen in app.screens():
            self.watch_screen(screen)
        self.events.buttons_changed.connect(self.schedule_bounds)
        self.events.clock_changed.connect(self.rescan)
        widget.layout_changed.connect(self.schedule_geometry)
        widget.launch_requested.connect(lambda: self.clear_notification("codex"))
        widget.claude_launch_requested.connect(lambda: self.clear_notification("claude"))
        self.events.foreground_changed.connect(self.foreground_changed)
        self.data_ready.connect(self.receive_data)
        self.bounds_ready.connect(self.receive_bounds)
        self.notification_ready.connect(self.receive_notification)
        widget.cycle_requested.connect(self.cycle)
        self.shell_timer = QTimer(self)
        # Recovery only; z-order is repaired by native events, never this timer.
        self.shell_timer.setInterval(15_000)
        self.shell_timer.timeout.connect(self.reposition)
        self.shell_timer.start()
        self.provider_timer = QTimer(self)
        self.provider_timer.setInterval(60_000)
        self.provider_timer.timeout.connect(self.refresh)
        self.provider_timer.start()
        self.notification_timer = QTimer(self)
        self.notification_timer.setInterval(1_000)
        self.notification_timer.timeout.connect(self.check_notifications)
        self.notification_files = QFileSystemWatcher(self)
        self.notification_files.fileChanged.connect(self.schedule_notification_check)
        self.notification_files.directoryChanged.connect(self.schedule_notification_check)
        self.notification_debounce = QTimer(self)
        self.notification_debounce.setSingleShot(True)
        self.notification_debounce.timeout.connect(self.check_notifications)
        self.watch_notification_files()
        self.set_notification_watch()
        self.claude_timer = QTimer(self)
        self.claude_timer.timeout.connect(self.refresh_claude)
        if not widget.is_mock:
            self.claude_timer.start(10000)
        self.refresh()
        self.reposition()

    def start_worker(self, name, work):
        if self.stopping:
            return
        self._workers = [thread for thread in self._workers if thread.is_alive()]
        thread = threading.Thread(target=work, daemon=True, name=name)
        self._workers.append(thread)
        thread.start()

    def stop(self, callback):
        if self.stopping:
            return
        self.provider.stop_new_work()
        self.stopping = True
        self._stopped_callback = callback
        for timer in (self.stack_timer, self.geometry_timer, self.buttons_timer,
                      self.claude_timer, self.settle_timer, self.shell_timer, self.provider_timer, self.notification_timer,
                      self.notification_debounce, self.widget.minute_timer):
            timer.stop()
        files = self.notification_files.files()
        directories = self.notification_files.directories()
        if files:
            self.notification_files.removePaths(files)
        if directories:
            self.notification_files.removePaths(directories)
        self.events.close()
        for surface in self.surfaces():
            self.detach(surface)
            surface.widget.minute_timer.stop()
        self._stop_timer.start()
        self._finish_stop()

    def _finish_stop(self):
        self._workers = [thread for thread in self._workers if thread.is_alive()]
        if self._workers:
            return
        self._stop_timer.stop()
        try:
            self.provider.close()
        except Exception:
            logging.exception("Provider cleanup failed")
        callback, self._stopped_callback = self._stopped_callback, None
        if callback:
            callback()

    @staticmethod
    def pulse_enabled(name, config):
        return config.show_claude_notification_pulse if name == "claude" else config.show_notification_pulse

    def set_notification_watch(self):
        """Poll the notification store only for apps whose emblem pulse is wanted."""
        wanted = {name for name in self.notification_watchers if self.pulse_enabled(name, self.config)}
        for name in wanted - self.watching:
            self.notification_watchers[name].reset()  # Toasts from while it was off are not new.
        for name in self.watching - wanted:
            self.clear_notification(name)
        added = wanted - self.watching
        self.watching = wanted
        if not wanted:
            self.notification_timer.stop()
            self.notification_debounce.stop()
        elif not self.notification_timer.isActive():
            self.notification_timer.start()
            self.check_notifications()
        elif added:
            self.check_notifications()

    def clear_notification(self, name=None):
        for surface in self.surfaces():
            surface.widget.stop_logo_pulse(name)

    def foreground_changed(self, hwnd):
        # Seeing the app by any route (taskbar, Alt+Tab, the toast) acknowledges its pulse.
        for name, app in (("codex", CODEX), ("claude", CLAUDE)):
            if any(surface.widget.pulses[name].active for surface in self.surfaces()):
                try:
                    if is_app_window(app, hwnd):
                        self.clear_notification(name)
                except OSError:
                    pass

    def check_notifications(self):
        if self.stopping or self.notification_busy or not self.notification_timer.isActive():
            return
        self.notification_busy = True
        watchers = {name: self.notification_watchers[name] for name in self.watching}

        def work():
            try:
                results = {}
                for name, watcher in watchers.items():
                    results[name] = (watcher.check(), watcher.has_toasts)
                self.notification_ready.emit(results, None)
            except Exception as error:
                self.notification_ready.emit({}, type(error).__name__)
        self.start_worker("app-notifications", work)

    def watch_notification_files(self):
        path = self.notification_watcher.path
        watched = set(self.notification_files.files() + self.notification_files.directories())
        for candidate in (path.parent, path, path.with_name(path.name + "-wal")):
            if candidate.exists() and str(candidate) not in watched:
                self.notification_files.addPath(str(candidate))

    def schedule_notification_check(self, _path):
        if self.stopping:
            return
        self.watch_notification_files()  # SQLite can recreate its WAL file.
        self.notification_debounce.start(80)

    def receive_notification(self, results, error):
        if self.stopping:
            return
        self.notification_busy = False
        if error:
            if not self.notification_error_reported:
                logging.warning("Notification watch unavailable: %s", error)
                self.notification_error_reported = True
            return
        self.notification_error_reported = False
        for name, (is_new, has_toasts) in results.items():
            if not self.pulse_enabled(name, self.config):
                continue
            if is_new:
                for surface in self.surfaces():
                    surface.widget.pulse_logo(name)
            elif not has_toasts:
                self.clear_notification(name)  # Dismissed from the notification center.

    def apply_config(self, config):
        if self.stopping:
            return
        self.config = config
        for surface in self.surfaces():
            widget = surface.widget
            widget.config = config
            widget.update_accessibility()
            widget.refresh_countdown()
        self.set_notification_watch()
        self.reposition()
        self.config_changed.emit(config)

    def schedule_stacking(self):
        if self.stopping:
            return
        if not self.stack_timer.isActive():
            self.stack_timer.start(0)

    def schedule_geometry(self):
        if self.stopping:
            return
        if not self.geometry_timer.isActive():
            self.geometry_timer.start(60)

    def schedule_bounds(self):
        if self.stopping:
            return
        if not self.buttons_timer.isActive():
            self.buttons_timer.start(120)

    def refresh_bounds(self):
        if self.stopping:
            return
        for surface in self.surfaces():
            if surface.taskbar:
                self.scan_bounds(surface)

    def ensure_stacking(self):
        if self.stopping:
            return
        for surface in self.surfaces():
            if surface.widget.isVisible() and surface.taskbar:
                hwnd = int(surface.widget.winId())
                if not is_own_window(hwnd) or get_parent(hwnd) != surface.taskbar.hwnd:
                    self.reposition()
                    return

    def refresh_claude(self):
        if self.stopping or self.widget.is_mock:
            return
        state = read_limits()
        available = bool(state) or claude_available()
        for surface in self.surfaces():
            if state != surface.widget.claude or available != surface.widget.claude_available:
                surface.widget.claude = state
                surface.widget.claude_available = available
                surface.widget.update_accessibility()
                surface.widget.refresh_countdown()

    def refresh(self):
        if self.stopping or self.provider_busy:
            return
        self.refresh_claude()
        self.provider_busy = True
        def work():
            try:
                self.data_ready.emit(self.provider.get_state(), None)
            except Exception as error:
                self.data_ready.emit(None, type(error).__name__)
        self.start_worker("limit-provider", work)

    def receive_data(self, state, error):
        if self.stopping:
            return
        self.provider_busy = False
        if error:
            logging.warning("Provider refresh failed: %s", error)
        for surface in self.surfaces():
            if error:
                surface.widget.error = True
                surface.widget.refresh_countdown()
            else:
                surface.widget.set_state(state)

    def cycle(self):
        if self.stopping:
            return
        if hasattr(self.provider, "cycle"):
            self.provider.cycle()
            self.refresh()

    def surfaces(self):
        return (self.primary, *self.secondary.values())

    def watch_screen(self, screen):
        screen.geometryChanged.connect(self.display_changed)
        screen.logicalDotsPerInchChanged.connect(self.display_changed)
        self.display_changed()

    def display_changed(self, *_):
        if not self.stopping:
            self.schedule_geometry()
            self.settle_timer.start(1200)

    def rescan(self):
        for surface in self.surfaces():
            surface.next_scan = 0
            surface.widget.placement = None
        self.reposition()

    def scan_bounds(self, surface):
        if self.stopping or surface.busy:
            return
        surface.busy = True
        surface.next_scan = time.monotonic() + 15
        bar = surface.taskbar

        def work():
            try:
                result = button_bounds(bar.hwnd)
                if result:
                    result += tray_bounds(bar.hwnd)
            except Exception as error:
                logging.warning("Taskbar discovery failed: %s", type(error).__name__)
                result = None
            self.bounds_ready.emit((surface, bar), result)
        self.start_worker("taskbar-discovery", work)

    def receive_bounds(self, request, bounds):
        surface, bar = request
        if self.stopping or surface not in self.surfaces():
            return
        surface.busy = False
        if bar == surface.taskbar:
            occupied = [(l, r) for l, t, r, b in bounds or []
                        if b > bar.top and t < bar.bottom and r > bar.left and l < bar.right]
            if occupied:
                surface.occupied = occupied
            elif surface.occupied is None:
                surface.next_scan = time.monotonic() + 1.2
                self.buttons_timer.start(1500)
        self.reposition()

    @staticmethod
    def detach(surface):
        widget = surface.widget
        widget.hide()
        if surface.parent is not None and widget.windowHandle():
            widget.windowHandle().setParent(None)
        surface.parent = None
        widget.placement = None

    def reposition(self):
        if self.stopping:
            return
        primary = discover()
        bars = {bar.hwnd: bar for bar in secondary_taskbars()}
        self.events.taskbar_hwnd = primary.hwnd if primary else 0
        self.events.secondary_hwnds = set(bars)
        for hwnd in self.secondary.keys() - bars.keys():
            old = self.secondary.pop(hwnd)
            self.detach(old)
            old.widget.close()
            old.widget.deleteLater()
        self.position_surface(self.primary, primary)
        for hwnd, bar in bars.items():
            if hwnd not in self.secondary:
                widget = LimitWidget(self.config, self.widget.is_mock, self.widget.test_mode)
                widget.launch_requested.connect(self.widget.launch_requested.emit)
                widget.claude_launch_requested.connect(self.widget.claude_launch_requested.emit)
                widget.cycle_requested.connect(self.cycle)
                widget.settings_requested.connect(self.widget.settings_requested.emit)
                widget.layout_changed.connect(self.schedule_geometry)
                widget.claude = self.widget.claude
                widget.claude_available = self.widget.claude_available
                if self.widget.state:
                    widget.set_state(self.widget.state)
                widget.error = self.widget.error
                widget.update_accessibility()
                self.secondary[hwnd] = Surface(widget)
            self.position_surface(self.secondary[hwnd], bar)

    def position_surface(self, surface, bar):
        widget = surface.widget
        if surface.taskbar != bar:
            if surface.taskbar and (not bar or bar.hwnd != surface.taskbar.hwnd):
                self.detach(surface)
            surface.taskbar, surface.occupied = bar, None
            surface.next_scan = 0
            widget.placement = None
        if not bar:
            widget.hide()
            return
        if not is_own_window(int(widget.winId())):
            widget.destroy()
            widget.create()
            apply_overlay_style(int(widget.winId()))
            widget.placement = None
        if time.monotonic() >= surface.next_scan:
            self.scan_bounds(surface)
        side = self.config.position
        safe = self.config.safe_right_x if surface is self.primary and side == "left" else None
        if surface.occupied is None and safe is None:
            widget.hide()
            return
        height = bar.bottom - bar.top
        logical_height = round(height / bar.scale)
        minimum = widget.minimum_width(logical_height)
        desired = min(self.config.width, widget.preferred_width(logical_height))
        slot = free_slot(bar, surface.occupied or [], self.config.offset_x, max(minimum, desired),
                         safe, minimum, side)
        if not slot:
            widget.hide()
            return
        x, width = slot
        rect = (x, bar.top, width, height)
        hwnd = int(widget.winId())
        attached = get_parent(hwnd) == bar.hwnd
        try:
            if not attached:
                parent = QWindow.fromWinId(bar.hwnd)
                if parent is None:
                    widget.hide()
                    return
                widget.windowHandle().setParent(parent)
                surface.parent = parent
                hwnd = int(widget.winId())
            if (not attached or widget.placement != rect or not widget.isVisible()
                    or not placement_matches(hwnd, *rect)):
                place_on_taskbar(hwnd, bar, *rect)
            if not widget.isVisible():
                widget.show()
                place_on_taskbar(int(widget.winId()), bar, *rect)
            widget.placement = rect
            widget.update()
        except OSError:
            widget.hide()
            widget.placement = None
            self.settle_timer.start(1200)
