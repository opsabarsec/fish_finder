"""Vector illustrations for the four environment cards (no image files needed).

Each scene is drawn with plain reportlab shapes inside a card-sized box, so it prints sharply at
any size. The scenes are deliberately simple and deterministic (seeded by habitat code).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable

from reportlab.lib.colors import Color
from reportlab.pdfgen.canvas import Canvas


def _rgb(value: str, alpha: float = 1.0) -> Color:
    value = value.lstrip("#")
    return Color(int(value[0:2], 16) / 255, int(value[2:4], 16) / 255, int(value[4:6], 16) / 255,
                 alpha=alpha)


def vertical_gradient(canvas: Canvas, x: float, y: float, w: float, h: float,
                      top: str, bottom: str, steps: int = 48) -> None:
    """Top-to-bottom colour blend drawn as thin strips."""
    top_rgb = [int(top.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)]
    bottom_rgb = [int(bottom.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)]
    strip = h / steps
    for index in range(steps):
        mix = index / (steps - 1)
        colour = Color(*[(top_rgb[c] + (bottom_rgb[c] - top_rgb[c]) * mix) / 255 for c in range(3)])
        canvas.setFillColor(colour)
        canvas.rect(x, y + h - (index + 1) * strip, w, strip + 0.6, stroke=0, fill=1)


def fish(canvas: Canvas, cx: float, cy: float, length: float, angle: float, body: str,
         alpha: float = 1.0) -> None:
    """A small fish silhouette (body ellipse + tail) pointing along ``angle`` degrees."""
    canvas.saveState()
    canvas.translate(cx, cy)
    canvas.rotate(angle)
    canvas.setFillColor(_rgb(body, alpha))
    canvas.ellipse(-length / 2, -length * 0.2, length / 2, length * 0.2, stroke=0, fill=1)
    tail = canvas.beginPath()
    tail.moveTo(-length * 0.4, 0)
    tail.lineTo(-length * 0.72, length * 0.22)
    tail.lineTo(-length * 0.72, -length * 0.22)
    tail.close()
    canvas.drawPath(tail, stroke=0, fill=1)
    canvas.setFillColor(Color(1, 1, 1, alpha))
    canvas.circle(length * 0.28, length * 0.06, length * 0.05, stroke=0, fill=1)
    canvas.restoreState()


def _blades(canvas: Canvas, rng: random.Random, x: float, w: float, base: float, count: int,
            tall: tuple[float, float], colours: tuple[str, ...], width: float) -> None:
    canvas.setLineCap(1)
    for _ in range(count):
        bx = x + rng.uniform(-4, w + 4)
        height = rng.uniform(*tall)
        lean = rng.uniform(-22, 22)
        canvas.setStrokeColor(_rgb(rng.choice(colours), 0.92))
        canvas.setLineWidth(rng.uniform(width * 0.7, width * 1.3))
        path = canvas.beginPath()
        path.moveTo(bx, base)
        path.curveTo(bx + lean * 0.3, base + height * 0.35, bx - lean * 0.8,
                     base + height * 0.7, bx + lean, base + height)
        canvas.drawPath(path, stroke=1, fill=0)


def rocks(canvas: Canvas, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random("rocks")
    vertical_gradient(canvas, x, y, w, h, "#3aa9cf", "#0c5f88")
    for index in range(4):  # soft light shafts
        canvas.setFillColor(Color(1, 1, 1, 0.07))
        start = x + w * (0.1 + 0.25 * index)
        shaft = canvas.beginPath()
        shaft.moveTo(start, y + h)
        shaft.lineTo(start + 26, y + h)
        shaft.lineTo(start + 70, y)
        shaft.lineTo(start + 20, y)
        shaft.close()
        canvas.drawPath(shaft, stroke=0, fill=1)
    shades = ("#4a4852", "#5d5b66", "#6f6c78", "#7f7b86")
    for cx, cy, rx, ry in (
        (0.15, 0.10, 0.34, 0.30), (0.62, 0.08, 0.40, 0.27), (0.92, 0.14, 0.26, 0.34),
        (0.40, 0.22, 0.22, 0.20), (0.80, 0.30, 0.18, 0.16),
    ):
        colour = rng.choice(shades)
        canvas.setFillColor(_rgb(colour))
        canvas.ellipse(x + w * (cx - rx), y + h * (cy - ry), x + w * (cx + rx), y + h * (cy + ry),
                       stroke=0, fill=1)
        canvas.setFillColor(Color(1, 1, 1, 0.10))
        canvas.ellipse(x + w * (cx - rx * 0.7), y + h * (cy + ry * 0.1), x + w * (cx + rx * 0.4),
                       y + h * (cy + ry * 0.85), stroke=0, fill=1)
    _blades(canvas, rng, x, w, y + h * 0.20, 26, (14, 30), ("#4f9d3a", "#7ab648", "#b88a3b"), 2.0)
    for _ in range(7):
        fish(canvas, x + rng.uniform(0.15, 0.9) * w, y + rng.uniform(0.45, 0.8) * h,
             rng.uniform(9, 13), rng.uniform(-12, 12) + rng.choice((0, 180)), "#e8892b")


def posidonia(canvas: Canvas, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random("posidonia")
    vertical_gradient(canvas, x, y, w, h, "#55c4be", "#17807a")
    canvas.setFillColor(_rgb("#d9c9a0"))
    canvas.ellipse(x - 20, y - 22, x + w + 20, y + 20, stroke=0, fill=1)
    greens = ("#2f9e44", "#46b05a", "#1f7a3a", "#6cc070")
    _blades(canvas, rng, x, w, y + 8, 120, (70, 115), greens, 2.2)
    for _ in range(5):
        fish(canvas, x + rng.uniform(0.1, 0.9) * w, y + rng.uniform(0.35, 0.7) * h,
             rng.uniform(10, 15), rng.uniform(-10, 10) + rng.choice((0, 180)), "#d8e4e6", 0.95)


def sandy_bottoms(canvas: Canvas, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random("sand")
    vertical_gradient(canvas, x, y, w, h, "#86d8e2", "#37a2c2")
    for _ in range(9):  # sunlight patches on the water
        canvas.setFillColor(Color(1, 1, 1, 0.13))
        px, py = x + rng.uniform(0, w), y + rng.uniform(0.35, 0.95) * h
        canvas.ellipse(px - 22, py - 5, px + 22, py + 5, stroke=0, fill=1)
    for base, amplitude, colour in ((0.30, 0.10, "#e9d9a8"), (0.20, 0.08, "#dcc994"),
                                    (0.10, 0.06, "#cdb980")):
        canvas.setFillColor(_rgb(colour))
        dune = canvas.beginPath()
        dune.moveTo(x - 4, y - 2)
        dune.lineTo(x - 4, y + h * base)
        dune.curveTo(
            x + w * 0.25, y + h * (base + amplitude), x + w * 0.45, y + h * (base - amplitude),
            x + w * 0.7, y + h * base,
        )
        dune.curveTo(x + w * 0.85, y + h * (base + amplitude * 0.8), x + w * 0.95, y + h * base,
                     x + w + 4, y + h * (base - 0.02))
        dune.lineTo(x + w + 4, y - 2)
        dune.close()
        canvas.drawPath(dune, stroke=0, fill=1)
    canvas.setStrokeColor(Color(0.55, 0.45, 0.25, 0.35))
    canvas.setLineWidth(0.6)
    for row in range(4):
        for col in range(7):
            sx = x + 12 + col * (w / 7) + (row % 2) * 12
            sy = y + 8 + row * 11
            arc = canvas.beginPath()
            arc.moveTo(sx, sy)
            arc.curveTo(sx + 6, sy + 3, sx + 14, sy + 3, sx + 20, sy)
            canvas.drawPath(arc, stroke=1, fill=0)
    for _ in range(3):
        fish(canvas, x + rng.uniform(0.2, 0.85) * w, y + rng.uniform(0.5, 0.75) * h,
             rng.uniform(10, 14), rng.choice((0, 180)), "#9a8f7a")


def open_water(canvas: Canvas, x: float, y: float, w: float, h: float) -> None:
    rng = random.Random("water")
    vertical_gradient(canvas, x, y, w, h, "#3dc0ee", "#05295c")
    for index in range(5):
        canvas.setFillColor(Color(1, 1, 1, 0.09))
        start = x + w * (0.05 + 0.21 * index)
        ray = canvas.beginPath()
        ray.moveTo(start, y + h)
        ray.lineTo(start + 20, y + h)
        ray.lineTo(start + 60 + index * 5, y)
        ray.lineTo(start + 10, y)
        ray.close()
        canvas.drawPath(ray, stroke=0, fill=1)
    centre_x, centre_y = x + w * 0.55, y + h * 0.5
    for _ in range(34):  # a loose school
        angle = rng.uniform(0, 2 * math.pi)
        radius = rng.uniform(0, 1) ** 0.7
        fish(canvas, centre_x + math.cos(angle) * radius * w * 0.34,
             centre_y + math.sin(angle) * radius * h * 0.30, rng.uniform(7, 10),
             rng.uniform(-14, 14), "#dfeaf2", 0.92)
    fish(canvas, x + w * 0.18, y + h * 0.28, 30, 8, "#1a3b66", 0.9)
    canvas.setStrokeColor(Color(1, 1, 1, 0.5))
    canvas.setLineWidth(0.6)
    for _ in range(14):
        canvas.circle(x + rng.uniform(0, w), y + rng.uniform(0.1, 0.9) * h, rng.uniform(1, 3),
                      stroke=1, fill=0)


SCENES: dict[str, Callable[[Canvas, float, float, float, float], None]] = {
    "rocks": rocks,
    "posidonia": posidonia,
    "sandy_bottoms": sandy_bottoms,
    "open_water": open_water,
}
