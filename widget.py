"""Small, custom-painted surfaces; no stock Qt controls or render loop.

The widget owns the layout: which apps are shown and in what order, stacked or side by side,
normal or compact, how detail is given up when space runs out, the text, clicks and notification
halos. styles.py only draws each limit's gauge in the slot the layout reserves for it.
"""
from ctypes import wintypes
from functools import lru_cache
from math import pi, sin
from pathlib import Path
from base64 import b64decode
from xml.etree import ElementTree
from PySide6.QtCore import (Qt, QElapsedTimer, QObject, QRectF, QPointF, QVariantAnimation, QEasingCurve, QTimer,
                            Signal)
from PySide6.QtGui import (QColor, QPainter, QPainterPath, QPen, QFont, QFontDatabase, QFontMetricsF, QImage,
                           QLinearGradient, QRadialGradient)
from PySide6.QtWidgets import QWidget
from time_helpers import format_reset_display, local_now
from windows.taskbar import apply_overlay_style
from paths import APP_NAME
from settings import NOTIFICATION_COLORS
from i18n import tr
from styles import AMBIENT, draw_gauge, fixed_span, gauge_height, level_color, ring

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


def shown_percent(remaining, limit_display="remaining"):
    """Providers report what is left; the widget may show what was spent instead."""
    if remaining is None:
        return None
    return 100 - remaining if limit_display == "used" else remaining


def percent_text(remaining, limit_display="remaining", language="en"):
    """Turkish puts the sign first ("%84"), English after ("84%")."""
    value = shown_percent(remaining, limit_display)
    return f"%{value:.0f}" if language == "tr" else f"{value:.0f}%"


def percent_color(remaining, ink, taskbar_theme="dark", colors="ice"):
    """Numbers stay neutral until the allowance is nearly gone."""
    if remaining is not None and remaining <= 15:
        return level_color(remaining, taskbar_theme, colors)
    return ink["text"]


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
        # At most ~22 px for a 23 px emblem, so the glow never covers the label beside it.
        radius = (16 + 6 * glow) * max(size, 18) / 23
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
SETTLED_GLOW = .3
PULSE_REPEAT_MS = 20_000
BLINK_MS = 1_600  # The reminder blink: short and bright, ~8 % of the time, easy to catch from the side.
PROVIDERS = ("codex", "claude")


def notification_glow(phase):
    """Grow and fade the halo around the logo."""
    if phase < .30:
        return sin(phase / .30 * pi / 2)
    if phase >= .88:
        return 0.
    return (1 - (phase - .30) / .58) ** 1.1


def blink_glow(phase):
    """Reminder blink: from the calm halo up to full and back."""
    return SETTLED_GLOW + (1 - SETTLED_GLOW) * sin(pi * phase) ** 2


class Pulse(QObject):
    """Notification halo for one app emblem: three pulses, then a calm halo that blinks now and then."""

    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget
        self.glow = 0.
        self.active = False
        self.blinking = False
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
        self.widget.update()  # Emblems can sit anywhere when the apps are side by side.

    def _changed(self, value):
        self.glow = (blink_glow if self.blinking else notification_glow)(float(value))
        self._refresh()

    def _settled(self):
        if self.active:
            self.glow = SETTLED_GLOW
            self._refresh()
            self.repeat.start()

    def _again(self):
        if self.active and self.widget.isVisible() and self.animation.state() == QVariantAnimation.State.Stopped:
            self.blinking = True
            self.animation.setDuration(BLINK_MS)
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
            self.blinking = False
            self.animation.setDuration(3_000)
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


# Layout --------------------------------------------------------------------------------------

EMBLEM_CENTER = 23.5  # Emblems share one column; clicks left of EMBLEM_EDGE open the app.
EMBLEM_EDGE = 43
CONTENT_LEFT = 46
GRID_RIGHT = 12
GROUP_GAP = 24  # Between two apps side by side.
DUAL_ROW_HEIGHT = 23
BAR_MAX = 104
LABEL_GAP, SUFFIX_GAP, ICON_GAP = 5, 3, 4
# One type family at two sizes: "row" for two stacked rows, "strip" for a single row.
GRID_METRICS = {
    "row": {"label": 11, "percent": 13, "caption": 11, "icon": 9, "gap": 8, "column_gap": 22, "tick": 6},
    "strip": {"label": 12, "percent": 15, "caption": 12, "icon": 10, "gap": 10, "column_gap": 28, "tick": 8},
}
FONT_FLOORS = {"label": 10, "percent": 12, "caption": 10, "suffix": 9}
# (reset icon, "used" tags, bar width range or None, reset value). "Used" tags: 2 = after every
# value, 1 = once per row, after the last value; they are never dropped, so a spent percentage is
# never mistaken for what is left. Space is given up in this order: icon, gauge, reset value, then
# the extra tags. Each bar range starts where the richer stage's ends, so a wider widget never
# draws a shorter bar. Fixed-size gauges (rings, cells) come and go with the same stages.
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


def grid_prepare(states, show_five_hour, show_weekly, now, reset_display, clock_format, language):
    columns = grid_columns(states, show_five_hour, show_weekly)
    captions = {}
    for row, state in enumerate(states):
        for index in columns:
            if limit_value(state, index) is None:
                continue
            reset = (state.five_hour_reset_at, state.weekly_reset_at)[index]
            captions[row, index] = short_caption(reset_caption(reset, now, RESET_MODES[index], reset_display,
                                                               clock_format, True, language))
    return columns, captions


def grid_stage(columns, captions, kind, stage, scale, bars, left, language, limit_display, style="classic"):
    """Place one stage of the grid. bars: width of flexible gauges (fixed gauges size themselves)."""
    with_icon, tags, bar_range, with_captions = stage
    metrics = GRID_METRICS[kind]
    fonts = grid_fonts(kind, scale)
    measure = {name: QFontMetricsF(value) for name, value in fonts.items()}
    percent_width = measure["percent"].horizontalAdvance("100%") + 1
    suffix_text = tr("used_short", language) if limit_display == "used" else ""
    suffix_width = measure["suffix"].horizontalAdvance(suffix_text) + SUFFIX_GAP if suffix_text else 0
    icon = metrics["icon"] + ICON_GAP if with_icon else 0
    x, cells, ticks = left, [], []
    for position, index in enumerate(columns):
        if position:
            x += metrics["column_gap"]
            ticks.append(x - metrics["column_gap"] / 2)
        label_width = measure["label"].horizontalAdvance(tr(LABEL_KEYS[index], language)) + 1
        values = [measure["caption"].horizontalAdvance(value) + 1
                  for (row, column), value in captions.items() if column == index] if with_captions else []
        caption_width = icon + max(values) if values else 0
        tagged = bool(suffix_width) and (tags == 2 or position == len(columns) - 1)
        cell = {"index": index, "label": (x, label_width), "suffix": tagged}
        x += label_width + LABEL_GAP
        own_width = percent_width + (suffix_width if tagged else 0)
        cell["percent"] = (x, own_width)
        x += own_width
        if bar_range:
            fixed = fixed_span(style, kind, len(columns))
            span = bars if fixed is None else fixed
            if span or fixed is None:
                cell["bar"] = (x + metrics["gap"], span)
                x += metrics["gap"] + span
        if caption_width:
            cell["caption"] = (x + metrics["gap"], caption_width)
            x += metrics["gap"] + caption_width
        cells.append(cell)
    end = x if cells else left
    return {"columns": cells, "ticks": ticks, "captions": captions, "icon": with_icon,
            "suffix": suffix_text if any(cell["suffix"] for cell in cells) else "", "scale": scale, "kind": kind,
            "style": style, "left": left, "end": end, "width": end + GRID_RIGHT}


def grid_layout(width, states, kind="row", show_five_hour=True, show_weekly=True, show_countdown=True,
                compact_view=False, now=None, reset_display="in", clock_format=24, language="en",
                font_scale=100, limit_display="remaining", left=CONTENT_LEFT, bar_width=None, style="classic"):
    """Lay one row per provider on a shared column grid so equal limits line up."""
    now = now or local_now()
    columns, captions = grid_prepare(states, show_five_hour, show_weekly, now, reset_display, clock_format,
                                     language)
    if compact_view:
        stages = COMPACT_STAGES if show_countdown else COMPACT_STAGES[-1:]
    else:
        stages = FULL_STAGES if show_countdown else BARE_STAGES
    attempts = [(font_scale, stage) for stage in stages]
    # Smaller type is the last resort, and then only for labels and values.
    attempts += [(scale, stages[-1]) for scale in (100, 85, 75) if scale < font_scale]
    flexible = columns if fixed_span(style, kind, len(columns)) is None else ()
    result = None
    for scale, stage in attempts:
        layout = grid_stage(columns, captions, kind, stage, scale, 0, left, language, limit_display, style)
        bar_range = stage[2]
        if bar_range and flexible:
            available = (width - layout["width"]) / len(flexible) if bar_width is None else bar_width
            if available < bar_range[0]:
                continue
            layout = grid_stage(columns, captions, kind, stage, scale, min(bar_range[1], available), left,
                                language, limit_display, style)
        layout["fits"] = layout["width"] <= width
        result = layout
        if result["fits"]:
            return result
    return result


def compact_layout(width, height, state, show_countdown=True, now=None, reset_display="in", clock_format=24,
                   language="en", show_five_hour=True, show_weekly=True, font_scale=100,
                   limit_display="remaining", left=CONTENT_LEFT):
    """One provider, one short row per limit: label, value and reset value, no gauges."""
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
    blocks, right = [], left
    for row, index in enumerate(indices):
        date = (state.five_hour_reset_at, state.weekly_reset_at)[index] if state else None
        caption = reset_caption(date, now, RESET_MODES[index], reset_display, clock_format, True,
                                language) if show_countdown else ""
        x = left
        block = {"index": index, "label": (x, label_width), "caption": caption,
                 "row": (row * row_height, row_height), "scale": font_scale}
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


def inline_layout(width, states, empties, height=48, show_five_hour=True, show_weekly=True, show_countdown=True,
                  compact_view=False, now=None, reset_display="in", clock_format=24, language="en", font_scale=100,
                  limit_display="remaining", bar_width=None, style="classic"):
    """Apps side by side on one row, each behind its emblem. When the row runs out of room the
    groups turn compact by themselves (two short lines each), and only then use smaller type."""
    now = now or local_now()
    size = min(23, height - 10)
    prepared = [grid_prepare((state,), show_five_hour, show_weekly, now, reset_display, clock_format, language)
                for state in states]
    attempts = []
    if not compact_view:
        attempts += [("grid", font_scale, stage) for stage in (FULL_STAGES[:3] if show_countdown else BARE_STAGES[:2])]
    attempts += [("compact", font_scale, show_countdown)]
    if show_countdown:
        attempts += [("compact", font_scale, False)]
    attempts += [("compact", scale, False) for scale in (100, 85, 75) if scale < font_scale]

    def build(mode, scale, option, bars):
        x = EMBLEM_CENTER - size / 2
        groups, end = [], x
        for state, empty, (columns, captions) in zip(states, empties, prepared):
            group = {"emblem": QRectF(x, (height - size) / 2, size, size)}
            content = x + CONTENT_LEFT - (EMBLEM_CENTER - 11.5)
            if empty:
                caption_font = grid_fonts("row", scale)["caption"]
                group.update(kind="empty", text=empty, left=content, scale=scale)
                end = content + QFontMetricsF(caption_font).horizontalAdvance(empty) + 1
            elif mode == "grid":
                layout = grid_stage(columns, captions, "strip", option, scale, bars, content, language,
                                    limit_display, style)
                group.update(kind="grid", layout=layout)
                end = layout["end"]
            else:
                blocks, right = compact_layout(0, height, state, option, now, reset_display, clock_format, language,
                                               show_five_hour, show_weekly, scale, limit_display, left=content)
                group.update(kind="compact", blocks=blocks, scale=scale)
                end = right - GRID_RIGHT
            groups.append(group)
            x = end + GROUP_GAP
        return groups, end + GRID_RIGHT

    result = None
    for mode, scale, option in attempts:
        groups, total = build(mode, scale, option, 0)
        bar_range = option[2] if mode == "grid" else None
        flexible = sum(len(columns) for (columns, _), empty in zip(prepared, empties)
                       if not empty and fixed_span(style, "strip", len(columns)) is None)
        if bar_range and flexible:
            available = (width - total) / flexible if bar_width is None else bar_width
            if available < bar_range[0]:
                continue
            groups, total = build(mode, scale, option, min(bar_range[1], available))
        result = {"groups": groups, "mode": mode, "scale": scale, "width": total, "fits": total <= width}
        if result["fits"]:
            return result
    return result


def weekly_only(state):
    return state is not None and state.five_hour_percent is None and state.weekly_percent is not None


def visible_indices(state, show_five_hour=True, show_weekly=True):
    if show_five_hour and show_weekly and weekly_only(state):
        return (1,)
    return tuple(index for index, enabled in enumerate((show_five_hour, show_weekly)) if enabled)


def emblem_ring_index(state, show_five_hour=True, show_weekly=True):
    """Halo style: the ring goes around the emblem only while that app shows a single limit."""
    shown = [index for index in visible_indices(state, show_five_hour, show_weekly)
             if limit_value(state, index) is not None]
    return shown[0] if len(shown) == 1 else None


def round_width(width, low=240, high=600):
    """Round up in 20 px steps so a ticking countdown does not nudge the window every minute."""
    return max(low, min(high, int(-(-width // 20) * 20)))


# Ambient shimmer: one shared, cheap clock. Every AMBIENT_EVERY_MS the gauges shimmer for
# AMBIENT_RUN_MS at ~20 fps, then rest (t = 0) until the next round. Only while visible.
AMBIENT_EVERY_MS = 20_000
AMBIENT_RUN_MS = 2_400
AMBIENT_FRAME_MS = 50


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
        self.ambient = 0.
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
        self.ambient_rest = QTimer(self)
        self.ambient_rest.setSingleShot(True)
        self.ambient_rest.setInterval(AMBIENT_EVERY_MS)
        self.ambient_rest.timeout.connect(self._ambient_begin)
        self.ambient_frames = QTimer(self)
        self.ambient_frames.setInterval(AMBIENT_FRAME_MS)
        self.ambient_frames.timeout.connect(self._ambient_step)
        self.ambient_clock = QElapsedTimer()

    # Which apps, in which order and arrangement ---------------------------------------------

    def providers(self):
        """Visible apps in the chosen order. Claude joins once its data source exists."""
        cfg = self.config
        order = PROVIDERS if cfg.provider_order == "codex_first" else PROVIDERS[::-1]
        claude_on = cfg.show_claude and bool(self.claude or self.claude_available)
        names = tuple(name for name in order if (cfg.show_codex if name == "codex" else claude_on))
        return names or ("claude",)

    def provider_state(self, name):
        return self.state if name == "codex" else self.claude

    def arrangement(self):
        return "single" if len(self.providers()) == 1 else self.config.arrangement

    def dual(self):
        return len(self.providers()) == 2

    def empty_text(self, name):
        if name == "claude" and not self.claude:
            return tr("no_current_data", self.config.language)
        return "—"

    def refresh_countdown(self):
        self.update_accessibility()
        self.sync_ambient()
        self.layout_changed.emit()
        if self.isVisible():
            self.update()

    def _hover_changed(self, value):
        self.hover = value
        self.update()

    def _progress_changed(self, value):
        self.values = tuple(a + (b - a) * value for a, b in zip(self._from, self._to))
        self.update()

    # Ambient shimmer ----------------------------------------------------------------------------

    def sync_ambient(self):
        if self.isVisible() and self.config.animations and self.config.style in AMBIENT:
            if not self.ambient_rest.isActive() and not self.ambient_frames.isActive():
                self.ambient_rest.start()
        else:
            self.ambient_rest.stop()
            self.ambient_frames.stop()
            self.ambient = 0.

    def _ambient_begin(self):
        self.ambient_clock.start()
        self.ambient_frames.start()

    def _ambient_step(self):
        self.ambient = self.ambient_clock.elapsed() / AMBIENT_RUN_MS
        if self.ambient >= 1:
            self.ambient = 0.
            self.ambient_frames.stop()
            self.ambient_rest.start()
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

    # Layout ---------------------------------------------------------------------------------

    def grid_states(self):
        return tuple(self.provider_state(name) for name in self.providers())

    def grid(self, width, height=None, bar_width=None, compact=None, style=None):
        """Single row or two stacked rows."""
        cfg = self.config
        height = self.height() if height is None else height
        dual = self.dual()
        left = CONTENT_LEFT if dual or height >= 38 else 6
        return grid_layout(width, self.grid_states(), "row" if dual else "strip", cfg.show_five_hour,
                           cfg.show_weekly, cfg.show_countdown, cfg.compact_view if compact is None else compact,
                           local_now(), cfg.reset_display, cfg.clock_format, cfg.language, cfg.font_scale,
                           cfg.limit_display, left, bar_width, style or cfg.style)

    def inline(self, width, height=None, bar_width=None):
        cfg = self.config
        height = self.height() if height is None else height
        names = self.providers()
        states = tuple(self.provider_state(name) for name in names)
        empties = tuple(self.empty_text(name) if state is None and name == "claude" else None
                        for name, state in zip(names, states))
        return inline_layout(width, states, empties, height, cfg.show_five_hour, cfg.show_weekly,
                             cfg.show_countdown, cfg.compact_view, local_now(), cfg.reset_display, cfg.clock_format,
                             cfg.language, cfg.font_scale, cfg.limit_display, bar_width, cfg.style)

    def compact(self, height=None, state=None, left=CONTENT_LEFT):
        cfg = self.config
        state = self.provider_state(self.providers()[0]) if state is None else state
        return compact_layout(self.width(), self.height() if height is None else height, state,
                              cfg.show_countdown, local_now(), cfg.reset_display, cfg.clock_format, cfg.language,
                              cfg.show_five_hour, cfg.show_weekly, cfg.font_scale, cfg.limit_display, left)

    def preferred_width(self, height=48):
        """Ask only for what the content needs, so no empty glass trails behind it."""
        cfg = self.config
        arrangement = self.arrangement()
        high = max(240, cfg.width)  # config.width is the upper bound.
        if arrangement == "inline":
            return round_width(self.inline(100_000, height, BAR_MAX)["width"], high=high)
        if cfg.compact_view:
            if arrangement == "stacked":
                return round_width(self.grid(100_000, height, compact=True)["width"], high=min(360, high))
            return round_width(self.compact(height)[1], high=min(360, high))
        return round_width(self.grid(100_000, height, bar_width=BAR_MAX)["width"], high=high)

    def minimum_width(self, height=48):
        arrangement = self.arrangement()
        if arrangement == "inline":
            # The narrowest compact form; below it the row would clip.
            return max(240, int(-(-self.inline(1, height)["width"] // 4) * 4))
        if arrangement == "stacked" or self.config.compact_view:
            return 240  # Two rows give up detail, then type size, before they clip.
        # One row keeps its reset values at full type size; gauges are the first to go.
        return max(240, int(-(-self.grid(100_000, height, bar_width=0, style="classic")["width"] // 4) * 4))

    def emblem_rects(self):
        """Click targets: each emblem opens its own app."""
        w, h = self.width(), self.height()
        names = self.providers()
        arrangement = self.arrangement()
        if arrangement == "stacked":
            return {names[0]: QRectF(0, 0, EMBLEM_EDGE, h / 2), names[1]: QRectF(0, h / 2, EMBLEM_EDGE, h / 2)}
        if arrangement == "inline":
            return {name: group["emblem"].adjusted(-9, -group["emblem"].top(), 9, h - group["emblem"].bottom())
                    for name, group in zip(names, self.inline(w)["groups"])}
        return {names[0]: QRectF(0, 0, EMBLEM_EDGE, h)} if h >= 38 else {}

    # Text for tooltips and screen readers --------------------------------------------------

    def provider_rows(self):
        """(name, [(index, remaining, reset value)]) for every provider on screen."""
        cfg = self.config
        for name in self.providers():
            state = self.provider_state(name)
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
            yield name.capitalize(), items

    def value_phrase(self, remaining, spoken=False):
        """"%89 kalan" / "%11 dolu" / "89% left" / "89 percent left"."""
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

        names = self.providers()
        lines, spoken = [], []
        for name, items in self.provider_rows():
            shown = "   ".join(f"{tr(LABEL_KEYS[index], language)} {self.value_phrase(remaining)}"
                               f" · {when(caption)}" for index, remaining, caption in items)
            said = ", ".join(f"{tr(('five', 'week')[index], language)}: {self.value_phrase(remaining, True)}"
                             f", {when(caption)}" for index, remaining, caption in items)
            if not items:
                shown = said = (self.empty_text(name.lower()) if len(names) == 2 or name == "Claude"
                                else tr("unavailable", language))
            lines.append(f"{name}  {shown}")
            spoken.append(f"{name}: {said}")
        if "claude" in names and self.claude:
            clock = "%H:%M" if cfg.clock_format == 24 else "%I:%M %p"
            updated = self.claude.last_updated.astimezone().strftime("%d.%m " + clock)
            lines.append(f"{tr('updated', language)} (Claude)  {updated}")
        if names == ("codex",) and not self.state:
            self.setToolTip("")
            self.setAccessibleDescription("")
            return
        self.setToolTip("\n".join(lines))
        self.setAccessibleDescription(". ".join(spoken) + ".")

    # Painting --------------------------------------------------------------------------------

    def halo_ring(self, state):
        cfg = self.config
        return emblem_ring_index(state, cfg.show_five_hour, cfg.show_weekly) if cfg.style == "halo" else None

    def draw_emblem(self, painter, name, rect, ring_radius=None):
        """App emblem with its notification halo; the halo style also rings it with the weekly limit."""
        cfg = self.config
        cx, cy = rect.center().x(), rect.center().y()
        size = rect.width()
        state = self.provider_state(name)
        index = self.halo_ring(state) if ring_radius else None
        if index is not None:
            small = ring_radius < 12
            stroke = 1.6 if small else 3
            animated = self.values[index] if name == "codex" else limit_value(state, index)
            ring(painter, cx, cy, ring_radius, stroke, shown_percent(animated, cfg.limit_display),
                 level_color(limit_value(state, index), cfg.taskbar_theme, cfg.palette), cfg.taskbar_theme,
                 self.ambient, self.glow(name), QColor(NOTIFICATION_COLORS[self.notification_color(name)][1]))
            size = 16 if small else 20
        codex_glyph(painter, cx - size / 2, cy - size / 2, self.glow(name), self.notification_color(name),
                    cfg.taskbar_theme, size, name)

    def paint_providers(self, painter, palette):
        """Two stacked rows on a shared column grid: label, value, gauge, reset."""
        h = self.height()
        row_h = min(DUAL_ROW_HEIGHT, h / 2)
        rows = ((h / 2 - row_h, row_h), (h / 2, row_h))
        names = self.providers()
        glyph = max(12, min(19, round(row_h) - 4))
        for row, name in enumerate(names):
            top, height = rows[row]
            rect = QRectF(EMBLEM_CENTER - glyph / 2, top + (height - glyph) / 2, glyph, glyph)
            self.draw_emblem(painter, name, rect, min(10.8, height / 2 - .8))
        self.paint_grid(painter, palette, self.grid(self.width()), self.grid_states(), rows, names)

    def paint_inline(self, painter, palette, clip):
        h = self.height()
        names = self.providers()
        layout = self.inline(self.width())
        for name, group in zip(names, layout["groups"]):
            self.draw_emblem(painter, name, group["emblem"], min(16, h / 2 - 6))
            state = self.provider_state(name)
            if group["kind"] == "grid":
                self.paint_grid(painter, palette, group["layout"], (state,), ((0, h),), (name,), clip)
            elif group["kind"] == "compact":
                self.paint_compact(painter, palette, clip, group["blocks"], state, name)
            else:
                painter.save()
                painter.setClipRect(clip)
                text_font = grid_fonts("row", group["scale"])["caption"]
                painter.setFont(text_font)
                painter.setPen(palette["muted"])
                painter.drawText(QRectF(group["left"], 0, self.width(), h),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, group["text"])
                painter.restore()

    def paint_grid(self, painter, palette, layout, states, rows, names=("codex",), clip=None):
        cfg = self.config
        kind, style = layout["kind"], layout["style"]
        metrics = GRID_METRICS[kind]
        fonts = grid_fonts(kind, layout["scale"])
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
            name = names[row] if row < len(names) else "codex"
            top, row_h = rows[row]
            center = top + row_h / 2
            if state is None and (len(states) == 2 or name == "claude"):
                draw((layout["left"], top, w - layout["left"] - GRID_RIGHT, row_h), self.empty_text(name),
                     palette["muted"], fonts["caption"])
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
                value = percent_text(remaining, cfg.limit_display, cfg.language)
                draw((x, top, width, row_h), value, percent_color(remaining, palette, cfg.taskbar_theme, cfg.palette),
                     fonts["percent"])
                if layout["suffix"] and id(cell) in tagged:
                    # Baseline-aligned "used" tag right after the number: "%84 dolu".
                    value_width = QFontMetricsF(fonts["percent"]).horizontalAdvance(value)
                    ascent_gap = (QFontMetricsF(fonts["percent"]).ascent()
                                  - QFontMetricsF(fonts["suffix"]).ascent()) / 2
                    draw((x + value_width + SUFFIX_GAP, top + ascent_gap, width, row_h), layout["suffix"],
                         palette["faint"], fonts["suffix"])
                if "bar" in cell and not (style == "halo" and index == self.halo_ring(state)):
                    x, width = cell["bar"]
                    animated = self.values[index] if name == "codex" else remaining
                    if fixed_span(style, kind, len(layout["columns"])):
                        height = width if style == "halo" else 14
                    else:
                        height = gauge_height(style, kind)
                    draw_gauge(painter, style, kind, QRectF(x, center - height / 2, width, height),
                               shown_percent(animated, cfg.limit_display), animated, cfg.taskbar_theme, cfg.palette,
                               self.ambient)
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

    def paint_compact(self, painter, palette, clip, blocks=None, state=None, name=None):
        cfg = self.config
        name = name or self.providers()[0]
        state = self.provider_state(name) if state is None else state
        if blocks is None:
            if state is None and name == "claude":
                text(painter, (CONTENT_LEFT, 0, self.width(), self.height()), self.empty_text(name),
                     palette["muted"], 11, font_scale=cfg.font_scale)
                return
            blocks, _ = self.compact(state=state)
        fonts = grid_fonts("row", blocks[0]["scale"] if blocks else cfg.font_scale)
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
            remaining = limit_value(state, index)
            x, width = block["percent"]
            value = percent_text(remaining, cfg.limit_display, cfg.language) if remaining is not None else "—"
            draw((x, top, width, row_h), value, percent_color(remaining, palette, cfg.taskbar_theme, cfg.palette),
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
        arrangement = self.arrangement()
        clip = QRectF(0, 0, w - 4, h)
        badge = None
        if self.is_mock:
            mock_label = tr("mock", cfg.language)
            badge_font = font(9, True, cfg.font_scale)
            badge_width = QFontMetricsF(badge_font).horizontalAdvance(mock_label) + 12
            badge = QRectF(max(46, w - badge_width - 6), h - 15, badge_width, 13)
            clip = QRectF(0, 0, badge.x() - 3, h)
        if arrangement == "stacked":
            self.paint_providers(p, palette)
        elif arrangement == "inline":
            self.paint_inline(p, palette, clip)
        else:
            name = self.providers()[0]
            if h >= 38:
                self.draw_emblem(p, name, QRectF(EMBLEM_CENTER - 11.5, (h - 23) / 2, 23, 23), min(16, h / 2 - 6))
            if cfg.compact_view:
                self.paint_compact(p, palette, clip, name=name)
            else:
                self.paint_grid(p, palette, self.grid(w), (self.provider_state(name),), ((0, h),), (name,), clip)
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
        if event.button() == Qt.MouseButton.LeftButton:
            for name, rect in self.emblem_rects().items():
                if rect.contains(event.position()):
                    self.stop_logo_pulse(name)
                    (self.claude_launch_requested if name == "claude" else self.launch_requested).emit()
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
        self.sync_ambient()

    def hideEvent(self, event):
        self.progress_animation.stop()
        for pulse in self.pulses.values():
            pulse.hidden()
        if self.state:
            self.values = (self.state.five_hour_percent or 0., self.state.weekly_percent or 0.)
        super().hideEvent(event)
        self.sync_ambient()
