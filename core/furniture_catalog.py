"""Furniture built from coloured boxes (pure data, no Qt/OpenGL).
Each part: (cx, cy, cz, sx, sy, sz, (r, g, b)[, tint]) - centre and size, item sits on y=0.
`tint` (optional) marks parts that take the item's chosen colour; the number scales the brightness of that colour
(1.0 = the colour itself, 1.15 = a lighter shade for cushions, 0.8 = darker for frames)."""

_BEIGE, _BEIGE_L = (0.85, 0.77, 0.64), (0.91, 0.84, 0.72)
_WOOD, _WOOD_D = (0.60, 0.41, 0.25), (0.42, 0.27, 0.15)
_DARK, _WARM = (0.17, 0.17, 0.2), (0.97, 0.87, 0.62)
_GREEN, _GREEN_L, _POT = (0.25, 0.5, 0.35), (0.34, 0.62, 0.43), (0.76, 0.5, 0.36)
_BLUE = (0.45, 0.5, 0.72)
_BOOKS = [(0.75, 0.3, 0.3), (0.3, 0.45, 0.7), (0.85, 0.7, 0.3), (0.35, 0.6, 0.45), (0.6, 0.4, 0.65)]


def _books():
    parts, i = [], 0
    for shelf_y in (0.04, 0.47, 0.92, 1.37):
        x = -0.4
        for w, h in ((0.08, 0.32), (0.07, 0.28), (0.09, 0.34), (0.07, 0.26), (0.08, 0.3), (0.09, 0.33)):
            parts.append((x + w / 2, shelf_y + h / 2 + 0.02, 0.0, w, h, 0.22, _BOOKS[i % len(_BOOKS)]))
            x += w + 0.015
            i += 1
        if shelf_y == 1.37:
            break
    return parts[:20]


CATALOG = {
    "sofa": {"label": "Sofa", "category": "Seating", "blurb": "Three-seat sofa with cushions.", "parts": [
        (-0.9, 0.05, -0.38, 0.08, 0.1, 0.08, _DARK), (0.9, 0.05, -0.38, 0.08, 0.1, 0.08, _DARK),
        (-0.9, 0.05, 0.38, 0.08, 0.1, 0.08, _DARK), (0.9, 0.05, 0.38, 0.08, 0.1, 0.08, _DARK),
        (0, 0.28, 0, 2.0, 0.36, 0.9, _BEIGE, 1.0), (0, 0.72, -0.33, 2.0, 0.52, 0.25, _BEIGE, 1.0),
        (-0.9, 0.55, 0, 0.2, 0.5, 0.9, _BEIGE, 0.92), (0.9, 0.55, 0, 0.2, 0.5, 0.9, _BEIGE, 0.92),
        (-0.43, 0.52, 0.1, 0.82, 0.14, 0.62, _BEIGE_L, 1.12), (0.43, 0.52, 0.1, 0.82, 0.14, 0.62, _BEIGE_L, 1.12),
        (-0.43, 0.8, -0.18, 0.8, 0.38, 0.14, _BEIGE_L, 1.12), (0.43, 0.8, -0.18, 0.8, 0.38, 0.14, _BEIGE_L, 1.12)]},
    "armchair": {"label": "Armchair", "category": "Seating", "blurb": "Comfortable single seat.", "parts": [
        (-0.36, 0.05, -0.36, 0.08, 0.1, 0.08, _DARK), (0.36, 0.05, -0.36, 0.08, 0.1, 0.08, _DARK),
        (-0.36, 0.05, 0.36, 0.08, 0.1, 0.08, _DARK), (0.36, 0.05, 0.36, 0.08, 0.1, 0.08, _DARK),
        (0, 0.27, 0, 0.9, 0.34, 0.9, _BLUE, 1.0), (0, 0.72, -0.34, 0.9, 0.58, 0.22, _BLUE, 1.0),
        (-0.37, 0.55, 0.03, 0.16, 0.3, 0.8, _BLUE, 0.9), (0.37, 0.55, 0.03, 0.16, 0.3, 0.8, _BLUE, 0.9),
        (0, 0.5, 0.06, 0.58, 0.12, 0.62, _BLUE, 1.15)]},
    "table": {"label": "Coffee table", "category": "Tables", "blurb": "Low wooden table with a shelf.", "parts": [
        (0, 0.4, 0, 1.2, 0.08, 0.7, _WOOD, 1.0),
        (-0.52, 0.18, -0.28, 0.07, 0.36, 0.07, _WOOD_D, 0.7), (0.52, 0.18, -0.28, 0.07, 0.36, 0.07, _WOOD_D, 0.7),
        (-0.52, 0.18, 0.28, 0.07, 0.36, 0.07, _WOOD_D, 0.7), (0.52, 0.18, 0.28, 0.07, 0.36, 0.07, _WOOD_D, 0.7),
        (0, 0.14, 0, 1.0, 0.04, 0.5, _WOOD_D, 0.85)]},
    "chair": {"label": "Chair", "category": "Seating", "blurb": "Dining or desk chair.", "parts": [
        (0, 0.45, 0, 0.55, 0.08, 0.55, _BLUE, 1.0), (0, 0.8, -0.25, 0.55, 0.62, 0.07, _BLUE, 0.9),
        (0, 1.12, -0.25, 0.6, 0.06, 0.09, _DARK),
        (-0.23, 0.2, -0.23, 0.06, 0.4, 0.06, _DARK), (0.23, 0.2, -0.23, 0.06, 0.4, 0.06, _DARK),
        (-0.23, 0.2, 0.23, 0.06, 0.4, 0.06, _DARK), (0.23, 0.2, 0.23, 0.06, 0.4, 0.06, _DARK)]},
    "lamp": {"label": "Floor lamp", "category": "Lighting", "blurb": "Warm standing lamp.", "parts": [
        (0, 0.03, 0, 0.35, 0.06, 0.35, _DARK), (0, 0.8, 0, 0.05, 1.5, 0.05, _DARK),
        (0, 1.55, 0, 0.45, 0.3, 0.45, _WARM, 1.0), (0, 1.74, 0, 0.3, 0.08, 0.3, _WARM, 0.92)]},
    "bed": {"label": "Bed", "category": "Bedroom", "blurb": "Double bed with pillows.", "parts": [
        (-0.75, 0.1, -0.98, 0.08, 0.2, 0.08, _WOOD_D), (0.75, 0.1, -0.98, 0.08, 0.2, 0.08, _WOOD_D),
        (-0.75, 0.1, 0.98, 0.08, 0.2, 0.08, _WOOD_D), (0.75, 0.1, 0.98, 0.08, 0.2, 0.08, _WOOD_D),
        (0, 0.28, 0, 1.6, 0.24, 2.1, _WOOD), (0, 0.5, 0.0, 1.5, 0.2, 1.95, (0.92, 0.9, 0.97)),
        (0, 0.6, 0.42, 1.52, 0.1, 1.2, (0.45, 0.55, 0.8), 1.0),
        (-0.38, 0.68, -0.78, 0.6, 0.14, 0.35, (1, 1, 1)), (0.38, 0.68, -0.78, 0.6, 0.14, 0.35, (1, 1, 1)),
        (0, 0.7, -1.02, 1.6, 1.0, 0.1, (0.29, 0.33, 0.5), 0.8)]},
    "plant": {"label": "Plant", "category": "Decor", "blurb": "Leafy plant in a pot.", "parts": [
        (0, 0.2, 0, 0.35, 0.4, 0.35, _POT, 1.0), (0, 0.41, 0, 0.3, 0.03, 0.3, (0.25, 0.17, 0.1)),
        (0, 0.7, 0, 0.3, 0.5, 0.3, _GREEN), (0.14, 0.9, 0.1, 0.26, 0.36, 0.26, _GREEN_L),
        (-0.14, 1.0, -0.1, 0.28, 0.4, 0.28, _GREEN), (0.04, 1.25, 0.02, 0.22, 0.28, 0.22, _GREEN_L)]},
    "desk": {"label": "Desk", "category": "Tables", "blurb": "Work desk with a drawer unit.", "parts": [
        (0, 0.74, 0, 1.4, 0.06, 0.7, _WOOD, 1.0),
        (-0.65, 0.36, -0.3, 0.06, 0.72, 0.06, _WOOD_D, 0.7), (-0.65, 0.36, 0.3, 0.06, 0.72, 0.06, _WOOD_D, 0.7),
        (0.65, 0.36, 0.3, 0.06, 0.72, 0.06, _WOOD_D, 0.7),
        (0.42, 0.37, -0.02, 0.5, 0.7, 0.62, _WOOD, 0.85), (0.42, 0.55, 0.3, 0.42, 0.02, 0.02, _DARK),
        (0.42, 0.3, 0.3, 0.42, 0.02, 0.02, _DARK), (-0.35, 0.85, -0.1, 0.45, 0.14, 0.04, _DARK)]},
    "bookshelf": {"label": "Bookshelf", "category": "Storage", "blurb": "Tall shelf filled with books.", "parts": [
        (-0.48, 0.9, 0, 0.04, 1.8, 0.35, _WOOD, 1.0), (0.48, 0.9, 0, 0.04, 1.8, 0.35, _WOOD, 1.0),
        (0, 0.9, -0.16, 1.0, 1.8, 0.03, _WOOD_D, 0.8),
        (0, 0.02, 0, 0.96, 0.04, 0.34, _WOOD, 1.0), (0, 0.45, 0, 0.96, 0.04, 0.34, _WOOD, 1.0),
        (0, 0.9, 0, 0.96, 0.04, 0.34, _WOOD, 1.0), (0, 1.35, 0, 0.96, 0.04, 0.34, _WOOD, 1.0),
        (0, 1.78, 0, 1.0, 0.04, 0.35, _WOOD, 1.0)] + _books()},
    "tvstand": {"label": "TV stand", "category": "Storage", "blurb": "Low cabinet with a TV.", "parts": [
        (0, 0.25, 0, 1.6, 0.5, 0.45, _WOOD, 1.0), (-0.4, 0.25, 0.23, 0.7, 0.4, 0.02, _WOOD_D, 0.8),
        (0.4, 0.25, 0.23, 0.7, 0.4, 0.02, _WOOD_D, 0.8),
        (0, 0.54, 0, 0.3, 0.08, 0.15, _DARK), (0, 0.95, 0, 1.1, 0.62, 0.05, _DARK), (0, 0.95, 0.03, 1.02, 0.54, 0.01,
                                                                                    (0.1, 0.16, 0.28))]},
}

# colours the user can pick for the tintable parts of any item (name, (r, g, b))
PALETTE = [("Sand", (0.85, 0.77, 0.64)), ("Charcoal", (0.28, 0.3, 0.36)), ("Sage", (0.5, 0.64, 0.52)),
           ("Navy", (0.25, 0.33, 0.55)), ("Terracotta", (0.78, 0.45, 0.33)), ("Cream", (0.94, 0.9, 0.82)),
           ("Rose", (0.82, 0.55, 0.6)), ("Walnut", (0.45, 0.3, 0.2))]


def half_extents(kind):
    """(half width, height, half depth) of the item's bounding box (used for picking and collisions)."""
    parts = CATALOG[kind]["parts"]
    hx = max(abs(p[0]) + p[3] / 2 for p in parts)
    hz = max(abs(p[2]) + p[5] / 2 for p in parts)
    height = max(p[1] + p[4] / 2 for p in parts)
    return hx, height, hz


def tinted(part, color):
    """Colour of one part given the item's chosen colour (None = the part's own colour)."""
    base = part[6]
    if color is None or len(part) < 8:
        return base
    k = part[7]
    return tuple(max(0.0, min(1.0, c * k)) for c in color)
