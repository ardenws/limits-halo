"""Gauge looks and colour palettes.

The widget lays everything out (rows, columns, order, compaction, text); a style only draws the
gauge of one limit in the slot the layout gives it, and says how wide that slot is:

- classic: thin bar (the original look)
- halo:    a luminous ring around the app emblem for the weekly limit; a small ring for the 5-hour one
- capsule: a glass pill filled with glowing liquid
- cells:   a lit cell meter, each cell 10 % of the limit

Colours come from a palette: the palette picks the calm colour for plenty left; amber, orange and
red always take over when little is left, so warnings mean the same in every palette.
"""
from math import cos, floor, pi, radians, sin

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QRadialGradient

STYLES = ("halo", "capsule", "cells", "classic")
PALETTES = ("ice", "level", "violet", "mono", "muted")
# Calm colour for plenty left, per palette and taskbar theme.
CALM = {
    "ice": ("#6fe3ff", "#0a7fc0"),
    "level": ("#4fd98f", "#13914a"),
    "violet": ("#b59aff", "#6a44d6"),
    "mono": ("#e9eef5", "#3b4857"),
    "muted": ("#a4b9ca", "#3f6a8e"),  # The original LimitsHalo colour.
}
WARNINGS = {  # (remaining <= limit, dark, light)
    5: ("#ff4f64", "#cc2a3d"),
    15: ("#ff8b3d", "#c4561a"),
    30: ("#ffc94a", "#a87300"),
}
AMBIENT = ("halo", "capsule", "cells")  # Styles with a slow, occasional shimmer.


def level_color(remaining, theme="dark", palette="ice"):
    for limit, colors in WARNINGS.items():
        if remaining <= limit:
            return QColor(colors[theme == "light"])
    return QColor(CALM.get(palette, CALM["ice"])[theme == "light"])


def with_alpha(color, alpha):
    color = QColor(color)
    color.setAlpha(max(0, min(255, round(alpha))))
    return color


def track_color(theme):
    return QColor(255, 255, 255, 46) if theme == "dark" else QColor(20, 30, 40, 40)


def glow_dot(painter, center, radius, color, alpha):
    gradient = QRadialGradient(center, radius)
    gradient.setColorAt(0, with_alpha(color, alpha))
    gradient.setColorAt(1, with_alpha(color, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawEllipse(center, radius, radius)


# Slot sizes ---------------------------------------------------------------------------------

def gauge_height(style, kind):
    """Bar thickness for the flexible styles; kind is "row" (two rows) or "strip" (one row)."""
    if style == "capsule":
        return 10 if kind == "row" else 13
    return 4 if kind == "row" else 5


def fixed_span(style, kind, columns=2):
    """Width of a fixed-size gauge, 0 for none, None for a flexible bar.

    Halo: with a single limit column the ring goes around the app emblem instead; with two, each
    limit gets its own small ring so a ring never sits next to another limit's label.
    """
    if style == "cells":
        return 10 * 4 + 9 * 2 if kind == "row" else 10 * 5 + 9 * 2
    if style == "halo":
        return 0 if columns == 1 else (15 if kind == "row" else 20)
    return None


# Drawing ----------------------------------------------------------------------------------------

def draw_gauge(painter, style, kind, rect, shown, remaining, theme, palette, t=0.):
    """One limit's gauge. shown: value on screen (remaining or used); remaining: drives the colour."""
    color = level_color(remaining, theme, palette)
    if style == "halo":
        radius = rect.height() / 2 - 1.5
        ring(painter, rect.center().x(), rect.center().y(), radius, 1.9 if kind == "row" else 2.3,
             shown, color, theme, t)
    elif style == "cells":
        cells(painter, rect, shown, color, theme, t, 4 if kind == "row" else 5, 10 if kind == "row" else 14)
    elif style == "capsule":
        capsule(painter, rect, shown, color, theme, t)
    else:
        line_bar(painter, rect, shown, color, theme)


def line_bar(painter, rect, shown, color, theme):
    height = rect.height()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(track_color(theme))
    painter.drawRoundedRect(rect, height / 2, height / 2)
    if shown > 0:
        fill = QRectF(rect.left(), rect.top(), min(rect.width(), max(height, rect.width() * shown / 100)), height)
        painter.setBrush(color)
        painter.drawRoundedRect(fill, height / 2, height / 2)
        if theme == "dark":
            painter.setBrush(QColor(255, 255, 255, 40))
            painter.drawRoundedRect(QRectF(fill.left() + 1, fill.top() + .5, max(0, fill.width() - 2), 1), .5, .5)


def ring(painter, cx, cy, radius, stroke, shown, color, theme, t=0., alert=0., alert_color=None):
    """A comet-like arc from 12 o'clock, clockwise; brightest at its head."""
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    track = track_color(theme)
    if alert and alert_color is not None:
        track = with_alpha(alert_color, 60 + 150 * alert)
    painter.setPen(QPen(track, stroke))
    painter.drawEllipse(QPointF(cx, cy), radius, radius)
    span = 360 * max(.02, min(1., shown / 100))
    pieces = max(6, round(span / 8))
    box = QRectF(cx - radius, cy - radius, 2 * radius, 2 * radius)
    for i in range(pieces):
        start = 90 - span * i / pieces
        pen = QPen(with_alpha(color, 255 * (.4 + .6 * (i + 1) / pieces)), stroke)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap if i == pieces - 1 else Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        painter.drawArc(box, round(start * 16), round(-span / pieces * 16 - 4))
    angle = radians(90 - span)
    head = QPointF(cx + radius * cos(angle), cy - radius * sin(angle))
    dark = theme == "dark"
    glow_dot(painter, head, stroke * (3.2 if dark else 2.2), color, 150 if dark else 70)
    if 0 < t < .7:  # Ambient sheen glides from the tail to the head.
        angle = radians(90 - span * t / .7)
        sheen = QPointF(cx + radius * cos(angle), cy - radius * sin(angle))
        glow_dot(painter, sheen, stroke * 1.9, QColor("white") if dark else color, 120 * sin(t / .7 * pi))
    painter.restore()


def cells(painter, rect, shown, color, theme, t, width, height):
    count, gap = 10, 2
    value = shown / 100 * count
    lit, partial = floor(value), value - floor(value)
    top = rect.center().y() - height / 2
    dark = theme == "dark"
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    for i in range(count):
        cell = QRectF(rect.left() + i * (width + gap), top, width, height)
        painter.setBrush(track_color(theme))
        painter.drawRoundedRect(cell, 1.5, 1.5)
        amount = 1. if i < lit else partial if i == lit else 0.
        if amount <= 0:
            continue
        alpha = 255 * (.35 + .65 * amount)
        if dark:
            painter.setBrush(with_alpha(color, alpha * .22))
            painter.drawRoundedRect(cell.adjusted(-1.4, -1.4, 1.4, 1.4), 2.5, 2.5)
        painter.setBrush(with_alpha(color, alpha))
        painter.drawRoundedRect(cell, 1.5, 1.5)
        if t > 0:  # Ambient shimmer walks across the lit cells.
            shimmer = max(0., 1 - abs(i - (t * (count + 4) - 2)) / 1.3)
            if shimmer:
                painter.setBrush(QColor(255, 255, 255, round((95 if dark else 60) * shimmer)))
                painter.drawRoundedRect(cell, 1.5, 1.5)
    painter.restore()


def capsule(painter, rect, shown, color, theme, t):
    radius = rect.height() / 2
    shape = QPainterPath()
    shape.addRoundedRect(rect, radius, radius)
    dark = theme == "dark"
    painter.save()
    painter.setClipPath(shape)
    painter.fillRect(rect, track_color(theme))
    fraction = max(0., min(1., shown / 100))
    if fraction > 0:
        edge = rect.left() + max(rect.height(), rect.width() * fraction)
        path = QPainterPath(QPointF(rect.left() - 2, rect.top()))
        for i in range(9):  # The meniscus wobbles a little while the ambient shimmer runs.
            y = rect.top() + rect.height() * i / 8
            wobble = 1.1 * sin(2 * pi * (i / 8 * 1.3 + t)) * (t > 0) if fraction < 1 else 0
            path.lineTo(QPointF(edge + wobble, y))
        path.lineTo(QPointF(rect.left() - 2, rect.bottom()))
        path.closeSubpath()
        liquid = QLinearGradient(rect.left(), 0, edge, 0)
        liquid.setColorAt(0, color.darker(150 if dark else 125))
        liquid.setColorAt(1, color.lighter(115) if dark else color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(liquid)
        painter.drawPath(path)
        if dark:
            glow_dot(painter, QPointF(edge, rect.center().y()), rect.height() * 1.3, color, 110)
    gloss = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + rect.height() * .6))
    gloss.setColorAt(0, QColor(255, 255, 255, 80 if dark else 120))
    gloss.setColorAt(1, QColor(255, 255, 255, 0))
    painter.fillRect(QRectF(rect.left(), rect.top(), rect.width(), rect.height() * .6), gloss)
    painter.restore()
    painter.save()
    painter.setPen(QPen(QColor(255, 255, 255, 50) if dark else QColor(0, 0, 0, 45), 1))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius, radius)
    painter.restore()
