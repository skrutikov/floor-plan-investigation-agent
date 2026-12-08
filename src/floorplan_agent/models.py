"""Validated planar geometry and floor-plan revisions."""
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator
from shapely.geometry import LineString, Point, Polygon

Coordinate = tuple[FiniteFloat, FiniteFloat]
TOLERANCE = 1e-6


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Room(Model):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    polygon: tuple[Coordinate, ...] = Field(min_length=3)

    @property
    def geometry(self) -> Polygon:
        return Polygon(self.polygon)

    @property
    def area(self) -> float:
        return self.geometry.area

    @model_validator(mode="after")
    def valid_polygon(self) -> Self:
        if not self.geometry.is_valid or self.area <= 0:
            raise ValueError("Room polygon must be valid and have positive area")
        return self


class Segment(Model):
    id: str = Field(min_length=1)
    start: Coordinate
    end: Coordinate

    @property
    def geometry(self) -> LineString:
        return LineString([self.start, self.end])

    @model_validator(mode="after")
    def nonzero_length(self) -> Self:
        if self.geometry.length <= TOLERANCE:
            raise ValueError("Segment must have positive length above tolerance")
        return self


class Wall(Segment):
    pass


class Door(Segment):
    wall_id: str = Field(min_length=1)


class FloorPlan(Model):
    property_id: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    units: str = Field(pattern=r"^m$")
    rooms: tuple[Room, ...] = Field(min_length=1)
    walls: tuple[Wall, ...] = ()
    doors: tuple[Door, ...] = ()

    @model_validator(mode="after")
    def valid_references(self) -> Self:
        for elements in (self.rooms, self.walls, self.doors):
            if len({element.id for element in elements}) != len(elements):
                raise ValueError("Duplicate IDs within an element type")
        walls = {wall.id: wall.geometry for wall in self.walls}
        for door in self.doors:
            if door.wall_id not in walls:
                raise ValueError(f"Door {door.id} references an unknown wall")
            wall = walls[door.wall_id]
            if any(wall.distance(Point(p)) > TOLERANCE for p in (door.start, door.end)):
                raise ValueError(f"Door {door.id} is outside its host wall")
        return self


def load_plan(path: str | Path) -> FloorPlan:
    return FloorPlan.model_validate_json(Path(path).read_text(encoding="utf-8"))
