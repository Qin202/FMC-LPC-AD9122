"""Read native straight and two-point circular traces. All lengths are planar mm."""
import csv
import math
from pathlib import Path


def read_traces(folder):
    rows = []
    for name in ("routes.csv", "arcs.csv"):
        path = Path(folder) / name
        if name == "arcs.csv" and not path.exists():
            continue  # Earlier straight-only board exports
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows.extend(csv.DictReader(stream))
    return rows


def trace_length(row):
    chord = math.hypot(float(row["x2"]) - float(row["x1"]),
                       float(row["y2"]) - float(row["y1"]))
    angle = math.radians(abs(float(row.get("angle_deg", 0))))
    if not 0 <= angle < 2 * math.pi:
        raise ValueError("Invalid sweep angle")
    return chord if not angle else chord * angle / (2 * math.sin(angle / 2))


def points(row, step_deg=1.0):
    """Approximation for plotting only. Use trace_length for calculations."""
    a, b = [complex(float(row["x"+i]), float(row["y"+i])) for i in "12"]
    sweep = float(row.get("angle_deg", 0))
    yield a.real, a.imag
    if sweep:
        angle = math.radians(sweep)
        center = (a+b)/2 + 0.5j*(b-a)/math.tan(angle/2)
        count = max(2, math.ceil(abs(sweep)/step_deg))
        for i in range(1, count):
            t = angle*i/count
            p = center + (a-center)*complex(math.cos(t), math.sin(t))
            yield p.real, p.imag
    yield b.real, b.imag
