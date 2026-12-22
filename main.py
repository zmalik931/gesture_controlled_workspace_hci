"""GESTURA - entry point.   Run:  python main.py   (from the main project folder)"""
import sys

from PySide6.QtCore import QPropertyAnimation
from PySide6.QtGui import QKeySequence, QShortcut, QSurfaceFormat
from PySide6.QtWidgets import (QApplication, QGraphicsOpacityEffect, QHBoxLayout,
                               QMainWindow, QMessageBox, QStackedWidget)

from core.app_info import APP_NAME, APP_TAGLINE
from core.project_store import ProjectStore
from core.settings import settings
from core.templates import build as build_template
from ui import theme
from ui.components import Backdrop
from ui.dashboard import DashboardPage
from ui.furniture_library import FurnitureLibraryPage
from ui.help_dialog import HelpDialog
from ui.gesture_tutorial import GestureTutorialPage
from ui.navigation import NAV_ITEMS, Sidebar
from ui.pages import MyProjectsPage
from ui.settings_page import SettingsPage
from ui.study import StudyPage
from ui.study_results import StudyResultsPage
from ui.templates_page import TemplatesPage
from ui.welcome import WelcomePage
from ui.room_selection import RoomSelectionPage
from ui.workspace import WorkspacePage


PAGE_TITLES = {"welcome": "Welcome", "dashboard": "Dashboard", "projects": "My Projects", "templates": "Room Templates",
               "furniture": "Furniture Library", "tutorial": "Gesture Tutorial", "study": "Usability Study", "results": "Study Results",
               "settings": "Settings", "room_selection": "Choose a Room", "workspace": "3D Workspace"}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} - {APP_TAGLINE}")
        self.resize(1366, 768)
        self.setMinimumSize(1100, 660)       # smallest supported window: every page fits without side-scrolling
        self.store = ProjectStore()

        root = Backdrop()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.sidebar = Sidebar()
        self.stack = QStackedWidget()
        layout.addWidget(self.sidebar)
        layout.addWidget(self.stack, 1)

        dashboard = DashboardPage(self.store)
        projects = MyProjectsPage(self.store)
        rooms = RoomSelectionPage()
        self.workspace = WorkspacePage(self.store)
        templates = TemplatesPage()
        library = FurnitureLibraryPage()
        self.pending_kind = None
        self.pages = {
            "welcome": WelcomePage(),
            "dashboard": dashboard,
            "projects": projects,
            "room_selection": rooms,
            "workspace": self.workspace,
            "templates": templates,
            "furniture": library,
            "tutorial": GestureTutorialPage(),
            "study": StudyPage(),
            "results": StudyResultsPage(),
            "settings": SettingsPage(),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)
            page.navigate.connect(self.navigate)
        templates.template_chosen.connect(self.use_template)
        library.add_requested.connect(self.add_from_library)
        dashboard.open_project.connect(self.open_project)
        projects.open_project.connect(self.open_project)
        rooms.room_chosen.connect(self.start_new_design)
        self.sidebar.navigate.connect(self.navigate)
        self.sidebar.help_requested.connect(self.show_help)
        self._current = None
        self._install_shortcuts()
        self.navigate("welcome" if settings.show_welcome else "dashboard")

    # ---- keyboard shortcuts (heuristic 7: flexibility and efficiency of use) ---------------
    def _install_shortcuts(self):
        for n, (key, _label, _icon) in enumerate(NAV_ITEMS, 1):
            QShortcut(QKeySequence(f"Alt+{n}"), self, activated=lambda k=key: self.navigate(k))
        QShortcut(QKeySequence("F1"), self, activated=self.show_help)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.focus_search)
        QShortcut(QKeySequence("/"), self, activated=self.focus_search)

    def show_help(self):
        HelpDialog(self).exec()

    def focus_search(self):
        search = getattr(getattr(self.stack.currentWidget(), "header", None), "search", None)
        if search is not None:
            search.edit.setFocus()
            search.edit.selectAll()

    # ---- navigation -----------------------------------------------------
    def navigate(self, key: str):
        page = self.pages.get(key)
        if page is None:
            return
        if self._current == "workspace" and key not in ("workspace", "room_selection") and not self._leave_workspace():
            return                                     # the user chose to stay
        if key not in ("room_selection", "workspace"):
            self.pending_kind = None
        if hasattr(page, "refresh"):
            page.refresh()
        self.stack.setCurrentWidget(page)
        self._current = key
        self.sidebar.setVisible(key != "welcome")      # the welcome screen uses the whole window
        self.sidebar.set_compact(key == "workspace")   # icons only next to the 3D room
        self.centralWidget().set_strength(1.0 if key == "welcome" else 0.38)
        self.sidebar.set_active(key)
        self.setWindowTitle(f"{PAGE_TITLES.get(key, key)} - {APP_NAME}")
        focus = self.focusWidget()
        if focus is not None and key != "workspace":
            focus.clearFocus()                         # no search box stealing focus (and the first key press)
        self._fade_in(page)

    def _leave_workspace(self):
        """Error prevention: ask before leaving a design that has unsaved changes."""
        if not self.workspace.is_dirty():
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Unsaved changes")
        box.setText("This design has changes you have not saved.")
        box.setInformativeText("Save it before leaving, or discard the changes.")
        save = box.addButton("Save", QMessageBox.AcceptRole)
        discard = box.addButton("Discard changes", QMessageBox.DestructiveRole)
        stay = box.addButton("Keep editing", QMessageBox.RejectRole)
        box.setDefaultButton(save)
        box.setEscapeButton(stay)
        box.exec()
        clicked = box.clickedButton()
        if clicked is save:
            self.workspace.save()
            return not self.workspace.is_dirty()
        return clicked is discard

    def _fade_in(self, page):
        if page is self.workspace or page is self.pages["welcome"] or settings.reduce_motion:
            return                      # opacity effects do not play well with OpenGL; welcome animates itself
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", page)
        anim.setDuration(220)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.finished.connect(lambda: page.setGraphicsEffect(None))
        anim.start(QPropertyAnimation.DeleteWhenStopped)

    # ---- opening the 3D workspace --------------------------------------------
    def start_new_design(self, room_type: str):
        self.workspace.open_new(room_type)
        self.navigate("workspace")
        if self.pending_kind:                       # an item chosen in the Furniture Library before a room existed
            self.workspace.view.add_item(self.pending_kind)
            self.pending_kind = None

    def use_template(self, template):
        self.workspace.open_scene(build_template(template), template["name"])
        self.navigate("workspace")

    def add_from_library(self, kind):
        if self.workspace.has_design():
            self.workspace.view.add_item(kind)
            self.navigate("workspace")
        else:
            self.pending_kind = kind
            self.navigate("room_selection")

    def open_project(self, project):
        self.workspace.open_project(project)
        self.navigate("workspace")

    def closeEvent(self, event):
        if self._current == "workspace" and not self._leave_workspace():
            event.ignore()
            return
        self.workspace.shutdown()
        super().closeEvent(event)


def main():
    fmt = QSurfaceFormat()
    fmt.setDepthBufferSize(24)
    fmt.setStencilBufferSize(8)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    theme.load_fonts()
    app.setStyleSheet(theme.stylesheet())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
