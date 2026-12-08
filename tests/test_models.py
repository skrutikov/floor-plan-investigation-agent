import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from floorplan_agent.models import FloorPlan, Room, load_plan
from floorplan_agent.visualization import render_comparison

CASE = Path(__file__).resolve().parents[1] / "data/cases/added_partition"


def test_revisions():
    first = load_plan(CASE / "preliminary.json")
    second = load_plan(CASE / "detailed.json")
    assert len(first.rooms) == 3
    assert len(second.rooms) == 4
    assert sum(r.area for r in first.rooms) == sum(r.area for r in second.rooms) == 36
    assert {r.id: r.area for r in second.rooms}["office"] == 8
    assert {r.id: r.area for r in first.rooms}["living"] == 24
    assert {r.id: r.area for r in second.rooms}["living"] == 16


def test_invalid_polygon():
    with pytest.raises(ValidationError):
        Room(id="bad", name="Bad", polygon=[(0, 0), (1, 1), (0, 1), (1, 0)])


@pytest.mark.parametrize("problem", ["unknown_wall", "off_wall", "duplicate_id", "zero_length", "wrong_units", "nonfinite"])
def test_invalid_plan(problem):
    data = json.loads((CASE / "detailed.json").read_text())
    if problem == "unknown_wall":
        data["doors"][0]["wall_id"] = "missing"
    elif problem == "off_wall":
        data["doors"][0]["start"] = [1, 3]
    elif problem == "duplicate_id":
        data["rooms"].append(data["rooms"][0])
    elif problem == "zero_length":
        data["walls"][0]["end"] = data["walls"][0]["start"]
    elif problem == "wrong_units":
        data["units"] = "cm"
    else:
        data["rooms"][0]["polygon"][0][0] = float("inf")
    with pytest.raises(ValidationError):
        FloorPlan.model_validate(data)


def test_render(tmp_path):
    output = render_comparison(load_plan(CASE / "preliminary.json"), load_plan(CASE / "detailed.json"), tmp_path / "nested/comparison.png")
    assert output.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_reject_different_property(tmp_path):
    first = load_plan(CASE / "preliminary.json")
    second = load_plan(CASE / "detailed.json").model_copy(update={"property_id": "different"})
    with pytest.raises(ValueError, match="same property"):
        render_comparison(first, second, tmp_path / "comparison.png")
