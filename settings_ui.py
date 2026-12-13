"""Localized settings window opened from the notification area."""
import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMessageBox, QRadioButton, QTabWidget, QVBoxLayout, QWidget)

from i18n import tr
from paths import APP_NAME
from settings import NOTIFICATION_COLORS
from startup import is_enabled, set_enabled
from styles import CALM, PALETTES, STYLES

SETTINGS_THEME = """
QDialog { background: #17191d; color: #e9eaec; font-family: 'Bahnschrift'; font-size: 14px; }
QLabel { color: #c8cdd3; font-size: 14px; font-weight: 600; }
QLabel#hint { color: #8e959e; font-weight: 400; }
QCheckBox, QRadioButton { color: #e5e7ea; font-size: 14px; font-weight: 400;
                          spacing: 8px; padding: 4px 0; }
QRadioButton:disabled, QCheckBox:disabled { color: #6c727a; }
QRadioButton::indicator { width: 16px; height: 16px; border: 1px solid #777e87;
                          border-radius: 8px; background: #24272c; }
QRadioButton::indicator:hover { border-color: #a7adb5; }
QRadioButton::indicator:checked { background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                                   stop:0 #17191d, stop:0.36 #17191d, stop:0.44 #d4772e, stop:1 #d4772e);
                                   border-color: #d4772e; }
QRadioButton::indicator:disabled { background: #30343a; border-color: #484d55; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #777e87;
                       border-radius: 4px; background: #24272c; }
QCheckBox::indicator:checked { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
                                stop:0 #e08a40, stop:1 #bd6326); border-color: #d4772e; }
QCheckBox::indicator:disabled { background: #30343a; border-color: #484d55; }
QFrame#separator { background: #34383e; border: 0; max-height: 1px; }
QTabWidget::pane { border: 0; border-top: 1px solid #34383e; top: -1px; }
QTabBar::tab { background: transparent; color: #9aa1aa; padding: 8px 16px 9px 16px; margin-right: 4px;
               font-size: 14px; font-weight: 600; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: #f0f1f3; border-bottom: 2px solid #d4772e; }
QTabBar::tab:hover { color: #d6dae0; }
"""
# Notification colours are round swatches; the checked one gets a light ring.
SWATCH_THEME = "".join(
    f'QRadioButton[choiceColor="{key}"]::indicator {{ width: 18px; height: 18px; border-radius: 10px; '
    f'background: {color}; border: 2px solid #17191d; }}\n'
    f'QRadioButton[choiceColor="{key}"]::indicator:checked {{ background: {color}; border: 2px solid #f2f3f5; }}\n'
    f'QRadioButton[choiceColor="{key}"]::indicator:disabled {{ background: #3a3e45; border-color: #17191d; }}\n'
    for key, (_, color) in NOTIFICATION_COLORS.items())
# Colour palettes show their calm colour in the radio dot.
PALETTE_THEME = "".join(
    f'QRadioButton[paletteColor="{key}"]::indicator {{ background: {CALM[key][0]}; border-color: {CALM[key][0]}; }}\n'
    f'QRadioButton[paletteColor="{key}"]::indicator:checked {{ background: qradialgradient(cx:0.5, cy:0.5, '
    f'radius:0.5, fx:0.5, fy:0.5, stop:0 #17191d, stop:0.36 #17191d, stop:0.44 {CALM[key][0]}, '
    f'stop:1 {CALM[key][0]}); border-color: #f2f3f5; }}\n'
    for key in PALETTES)
LABEL_WIDTH = 140
CELL_WIDTH = 236


class RadioChoices(QWidget):
    def __init__(self, options, columns=2, cell_width=CELL_WIDTH):
        super().__init__()
        self.group = QButtonGroup(self)
        self.options = options
        self.buttons = []
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(14)
        layout.setVerticalSpacing(4)
        for column in range(columns):
            layout.setColumnMinimumWidth(column, cell_width)
        layout.setColumnStretch(columns - 1, 1)
        for index, (value, _) in enumerate(options):
            button = QRadioButton()
            button.setFixedWidth(cell_width)
            self.group.addButton(button, index)
            self.buttons.append(button)
            layout.addWidget(button, index // columns, index % columns, Qt.AlignmentFlag.AlignLeft)

    def currentData(self):
        index = self.group.checkedId()
        return self.options[index][0] if index >= 0 else None

    def setCurrentData(self, value):
        for index, (option, _) in enumerate(self.options):
            if option == value:
                self.buttons[index].setChecked(True)
                return

    def setLabels(self, language):
        for button, (_, key) in zip(self.buttons, self.options):
            if key:
                button.setText(tr(key, language))


class SwatchChoices(RadioChoices):
    """Notification colour for one app: six round swatches and "Off" on one line."""

    def __init__(self):
        QWidget.__init__(self)
        self.group = QButtonGroup(self)
        self.options = tuple((key, key) for key in NOTIFICATION_COLORS) + ((None, "alert_off"),)
        self.buttons = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        for index, (value, _) in enumerate(self.options):
            button = QRadioButton()
            button.setProperty("choiceColor", value or "none")
            if value:
                button.setFixedWidth(30)
            self.group.addButton(button, index)
            self.buttons.append(button)
            layout.addWidget(button)
        layout.addStretch(1)

    def setLabels(self, language):
        for button, (value, key) in zip(self.buttons, self.options):
            if value:  # Swatches carry their name for tooltips and screen readers only.
                button.setToolTip(tr(key, language))
                button.setAccessibleName(tr(key, language))
            else:
                button.setText(tr(key, language))


def sample_states():
    now = datetime.now(timezone.utc)
    from models import LimitState
    return (LimitState(None, None, 89, now + timedelta(days=6, minutes=1), now),
            LimitState(None, None, 34, now + timedelta(days=6, hours=3, minutes=1), now))


PREVIEW_WIDTH = 210  # Logical width of every style thumbnail; the reset values are left out to fit.
PREVIEW_GAP = 10  # Space between a thumbnail and the style name.


def preview_config(style, config):
    return replace(config, style=style, arrangement="stacked", compact_view=False, font_scale=100,
                   show_countdown=False, show_codex=True, show_claude=True, provider_order="codex_first")


def style_preview(style, config):
    """A small live render of the widget in one style, for the style choices."""
    from widget import LimitWidget  # Late import: the widget pulls in the taskbar helpers.
    codex, claude = sample_states()
    widget = LimitWidget(preview_config(style, config), is_mock=False)
    try:
        widget.minute_timer.stop()
        widget.claude, widget.claude_available = claude, True
        widget.set_state(codex)
        widget.resize(PREVIEW_WIDTH, 48)
        image = QImage((PREVIEW_WIDTH + PREVIEW_GAP) * 2, 96, QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(2)
        image.fill(0)
        with QPainter(image) as painter:
            painter.fillRect(0, 0, PREVIEW_WIDTH, 48, QColor("#202020" if config.taskbar_theme == "dark"
                                                             else "#f3f3f3"))
        widget.render(image)
    finally:
        widget.close()
        widget.deleteLater()
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(96 / 26)  # Shown 26 px tall.
    return pixmap


class SettingsWindow(QDialog):
    def __init__(self, controls, icon):
        super().__init__()
        self.controls = controls
        self.preview_key = None
        self.setWindowIcon(icon)
        self.setFixedWidth(760)
        self.setStyleSheet(SETTINGS_THEME)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 20, 26, 22)
        root.setSpacing(12)
        self.labels = {}

        top = QGridLayout()
        top.setHorizontalSpacing(20)
        top.setColumnMinimumWidth(0, LABEL_WIDTH)
        self.language_label = self._label("language")
        self.language = RadioChoices((("tr", None), ("en", None)))
        self.language.buttons[0].setText("Türkçe")
        self.language.buttons[1].setText("English")
        top.addWidget(self.language_label, 0, 0)
        top.addWidget(self.language, 0, 1)
        root.addLayout(top)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        root.addWidget(self.tabs)

        # Look
        look, grid = self._page()
        self.style_label = self._label("style")
        self.style_choice = RadioChoices(tuple((key, f"style_{key}") for key in STYLES))
        for button in self.style_choice.buttons:
            button.setIconSize(QSize(120, 26))
        self.palette_label = self._label("palette")
        self.palette_choice = RadioChoices(tuple((key, f"palette_{key}") for key in PALETTES), columns=3,
                                           cell_width=150)
        for button, key in zip(self.palette_choice.buttons, PALETTES):
            button.setProperty("paletteColor", key)
        self.arrangement_label = self._label("arrangement")
        self.arrangement = RadioChoices((("stacked", "stacked"), ("inline", "inline")))
        self.view_label = self._label("view")
        self.view = RadioChoices(((False, "normal"), (True, "compact")))
        self.taskbar_theme_label = self._label("taskbar_theme")
        self.taskbar_theme = RadioChoices((("dark", "taskbar_dark"), ("light", "taskbar_light")))
        self.font_label = self._label("font_size")
        self.font_size = RadioChoices(((85, "font_small"), (100, "font_default"), (115, "font_large")),
                                      columns=3, cell_width=150)
        self.animation_label = self._label("animation")
        self.animation = RadioChoices(((True, "on"), (False, "off")))
        self._rows(grid, ((self.style_label, self.style_choice), (self.palette_label, self.palette_choice),
                          (self.animation_label, self.animation), None,
                          (self.arrangement_label, self.arrangement), (self.view_label, self.view),
                          (self.taskbar_theme_label, self.taskbar_theme), (self.font_label, self.font_size)))
        self.tabs.addTab(look, "")

        # Apps and limits
        data, grid = self._page()
        self.apps_label = self._label("apps")
        apps = QWidget()
        apps_layout = QHBoxLayout(apps)
        apps_layout.setContentsMargins(0, 0, 0, 0)
        apps_layout.setSpacing(14)
        self.codex_box, self.claude_box = QCheckBox("Codex"), QCheckBox("Claude")
        for box in (self.codex_box, self.claude_box):
            box.setFixedWidth(CELL_WIDTH)
            apps_layout.addWidget(box)
        apps_layout.addStretch(1)
        self.order_label = self._label("order")
        self.order = RadioChoices((("codex_first", "codex_first"), ("claude_first", "claude_first")))
        self.position_label = self._label("position")
        self.position = RadioChoices((("left", "position_left"), ("right", "position_right")))
        self.limits_label = self._label("limits")
        limits = QWidget()
        limits_layout = QHBoxLayout(limits)
        limits_layout.setContentsMargins(0, 0, 0, 0)
        limits_layout.setSpacing(14)
        self.five, self.week = QCheckBox(), QCheckBox()
        for box in (self.five, self.week):
            box.setFixedWidth(CELL_WIDTH)
            limits_layout.addWidget(box)
        limits_layout.addStretch(1)
        self.limit_display_label = self._label("limit_display")
        self.limit_display = RadioChoices((("remaining", "show_remaining"), ("used", "show_used")))
        self.reset_label = self._label("reset_mode")
        self.reset = RadioChoices((("in", "remaining"), ("at", "clock_time")))
        self.clock_label = self._label("clock_format")
        self.clock = RadioChoices(((12, "hours_12"), (24, "hours_24")))
        self._rows(grid, ((self.apps_label, apps), (self.order_label, self.order),
                          (self.position_label, self.position), None, (self.limits_label, limits),
                          (self.limit_display_label, self.limit_display), (self.reset_label, self.reset),
                          (self.clock_label, self.clock)))
        self.tabs.addTab(data, "")

        # Notifications: Codex and Claude side by side in the same shape.
        alerts, grid = self._page()
        self.color_label, self.claude_color_label = self._label("codex_alert"), self._label("claude_alert")
        self.color, self.claude_color = SwatchChoices(), SwatchChoices()
        self.alerts_hint = QLabel()
        self.alerts_hint.setObjectName("hint")
        self.alerts_hint.setWordWrap(True)
        self._rows(grid, ((self.color_label, self.color), (self.claude_color_label, self.claude_color),
                          (None, self.alerts_hint)))
        self.tabs.addTab(alerts, "")

        self.startup = QCheckBox()
        root.addWidget(self.startup)
        footer = QWidget()
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(0, 2, 0, 0)
        footer_layout.setSpacing(3)
        self.project_credit = QLabel("Arden Works Project")
        self.project_credit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.project_links = QLabel(
            '<a href="https://arden.ws" style="color:#aab4c1; text-decoration:underline;">arden.ws</a>'
            '  ·  '
            '<a href="https://github.com/ardenws/limits-halo" '
            'style="color:#aab4c1; text-decoration:underline;">github</a>')
        self.project_links.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.project_links.setTextFormat(Qt.TextFormat.RichText)
        self.project_links.setOpenExternalLinks(True)
        self.project_links.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        footer_layout.addWidget(self.project_credit)
        footer_layout.addWidget(self.project_links)
        root.addWidget(footer)

        self.sync(controls.controller.config)
        self.sync_startup()
        radio = (
            (self.language, "language"), (self.style_choice, "style"), (self.palette_choice, "palette"),
            (self.animation, "animations"),
            (self.arrangement, "arrangement"), (self.view, "compact_view"), (self.taskbar_theme, "taskbar_theme"),
            (self.font_size, "font_scale"), (self.order, "provider_order"), (self.position, "position"),
            (self.limit_display, "limit_display"), (self.clock, "clock_format"))
        for choices, name in radio:
            choices.group.idClicked.connect(
                lambda _, choices=choices, name=name: controls.change_setting(name, choices.currentData()))
        for box, name in ((self.five, "show_five_hour"), (self.week, "show_weekly"),
                          (self.codex_box, "show_codex"), (self.claude_box, "show_claude")):
            box.toggled.connect(lambda value, name=name: controls.change_setting(name, value))
        self.reset.group.idClicked.connect(lambda _: controls.change_reset(self.reset.currentData()))
        self.color.group.idClicked.connect(lambda _: controls.change_notification(self.color.currentData()))
        self.claude_color.group.idClicked.connect(
            lambda _: controls.change_notification(self.claude_color.currentData(), "claude"))
        self.startup.toggled.connect(controls.toggle_startup)

    def _label(self, key):
        label = QLabel()
        label.setFixedWidth(LABEL_WIDTH)
        label.setWordWrap(True)
        self.labels[label] = key
        return label

    @staticmethod
    def _page():
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 16, 0, 6)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(10)
        grid.setColumnMinimumWidth(0, LABEL_WIDTH)
        grid.setColumnStretch(1, 1)
        return page, grid

    @staticmethod
    def _rows(grid, rows):
        for row, item in enumerate(rows):
            if item is None:
                line = QFrame()
                line.setObjectName("separator")
                line.setFixedHeight(1)
                grid.addWidget(line, row, 0, 1, 2)
                continue
            label, control = item
            if label is not None:
                grid.addWidget(label, row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(control, row, 1)
        grid.setRowStretch(len(rows), 1)

    def sync_startup(self):
        previous = self.startup.blockSignals(True)
        try:
            self.startup.setChecked(is_enabled())
            self.startup.setEnabled(True)
        except OSError:
            logging.warning("Startup setting unavailable", exc_info=True)
            self.startup.setEnabled(False)
        finally:
            self.startup.blockSignals(previous)

    def sync(self, config):
        theme = SETTINGS_THEME + SWATCH_THEME + PALETTE_THEME
        self.setStyleSheet(theme.replace("14px", f"{round(14 * config.font_scale / 100)}px"))
        title_size = round(12 * config.font_scale / 100)
        link_size = round(11 * config.font_scale / 100)
        self.project_credit.setStyleSheet(f"color: #b9bec5; font-size: {title_size}px; font-weight: 600;")
        self.project_links.setStyleSheet(f"color: #9099a4; font-size: {link_size}px; font-weight: 400;")
        self.alerts_hint.setStyleSheet(f"font-size: {round(12 * config.font_scale / 100)}px;")
        for control, value in ((self.five, config.show_five_hour), (self.week, config.show_weekly),
                               (self.codex_box, config.show_codex), (self.claude_box, config.show_claude)):
            control.blockSignals(True)
            control.setChecked(value)
            control.blockSignals(False)
        choices = ((self.language, config.language), (self.style_choice, config.style),
                   (self.palette_choice, config.palette), (self.animation, config.animations),
                   (self.arrangement, config.arrangement),
                   (self.view, config.compact_view), (self.taskbar_theme, config.taskbar_theme),
                   (self.font_size, config.font_scale), (self.order, config.provider_order),
                   (self.position, config.position), (self.limit_display, config.limit_display),
                   (self.reset, config.reset_display), (self.clock, config.clock_format),
                   (self.color, config.notification_color if config.show_notification_pulse else None),
                   (self.claude_color,
                    config.claude_notification_color if config.show_claude_notification_pulse else None))
        for control, value in choices:
            control.setCurrentData(value)
        # Order and side-by-side only matter while both apps are shown.
        both = config.show_codex and config.show_claude
        for button in self.order.buttons + self.arrangement.buttons:
            button.setEnabled(both)
        for button in self.claude_color.buttons:
            button.setEnabled(config.show_claude)
        for button in self.color.buttons:
            button.setEnabled(config.show_codex)
        self.retranslate(config.language)
        key = (config.taskbar_theme, config.palette, config.language, config.limit_display)
        if key != self.preview_key:  # Re-render the style previews only when they would look different.
            self.preview_key = key
            for button, style in zip(self.style_choice.buttons, STYLES):
                button.setIcon(QIcon(style_preview(style, config)))

    def retranslate(self, language):
        self.setWindowTitle(f"{APP_NAME} · {tr('settings', language)}")
        for label, key in self.labels.items():
            label.setText(tr(key, language))
        for target, key in ((self.five, "five"), (self.week, "week"), (self.startup, "startup"),
                            (self.alerts_hint, "alerts_hint")):
            target.setText(tr(key, language))
        for index, key in enumerate(("tab_look", "tab_data", "tab_alerts")):
            self.tabs.setTabText(index, tr(key, language))
        for choices in (self.style_choice, self.palette_choice, self.animation, self.arrangement, self.view,
                        self.taskbar_theme,
                        self.font_size, self.order, self.position, self.limit_display, self.reset, self.clock,
                        self.color, self.claude_color):
            choices.setLabels(language)


class SettingsControls:
    def __init__(self, controller, config_file):
        self.controller = controller
        self.config_file = Path(config_file)
        icon = QIcon(str(Path(__file__).resolve().parent / "assets" / "limitshalo-brand.ico"))
        self.settings = SettingsWindow(self, icon)

    def show_settings(self):
        logging.info("Opening settings")
        dialog = self.settings
        dialog.sync_startup()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen:
            dialog.setScreen(screen)
        dialog.showNormal()
        if screen:
            area = screen.availableGeometry()
            frame = dialog.frameGeometry()
            frame.moveCenter(area.center())
            dialog.move(max(area.left(), frame.left()), max(area.top(), frame.top()))
        dialog.raise_()
        dialog.activateWindow()
        if dialog.windowHandle():
            dialog.windowHandle().requestActivate()
        logging.info("Settings show completed")

    def change_setting(self, name, value):
        self.change_settings(**{name: value})

    def change_reset(self, value):
        self.change_settings(reset_display=value, show_countdown=True)

    def change_notification(self, value, app="codex"):
        color, pulse = (("claude_notification_color", "show_claude_notification_pulse") if app == "claude"
                        else ("notification_color", "show_notification_pulse"))
        if value is None:
            self.change_settings(**{pulse: False})
        else:
            self.change_settings(**{color: value, pulse: True})

    def change_settings(self, **changes):
        previous = self.controller.config
        updated = replace(previous, **changes)
        if not (updated.show_five_hour or updated.show_weekly) or not (updated.show_codex or updated.show_claude):
            self.settings.sync(previous)  # Keep at least one limit and one app on screen.
            return
        try:
            updated.save(self.config_file)
        except OSError as error:
            self.settings.sync(previous)
            QMessageBox.warning(self.settings, APP_NAME,
                                f"{tr('saving_failed', previous.language)}: {error}")
            return
        self.controller.apply_config(updated)
        self.settings.sync(updated)

    def toggle_startup(self, checked):
        try:
            set_enabled(checked)
        except OSError as error:
            self.settings.startup.blockSignals(True)
            self.settings.startup.setChecked(is_enabled())
            self.settings.startup.blockSignals(False)
            QMessageBox.warning(self.settings, APP_NAME,
                                f"{tr('startup_failed', self.controller.config.language)}: {error}")
