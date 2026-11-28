"""Ready-made room layouts (pure data). Every template is checked by tests so nothing overlaps or leaves the floor."""
from __future__ import annotations

from core.scene import FurnitureItem, Scene

# (kind, x, z, rotation_degrees)
TEMPLATES = [
    {"name": "Cozy Living Room", "room": "Living Room",
     "blurb": "Sofa, two armchairs and a coffee table around a lamp-lit corner.",
     "items": [("sofa", 0, -2.3, 0), ("table", 0, -0.9, 0), ("armchair", -2.4, -0.9, 90), ("armchair", 2.4, -0.9, 270),
               ("lamp", -3.3, -2.5, 0), ("plant", 3.3, -2.5, 0), ("bookshelf", -3.7, 1.2, 90)]},
    {"name": "Media Lounge", "room": "Living Room",
     "blurb": "A TV wall with a sofa facing it and room to walk around.",
     "items": [("tvstand", 0, -2.65, 0), ("sofa", 0, 1.3, 180), ("table", 0, 0.1, 0), ("plant", -3.2, -2.5, 0),
               ("lamp", 3.2, -2.5, 0), ("armchair", -2.6, 0.9, 90)]},
    {"name": "Minimalist Bedroom", "room": "Bedroom",
     "blurb": "Bed against the wall, two lamps and a reading chair.",
     "items": [("bed", 0, -1.8, 0), ("lamp", -1.6, -2.6, 0), ("lamp", 1.6, -2.6, 0), ("plant", 3.3, -2.5, 0),
               ("chair", 2.8, 0.6, 270), ("bookshelf", -3.7, 0.4, 90)]},
    {"name": "Study Corner", "room": "Office",
     "blurb": "A desk and chair between two bookshelves, with a reading nook.",
     "items": [("desk", 0, -2.55, 0), ("chair", 0, -1.55, 180), ("bookshelf", -3.0, -2.75, 0),
               ("bookshelf", 3.0, -2.75, 0), ("lamp", 1.6, -2.55, 0), ("plant", -1.8, -2.55, 0),
               ("armchair", 2.8, 0.8, 270)]},
    {"name": "Shared Office", "room": "Office",
     "blurb": "Two desks with chairs, shelves and plants.",
     "items": [("desk", -1.9, -2.5, 0), ("desk", 1.9, -2.5, 0), ("chair", -1.9, -1.5, 180), ("chair", 1.9, -1.5, 180),
               ("bookshelf", 0, -2.75, 0), ("plant", -3.4, -2.5, 0), ("plant", 3.4, -2.5, 0)]},
]


def build(template) -> Scene:
    scene = Scene(template["room"])
    scene.items = [FurnitureItem(k, x, z, rot) for k, x, z, rot in template["items"]]
    return scene
