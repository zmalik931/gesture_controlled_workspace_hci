"""Project storage (no Qt imports - pure application logic).

Projects are JSON files in  projects/<id>.json  (in the main project folder):
    {"name": "My Living Room", "room_type": "Living Room", ...your scene data...}
An optional  <id>.png  next to it is used as the preview thumbnail.
"Last modified" is the file's real modification time, so nothing is invented.
Your OpenGL workspace will later write these files; the dashboard only reads them.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

PROJECTS_DIR = Path(__file__).resolve().parent.parent / "projects"


@dataclass
class Project:
    id: str
    name: str
    room_type: str
    modified: datetime
    path: Path
    thumbnail: Path | None = None


class ProjectStore:
    def __init__(self, directory: Path | str = PROJECTS_DIR):
        self.directory = Path(directory)

    def list_projects(self, query: str = "") -> list[Project]:
        found: list[Project] = []
        if not self.directory.is_dir():
            return found
        for f in self.directory.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                modified = datetime.fromtimestamp(f.stat().st_mtime)
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            thumb = f.with_suffix(".png")
            found.append(Project(
                id=f.stem,
                name=str(data.get("name") or f.stem),
                room_type=str(data.get("room_type") or "Room"),
                modified=modified,
                path=f,
                thumbnail=thumb if thumb.exists() else None,
            ))
        found.sort(key=lambda p: p.modified, reverse=True)
        q = query.strip().lower()
        if q:
            found = [p for p in found if q in p.name.lower() or q in p.room_type.lower()]
        return found

    # ---- saving / loading (used by the 3D workspace) ----------------------
    def load(self, project: Project) -> dict:
        try:
            data = json.loads(project.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def delete(self, project: Project) -> bool:
        """Remove a project and its preview image. Returns True if the file is gone."""
        try:
            project.path.unlink(missing_ok=True)
            project.path.with_suffix(".png").unlink(missing_ok=True)
            return True
        except OSError:
            return False

    def save(self, name: str, scene_dict: dict, existing: Project | None = None) -> Project:
        self.directory.mkdir(parents=True, exist_ok=True)
        if existing is not None:
            path = existing.path
        else:
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"
            path = self.directory / f"{slug}-{int(time.time())}.json"
        data = {"version": 1, "name": name, **scene_dict}
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        thumb = path.with_suffix(".png")
        return Project(id=path.stem, name=name, room_type=str(scene_dict.get("room_type") or "Room"),
                       modified=datetime.fromtimestamp(path.stat().st_mtime), path=path,
                       thumbnail=thumb if thumb.exists() else None)
