"""Gesture definitions shared by the dashboard guide, the Help dialog and the tutorial page."""

GESTURES = [
    {"icon": "pinch", "title": "Pinch", "short": "Select furniture",
     "detail": "Bring your thumb and index finger together over a piece of furniture to select it.",
     "pose": "Open hand facing the camera, fingers relaxed.",
     "do": "Touch your thumb tip to your index fingertip while the cursor is over the square.",
     "result": "The square highlights and the cursor turns solid."},
    {"icon": "move", "title": "Pinch and move", "short": "Move furniture",
     "detail": "Keep the pinch closed and move your hand. The selected furniture follows it.",
     "pose": "Thumb and index finger pinched.",
     "do": "Keep pinching and slide your hand across the camera view, then open your fingers to drop.",
     "result": "The square follows your hand and stays where you let go."},
    {"icon": "rotate", "title": "Rotate handle", "short": "Rotate furniture",
     "detail": "Pinch the round handle above the selected furniture, then move your hand left or right. "
               "Shortcut: raise two fingers and turn your wrist.",
     "pose": "Point at the round handle above the square.",
     "do": "Pinch the handle, then move your hand left or right. Open your fingers to stop.",
     "result": "The square turns with your hand."},
    {"icon": "resize", "title": "Two-hand distance", "short": "Resize furniture",
     "detail": "Show both hands and move them apart to enlarge, or closer to shrink.",
     "pose": "Both hands visible, each one pinching.",
     "do": "Pinch with both hands, then move your hands apart (bigger) or together (smaller).",
     "result": "The square grows or shrinks with the distance between your hands."},
]
