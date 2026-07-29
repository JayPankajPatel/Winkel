from pathlib import Path

from PySide6.QtCore import Qt

from sv_graph.browser import DesignBrowser
from sv_graph.gui import PATH_ROLE, MainWindow

FLOW = Path(__file__).parent / "fixtures" / "flow"


def _browser() -> DesignBrowser:
    return DesignBrowser.from_design(FLOW / "design.f", "flow_top")


def test_window_tree_root_matches_browser_root(qtbot):
    browser = _browser()
    window = MainWindow(browser)
    qtbot.addWidget(window)

    root_item = window.tree.topLevelItem(0)
    assert root_item.data(0, PATH_ROLE) == browser.root()


def test_selecting_instance_populates_signal_list(qtbot):
    browser = _browser()
    window = MainWindow(browser)
    qtbot.addWidget(window)

    root_item = window.tree.topLevelItem(0)
    root_item.setSelected(True)

    displayed = {
        window.signal_list.item(i).data(Qt.UserRole)
        for i in range(window.signal_list.count())
    }
    assert displayed == set(browser.signals_of(browser.root()))
