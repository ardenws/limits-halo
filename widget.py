"""Small, custom-painted surfaces; no stock Qt controls or render loop."""
from ctypes import wintypes
from functools import lru_cache
from math import pi, sin
from pathlib import Path
from base64 import b64decode
from xml.etree import ElementTree
from PySide6.QtCore import Qt, QObject, QRectF, QPointF, QVariantAnimation, QEasingCurve, QTimer, Signal
from PySide6.QtGui import (QColor, QPainter, QPainterPath, QPen, QFont, QFontDatabase, QFontMetricsF, QImage,
                           QLinearGradient, QRadialGradient)
from PySide6.QtWidgets import QWidget
from models import severity
from time_helpers import format_reset_display, local_now
from windows.taskbar import apply_overlay_style
from paths import APP_NAME
from settings import NOTIFICATION_COLORS
from i18n import tr

TEXT = QColor("#f7fbff")
MUTED = QColor("#c9d5e2")
# text: values · muted: reset values · label: limit names · faint: reset icon, "used" tag, gaps.
WIDGET_PALETTES = {
    "dark": {
        "text": TEXT, "muted": MUTED, "label": QColor(233, 245, 255, 158), "faint": QColor(219, 230, 242, 112),
        "icon": "#ffffff", "surface": QColor(20, 20, 20),
        "divider": QColor(255, 255, 255, 32), "track": QColor(255, 255, 255, 60),
        "status": QColor("#cbb387"),
    },
    "light": {
        "text": QColor("#17212c"), "muted": QColor("#3b4857"), "label": QColor("#5a6878"),
        "faint": QColor(59, 72, 87, 135),
        "icon": "#202b38", "surface": QColor(255, 255, 255),
        "divider": QColor(20, 30, 40, 60), "track": QColor(20, 30, 40, 55),
        "status": QColor("#80643b"),
    },
}


@lru_cache(maxsize=96)
def font(size=11, medium=False, font_scale=100, floor=0):
    """Scaled UI font; `floor` keeps the smallest text legible at 85 %."""
    families = QFontDatabase.families()
    family = next((name for name in ("Segoe UI Variable", "Inter", "Segoe UI") if name in families), "Segoe UI")
    result = QFont(family)
    result.setPixelSize(max(floor, round(size * font_scale / 100)))
    result.setWeight(QFont.Weight.DemiBold if medium else QFont.Weight.Normal)
    return result


def text(painter, rect, value, color=TEXT, size=11, medium=False,
         align=Qt.AlignmentFlag.AlignLeft, font_scale=100):
    painter.setFont(font(size, medium, font_scale))
    painter.setPen(color)
    painter.drawText(QRectF(*rect), align | Qt.AlignmentFlag.AlignVCenter, value)


def caption_prefix(caption):
    return next((prefix for prefix in ("Reset: ", "Resets in ", "Resets at ", "Resets: ", "Kalan ", "Sıfırlanır ")
                 if caption.startswith(prefix)), "")


def short_caption(caption):
    """The reset value alone; the widget marks it with a reset icon instead of a word."""
    return caption[len(caption_prefix(caption)):]


def reset_caption(reset_at, now, mode, display, clock_format, compact=False, language="en"):
    if not reset_at:
        return ("Sıfırlanır —" if language == "tr" else "Resets at —") if display == "at" else "Reset: —"
    return format_reset_display(reset_at, now, mode, display, clock_format, compact, language)


RESETTING = ("Resetting…", "Sıfırlanıyor…")
LIMIT_DISPLAYS = ("remaining", "used")
LABEL_KEYS = ("five_short", "week_short")
RESET_MODES = ("five_hour", "weekly")
# Severity hues read on a light taskbar without turning grey.
LIGHT_LEVELS = {"#e68d91": "#b4434b", "#dba078": "#a35d2a", "#cbb387": "#84672a", "#a4b9ca": "#3f6a8e"}


def shown_percent(remaining, limit_display="remaining"):
    """Providers report what is left; the widget may show what was spent instead."""
    if remaining is None:
        return None
    return 100 - remaining if limit_display == "used" else remaining


def level_color(remaining, taskbar_theme="dark"):
    color = severity(remaining)
    return QColor(LIGHT_LEVELS[color] if taskbar_theme == "light" else color)


def percent_color(remaining, palette, taskbar_theme="dark"):
    """Numbers stay neutral until the allowance is nearly gone."""
    return level_color(remaining, taskbar_theme) if remaining is not None and remaining <= 15 else palette["text"]


def bar(painter, x, y, width, percent, height=4, taskbar_theme="dark", remaining=None):
    """Fill shows the displayed value; the colour always follows what is left."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(WIDGET_PALETTES[taskbar_theme]["track"])
    painter.drawRoundedRect(QRectF(x, y, width, height), height / 2, height / 2)
    if percent > 0:
        color = level_color(percent if remaining is None else remaining, taskbar_theme)
        fill_width = min(width, max(height, width * percent / 100))
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(x, y, fill_width, height), height / 2, height / 2)
        if taskbar_theme == "dark" and height >= 4:
            painter.setBrush(QColor(255, 255, 255, 34))
            painter.drawRoundedRect(QRectF(x + 1, y + .5, max(0, fill_width - 2), 1), .5, .5)


def reset_icon(painter, x, center_y, size, color):
    """A small clockwise arrow that stands for "resets" in both languages."""
    radius = size / 2 - .9
    cx, cy = x + size / 2, center_y
    pen = QPen(color, max(1.2, size / 8))
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.save()
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawArc(QRectF(cx - radius, cy - radius, 2 * radius, 2 * radius), 70 * 16, -290 * 16)
    # The arc ends at 140° (upper left) heading clockwise, i.e. towards the gap at the top.
    end = QPointF(cx + radius * -0.766, cy - radius * 0.643)
    direction = QPointF(0.643, -0.766)
    normal = QPointF(-direction.y(), direction.x())
    head = size * .3
    arrow = QPainterPath(end + direction * head)
    arrow.lineTo(end - normal * head * .95 - direction * head * .15)
    arrow.lineTo(end + normal * head * .95 - direction * head * .15)
    arrow.closeSubpath()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPath(arrow)
    painter.restore()


def draw_mock_badge(painter, badge, label, badge_font):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(35, 25, 12, 235))
    painter.drawRoundedRect(badge, 3, 3)
    painter.setFont(badge_font)
    painter.setPen(QColor("#ffbd63"))
    painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)


@lru_cache(maxsize=4)
def logo_image(taskbar_theme="dark", name="codex"):
    """Tint the supplied app silhouette for the chosen taskbar background."""
    filename = f"{name}-icon.svg"
    root = ElementTree.parse(Path(__file__).parent / "assets" / filename).getroot()
    image_node = root.find(".//{http://www.w3.org/2000/svg}image")
    if image_node is None:
        raise ValueError(f"{filename} has no embedded image")
    href = image_node.get("{http://www.w3.org/1999/xlink}href", "")
    if not href.startswith("data:image/png;base64,"):
        raise ValueError(f"{filename} has an unsupported embedded image")
    image = QImage.fromData(b64decode(href.split(",", 1)[1]), "PNG")
    if image.isNull():
        raise ValueError(f"Could not decode {filename} image")
    tinted = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(tinted)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(tinted.rect(), QColor(WIDGET_PALETTES[taskbar_theme]["icon"]))
    painter.end()
    return tinted


def codex_glyph(painter, x, y, glow=0., glow_color="amber", taskbar_theme="dark", size=23, name="codex"):
    image = logo_image(taskbar_theme, name)
    target = QRectF(x, y, size, size)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    if glow > 0:
        accent = QColor(NOTIFICATION_COLORS[glow_color][1])
        center = QPointF(x + size / 2, y + size / 2)
        radius = (16 + 13 * glow) * size / 23
        halo = QRadialGradient(center, radius)
        halo.setColorAt(0, QColor(accent.red(), accent.green(), accent.blue(), round(215 * glow)))
        halo.setColorAt(.55, QColor(accent.red(), accent.green(), accent.blue(), round(135 * glow)))
        halo.setColorAt(1, QColor(accent.red(), accent.green(), accent.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(center, radius, radius)
    painter.drawImage(target, image)
    painter.restore()


PULSE_LOOPS = 3  # Then a quiet steady halo that blinks again every PULSE_REPEAT_MS until seen.
SETTLED_GLOW = .35
PULSE_REPEAT_MS = 30_000
PROVIDERS = ("codex", "claude")


class Pulse(QObject):
    """Notification halo for one app emblem: three pulses, then a calm halo that blinks now and then."""

    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget
        self.glow = 0.
        self.active = False
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(3_000)
        self.animation.setStartValue(0.)
        self.animation.setEndValue(1.)
        self.animation.setLoopCount(PULSE_LOOPS)
        self.animation.valueChanged.connect(self._changed)
        self.animation.finished.connect(self._settled)
        self.repeat = QTimer(self)
        self.repeat.setSingleShot(True)
        self.repeat.setInterval(PULSE_REPEAT_MS)
        self.repeat.timeout.connect(self._again)

    def _refresh(self):
        self.widget.update(0, 0, 60, self.widget.height())

    def _changed(self, value):
        self.glow = notification_glow(float(value))
        self._refresh()

    def _settled(self):
        if self.active:
            self.glow = SETTLED_GLOW
            self._refresh()
            self.repeat.start()

    def _again(self):
        if self.active and self.widget.isVisible() and self.animation.state() == QVariantAnimation.State.Stopped:
            self.animation.setLoopCount(1)
            self.animation.start()

    def start(self):
        self.active = True
        if not self.widget.isVisible():
            return
        self.repeat.stop()
        if self.animation.state() == QVariantAnimation.State.Paused:
            self.animation.resume()
        elif self.animation.state() != QVariantAnimation.State.Running:
            self.animation.setLoopCount(PULSE_LOOPS)
            self.animation.start()

    def stop(self):
        self.active = False
        self.animation.stop()
        self.repeat.stop()
        self.glow = 0.
        self._refresh()

    def shown(self):
        if not self.active:
            return
        if self.animation.state() == QVariantAnimation.State.Paused:
            self.animation.resume()
        elif self.glow == 0:  # Pulse queued while hidden.
            self.start()
        else:
            self.repeat.start()

    def hidden(self):
        if self.animation.state() == QVariantAnimation.State.Running:
            self.animation.pause()
        self.repeat.stop()


def notification_glow(phase):
    """Grow and fade the amber halo around the logo."""
    if phase < .30:
        return sin(phase / .30 * pi / 2)
    if phase >= .88:
        return 0.
    return (1 - (phase - .30) / .58) ** 1.1


EMBLEM_CENTER = 23.5  # Emblems share one column; clicks left of EMBLEM_EDGE open the app.
EMBLEM_EDGE = 43
CONTENT_LEFT = 46
GRID_RIGHT = 12
DUAL_ROW_HEIGHT = 23
BAR_MAX = 104
LABEL_GAP, SUFFIX_GAP, ICON_GAP = 5, 3, 4
# One type family at two sizes: "row" for the two-row Codex/Claude view, "strip" for a single row.
GRID_METRICS = {
    "row": {"label": 11, "percent": 13, "caption": 11, "bar": 3, "icon": 9, "gap": 8, "column_gap": 22, "tick": 6},
    "strip": {"label": 12, "percent": 15, "caption": 12, "bar": 4, "icon": 10, "gap": 10, "column_gap": 28,
              "tick": 8},
}
FONT_FLOORS = {"label": 10, "percent": 12, "caption": 10, "suffix": 9}
# (reset icon, "used" tags, bar width range or None, reset value). "Used" tags: 2 = after every
# value, 1 = once per row, after the last value; they are never dropped, so a spent percentage is
# never mistaken for what is left. Space is given up in this order: icon, bar, reset value, then
# the extra tags. Each bar range starts where the richer stage's ends, so a wider widget never
# draws a shorter bar.
FULL_STAGES = ((True, 2, (64, BAR_MAX), True), (False, 2, (40, 64), True), (False, 2, None, True),
               (False, 2, None, False), (False, 1, None, False))
BARE_STAGES = ((False, 2, (40, BAR_MAX), False), (False, 2, None, False), (False, 1, None, False))
COMPACT_STAGES = ((True, 2, None, True), (False, 2, None, True), (False, 2, None, False),
                  (False, 1, None, False))


def grid_fonts(kind="row", font_scale=100):
    metrics = GRID_METRICS[kind]
    return {"label": font(metrics["label"], True, font_scale, FONT_FLOORS["label"]),
            "percent": font(metrics["percent"], True, font_scale, FONT_FLOORS["percent"]),
            "caption": font(metrics["caption"], False, font_scale, FONT_FLOORS["caption"]),
            "suffix": font(metrics["caption"] - 1, False, font_scale, FONT_FLOORS["suffix"])}


def limit_value(state, index):
    return (state.five_hour_percent, state.weekly_percent)[index] if state else None


def grid_columns(states, show_five_hour=True, show_weekly=True):
    """Only limits that some provider reports get a column; before any data, the enabled ones."""
    enabled = tuple(index for index, on in enumerate((show_five_hour, show_weekly)) if on)
    if not any(states):
        return enabled
    return tuple(index for index in enabled if any(limit_value(state, index) is not None for state in states))


def grid_layout(width, states, kind="row", show_five_hour=True, show_weekly=True, show_countdown=True,
                compact_view=False, now=None, reset_display="in", clock_format=24, language="en",
                font_scale=100, limit_display="remaining", left=CONTENT_LEFT, bar_width=None):
    """Lay one row per provider on a shared column grid so equal limits line up."""
    now = now or local_now()
    metrics = GRID_METRICS[kind]
    columns = grid_columns(states, show_five_hour, show_weekly)
    captions = {}
    for row, state in enumerate(states):
        for index in columns:
            if limit_value(state, index) is None:
                continue
            reset = (state.five_hour_reset_at, state.weekly_reset_at)[index]
            captions[row, index] = short_caption(reset_caption(reset, now, RESET_MODES[index], reset_display,
                                                               clock_format, True, language))
    if compact_view:
        stages = COMPACT_STAGES if show_countdown else COMPACT_STAGES[-1:]
    else:
        stages = FULL_STAGES if show_countdown else BARE_STAGES
    suffix_text = tr("used_short", language) if limit_display == "used" else ""
    attempts = [(font_scale, stage) for stage in stages]
    # Smaller type is the last resort, and then only for labels and values.
    attempts += [(scale, stages[-1]) for scale in (100, 85, 75) if scale < font_scale]
    result = None
    for scale, (with_icon, tags, bar_range, with_captions) in attempts:
        fonts = grid_fonts(kind, scale)
        measure = {name: QFontMetricsF(value) for name, value in fonts.items()}
        percent_width = measure["percent"].horizontalAdvance("100%") + 1
        suffix_width = measure["suffix"].horizontalAdvance(suffix_text) + SUFFIX_GAP if suffix_text else 0
        icon = metrics["icon"] + ICON_GAP if with_icon else 0
        specs = []
        fixed = left + GRID_RIGHT + metrics["column_gap"] * max(0, len(columns) - 1)
        for position, index in enumerate(columns):
            label_width = measure["label"].horizontalAdvance(tr(LABEL_KEYS[index], language)) + 1
            values = [measure["caption"].horizontalAdvance(value) + 1
                      for (row, column), value in captions.items() if column == index] if with_captions else []
            caption_width = icon + max(values) if values else 0
            tagged = bool(suffix_width) and (tags == 2 or position == len(columns) - 1)
            specs.append((index, label_width, caption_width, tagged))
            fixed += label_width + LABEL_GAP + percent_width + (suffix_width if tagged else 0)
            fixed += metrics["gap"] + caption_width if caption_width else 0
            fixed += metrics["gap"] if bar_range else 0
        bars = 0
        if bar_range and columns:
            available = (width - fixed) / len(columns) if bar_width is None else bar_width
            if available < bar_range[0]:
                continue
            bars = min(bar_range[1], available)
        total = fixed + bars * len(columns)
        x, cells, ticks = left, [], []
        for position, (index, label_width, caption_width, tagged) in enumerate(specs):
            if position:
                ticks.append(x - metrics["column_gap"] / 2)
            cell = {"index": index, "label": (x, label_width), "suffix": tagged}
            x += label_width + LABEL_GAP
            own_width = percent_width + (suffix_width if tagged else 0)
            cell["percent"] = (x, own_width)
            x += own_width
            if bar_range:
                cell["bar"] = (x + metrics["gap"], bars)
                x += metrics["gap"] + bars
            if caption_width:
                cell["caption"] = (x + metrics["gap"], caption_width)
                x += metrics["gap"] + caption_width
            cells.append(cell)
            x += metrics["column_gap"]
        result = {"columns": cells, "ticks": ticks, "captions": captions, "icon": with_icon,
                  "suffix": suffix_text if any(spec[3] for spec in specs) else "", "scale": scale, "kind": kind,
                  "width": total, "fits": total <= width}
        if result["fits"]:
            return result
    return result


def compact_layout(width, height, state, show_countdown=True, now=None, reset_display="in", clock_format=24,
                   language="en", show_five_hour=True, show_weekly=True, font_scale=100,
                   limit_display="remaining"):
    """One provider, one short row per limit: label, value and reset value, no bars."""
    now = now or local_now()
    indices = visible_indices(state, show_five_hour, show_weekly)
    row_height = height / len(indices)
    fonts = grid_fonts("row", font_scale)
    measure = {name: QFontMetricsF(value) for name, value in fonts.items()}
    label_width = max(measure["label"].horizontalAdvance(tr(LABEL_KEYS[index], language)) for index in indices) + 1
    suffix = tr("used_short", language) if limit_display == "used" else ""
    percent_width = measure["percent"].horizontalAdvance("100%") + 1
    if suffix:
        percent_width += SUFFIX_GAP + measure["suffix"].horizontalAdvance(suffix)
    icon = GRID_METRICS["row"]["icon"] + ICON_GAP
    blocks, right = [], CONTENT_LEFT
    for row, index in enumerate(indices):
        date = (state.five_hour_reset_at, state.weekly_reset_at)[index] if state else None
        caption = reset_caption(date, now, RESET_MODES[index], reset_display, clock_format, True,
                                language) if show_countdown else ""
        x = CONTENT_LEFT
        block = {"index": index, "label": (x, label_width), "caption": caption,
                 "row": (row * row_height, row_height)}
        x += label_width + LABEL_GAP
        block["percent"] = (x, percent_width)
        x += percent_width
        if show_countdown:
            x += GRID_METRICS["row"]["gap"]
            block["countdown"] = (x, icon + measure["caption"].horizontalAdvance(short_caption(caption)) + 1)
            x += block["countdown"][1]
        blocks.append(block)
        right = max(right, x)
    return blocks, right + GRID_RIGHT


def weekly_only(state):
    return state is not None and state.five_hour_percent is None and state.weekly_percent is not None


def visible_indices(state, show_five_hour=True, show_weekly=True):
    if show_five_hour and show_weekly and weekly_only(state):
        return (1,)
    return tuple(index for index, enabled in enumerate((show_five_hour, show_weekly)) if enabled)


def round_width(width, low=240, high=600):
    """Round up in 20 px steps so a ticking countdown does not nudge the window every minute."""
    return max(low, min(high, int(-(-width // 20) * 20)))


class Overlay(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        apply_overlay_style(int(self.winId()))

    def nativeEvent(self, kind, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == 0x21:  # WM_MOUSEACTIVATE: handle mouse, preserve foreground.
            return True, 3  # MA_NOACTIVATE
        return super().nativeEvent(kind, message)


class LimitWidget(Overlay):
    cycle_requested = Signal()
    layout_changed = Signal()
    launch_requested = Signal()
    claude_launch_requested = Signal()
    settings_requested = Signal()

    def __init__(self, config, is_mock=True, test_mode=False):
        super().__init__()
        self.config, self.is_mock, self.test_mode = config, is_mock, test_mode
        self.state = None
        self.claude = None
        self.claude_available = False
        self.error = False
        self.values = (0., 0.)
        self.hover = 0.
        self.pulses = {name: Pulse(self) for name in PROVIDERS}
        self.placement = None
        self.setWindowTitle(APP_NAME)
        self.setAccessibleName(APP_NAME)
        self.setWindowOpacity(1)
        self.resize(config.width, 40)
        self.setMouseTracking(True)
        self.hover_animation = QVariantAnimation(self)
        self.hover_animation.setDuration(170)
        self.hover_animation.valueChanged.connect(self._hover_changed)
        self.progress_animation = QVariantAnimation(self)
        self.progress_animation.setDuration(260)
        self.progress_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.progress_animation.valueChanged.connect(self._progress_changed)
        self.minute_timer = QTimer(self)
        self.minute_timer.setInterval(60_000)
        self.minute_timer.timeout.connect(self.refresh_countdown)
        self.minute_timer.start()

    def dual(self):
        """Show Codex and Claude on separate rows once Claude data exists."""
        return bool(self.claude or self.claude_available)

    def refresh_countdown(self):
        self.update_accessibility()
        self.layout_changed.emit()
        if self.isVisible():
            self.update()

    def _hover_changed(self, value):
        self.hover = value
        self.update()

    def _progress_changed(self, value):
        self.values = tuple(a + (b - a) * value for a, b in zip(self._from, self._to))
        self.update()

    # Notification halo: one per app emblem. The codex-named aliases keep the old API working.

    @property
    def logo_animation(self):
        return self.pulses["codex"].animation

    @property
    def logo_glow(self):
        return self.pulses["codex"].glow

    @property
    def notification_active(self):
        return any(pulse.active for pulse in self.pulses.values())

    def glow(self, provider):
        return self.pulses[provider].glow

    def notification_color(self, provider):
        return self.config.claude_notification_color if provider == "claude" else self.config.notification_color

    def pulse_logo(self, provider="codex"):
        self.pulses[provider].start()

    def stop_logo_pulse(self, provider=None):
        for name in (provider,) if provider else PROVIDERS:
            self.pulses[name].stop()

    def set_state(self, state):
        self.error = False
        old = self.state
        self.state = state
        targets = (state.five_hour_percent or 0., state.weekly_percent or 0.)
        self.update_accessibility()
        if old is None or not self.isVisible():
            self.values = targets
        elif targets != (old.five_hour_percent or 0., old.weekly_percent or 0.):
            self.progress_animation.stop()
            self._from, self._to = self.values, targets
            self.progress_animation.setStartValue(0.)
            self.progress_animation.setEndValue(1.)
            self.progress_animation.start()
        self.refresh_countdown()

    def empty_provider_text(self, name):
        if name == "Claude" and not self.claude:
            return tr("no_current_data", self.config.language)
        return "—"

    # Layout ---------------------------------------------------------------------------------

    def grid_states(self):
        return (self.state, self.claude) if self.dual() else (self.state,)

    def grid(self, width, height=None, bar_width=None, compact=None):
        cfg = self.config
        height = self.height() if height is None else height
        dual = self.dual()
        left = CONTENT_LEFT if dual or height >= 38 else 6
        return grid_layout(width, self.grid_states(), "row" if dual else "strip", cfg.show_five_hour,
                           cfg.show_weekly, cfg.show_countdown, cfg.compact_view if compact is None else compact,
                           local_now(), cfg.reset_display, cfg.clock_format, cfg.language, cfg.font_scale,
                           cfg.limit_display, left, bar_width)

    def compact(self, height=None):
        cfg = self.config
        return compact_layout(self.width(), self.height() if height is None else height, self.state,
                              cfg.show_countdown, local_now(), cfg.reset_display, cfg.clock_format, cfg.language,
                              cfg.show_five_hour, cfg.show_weekly, cfg.font_scale, cfg.limit_display)

    def preferred_width(self, height=48):
        """Ask only for what the content needs, so no empty glass trails behind it."""
        cfg = self.config
        if cfg.compact_view:
            if self.dual():
                return round_width(self.grid(100_000, height, compact=True)["width"], high=360)
            return round_width(self.compact(height)[1], high=360)
        return round_width(self.grid(100_000, height, bar_width=BAR_MAX)["width"])

    def minimum_width(self, height=48):
        if self.dual() or self.config.compact_view:
            return 240  # Two rows give up detail, then type size, before they clip.
        # One row keeps its reset values at full type size; a zero bar budget skips every bar stage.
        return max(240, int(-(-self.grid(100_000, height, bar_width=0)["width"] // 4) * 4))

    # Text for tooltips and screen readers --------------------------------------------------

    def provider_rows(self):
        """(name, [(index, remaining, reset value)]) for every provider on screen."""
        cfg = self.config
        providers = (("Codex", self.state), ("Claude", self.claude)) if self.dual() else (("Codex", self.state),)
        for name, state in providers:
            items = []
            if state:
                for index in visible_indices(state, cfg.show_five_hour, cfg.show_weekly):
                    remaining = limit_value(state, index)
                    if remaining is None:
                        continue
                    reset = (state.five_hour_reset_at, state.weekly_reset_at)[index]
                    caption = reset_caption(reset, local_now(), RESET_MODES[index], cfg.reset_display,
                                            cfg.clock_format, True, cfg.language)
                    items.append((index, remaining, short_caption(caption)))
            yield name, items

    def value_phrase(self, remaining, spoken=False):
        """"%89 kalan" / "89% left" / "89 percent left"."""
        cfg = self.config
        used = cfg.limit_display == "used"
        value = shown_percent(remaining, cfg.limit_display)
        suffix = tr("used_suffix" if used else "left_suffix", cfg.language)
        if cfg.language == "tr":
            return f"%{value:.0f} {suffix}"
        if spoken:
            return f"{value:.0f} percent {suffix}"
        return f"{value:.0f}% {suffix}"

    def update_accessibility(self):
        cfg = self.config
        language = cfg.language
        reset_word = tr("reset_word", language)

        def when(caption):
            # "Resetting…" already says it; "resets Resetting…" would repeat it.
            return caption if caption in RESETTING else f"{reset_word} {caption}"

        lines, spoken = [], []
        for name, items in self.provider_rows():
            shown = "   ".join(f"{tr(LABEL_KEYS[index], language)} {self.value_phrase(remaining)}"
                               f" · {when(caption)}" for index, remaining, caption in items)
            said = ", ".join(f"{tr(('five', 'week')[index], language)}: {self.value_phrase(remaining, True)}"
                             f", {when(caption)}" for index, remaining, caption in items)
            if not items:
                shown = said = self.empty_provider_text(name) if self.dual() else tr("unavailable", language)
            lines.append(f"{name}  {shown}")
            spoken.append(f"{name}: {said}")
        if self.dual():
            if self.claude:
                clock = "%H:%M" if cfg.clock_format == 24 else "%I:%M %p"
                updated = self.claude.last_updated.astimezone().strftime("%d.%m " + clock)
                lines.append(f"{tr('updated', language)} (Claude)  {updated}")
        elif not self.state:
            self.setToolTip("")
            self.setAccessibleDescription("")
            return
        self.setToolTip("\n".join(lines))
        self.setAccessibleDescription(". ".join(spoken) + ".")

    # Painting --------------------------------------------------------------------------------

    def paint_providers(self, painter, palette):
        """Codex and Claude rows on a shared column grid: label, value, bar, reset."""
        h = self.height()
        row_h = min(DUAL_ROW_HEIGHT, h / 2)
        rows = ((h / 2 - row_h, row_h), (h / 2, row_h))
        glyph = max(12, min(19, round(row_h) - 4))
        for row, name in enumerate(("codex", "claude")):
            top, height = rows[row]
            codex_glyph(painter, EMBLEM_CENTER - glyph / 2, top + (height - glyph) / 2,
                        self.glow(name), self.notification_color(name), self.config.taskbar_theme, glyph, name)
        self.paint_grid(painter, palette, self.grid(self.width()), (self.state, self.claude), rows)

    def paint_grid(self, painter, palette, layout, states, rows, clip=None):
        cfg = self.config
        metrics = GRID_METRICS[layout["kind"]]
        fonts = grid_fonts(layout["kind"], layout["scale"])
        icon_size = metrics["icon"]
        w = self.width()
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        def draw(rect, value, color, qfont):
            painter.setFont(qfont)
            painter.setPen(color)
            painter.drawText(QRectF(*rect), align, value)

        painter.save()
        painter.setClipRect(clip or QRectF(0, 0, w - 4, self.height()))
        for row, state in enumerate(states):
            top, row_h = rows[row]
            center = top + row_h / 2
            if state is None and len(states) == 2:
                empty = self.empty_provider_text("Claude" if row else "Codex")
                draw((CONTENT_LEFT, top, w - CONTENT_LEFT - GRID_RIGHT, row_h), empty, palette["muted"],
                     fonts["caption"])
                continue
            present = []
            valued = [cell for cell in layout["columns"] if limit_value(state, cell["index"]) is not None]
            # When tags are reduced to one per row, it goes after the row's last value.
            tagged = {id(cell) for cell in valued if cell["suffix"]}
            if layout["suffix"] and valued and not tagged:
                tagged = {id(valued[-1])}
            for cell in layout["columns"]:
                index = cell["index"]
                remaining = limit_value(state, index)
                x, width = cell["label"]
                if remaining is None and state is not None:
                    # Another provider reports this limit; this one does not.
                    draw((x, top, width + 20, row_h), "—", palette["faint"], fonts["label"])
                    continue
                present.append(cell)
                draw((x, top, width + 1, row_h), tr(LABEL_KEYS[index], cfg.language), palette["label"],
                     fonts["label"])
                x, width = cell["percent"]
                if remaining is None:
                    draw((x, top, width, row_h), "—", palette["muted"], fonts["percent"])
                    continue
                value = f"{shown_percent(remaining, cfg.limit_display):.0f}%"
                draw((x, top, width, row_h), value, percent_color(remaining, palette, cfg.taskbar_theme),
                     fonts["percent"])
                if layout["suffix"] and id(cell) in tagged:
                    # Baseline-aligned "used" tag right after the number.
                    value_width = QFontMetricsF(fonts["percent"]).horizontalAdvance(value)
                    ascent_gap = (QFontMetricsF(fonts["percent"]).ascent()
                                  - QFontMetricsF(fonts["suffix"]).ascent()) / 2
                    draw((x + value_width + SUFFIX_GAP, top + ascent_gap, width, row_h), layout["suffix"],
                         palette["faint"], fonts["suffix"])
                if "bar" in cell:
                    x, width = cell["bar"]
                    animated = self.values[index] if row == 0 else remaining
                    bar(painter, x, center - metrics["bar"] / 2, width,
                        shown_percent(animated, cfg.limit_display), metrics["bar"], cfg.taskbar_theme, animated)
                if "caption" in cell:
                    x, width = cell["caption"]
                    if layout["icon"]:
                        reset_icon(painter, x, center + .5, icon_size, palette["faint"])
                        x += icon_size + ICON_GAP
                    draw((x, top, width, row_h), layout["captions"][row, index], palette["muted"],
                         fonts["caption"])
            painter.setPen(QPen(palette["divider"], 1))
            for position, tick in enumerate(layout["ticks"]):
                # Only separate two values that are both on this row.
                if all(cell in present for cell in layout["columns"][position:position + 2]):
                    painter.drawLine(QPointF(round(tick) + .5, center - metrics["tick"]),
                                     QPointF(round(tick) + .5, center + metrics["tick"]))
        painter.restore()

    def paint_compact(self, painter, palette, clip):
        cfg = self.config
        blocks, _ = self.compact()
        fonts = grid_fonts("row", cfg.font_scale)
        icon_size = GRID_METRICS["row"]["icon"]
        suffix = tr("used_short", cfg.language) if cfg.limit_display == "used" else ""
        painter.save()
        painter.setClipRect(clip)
        for block in blocks:
            index = block["index"]
            top, row_h = block["row"]
            center = top + row_h / 2

            def draw(rect, value, color, qfont):
                painter.setFont(qfont)
                painter.setPen(color)
                painter.drawText(QRectF(*rect), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, value)

            x, width = block["label"]
            draw((x, top, width + 1, row_h), tr(LABEL_KEYS[index], cfg.language), palette["label"], fonts["label"])
            remaining = limit_value(self.state, index)
            x, width = block["percent"]
            value = f"{shown_percent(remaining, cfg.limit_display):.0f}%" if remaining is not None else "—"
            draw((x, top, width, row_h), value, percent_color(remaining, palette, cfg.taskbar_theme),
                 fonts["percent"])
            if suffix and remaining is not None:
                value_width = QFontMetricsF(fonts["percent"]).horizontalAdvance(value)
                ascent_gap = (QFontMetricsF(fonts["percent"]).ascent() - QFontMetricsF(fonts["suffix"]).ascent()) / 2
                draw((x + value_width + SUFFIX_GAP, top + ascent_gap, width, row_h), suffix, palette["faint"],
                     fonts["suffix"])
            if "countdown" in block:
                x, width = block["countdown"]
                reset_icon(painter, x, center + .5, icon_size, palette["faint"])
                draw((x + icon_size + ICON_GAP, top, width, row_h), short_caption(block["caption"]),
                     palette["muted"], fonts["caption"])
        painter.restore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cfg = self.config
        palette = WIDGET_PALETTES[cfg.taskbar_theme]
        glass = QLinearGradient(0, 0, 0, h)
        alpha = cfg.opacity
        for position, base_alpha in ((0, 35), (.48, 30), (1, 35)):
            surface = QColor(palette["surface"])
            surface.setAlpha(round((base_alpha + 5 * self.hover) * alpha))
            glass.setColorAt(position, surface)
        p.fillRect(self.rect(), glass)
        fade_start = max(0, w - 52)
        edge = QLinearGradient(fade_start, 0, w, 0)
        edge.setColorAt(0, QColor(0, 0, 0, 255))
        edge.setColorAt(1, QColor(0, 0, 0, 0))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        p.fillRect(QRectF(fade_start, 0, w - fade_start, h), edge)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self.dual():
            self.paint_providers(p, palette)
            if self.error:
                p.fillRect(QRectF(w - 6, 4, 3, 3), palette["status"])
            return
        show_emblem = h >= 38
        if show_emblem:
            codex_glyph(p, EMBLEM_CENTER - 11.5, (h - 23) / 2, self.logo_glow, cfg.notification_color,
                        cfg.taskbar_theme)
        clip = QRectF(0, 0, w - 4, h)
        badge = None
        if self.is_mock:
            mock_label = tr("mock", cfg.language)
            badge_font = font(9, True, cfg.font_scale)
            badge_width = QFontMetricsF(badge_font).horizontalAdvance(mock_label) + 12
            badge = QRectF(max(46, w - badge_width - 6), h - 15, badge_width, 13)
            clip = QRectF(0, 0, badge.x() - 3, h)
        if cfg.compact_view:
            self.paint_compact(p, palette, clip)
        else:
            self.paint_grid(p, palette, self.grid(w), (self.state,), ((0, h),), clip)
        if badge is not None:
            draw_mock_badge(p, badge, mock_label, badge_font)
        if self.error:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(palette["status"])
            p.drawEllipse(QRectF(w - 6, 4, 3, 3))

    # Input ------------------------------------------------------------------------------------

    def animate_hover(self, target):
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover)
        self.hover_animation.setEndValue(target)
        self.hover_animation.start()

    def enterEvent(self, event):
        self.animate_hover(1.)

    def leaveEvent(self, event):
        self.animate_hover(0.)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.height() >= 38 and event.position().x() < EMBLEM_EDGE:
            if self.dual() and event.position().y() >= self.height() / 2:
                self.stop_logo_pulse("claude")
                self.claude_launch_requested.emit()
            else:
                self.stop_logo_pulse("codex")
                self.launch_requested.emit()
            return
        if event.button() == Qt.MouseButton.RightButton:
            if self.test_mode:
                self.cycle_requested.emit()
            else:
                self.settings_requested.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        for pulse in self.pulses.values():
            pulse.shown()

    def hideEvent(self, event):
        self.progress_animation.stop()
        for pulse in self.pulses.values():
            pulse.hidden()
        if self.state:
            self.values = (self.state.five_hour_percent or 0., self.state.weekly_percent or 0.)
        super().hideEvent(event)
