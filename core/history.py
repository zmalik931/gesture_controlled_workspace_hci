"""Undo / redo history. Stores whole-scene snapshots (see Scene.snapshot), so it works for any edit."""


class History:
    def __init__(self, limit=60):
        self.limit = limit
        self._undo = []
        self._redo = []

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    def clear(self):
        self._undo.clear()
        self._redo.clear()

    def record(self, state):
        """Call with the state from BEFORE a change was made."""
        self._undo.append(state)
        del self._undo[:-self.limit]
        self._redo.clear()

    def undo(self, current):
        if not self._undo:
            return None
        self._redo.append(current)
        return self._undo.pop()

    def redo(self, current):
        if not self._redo:
            return None
        self._undo.append(current)
        return self._redo.pop()
