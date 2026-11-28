"""Scene model: a room type plus furniture items (pure data)."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from core.collision import find_free_spot
from core.furniture_catalog import CATALOG

ROOM_X, ROOM_Z = 3.6, 2.6      # furniture centre limits inside the room


@dataclass
class FurnitureItem:
    kind: str
    x: float = 0.0
    z: float = 0.0
    rotation: float = 0.0      # degrees around the vertical axis
    scale: float = 1.0
    color: tuple | None = None    # chosen colour (r, g, b) or None for the original colours
    glossy: bool = False


def _color(value):
    try:
        c = tuple(float(v) for v in value)
        return c if len(c) == 3 else None
    except (TypeError, ValueError):
        return None


class Scene:
    def __init__(self, room_type="Living Room"):
        self.room_type = room_type
        self.items: list[FurnitureItem] = []

    def add(self, kind):
        x, z = find_free_spot(self.items, kind)
        item = FurnitureItem(kind, x=x, z=z)
        self.items.append(item)
        return item

    def remove(self, item):
        if item in self.items:
            self.items.remove(item)

    def snapshot(self):
        """Immutable copy of the furniture state, used by undo/redo."""
        return tuple((i.kind, i.x, i.z, i.rotation, i.scale, i.color, i.glossy) for i in self.items)

    def restore(self, snap):
        self.items = [FurnitureItem(*t) for t in snap]

    def to_dict(self):
        return {"room_type": self.room_type, "furniture": [dict(asdict(i), color=list(i.color) if i.color else None) for i in self.items]}

    @classmethod
    def from_dict(cls, data):
        scene = cls(str(data.get("room_type") or "Room"))
        for raw in data.get("furniture") or []:
            try:
                if raw["kind"] not in CATALOG:
                    continue
                scene.items.append(FurnitureItem(raw["kind"], float(raw.get("x", 0)), float(raw.get("z", 0)),
                                                 float(raw.get("rotation", 0)), float(raw.get("scale", 1)),
                                                 _color(raw.get("color")), bool(raw.get("glossy", False))))
            except (KeyError, TypeError, ValueError):
                continue
        return scene
