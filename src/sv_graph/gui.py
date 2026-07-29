"""Stage 4: the Qt widget layer over ``DesignBrowser``.

Every widget here is a thin translation of selections into
``DesignBrowser`` calls and results into rows. The interesting behaviour
(queries, graph construction) lives in ``browser.py`` and is tested there
without a display; import PySide6 only in this module so the library and
the ``sv-graph`` CLI keep working without Qt installed.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSplitter,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sv_graph.browser import DesignBrowser
from sv_graph.load import DesignLoadError

PATH_ROLE = Qt.UserRole
POPULATED_ROLE = Qt.UserRole + 1


def _short_name(path: str) -> str:
    return path.rsplit(".", 1)[-1]


def _panel(title: str, widget: QWidget) -> QWidget:
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.addWidget(QLabel(title))
    layout.addWidget(widget)
    return container


class MainWindow(QMainWindow):
    """Instance tree, signal list, driver panel, and path panel over one design."""

    def __init__(self, browser: DesignBrowser) -> None:
        super().__init__()
        self.browser = browser
        self._current_signal: str | None = None
        self._source: str | None = None
        self._sink: str | None = None

        self.setWindowTitle("sv-graph")

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Instance"])
        self.tree.itemExpanded.connect(self._on_instance_expand)
        self.tree.itemSelectionChanged.connect(self._on_instance_selected)

        self.signal_list = QListWidget()
        self.signal_list.itemSelectionChanged.connect(self._on_signal_selected)

        self.summary_label = QLabel("")
        self.driver_tree = QTreeWidget()
        self.driver_tree.setHeaderLabels(["Driver", "Kind"])
        self.driver_tree.itemExpanded.connect(self._on_driver_expand)
        driver_widget = QWidget()
        driver_layout = QVBoxLayout(driver_widget)
        driver_layout.addWidget(QLabel("Drivers"))
        driver_layout.addWidget(self.summary_label)
        driver_layout.addWidget(self.driver_tree)

        self.source_label = QLabel("Source: (none)")
        self.sink_label = QLabel("Sink: (none)")
        set_source_btn = QPushButton("Set as source")
        set_sink_btn = QPushButton("Set as sink")
        find_path_btn = QPushButton("Find path")
        set_source_btn.clicked.connect(self._set_source)
        set_sink_btn.clicked.connect(self._set_sink)
        find_path_btn.clicked.connect(self._find_path)
        self.path_view = QTextEdit()
        self.path_view.setReadOnly(True)
        path_widget = QWidget()
        path_layout = QVBoxLayout(path_widget)
        path_layout.addWidget(QLabel("Path"))
        path_layout.addWidget(self.source_label)
        path_layout.addWidget(set_source_btn)
        path_layout.addWidget(self.sink_label)
        path_layout.addWidget(set_sink_btn)
        path_layout.addWidget(find_path_btn)
        path_layout.addWidget(self.path_view)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(_panel("Instances", self.tree))
        splitter.addWidget(_panel("Signals", self.signal_list))
        splitter.addWidget(driver_widget)
        splitter.addWidget(path_widget)
        splitter.setSizes([250, 220, 450, 450])
        self.setCentralWidget(splitter)

        root = self.browser.root()
        self.tree.addTopLevelItem(self._make_instance_item(root))

    # -- instance tree -----------------------------------------------

    def _make_instance_item(self, path: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([_short_name(path)])
        item.setData(0, PATH_ROLE, path)
        item.setData(0, POPULATED_ROLE, False)
        if self.browser.children_of(path):
            item.addChild(QTreeWidgetItem(["Loading…"]))
        return item

    def _on_instance_expand(self, item: QTreeWidgetItem) -> None:
        if item.data(0, POPULATED_ROLE):
            return
        item.takeChildren()
        path = item.data(0, PATH_ROLE)
        for child in self.browser.children_of(path):
            item.addChild(self._make_instance_item(child))
        item.setData(0, POPULATED_ROLE, True)

    def _on_instance_selected(self) -> None:
        items = self.tree.selectedItems()
        if not items:
            return
        path = items[0].data(0, PATH_ROLE)
        self.signal_list.clear()
        for signal in self.browser.signals_of(path):
            list_item = QListWidgetItem(_short_name(signal))
            list_item.setData(Qt.UserRole, signal)
            self.signal_list.addItem(list_item)
        self._current_signal = None
        self.summary_label.setText("")
        self.driver_tree.clear()

    # -- signal list / driver panel -----------------------------------

    def _make_driver_item(self, path: str, kind: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([path, kind])
        item.setData(0, PATH_ROLE, path)
        item.setData(0, POPULATED_ROLE, False)
        if self.browser.driver_rows(path):
            item.addChild(QTreeWidgetItem(["Loading…"]))
        return item

    def _on_driver_expand(self, item: QTreeWidgetItem) -> None:
        if item.data(0, POPULATED_ROLE):
            return
        item.takeChildren()
        path = item.data(0, PATH_ROLE)
        for driver, kind in self.browser.driver_rows(path):
            item.addChild(self._make_driver_item(driver, kind))
        item.setData(0, POPULATED_ROLE, True)
        self._resize_driver_columns()

    def _resize_driver_columns(self) -> None:
        self.driver_tree.resizeColumnToContents(0)
        self.driver_tree.resizeColumnToContents(1)

    def _on_signal_selected(self) -> None:
        items = self.signal_list.selectedItems()
        if not items:
            return
        signal = items[0].data(Qt.UserRole)
        self._current_signal = signal

        summary = self.browser.summary(signal)
        self.summary_label.setText(
            f"{summary['drivers']} drivers · cone {summary['cone']} · "
            f"{summary['roots']} roots"
        )

        self.driver_tree.clear()
        for driver, kind in self.browser.driver_rows(signal):
            self.driver_tree.addTopLevelItem(self._make_driver_item(driver, kind))
        self._resize_driver_columns()

    # -- path panel -----------------------------------------------------

    def _set_source(self) -> None:
        if self._current_signal is None:
            return
        self._source = self._current_signal
        self.source_label.setText(f"Source: {self._source}")

    def _set_sink(self) -> None:
        if self._current_signal is None:
            return
        self._sink = self._current_signal
        self.sink_label.setText(f"Sink: {self._sink}")

    def _find_path(self) -> None:
        if self._source is None or self._sink is None:
            return
        rows = self.browser.path_rows(self._source, self._sink)
        if rows is None:
            self.path_view.setPlainText("no path found")
            return
        lines = [f"{signal}  [{kind}]" if kind else signal for signal, kind in rows]
        self.path_view.setPlainText("\n".join(lines))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sv-graph-gui",
        description="Browse a SystemVerilog design's module and signal graphs.",
    )
    parser.add_argument(
        "--filelist",
        required=True,
        help="Path to a .f-style filelist listing the design sources.",
    )
    parser.add_argument(
        "--top",
        required=True,
        help="Name of the top module. Not auto-detected.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    app = QApplication(sys.argv[:1])

    status = QLabel(f"Loading {args.top}…")
    status.setWindowFlag(Qt.Window)
    status.setContentsMargins(20, 20, 20, 20)
    status.show()
    app.processEvents()

    try:
        browser = DesignBrowser.from_design(args.filelist, args.top)
    except DesignLoadError as error:
        status.close()
        print(f"sv-graph-gui: {error}", file=sys.stderr)
        return 1

    status.close()

    window = MainWindow(browser)
    window.resize(1200, 800)
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
