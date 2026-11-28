"""My Projects + placeholder pages."""
from PySide6.QtCore import Signal

from core.project_store import ProjectStore
from ui.components import PlaceholderPage, ProjectsView, ScrollPage, confirm_delete


class MyProjectsPage(ScrollPage):
    open_project = Signal(object)

    def __init__(self, store: ProjectStore, parent=None):
        super().__init__("My Projects", show_search=True, parent=parent,
                         subtitle="Every design you have saved. Open one to keep editing.")
        self.store = store
        self.view = ProjectsView()
        self.view.open_requested.connect(self.open_project)
        self.view.create_clicked.connect(lambda: self.navigate.emit("room_selection"))
        self.view.delete_requested.connect(self._delete)
        self.body.addWidget(self.view)
        self.body.addStretch(1)
        self.header.search.textChanged.connect(lambda _t: self.refresh())
        self.refresh()

    def _delete(self, project):
        if confirm_delete(self.window(), project):
            self.store.delete(project)
            self.refresh()

    def refresh(self):
        query = self.header.search.edit.text()
        self.view.show_projects(self.store.list_projects(query), query)


def make_templates_page():
    return PlaceholderPage(
        "Room Templates",
        "Ready-made room layouts will be listed here once template files exist. "
        "Until then, start from a blank room.", "house",
        action=("Start a new design", "room_selection"))


def make_settings_page():
    return PlaceholderPage(
        "Settings",
        "Camera selection, gesture sensitivity and display options will live here.", "settings")
