"""Page 1: Home Dashboard."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from core.project_store import ProjectStore
from ui.art import scene_factory
from ui.components import (ActionCard, Card, GradientButton, ProjectsView,
                           RoundedImage, ScrollPage, confirm_delete, make_label)
from ui.theme import ELECTRIC, MUTED

RECENT_LIMIT = 6


class DashboardPage(ScrollPage):
    open_project = Signal(object)

    def __init__(self, store: ProjectStore, parent=None):
        super().__init__("Dashboard", show_search=True, parent=parent,
                         subtitle="Start a design, reopen a project, or learn the gestures.")
        self.store = store
        self.body.addWidget(self._hero())
        self.body.addWidget(self._recent())
        self.body.addLayout(self._quick_actions())
        self.body.addStretch(1)
        self.header.search.textChanged.connect(lambda _t: self.refresh())
        self.refresh()

    # ---- sections -------------------------------------------------------
    def _hero(self):
        """Compact banner: a one-line welcome, ONE prominent action and one smaller one."""
        hero = Card(radius=22, fill=("#16224A", "#1D1747"), hover_glow=False)
        hero.setMinimumHeight(190)
        lay = QHBoxLayout(hero)
        lay.setContentsMargins(36, 22, 22, 22)
        lay.setSpacing(28)
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addStretch(1)
        left.addWidget(make_label("Design your space with your hands", 28, 800, wrap=True))
        left.addWidget(make_label("Start a room, arrange furniture, and keep it all in My Projects.", 14, 400, MUTED, True))
        left.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(12)
        create = GradientButton("+ Create new project", height=48)
        create.setMinimumWidth(190)
        create.clicked.connect(lambda: self.navigate.emit("room_selection"))
        explore = GradientButton("Templates", primary=False, height=40)
        explore.clicked.connect(lambda: self.navigate.emit("templates"))
        row.addWidget(create)
        row.addWidget(explore)
        row.addStretch(1)
        left.addLayout(row)
        left.addStretch(1)
        image = RoundedImage(scene_factory("living", "hero_living_room.png"), 16)
        image.setMinimumHeight(150)
        image.setMaximumWidth(380)
        lay.addLayout(left, 6)
        lay.addWidget(image, 4)
        return hero

    def _quick_actions(self):
        row = QHBoxLayout()
        row.setSpacing(20)
        specs = [
            ("armchair", "Furniture Library", "Browse every piece you can add.", "furniture", "furniture"),
            ("hand", "Gesture Tutorial", "Learn and practise the four gestures.", "blueprint", "tutorial"),
            ("settings", "Settings", "Tune sensitivity and accessibility.", "bedroom", "settings"),
        ]
        for icon, title, desc, scene, route in specs:
            card = ActionCard(icon, title, desc, scene)
            card.clicked.connect(lambda r=route: self.navigate.emit(r))
            row.addWidget(card, 1)
        return row

    def _recent(self):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        head = QHBoxLayout()
        head.addWidget(make_label("Recent Projects", 20, 700))
        head.addStretch(1)
        more = GradientButton("View all →", primary=False, height=34)
        more.clicked.connect(lambda: self.navigate.emit("projects"))
        head.addWidget(more)
        lay.addLayout(head)
        self.projects_view = ProjectsView()
        self.projects_view.open_requested.connect(self.open_project)
        self.projects_view.create_clicked.connect(lambda: self.navigate.emit("room_selection"))
        self.projects_view.delete_requested.connect(self._delete)
        lay.addWidget(self.projects_view)
        return box

    # ---- data -----------------------------------------------------------
    def _delete(self, project):
        if confirm_delete(self.window(), project):
            self.store.delete(project)
            self.refresh()

    def refresh(self):
        query = self.header.search.edit.text()
        projects = self.store.list_projects(query)[:RECENT_LIMIT]
        self.projects_view.show_projects(projects, query)
