"""Render two plan revisions in the same coordinate system."""
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Polygon as PolygonPatch

from .models import FloorPlan


def render_comparison(first: FloorPlan, second: FloorPlan, output: str | Path) -> Path:
    if first.property_id != second.property_id:
        raise ValueError("Plans must describe the same property")
    figure = Figure(figsize=(10, 5), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots(1, 2, sharex=True, sharey=True)
    for ax, plan in zip(axes, (first, second), strict=True):
        for room in plan.rooms:
            ax.add_patch(PolygonPatch(room.polygon, facecolor="#dbeafe", edgecolor="#93c5fd"))
            label = room.geometry.representative_point()
            ax.text(label.x, label.y, f"{room.name}\n{room.area:g} m²", ha="center", va="center", fontsize=9)
        for wall in plan.walls:
            ax.plot(*zip(wall.start, wall.end), color="#1f2937", linewidth=3, solid_capstyle="butt")
        for door in plan.doors:
            ax.plot(*zip(door.start, door.end), color="white", linewidth=4, solid_capstyle="butt")
            ax.plot(*zip(door.start, door.end), color="#2563eb", linewidth=1.5, linestyle="--")
        ax.set_title(f"{plan.revision.title()} — {len(plan.rooms)} rooms")
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.autoscale_view()
        ax.margins(0.08)
    figure.suptitle(f"Property {first.property_id} | walls: solid; doors: dashed")
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=160)
    return path
