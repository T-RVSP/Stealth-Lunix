"""Qt interface for Stealth Lunix, same layout/theme/icon as Stealth Luma (Windows)."""

from __future__ import annotations

import hashlib
import logging
import os
import sys
import traceback

import steamlunix_core as core
from ui import i18n
from ui.theme import Colors, apply_theme, tray_menu_stylesheet


def _load_qt():
    try:
        from PyQt6 import QtCore, QtGui, QtWidgets
        return QtCore, QtGui, QtWidgets, True
    except ImportError:
        pass
    try:
        from PyQt5 import QtCore, QtGui, QtWidgets
        return QtCore, QtGui, QtWidgets, False
    except ImportError as err:
        raise ImportError("ni PyQt6 ni PyQt5 ne sont installes (%s)" % err) from err


def _res_path(name: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "resources", name)


def _icon_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")


_EXTRA = {
    "fr": {
        "engine_title": "Moteur 64 bits non installé",
        "engine_text": (
            "Steam doit être lancé avec le moteur slsteam-moon-x64 (steamrt64).\n\n"
            "Cliquez sur « Installer le moteur » pour le copier dans "
            "~/.local/share/SLSsteam, puis relancez le lancement."
        ),
        "engine_install": "Installer le moteur",
        "engine_installing": "Installation du moteur…",
        "engine_installed": "Moteur 64 bits installé.",
        "engine_failed": "Échec de l'installation du moteur.",
        "steam_version": "Client Steam 64 bits (steamrt64)\nMoteur : slsteam-moon-x64",
        "dlc_loaded": "{0} DLC chargé(s), {1} ajouté(s).",
        "dlc_none": "Aucun DLC trouvé pour ce jeu.",
        "select_game_for_dlc": "Sélectionnez un jeu dans la liste.",
        "confirm_delete_profile": "Supprimer le profil « {0} » ?",
        "profile_deleted": "Profil supprimé.",
        "entries_added": "{0} entrée(s) ajoutée(s) au profil.",
        "entries_skipped": " {0} ignorée(s) (limite {1}).",
        "fill_id_name": "Renseignez l'ID et le nom avant d'ajouter.",
        "profile_full": "Le profil est plein (limite : {0}).",
        "profile_exists": "Ce profil existe déjà : {0}",
        "profile_name_required": "Indiquez un nom de profil.",
        "cannot_create_profile": "Impossible de créer le profil.",
        "cannot_delete_profile": "Impossible de supprimer le dernier profil.",
        "invalid_steam_path": "Chemin Steam invalide.",
        "cannot_close_steam": "Impossible de fermer Steam. Fermez-le manuellement puis réessayez.",
        "stealth_launch_failed": "Échec du lancement en mode furtif.",
        "steam_restore_ok": "Moteur retiré et Steam restauré.",
        "steam_restore_failed": "Échec de la restauration : {0}",
        "confirm_steam_restore": (
            "Retirer le moteur 64 bits et le Lua de Steam ?\n\n"
            "Steam sera arrêté, le moteur désinstallé et le Lua supprimé."
        ),
        "language": "Langue",
        "already_running": "Stealth Lunix est déjà en cours d'exécution.",
        "welcome_popup": (
            "Merci d'utiliser {0}.\n\n"
            "Ceci est uniquement un gestionnaire de jeux. Le moteur 64 bits "
            "s'installe dans ~/.local/share/SLSsteam depuis l'application."
        ),
        "update_available_linux": (
            "Une nouvelle version de Stealth Lunix est disponible : {0} "
            "(installée : {1}).\n\nOuvrir la page des versions ?"
        ),
        "profile_limit_reached": "\n\n{0} entrée(s) au total - limite de {1} atteinte.",
        "create_profile_first": "Créez d'abord un profil.",
    },
    "en": {
        "engine_title": "64-bit engine not installed",
        "engine_text": (
            "Steam must be launched with the slsteam-moon-x64 engine (steamrt64).\n\n"
            "Click “Install engine” to copy it into ~/.local/share/SLSsteam, "
            "then launch again."
        ),
        "engine_install": "Install engine",
        "engine_installing": "Installing engine…",
        "engine_installed": "64-bit engine installed.",
        "engine_failed": "Engine installation failed.",
        "steam_version": "64-bit Steam client (steamrt64)\nEngine: slsteam-moon-x64",
        "dlc_loaded": "{0} DLC found, {1} added.",
        "dlc_none": "No DLC found for this game.",
        "select_game_for_dlc": "Select a game in the list.",
        "confirm_delete_profile": "Delete profile “{0}”?",
        "profile_deleted": "Profile deleted.",
        "entries_added": "{0} entry(ies) added to profile.",
        "entries_skipped": " {0} skipped (limit {1}).",
        "fill_id_name": "Fill in the ID and name before adding.",
        "profile_full": "Profile is full (limit: {0}).",
        "profile_exists": "This profile already exists: {0}",
        "profile_name_required": "Enter a profile name.",
        "cannot_create_profile": "Cannot create the profile.",
        "cannot_delete_profile": "Cannot delete the last profile.",
        "invalid_steam_path": "Invalid Steam path.",
        "cannot_close_steam": "Cannot close Steam. Close it manually and try again.",
        "stealth_launch_failed": "Stealth launch failed.",
        "steam_restore_ok": "Engine removed and Steam restored.",
        "steam_restore_failed": "Restore failed: {0}",
        "confirm_steam_restore": (
            "Remove the 64-bit engine and Steam Lua?\n\n"
            "Steam will be stopped, the engine uninstalled and the Lua removed."
        ),
        "language": "Language",
        "already_running": "Stealth Lunix is already running.",
        "welcome_popup": (
            "Thank you for using {0}.\n\n"
            "This is only a game manager. The 64-bit engine is installed into "
            "~/.local/share/SLSsteam from the application."
        ),
        "update_available_linux": (
            "A new Stealth Lunix version is available: {0} "
            "(installed: {1}).\n\nOpen the releases page?"
        ),
        "profile_limit_reached": "\n\n{0} entry(ies) total - limit of {1} reached.",
        "create_profile_first": "Create a profile first.",
    },
}


def xtr(key: str, *args) -> str:
    lang = i18n.current_language()
    text = _EXTRA.get(lang, _EXTRA["fr"]).get(key, _EXTRA["fr"].get(key, key))
    return text.format(*args) if args else text


def run_gui() -> int:
    try:
        QtCore, QtGui, QtWidgets, qt6 = _load_qt()
    except ImportError as err:
        print("Interface graphique indisponible: %s" % err, file=sys.stderr)
        print("Utilisez les commandes CLI: python3 main.py status", file=sys.stderr)
        return 1

    from PyQt6.QtCore import Qt, QAbstractTableModel, QModelIndex, QSize, QEvent, QTimer, QThread, pyqtSignal
    from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence, QPainter, QPalette, QPixmap, QShortcut
    from PyQt6.QtWidgets import (
        QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout,
        QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QPushButton,
        QScrollArea, QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
        QSystemTrayIcon, QTableView, QToolButton, QVBoxLayout, QWidget,
    )

    class EditorTableModel(QAbstractTableModel):
        TYPES = ("Game", "DLC")
        ACTION_COLUMN = 3

        @classmethod
        def headers(cls):
            return [i18n.tr("editor_col_id"), i18n.tr("editor_col_name"),
                    i18n.tr("editor_col_type"), ""]

        @classmethod
        def type_placeholder(cls):
            return i18n.tr("editor_type_choose")

        @classmethod
        def field_placeholders(cls):
            return {0: i18n.tr("editor_ph_id"), 1: i18n.tr("editor_ph_name")}

        def __init__(self, rows=None, parent=None):
            super().__init__(parent)
            self.rows = rows or []

        def refresh_labels(self):
            self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self.columnCount() - 1)

        def rowCount(self, parent=QModelIndex()):
            return len(self.rows)

        def columnCount(self, parent=QModelIndex()):
            return 4

        def data(self, index, role=Qt.ItemDataRole.DisplayRole):
            if not index.isValid():
                return None
            if index.column() == self.ACTION_COLUMN:
                return None
            if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
                value = self.rows[index.row()][index.column()]
                if index.column() == 2 and role == Qt.ItemDataRole.DisplayRole:
                    return value if value in self.TYPES else self.type_placeholder()
                return value
            if index.column() == 2 and role == Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignCenter
            return None

        def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
            if not index.isValid() or role != Qt.ItemDataRole.EditRole:
                return False
            if index.column() == self.ACTION_COLUMN:
                return False
            value = str(value).strip()
            if index.column() == 2:
                if value == self.type_placeholder() or value not in self.TYPES:
                    value = ""
            self.rows[index.row()][index.column()] = value
            self.dataChanged.emit(index, index, [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole])
            return True

        def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
            if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
                return self.headers()[section]
            return None

        def flags(self, index):
            if not index.isValid():
                return Qt.ItemFlag.NoItemFlags
            if index.column() == self.ACTION_COLUMN:
                return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            return (Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsEditable)

        def add_row(self, app_id="", name="", app_type=""):
            row = len(self.rows)
            self.beginInsertRows(QModelIndex(), row, row)
            stored_type = app_type if app_type in self.TYPES else ""
            self.rows.append([app_id, name, stored_type])
            self.endInsertRows()

        def remove_rows(self, row_indices):
            for row in sorted(set(row_indices), reverse=True):
                if 0 <= row < len(self.rows):
                    self.beginRemoveRows(QModelIndex(), row, row)
                    del self.rows[row]
                    self.endRemoveRows()

    class EditorTableHeader(QHeaderView):
        add_row_clicked = pyqtSignal()
        ACTION_COLUMN = 3
        ADD_BTN_SIZE = 22

        def __init__(self, orientation, parent=None):
            super().__init__(orientation, parent)
            self.setSectionsClickable(False)
            self._add_btn = QToolButton(self)
            self._add_btn.setText("+")
            self._add_btn.setObjectName("editor_header_add_btn")
            self._add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._add_btn.setToolTip(i18n.tr("editor_add_row_tooltip"))
            self._add_btn.clicked.connect(self.add_row_clicked.emit)
            self.sectionResized.connect(self._reposition_add_btn)
            self.geometriesChanged.connect(self._reposition_add_btn)

        def showEvent(self, event):
            super().showEvent(event)
            self._reposition_add_btn()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._reposition_add_btn()

        def _reposition_add_btn(self, *_args):
            if self.count() <= self.ACTION_COLUMN:
                self._add_btn.hide()
                return
            x = self.sectionViewportPosition(self.ACTION_COLUMN)
            width = self.sectionSize(self.ACTION_COLUMN)
            size = self.ADD_BTN_SIZE
            y = max(0, (self.height() - size) // 2)
            self._add_btn.setFixedSize(size, size)
            self._add_btn.move(x + (width - size) // 2, y)
            self._add_btn.raise_()
            self._add_btn.show()

    class DeleteRowDelegate(QStyledItemDelegate):
        delete_clicked = pyqtSignal(int)

        def paint(self, painter, option, index):
            painter.save()
            if option.state & QStyle.StateFlag.State_MouseOver:
                painter.fillRect(option.rect, QColor(Colors.SURFACE_ELEVATED))
            painter.setPen(QColor(Colors.DANGER))
            font = painter.font()
            font.setPointSize(font.pointSize() + 2)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(option.rect, Qt.AlignmentFlag.AlignCenter, "×")
            painter.restore()

        def editorEvent(self, event, model, option, index):
            etype = event.type()
            if etype not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
                return False
            if event.button() != Qt.MouseButton.LeftButton:
                return False
            hit_rect = option.rect.adjusted(-4, -2, 4, 2)
            if not hit_rect.contains(event.pos()):
                return False
            if etype == QEvent.Type.MouseButtonRelease:
                self.delete_clicked.emit(index.row())
            return True

    class CellEditorDelegate(QStyledItemDelegate):
        def _placeholders(self):
            return EditorTableModel.field_placeholders()

        def _cell_text(self, index):
            value = str(index.data(Qt.ItemDataRole.EditRole) or "").strip()
            return value or self._placeholders().get(index.column(), "")

        def _is_placeholder(self, index):
            value = str(index.data(Qt.ItemDataRole.EditRole) or "").strip()
            return not value and index.column() in self._placeholders()

        def paint(self, painter, option, index):
            options = QStyleOptionViewItem(option)
            self.initStyleOption(options, index)
            options.text = self._cell_text(index)
            if self._is_placeholder(index):
                options.palette.setColor(QPalette.ColorRole.Text, QColor(Colors.TEXT_DIM))
            widget = option.widget
            if widget:
                widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, options, painter, widget)

        def createEditor(self, parent, option, index):
            editor = QLineEdit(parent)
            editor.setFrame(False)
            editor.setObjectName("editor_cell_input")
            placeholder = self._placeholders().get(index.column())
            if placeholder:
                editor.setPlaceholderText(placeholder)
            return editor

        def setEditorData(self, editor, index):
            value = index.data(Qt.ItemDataRole.EditRole)
            editor.setText(str(value) if value else "")

        def updateEditorGeometry(self, editor, option, index):
            editor.setGeometry(option.rect.adjusted(4, 3, -4, -3))

        def sizeHint(self, option, index):
            size = super().sizeHint(option, index)
            return QSize(size.width(), 36)

    class TypeDelegate(QStyledItemDelegate):
        TYPES = EditorTableModel.TYPES

        def _display_text(self, index):
            value = index.data(Qt.ItemDataRole.EditRole)
            return value if value in self.TYPES else EditorTableModel.type_placeholder()

        def paint(self, painter, option, index):
            options = QStyleOptionViewItem(option)
            self.initStyleOption(options, index)
            options.text = self._display_text(index)
            if options.text == EditorTableModel.type_placeholder():
                options.palette.setColor(QPalette.ColorRole.Text, QColor(Colors.TEXT_DIM))
            options.displayAlignment = Qt.AlignmentFlag.AlignCenter
            widget = option.widget
            if widget:
                widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, options, painter, widget)

        def createEditor(self, parent, option, index):
            editor = QComboBox(parent)
            editor.setObjectName("editor_cell_combo")
            editor.addItems(list(self.TYPES))
            current = index.data(Qt.ItemDataRole.EditRole)
            if current in self.TYPES:
                editor.setCurrentText(current)
            else:
                editor.setCurrentIndex(-1)
            QTimer.singleShot(0, editor.showPopup)
            return editor

        def setEditorData(self, editor, index):
            current = index.data(Qt.ItemDataRole.EditRole)
            if current in self.TYPES:
                editor.setCurrentText(current)
            else:
                editor.setCurrentIndex(-1)

        def setModelData(self, editor, model, index):
            text = editor.currentText()
            if text in self.TYPES:
                model.setData(index, text, Qt.ItemDataRole.EditRole)

        def updateEditorGeometry(self, editor, option, index):
            editor.setGeometry(option.rect.adjusted(4, 3, -4, -3))

        def sizeHint(self, option, index):
            return QSize(option.rect.width(), 36)

    class DlcThread(QThread):
        done = pyqtSignal(list, str)

        def __init__(self, appid, name):
            super().__init__()
            self.appid = appid
            self.name = name

        def run(self):
            try:
                dlcs = core.fetch_game_dlcs(self.appid, self.name, None)
                self.done.emit(dlcs, "")
            except Exception as err:  # noqa: BLE001 - reported to the UI
                self.done.emit([], str(err))

    class ReloadSteamProfilesThread(QThread):
        done = pyqtSignal(object)

        def __init__(self, steam_path, profile_name, manager):
            super().__init__()
            self.steam_path = steam_path
            self.profile_name = profile_name
            self.manager = manager

        def run(self):
            try:
                profile = self.manager.profiles.get(self.profile_name)
                if not profile:
                    self.done.emit("missing")
                    return
                self.done.emit(core.refresh_steam_launch_profiles(
                    self.manager, self.steam_path, profile))
            except Exception as err:  # noqa: BLE001 - reported to the UI
                self.done.emit(err)

    class SyncInstalledProfilesThread(QThread):
        done = pyqtSignal(object)

        def __init__(self, steam_path, manager):
            super().__init__()
            self.steam_path = steam_path
            self.manager = manager

        def run(self):
            try:
                self.done.emit(core.sync_installed_game_profiles(
                    self.manager, self.steam_path, load_dlc=True))
            except Exception as err:  # noqa: BLE001 - reported to the UI
                self.done.emit(err)

    class UpdateCheckThread(QThread):
        done = pyqtSignal(object)

        def run(self):
            import json
            import urllib.request
            try:
                url = "https://api.github.com/repos/T-RVSP/Stealth-Lunix/releases/latest"
                request = urllib.request.Request(url, headers={"User-Agent": core.APP_NAME})
                with urllib.request.urlopen(request, timeout=8) as response:
                    data = json.loads(response.read().decode("utf-8"))
                tag = str(data.get("tag_name") or data.get("name") or "").lstrip("v")
                if tag and core.version_tuple(tag) > core.version_tuple(core.CURRENT_VERSION):
                    self.done.emit((tag, str(data.get("html_url") or "")))
            except Exception:  # no network or repo without releases: silent
                pass

    class MainWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.cfg = core.Config.load()
            self.manager = core.ProfileManager()
            self.dlc_thread = None
            self.reload_thread = None
            self.sync_thread = None
            self._installed_signature = None
            self._installed_sync_pending = False
            self._installed_watch_timer = QTimer(self)
            self._installed_watch_timer.setInterval(4000)
            self._installed_watch_timer.timeout.connect(self._check_installed_changes)
            self.update_thread = None
            self._popup_ok = None
            self._popup_cancel = None
            self._in_tray = False
            self._tray_available = False
            self._overlay_widgets = []
            self._build_ui()
            self._setup_tray()
            self._connect()
            self._apply_language()
            self._apply_startup_profile()
            self._refresh_status()
            QTimer.singleShot(150, self._startup_dialogs)

        # ------------------------------------------------------------------
        # UI construction (same layout/object names as Stealth Luma Windows)
        # ------------------------------------------------------------------
        def _build_ui(self):
            self.setWindowTitle(core.APP_NAME)
            self.setWindowIcon(QIcon(_icon_path()))
            self.setMinimumSize(960, 640)
            self.resize(1180, 760)

            central = QWidget(self)
            central.setObjectName("centralwidget")
            self.setCentralWidget(central)
            root_layout = QVBoxLayout(central)
            root_layout.setContentsMargins(0, 0, 0, 0)
            root_layout.setSpacing(0)

            self.main_panel = QWidget(central)
            self.main_panel.setObjectName("main_panel")
            root_layout.addWidget(self.main_panel)
            panel_layout = QVBoxLayout(self.main_panel)
            panel_layout.setContentsMargins(20, 16, 20, 16)
            panel_layout.setSpacing(14)

            # Header
            header = QHBoxLayout()
            header.setSpacing(12)
            header.addStretch(1)
            self.label_main = QLabel(core.APP_NAME)
            self.label_main.setObjectName("label_main")
            header.addWidget(self.label_main, 0, Qt.AlignmentFlag.AlignCenter)
            header.addStretch(1)
            meta = QHBoxLayout()
            meta.setSpacing(8)
            meta.setContentsMargins(0, 0, 0, 0)
            self.author_label = QLabel("")
            self.author_label.setObjectName("author_label")
            self.version_label = QLabel("v%s" % core.CURRENT_VERSION)
            self.version_label.setObjectName("version_label")
            meta.addWidget(self.author_label)
            meta.addWidget(self.version_label)
            meta_widget = QWidget()
            meta_widget.setLayout(meta)
            header.addWidget(meta_widget, 0,
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
            panel_layout.addLayout(header)

            content = QHBoxLayout()
            content.setSpacing(16)

            # Left card: editor
            left_card = QFrame()
            left_card.setObjectName("card")
            left_layout = QVBoxLayout(left_card)
            left_layout.setContentsMargins(16, 16, 16, 12)
            left_layout.setSpacing(10)

            self.editor_label = QLabel("")
            self.editor_label.setObjectName("label_editor")
            left_layout.addWidget(self.editor_label)

            editor_toolbar = QHBoxLayout()
            editor_toolbar.setSpacing(8)
            self.add_to_profile = QPushButton("")
            self.add_to_profile.setObjectName("add_to_profile")
            self.add_to_profile.setCursor(Qt.CursorShape.PointingHandCursor)
            self.add_to_profile.setFixedSize(84, 30)
            editor_toolbar.addWidget(self.add_to_profile)
            editor_toolbar.addStretch(1)
            self.lang_fr_btn = QPushButton("FR")
            self.lang_fr_btn.setObjectName("lang_fr_btn")
            self.lang_fr_btn.setCheckable(True)
            self.lang_fr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.lang_fr_btn.setFixedSize(32, 32)
            self.lang_en_btn = QPushButton("EN")
            self.lang_en_btn.setObjectName("lang_en_btn")
            self.lang_en_btn.setCheckable(True)
            self.lang_en_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.lang_en_btn.setFixedSize(32, 32)
            self.settings_btn = QPushButton("")
            self.settings_btn.setObjectName("settings_btn")
            self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.settings_btn.setFixedSize(36, 36)
            self.settings_btn.setIcon(QIcon(_res_path("settings-icon.png")))
            self.settings_btn.setIconSize(QSize(26, 26))
            editor_toolbar.addWidget(self.lang_fr_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            editor_toolbar.addWidget(self.lang_en_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            editor_toolbar.addWidget(self.settings_btn, 0, Qt.AlignmentFlag.AlignVCenter)
            left_layout.addLayout(editor_toolbar)

            self.search_result = QTableView()
            self.search_result.setObjectName("editor_table")
            self.search_result.setFrameShape(QFrame.Shape.NoFrame)
            self.search_result.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
            self.search_result.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            self.search_result.setAlternatingRowColors(False)
            self.search_result.setWordWrap(False)
            self.search_result.setTextElideMode(Qt.TextElideMode.ElideRight)
            self.search_result.setShowGrid(True)
            self.search_result.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.search_result.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.search_result.setCornerButtonEnabled(False)
            self.search_result.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed)
            v_header = self.search_result.verticalHeader()
            v_header.setVisible(False)
            v_header.setDefaultSectionSize(36)
            v_header.setMinimumSectionSize(36)
            h_header = EditorTableHeader(Qt.Orientation.Horizontal, self.search_result)
            h_header.setObjectName("editor_table_header")
            self.search_result.setHorizontalHeader(h_header)
            h_header.add_row_clicked.connect(self.add_editor_row)
            h_header.setStretchLastSection(False)
            h_header.setMinimumHeight(32)
            h_header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            h_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            h_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            h_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
            h_header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
            self.search_result.setColumnWidth(0, 96)
            self.search_result.setColumnWidth(2, 76)
            self.search_result.setColumnWidth(3, 40)
            palette = self.search_result.palette()
            palette.setColor(QPalette.ColorRole.Base, QColor(Colors.INPUT_BG))
            palette.setColor(QPalette.ColorRole.AlternateBase, QColor(Colors.INPUT_BG))
            palette.setColor(QPalette.ColorRole.Text, QColor(Colors.TEXT))
            palette.setColor(QPalette.ColorRole.Highlight, QColor(Colors.INPUT_BG))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor(Colors.TEXT))
            self.search_result.setPalette(palette)
            self.editor_model = EditorTableModel()
            self.search_result.setModel(self.editor_model)
            self.cell_delegate = CellEditorDelegate(self.search_result)
            self.type_delegate = TypeDelegate(self.search_result)
            self.delete_delegate = DeleteRowDelegate(self.search_result)
            self.search_result.setItemDelegateForColumn(0, self.cell_delegate)
            self.search_result.setItemDelegateForColumn(1, self.cell_delegate)
            self.search_result.setItemDelegateForColumn(2, self.type_delegate)
            self.search_result.setItemDelegateForColumn(3, self.delete_delegate)
            self.delete_delegate.delete_clicked.connect(self.remove_editor_row)
            left_layout.addWidget(self.search_result, 1)
            content.addWidget(left_card, 1)

            # Right card: profile + games list
            right_card = QFrame()
            right_card.setObjectName("card")
            right_card.setFixedWidth(300)
            right_layout = QVBoxLayout(right_card)
            right_layout.setContentsMargins(16, 16, 16, 12)
            right_layout.setSpacing(10)

            self.label_profile = QLabel("")
            self.label_profile.setObjectName("label_profile")
            right_layout.addWidget(self.label_profile)
            self.profile_selector = QComboBox()
            self.profile_selector.setObjectName("profile_selector")
            self.profile_selector.setCursor(Qt.CursorShape.ArrowCursor)
            self.profile_selector.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.profile_selector.setFrame(False)
            right_layout.addWidget(self.profile_selector)

            profile_toolbar = QHBoxLayout()
            profile_toolbar.setSpacing(8)
            self.create_profile = QPushButton("")
            self.create_profile.setObjectName("create_profile")
            self.create_profile.setCursor(Qt.CursorShape.PointingHandCursor)
            self.delete_profile = QPushButton("")
            self.delete_profile.setObjectName("delete_profile")
            self.delete_profile.setCursor(Qt.CursorShape.PointingHandCursor)
            for btn in (self.create_profile, self.delete_profile):
                btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                btn.setMinimumHeight(32)
            profile_toolbar.addWidget(self.create_profile, 1)
            profile_toolbar.addWidget(self.delete_profile, 1)
            right_layout.addLayout(profile_toolbar)

            self.label_games_list = QLabel("")
            self.label_games_list.setObjectName("label_games_list")
            right_layout.addWidget(self.label_games_list)
            self.games_list = QListWidget()
            self.games_list.setObjectName("games_list")
            self.games_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            self.games_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.games_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            right_layout.addWidget(self.games_list, 1)

            self.load_installed_btn = QPushButton("")
            self.load_installed_btn.setObjectName("load_installed_btn")
            self.load_installed_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.load_installed_btn.setMinimumHeight(36)
            right_layout.addWidget(self.load_installed_btn)

            profile_actions = QHBoxLayout()
            profile_actions.setSpacing(8)
            self.run_GreenLuma_btn = QPushButton("")
            self.run_GreenLuma_btn.setObjectName("run_GreenLuma_btn")
            self.run_GreenLuma_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.remove_game = QPushButton("")
            self.remove_game.setObjectName("remove_game")
            self.remove_game.setCursor(Qt.CursorShape.PointingHandCursor)
            for btn in (self.run_GreenLuma_btn, self.remove_game):
                btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                btn.setMinimumHeight(36)
            profile_actions.addWidget(self.run_GreenLuma_btn, 1)
            profile_actions.addWidget(self.remove_game, 1)
            right_layout.addLayout(profile_actions)
            content.addWidget(right_card, 0)
            panel_layout.addLayout(content, 1)

            self._build_overlays(central)
            self._overlay_widgets = [
                self.profile_create_window, self.settings_window, self.generic_popup,
                self.closing_steam, self.engine_install_window,
            ]

        def _make_overlay(self, parent, min_w=420, max_w=640, min_h=0, max_h=0):
            panel = QWidget(parent)
            panel.setObjectName("overlay_panel")
            panel.hide()
            panel.setMinimumWidth(min_w)
            panel.setMaximumWidth(max_w)
            if min_h:
                panel.setMinimumHeight(min_h)
            if max_h:
                panel.setMaximumHeight(max_h)
            return panel

        def _build_overlays(self, central):
            # Profile create
            p = self._make_overlay(central)
            lay = QVBoxLayout(p)
            lay.setContentsMargins(24, 24, 24, 24)
            lay.setSpacing(14)
            self.label_profile_name = QLabel("")
            self.label_profile_name.setObjectName("label_profile_name")
            lay.addWidget(self.label_profile_name)
            self.profile_name = QLineEdit()
            self.profile_name.setMinimumHeight(36)
            lay.addWidget(self.profile_name)
            lay.addStretch(1)
            row = QHBoxLayout()
            row.setSpacing(12)
            self.create_profile_btn = QPushButton("")
            self.create_profile_btn.setObjectName("create_profile_btn")
            self.create_profile_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.cancel_profile_btn = QPushButton("")
            self.cancel_profile_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(self.create_profile_btn, 1)
            row.addWidget(self.cancel_profile_btn, 1)
            lay.addLayout(row)
            self.profile_create_window = p

            # Engine install overlay (same visual role as GreenLuma install overlay)
            p = self._make_overlay(central, 460, 560, 300, 520)
            lay = QVBoxLayout(p)
            lay.setContentsMargins(24, 24, 24, 24)
            lay.setSpacing(14)
            self.engine_install_title = QLabel("")
            self.engine_install_title.setObjectName("label_greenluma_install_title")
            lay.addWidget(self.engine_install_title)
            self.engine_install_text = QLabel("")
            self.engine_install_text.setObjectName("greenluma_install_text")
            self.engine_install_text.setWordWrap(True)
            self.engine_install_text.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            lay.addWidget(self.engine_install_text)
            self.engine_install_btn = QPushButton("")
            self.engine_install_btn.setObjectName("greenluma_install_download_btn")
            self.engine_install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            lay.addWidget(self.engine_install_btn)
            self.engine_install_status = QLabel("")
            self.engine_install_status.setObjectName("greenluma_install_status")
            self.engine_install_status.setWordWrap(True)
            lay.addWidget(self.engine_install_status)
            lay.addStretch(1)
            cancel_row = QHBoxLayout()
            cancel_row.addStretch(1)
            self.engine_install_cancel = QPushButton("")
            self.engine_install_cancel.setObjectName("greenluma_install_cancel_btn")
            self.engine_install_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
            cancel_row.addWidget(self.engine_install_cancel)
            lay.addLayout(cancel_row)
            self.engine_install_window = p

            # Settings
            p = self._make_overlay(central, 500, 540, 380, 520)
            lay = QVBoxLayout(p)
            lay.setContentsMargins(24, 20, 24, 16)
            lay.setSpacing(16)
            self.settings_label_main = QLabel("")
            self.settings_label_main.setObjectName("settings_label_main")
            self.settings_label_main.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(self.settings_label_main)

            paths = QFrame()
            paths.setObjectName("settings_section")
            pl = QVBoxLayout(paths)
            pl.setContentsMargins(14, 12, 14, 12)
            pl.setSpacing(10)
            self.settings_paths_title = QLabel("")
            self.settings_paths_title.setObjectName("settings_section_title")
            pl.addWidget(self.settings_paths_title)
            self.settings_label_steam = QLabel("")
            self.settings_label_steam.setObjectName("settings_label_steam")
            pl.addWidget(self.settings_label_steam)
            self.settings_steam_path = QLineEdit()
            self.settings_steam_path.setMinimumHeight(36)
            pl.addWidget(self.settings_steam_path)
            lay.addWidget(paths)

            steam_sec = QFrame()
            steam_sec.setObjectName("settings_section")
            sl = QVBoxLayout(steam_sec)
            sl.setContentsMargins(14, 12, 14, 12)
            sl.setSpacing(10)
            self.settings_steam_title = QLabel("")
            self.settings_steam_title.setObjectName("settings_section_title")
            sl.addWidget(self.settings_steam_title)
            self.settings_steam_version_label = QLabel("")
            self.settings_steam_version_label.setObjectName("settings_steam_version_label")
            sl.addWidget(self.settings_steam_version_label)
            self.settings_steam_restore_btn = QPushButton("")
            self.settings_steam_restore_btn.setObjectName("settings_steam_restore_btn")
            self.settings_steam_restore_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            sl.addWidget(self.settings_steam_restore_btn)
            lay.addWidget(steam_sec)

            app_sec = QFrame()
            app_sec.setObjectName("settings_section")
            al = QVBoxLayout(app_sec)
            al.setContentsMargins(14, 12, 14, 12)
            al.setSpacing(10)
            self.settings_app_title = QLabel("")
            self.settings_app_title.setObjectName("settings_section_title")
            al.addWidget(self.settings_app_title)
            self.update_checkbox = QPushButton("")
            self.update_checkbox.setObjectName("add_to_profile")
            self.update_checkbox.setCursor(Qt.CursorShape.PointingHandCursor)
            al.addWidget(self.update_checkbox)
            lay.addWidget(app_sec)
            lay.addStretch(1)
            footer = QHBoxLayout()
            footer.addStretch(1)
            self.settings_cancel_btn = QPushButton("")
            self.settings_cancel_btn.setObjectName("settings_cancel_btn")
            self.settings_cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            footer.addWidget(self.settings_cancel_btn)
            lay.addLayout(footer)
            self.settings_window = p

            # Generic popup
            p = self._make_overlay(central, 420, 560, 180, 360)
            lay = QVBoxLayout(p)
            lay.setContentsMargins(24, 24, 24, 24)
            lay.setSpacing(16)
            self.popup_text = QLabel("")
            self.popup_text.setObjectName("popup_text")
            self.popup_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.popup_text.setWordWrap(True)
            lay.addWidget(self.popup_text, 1)
            row = QHBoxLayout()
            row.setSpacing(12)
            self.popup_btn1 = QPushButton("")
            self.popup_btn1.setObjectName("popup_btn1")
            self.popup_btn1.setCursor(Qt.CursorShape.PointingHandCursor)
            self.popup_btn2 = QPushButton("")
            self.popup_btn2.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(self.popup_btn1, 1)
            row.addWidget(self.popup_btn2, 1)
            lay.addLayout(row)
            self.generic_popup = p

            # Closing Steam
            p = self._make_overlay(central, 420, 620, 181, 181)
            lay = QVBoxLayout(p)
            lay.setContentsMargins(32, 32, 32, 32)
            self.label_close_steam = QLabel("")
            self.label_close_steam.setObjectName("label_close_steam")
            self.label_close_steam.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(self.label_close_steam, 0, Qt.AlignmentFlag.AlignCenter)
            self.closing_steam = p

        # ------------------------------------------------------------------
        # Wiring
        # ------------------------------------------------------------------
        def _connect(self):
            self.profile_selector.currentIndexChanged.connect(self._on_profile_changed)
            self.create_profile.clicked.connect(self._show_create_profile)
            self.create_profile_btn.clicked.connect(self._create_profile)
            self.cancel_profile_btn.clicked.connect(lambda: self._hide_overlay(self.profile_create_window))
            self.delete_profile.clicked.connect(self._confirm_delete_profile)
            self.remove_game.clicked.connect(self._remove_selected)
            self.games_list.customContextMenuRequested.connect(self._show_games_list_menu)
            self.add_to_profile.clicked.connect(self._add_editor_to_profile)
            self.settings_btn.clicked.connect(self._toggle_settings)
            self.settings_cancel_btn.clicked.connect(self._cancel_settings)
            self.settings_steam_restore_btn.clicked.connect(self._confirm_restore)
            self.update_checkbox.clicked.connect(self._toggle_check_update)
            self.run_GreenLuma_btn.clicked.connect(self._launch)
            self.load_installed_btn.clicked.connect(self._load_selected_config)
            self.lang_fr_btn.clicked.connect(lambda: self._set_language("fr"))
            self.lang_en_btn.clicked.connect(lambda: self._set_language("en"))
            self.engine_install_btn.clicked.connect(self._install_engine)
            self.engine_install_cancel.clicked.connect(lambda: self._hide_overlay(self.engine_install_window))
            self.popup_btn1.clicked.connect(self._popup_ok_clicked)
            self.popup_btn2.clicked.connect(self._popup_cancel_clicked)
            del_editor = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.search_result)
            del_editor.activated.connect(self._remove_editor_rows)

        # ------------------------------------------------------------------
        # Tray
        # ------------------------------------------------------------------
        def _setup_tray(self):
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return
            icon = QIcon(_icon_path())
            if icon.isNull():
                return
            self.tray_icon = QSystemTrayIcon(icon, QApplication.instance())
            self.tray_icon.setToolTip(core.APP_NAME)
            self.tray_menu = QMenu()
            self.tray_menu.setObjectName("tray_menu")
            self.tray_menu.setStyleSheet(tray_menu_stylesheet())
            # Use plain QActions: KDE Plasma exports the tray menu over DBusMenu,
            # which cannot render embedded QWidgetAction buttons.
            self.tray_open_action = QAction(i18n.tr("tray_open"), self)
            self.tray_open_action.triggered.connect(self._show_from_tray)
            self.tray_close_action = QAction(i18n.tr("tray_close"), self)
            self.tray_close_action.triggered.connect(self._quit_application)
            self.tray_menu.addAction(self.tray_open_action)
            self.tray_menu.addAction(self.tray_close_action)
            self.tray_icon.setContextMenu(self.tray_menu)
            self.tray_icon.activated.connect(self._on_tray_activated)
            self.tray_icon.show()
            self._tray_available = True

        def _on_tray_activated(self, reason):
            if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
                self._show_from_tray()

        def _show_from_tray(self):
            self._in_tray = False
            self.showNormal()
            self.raise_()
            self.activateWindow()

        def _minimize_to_tray(self):
            if not self._tray_available:
                self.showMinimized()
                return
            for overlay in self._overlay_widgets:
                if not overlay.isHidden():
                    self._hide_overlay(overlay)
            self._in_tray = True
            self.hide()
            if self.tray_icon.supportsMessages():
                self.tray_icon.showMessage(
                    i18n.tr("tray_running"), i18n.tr("tray_minimized_body"),
                    QSystemTrayIcon.MessageIcon.Information, 5000)

        def _quit_application(self):
            cfg = core.Config.load()
            steam = cfg.steam_path
            try:
                if core.session_active() and core.is_valid_steam_path(steam):
                    # Windows Stealth Luma restores Steam on quit: stop the
                    # stealth session, remove the Lua and relaunch Steam normally.
                    was_running = core.is_steam_running(steam)
                    if was_running:
                        core.stop_steam(steam)
                    core.cleanup_session(steam)
                    if was_running:
                        core.launch_steam_normal(steam)
                elif core.is_valid_steam_path(steam) and not core.is_steam_running(steam):
                    core.cleanup_session(steam)
            except Exception:  # noqa: BLE001 - best effort cleanup on quit
                logging.exception("quit cleanup")
            if getattr(self, "tray_icon", None):
                self.tray_icon.hide()
            QApplication.instance().quit()

        def closeEvent(self, event):
            self._quit_application()
            event.accept()

        def changeEvent(self, event):
            if (event.type() == QEvent.Type.WindowStateChange
                    and self.windowState() & Qt.WindowState.WindowMinimized
                    and not self._in_tray):
                self.setWindowState(Qt.WindowState.WindowNoState)
                self._minimize_to_tray()
                return
            super().changeEvent(event)

        # ------------------------------------------------------------------
        # Language / texts
        # ------------------------------------------------------------------
        def _apply_language(self):
            self.author_label.setText(i18n.tr("developed_by"))
            self.editor_label.setText(i18n.tr("editor_title"))
            self.label_profile.setText(i18n.tr("profile"))
            self.create_profile.setText(i18n.tr("create_profile"))
            self.create_profile.setToolTip(i18n.tr("create_profile_tooltip"))
            self.delete_profile.setText(i18n.tr("delete_profile"))
            self.delete_profile.setToolTip(i18n.tr("delete_profile_tooltip"))
            self.add_to_profile.setText(i18n.tr("add"))
            self.remove_game.setText(i18n.tr("remove"))
            self.run_GreenLuma_btn.setText(i18n.tr("launch"))
            self.load_installed_btn.setText(i18n.tr("load"))
            self.load_installed_btn.setToolTip(i18n.tr("load_tooltip_default"))
            self.label_games_list.setText(i18n.tr("active_games"))
            self.label_profile_name.setText(i18n.tr("installed_game"))
            self.profile_name.setPlaceholderText(i18n.tr("profile_name_ph"))
            self.create_profile_btn.setText(i18n.tr("create_profile_btn"))
            self.cancel_profile_btn.setText(i18n.tr("cancel"))
            self.popup_btn1.setText(i18n.tr("ok"))
            self.popup_btn2.setText(i18n.tr("cancel"))
            self.label_close_steam.setText(i18n.tr("closing_steam"))
            self.settings_label_main.setText(i18n.tr("settings"))
            self.settings_paths_title.setText(i18n.tr("settings_paths"))
            self.settings_label_steam.setText(i18n.tr("steam_path"))
            self.settings_steam_path.setPlaceholderText(i18n.tr("steam_folder_ph"))
            self.settings_steam_title.setText(i18n.tr("settings_steam_version"))
            self.settings_app_title.setText(i18n.tr("settings_app"))
            self.settings_cancel_btn.setText(i18n.tr("cancel"))
            self.settings_steam_restore_btn.setText(i18n.tr("restore"))
            self.settings_steam_version_label.setText(xtr("steam_version"))
            self.engine_install_title.setText(xtr("engine_title"))
            self.engine_install_text.setText(xtr("engine_text"))
            self.engine_install_btn.setText(xtr("engine_install"))
            self.engine_install_cancel.setText(i18n.tr("cancel"))
            self._refresh_update_checkbox_text()
            self._refresh_editor_labels()
            if hasattr(self, "tray_open_action"):
                self.tray_open_action.setText(i18n.tr("tray_open"))
                self.tray_close_action.setText(i18n.tr("tray_close"))
            self.lang_fr_btn.setChecked(i18n.current_language() == "fr")
            self.lang_en_btn.setChecked(i18n.current_language() == "en")
            profile = self._current_profile()
            if profile:
                self._show_profile_games(profile)

        def _refresh_update_checkbox_text(self):
            cfg = core.Config.load()
            mark = "✓ " if cfg.check_update else ""
            self.update_checkbox.setText(mark + i18n.tr("check_updates"))

        def _toggle_check_update(self):
            cfg = core.Config.load()
            cfg.check_update = not cfg.check_update
            cfg.save()
            self._refresh_update_checkbox_text()

        def _refresh_editor_labels(self):
            header = self.search_result.horizontalHeader()
            if isinstance(header, EditorTableHeader):
                header._add_btn.setToolTip(i18n.tr("editor_add_row_tooltip"))
            self.editor_model.refresh_labels()
            self.search_result.viewport().update()

        def _set_language(self, language):
            cfg = core.Config.load()
            cfg.language = i18n.normalize_language(language)
            cfg.save()
            self._apply_language()

        # ------------------------------------------------------------------
        # Overlays
        # ------------------------------------------------------------------
        def _position_overlay(self, panel):
            cw = self.centralWidget()
            panel.adjustSize()
            max_w = panel.maximumWidth() if panel.maximumWidth() > 0 else 540
            min_w = panel.minimumWidth() if panel.minimumWidth() > 0 else 420
            max_h = min(panel.maximumHeight() if panel.maximumHeight() > 0 else 680,
                        cw.height() - 40)
            min_h = panel.minimumHeight() if panel.minimumHeight() > 0 else 160
            w = min(max(panel.sizeHint().width(), min_w), max_w)
            h = min(max(panel.sizeHint().height(), min_h), max_h)
            panel.resize(w, h)
            panel.move(max(0, (cw.width() - w) // 2), max(0, (cw.height() - h) // 2))

        def _show_overlay(self, panel):
            self._position_overlay(panel)
            panel.show()
            panel.raise_()
            self.main_panel.setEnabled(False)

        def _hide_overlay(self, panel):
            panel.hide()
            self.main_panel.setEnabled(True)
            self.main_panel.raise_()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            for overlay in self._overlay_widgets:
                if not overlay.isHidden():
                    self._position_overlay(overlay)

        def show_popup(self, message, ok_callback=None, cx_callback=None):
            self._popup_ok = ok_callback
            self._popup_cancel = cx_callback
            self.popup_text.setText(message)
            self.popup_btn1.setText(i18n.tr("ok"))
            self.popup_btn2.setText(i18n.tr("cancel"))
            self.popup_btn2.setVisible(cx_callback is not None)
            self._show_overlay(self.generic_popup)

        def _popup_ok_clicked(self):
            cb = self._popup_ok
            self._popup_ok = None
            self._popup_cancel = None
            self._hide_overlay(self.generic_popup)
            if cb:
                cb()

        def _popup_cancel_clicked(self):
            cb = self._popup_cancel
            self._popup_ok = None
            self._popup_cancel = None
            self._hide_overlay(self.generic_popup)
            if cb:
                cb()

        # ------------------------------------------------------------------
        # Profiles
        # ------------------------------------------------------------------
        def _current_profile_name(self):
            return self.profile_selector.currentText()

        def _current_profile(self):
            return self.manager.get(self._current_profile_name())

        def _apply_startup_profile(self):
            cfg = core.Config.load()
            if core.is_valid_steam_path(self.cfg.steam_path):
                try:
                    synced, renamed = core.sync_profiles_from_steam(
                        self.manager, self.cfg.steam_path, cfg.last_profile)
                    if synced:
                        if cfg.last_profile in renamed:
                            cfg.last_profile = renamed[cfg.last_profile]
                            cfg.save()
                    core.ensure_steam_profile_links(self.manager, self.cfg.steam_path)
                except Exception:  # noqa: BLE001 - account sync is best effort
                    logging.exception("sync steam profiles")
            default_name = core.get_default_steam_profile_name(
                self.manager, self.cfg.steam_path)
            preferred = default_name or cfg.last_profile
            self._refresh_profile_selector(preferred=preferred)
            profile = self._current_profile()
            if profile:
                self._show_profile_games(profile)
                cfg.last_profile = profile.name
                cfg.save()
            self._start_installed_sync()
            self._installed_signature = self._installed_signature_now()
            self._installed_watch_timer.start()

        def _installed_signature_now(self):
            if not core.is_valid_steam_path(self.cfg.steam_path):
                return ()
            entries = []
            for folder in core.get_library_folders(self.cfg.steam_path):
                try:
                    names = os.listdir(folder)
                except OSError:
                    continue
                for name in names:
                    if not (name.startswith("appmanifest_") and name.endswith(".acf")):
                        continue
                    path = os.path.realpath(os.path.join(folder, name))
                    try:
                        stat = os.stat(path)
                    except OSError:
                        continue
                    entries.append((path, stat.st_mtime_ns, stat.st_size))
            entries.sort()
            return tuple(entries)

        def _check_installed_changes(self):
            signature = self._installed_signature_now()
            if signature == self._installed_signature:
                return
            self._installed_signature = signature
            self._start_installed_sync()

        def _refresh_profile_selector(self, preferred=None):
            current = preferred or self._current_profile_name() or self.cfg.last_profile
            self.profile_selector.blockSignals(True)
            self.profile_selector.clear()
            names = core.get_ordered_profile_names(self.manager, self.cfg.steam_path)
            self.profile_selector.addItems(names)
            if current in names:
                self.profile_selector.setCurrentText(current)
            elif names:
                self.profile_selector.setCurrentIndex(0)
            self.profile_selector.blockSignals(False)

        def _start_installed_sync(self):
            if not core.is_valid_steam_path(self.cfg.steam_path):
                return
            if self.sync_thread is not None and self.sync_thread.isRunning():
                self._installed_sync_pending = True
                return
            self.sync_thread = SyncInstalledProfilesThread(self.cfg.steam_path, self.manager)
            self.sync_thread.done.connect(self._on_installed_synced)
            self.sync_thread.start()

        def _on_installed_synced(self, result):
            if isinstance(result, Exception):
                logging.warning("sync installed profiles: %s", result)
            else:
                created = result.get("created", []) if isinstance(result, dict) else []
                removed = result.get("removed", []) if isinstance(result, dict) else []
                links_changed = core.ensure_steam_profile_links(self.manager, self.cfg.steam_path)
                if created or removed or links_changed:
                    current = self._current_profile_name()
                    if current in removed:
                        fallback = core.get_default_steam_profile_name(self.manager, self.cfg.steam_path)
                        names = core.get_ordered_profile_names(self.manager, self.cfg.steam_path)
                        current = fallback if fallback in self.manager.profiles else (names[0] if names else "")
                    self._refresh_profile_selector(preferred=current)
                    profile = self._current_profile()
                    if profile:
                        self._show_profile_games(profile)
            if self._installed_sync_pending:
                self._installed_sync_pending = False
                QTimer.singleShot(0, self._start_installed_sync)

        def _on_profile_changed(self, _index):
            name = self._current_profile_name()
            cfg = core.Config.load()
            cfg.last_profile = name
            cfg.save()
            profile = self._current_profile()
            if profile:
                self._show_profile_games(profile)

        def _parse_linked_profile_name(self, text):
            text = text.strip()
            if text.endswith(")") and " (" in text:
                return text.rsplit(" (", 1)[0]
            return text

        def _update_profile_toolbar(self, profile):
            self.delete_profile.setVisible(core.can_delete_profile(profile, self.cfg.steam_path))
            if core.is_steam_account_profile(profile):
                self.load_installed_btn.setToolTip(i18n.tr("load_tooltip_steam"))
            else:
                self.load_installed_btn.setToolTip(i18n.tr("load_tooltip_default"))

        def _show_profile_games(self, profile):
            self.games_list.clear()
            self._update_profile_toolbar(profile)
            if not profile:
                self.label_games_list.setText(i18n.tr("active_games"))
                return
            if core.is_steam_account_profile(profile):
                linked = list(profile.linked_game_profiles)
                launch_games = core.merge_linked_profile_games(profile, self.manager)
                count = len(launch_games)
                for linked_name in linked:
                    child = self.manager.profiles.get(linked_name)
                    if not child:
                        continue
                    main_game = core.get_profile_main_game(child, self.cfg.steam_path)
                    appid = main_game.id if main_game else str(child.source_app_id or "")
                    entry = QListWidgetItem("%s (%d)" % (linked_name, len(child.games)))
                    if appid:
                        entry.setData(Qt.ItemDataRole.UserRole, str(appid))
                        entry.setData(Qt.ItemDataRole.UserRole + 1, "Game")
                    self._apply_onlinefix_marker(entry)
                    self.games_list.addItem(entry)
                if self.games_list.count() > 0:
                    self.games_list.setCurrentRow(0)
                if count > core.APPLIST_MAX_ENTRIES:
                    suffix = i18n.tr("active_games_over_limit", core.APPLIST_MAX_ENTRIES)
                elif count == core.APPLIST_MAX_ENTRIES:
                    suffix = i18n.tr("active_games_at_limit", core.APPLIST_MAX_ENTRIES)
                else:
                    suffix = i18n.tr("active_games_count", count, core.APPLIST_MAX_ENTRIES)
                self.label_games_list.setText(i18n.tr("steam_launch_profiles") + suffix)
                return
            for game in profile.games:
                label = game.name
                if game.type == "DLC":
                    label += i18n.tr("dlc_suffix")
                entry = QListWidgetItem(label)
                entry.setData(Qt.ItemDataRole.UserRole, str(game.id))
                entry.setData(Qt.ItemDataRole.UserRole + 1, game.type)
                self._apply_onlinefix_marker(entry)
                self.games_list.addItem(entry)
            count = len(profile.games)
            if count > core.APPLIST_MAX_ENTRIES:
                suffix = i18n.tr("active_games_over_limit", core.APPLIST_MAX_ENTRIES)
            elif count == core.APPLIST_MAX_ENTRIES:
                suffix = i18n.tr("active_games_at_limit", core.APPLIST_MAX_ENTRIES)
            else:
                suffix = i18n.tr("active_games_count", count, core.APPLIST_MAX_ENTRIES)
            self.label_games_list.setText(i18n.tr("active_games") + suffix)
            main_game = core.get_profile_main_game(profile, self.cfg.steam_path)
            if main_game:
                for index in range(self.games_list.count()):
                    item = self.games_list.item(index)
                    label = item.text().replace(i18n.tr("dlc_suffix"), "")
                    if label == main_game.name and i18n.tr("dlc_suffix") not in item.text():
                        self.games_list.setCurrentRow(index)
                        break

        def _onlinefix_badge_icon(self):
            if not hasattr(self, "_onlinefix_icon_cache"):
                pixmap = QPixmap(14, 14)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(QColor("#0c1017"))
                painter.setBrush(QColor(Colors.ACCENT))
                painter.drawEllipse(1, 1, 12, 12)
                painter.end()
                self._onlinefix_icon_cache = QIcon(pixmap)
            return self._onlinefix_icon_cache

        def _apply_onlinefix_marker(self, entry):
            appid = entry.data(Qt.ItemDataRole.UserRole)
            is_game = entry.data(Qt.ItemDataRole.UserRole + 1) == "Game"
            font = entry.font()
            if is_game and appid and core.is_onlinefix_enabled(appid):
                entry.setIcon(self._onlinefix_badge_icon())
                entry.setData(Qt.ItemDataRole.ForegroundRole, QColor(Colors.ACCENT))
                font.setBold(True)
                entry.setFont(font)
                entry.setToolTip(i18n.tr("onlinefix_badge_tooltip"))
                return
            entry.setIcon(QIcon())
            entry.setData(Qt.ItemDataRole.ForegroundRole, None)
            font.setBold(False)
            entry.setFont(font)
            entry.setToolTip("")

        def _show_games_list_menu(self, pos):
            entry = self.games_list.itemAt(pos)
            if entry is None:
                return
            appid = entry.data(Qt.ItemDataRole.UserRole)
            if not appid or entry.data(Qt.ItemDataRole.UserRole + 1) != "Game":
                return
            enabled = core.is_onlinefix_enabled(appid)
            menu = QMenu(self.games_list)
            action = menu.addAction(
                i18n.tr("onlinefix_disable" if enabled else "onlinefix_enable"))
            global_pos = self.games_list.viewport().mapToGlobal(pos)
            if menu.exec(global_pos) != action:
                return
            core.set_onlinefix_enabled(appid, not enabled)
            self._apply_onlinefix_marker(entry)
            cfg = core.Config.load()
            if cfg.steam_path and core.is_valid_steam_path(cfg.steam_path):
                if not core.sync_onlinefix_launch_options(cfg.steam_path):
                    logging.warning("Option -onlinefix non appliquee maintenant dans localconfig.vdf")

        def _sync_lua(self, profile):
            cfg = core.Config.load()
            if cfg.steam_path and core.is_valid_steam_path(cfg.steam_path):
                try:
                    games = core.get_launch_games_for_profile(profile, self.manager)
                    core.write_lua(games, cfg.steam_path, profile.name)
                except (OSError, RuntimeError) as err:
                    logging.warning("Lua non ecrit: %s", err)

        def _show_create_profile(self):
            self.profile_name.clear()
            self._refresh_editor_labels()
            self._show_overlay(self.profile_create_window)
            self.profile_name.setFocus()

        def _create_profile(self):
            name = self.profile_name.text().strip()
            if not name:
                self.show_popup(xtr("profile_name_required"))
                return
            if name in self.manager.profiles or core.find_game_profile(
                    self.manager, core.Game("", name, "Game")):
                self.show_popup(i18n.tr("profile_exists", name))
                return
            profile = self.manager.create_profile(name)
            if not profile:
                self.show_popup(xtr("cannot_create_profile"))
                return
            self.cfg = core.Config.load()
            self.cfg.last_profile = name
            self.cfg.save()
            self._hide_overlay(self.profile_create_window)
            core.ensure_steam_profile_links(self.manager, self.cfg.steam_path)
            self._refresh_profile_selector(preferred=name)
            self._show_profile_games(profile)

        def _confirm_delete_profile(self):
            name = self._current_profile_name()
            if not name or name not in self.manager.profiles:
                return
            profile = self.manager.profiles[name]
            if core.is_steam_account_profile(profile):
                self.show_popup(i18n.tr("steam_profile_no_delete"))
                return
            if core.is_installed_game_profile(profile, self.cfg.steam_path):
                return
            self.show_popup(i18n.tr("confirm_delete_profile", name),
                            lambda: self._delete_profile(name))

        def _delete_profile(self, name):
            profile = self.manager.profiles.get(name)
            if not profile or not core.can_delete_profile(profile, self.cfg.steam_path):
                return
            self.manager.delete(name)
            core.remove_game_profile_from_steam_links(self.manager, name)
            names = core.get_ordered_profile_names(self.manager, self.cfg.steam_path)
            self.cfg = core.Config.load()
            if self.cfg.last_profile == name or self.cfg.last_profile not in self.manager.profiles:
                self.cfg.last_profile = names[0] if names else ""
                self.cfg.save()
            self._refresh_profile_selector(preferred=self.cfg.last_profile)
            self._show_profile_games(self._current_profile())

        def _remove_selected(self):
            profile = self._current_profile()
            if not profile:
                return
            if core.is_steam_account_profile(profile):
                items = self.games_list.selectedItems()
                excluded = False
                for item in items:
                    linked_name = self._parse_linked_profile_name(item.text())
                    if linked_name in profile.linked_game_profiles:
                        core.exclude_game_profile_from_steam(profile, linked_name)
                        excluded = True
                if excluded:
                    profile.export()
                    self._show_profile_games(profile)
                    self._sync_lua(profile)
                return
            rows = sorted({i.row() for i in self.games_list.selectedIndexes()}, reverse=True)
            removed = False
            for row in rows:
                if 0 <= row < len(profile.games):
                    profile.remove_game(profile.games[row].id)
                    removed = True
            if removed:
                profile.export()
                self._show_profile_games(profile)
                self._sync_lua(profile)

        def _load_selected_config(self):
            profile = self._current_profile()
            if not profile:
                return
            if not core.is_valid_steam_path(self.cfg.steam_path):
                self.show_popup(i18n.tr("invalid_steam_path"))
                return
            if core.is_steam_account_profile(profile):
                self._reload_steam_profiles(profile)
                return
            row = self.games_list.currentRow()
            if row < 0 or row >= len(profile.games):
                self.show_popup(xtr("select_game_for_dlc"))
                return
            game = profile.games[row]
            if game.type == "DLC":
                self.show_popup(i18n.tr("select_game_not_dlc"))
                return
            self.load_installed_btn.setEnabled(False)
            self.load_installed_btn.setText(i18n.tr("importing"))
            self.dlc_thread = DlcThread(game.id, game.name)
            self.dlc_thread.done.connect(self._on_dlc_loaded)
            self.dlc_thread.start()

        def _reload_steam_profiles(self, profile):
            if self.reload_thread is not None and self.reload_thread.isRunning():
                return
            self.load_installed_btn.setEnabled(False)
            self.load_installed_btn.setText(i18n.tr("importing"))
            self.label_games_list.setText(i18n.tr("steam_reloading"))
            self.reload_thread = ReloadSteamProfilesThread(
                self.cfg.steam_path, profile.name, self.manager)
            self.reload_thread.done.connect(self._on_steam_profiles_reloaded)
            self.reload_thread.start()

        def _on_steam_profiles_reloaded(self, result):
            self.load_installed_btn.setEnabled(True)
            self.load_installed_btn.setText(i18n.tr("load"))
            profile = self._current_profile()
            if isinstance(result, Exception):
                self.show_popup(i18n.tr("cannot_load_config", result))
                return
            if result == "missing" or not profile:
                return
            self._show_profile_games(profile)
            self._sync_lua(profile)
            total = len(core.merge_linked_profile_games(profile, self.manager))
            reloaded = int(result.get("reloaded", 0))
            errors = result.get("errors", [])
            message = i18n.tr("steam_reload_done", reloaded, total, core.APPLIST_MAX_ENTRIES)
            if errors:
                message += "\n\n" + i18n.tr("steam_reload_partial", len(errors), reloaded + len(errors))
            self.show_popup(message)

        def _on_dlc_loaded(self, dlcs, error):
            self.load_installed_btn.setEnabled(True)
            self.load_installed_btn.setText(i18n.tr("load"))
            profile = self._current_profile()
            if error:
                self.show_popup(i18n.tr("cannot_load_config", error))
                return
            if not profile:
                return
            if not dlcs:
                self.show_popup(xtr("dlc_none"))
                return
            added = 0
            for dlc in dlcs:
                if len(profile.games) >= core.APPLIST_MAX_ENTRIES:
                    break
                if profile.add_game(dlc):
                    added += 1
            profile.export()
            self._show_profile_games(profile)
            self._sync_lua(profile)
            self.show_popup(xtr("dlc_loaded", len(dlcs), added))

        # ------------------------------------------------------------------
        # Editor table
        # ------------------------------------------------------------------
        def add_editor_row(self):
            self.editor_model.add_row()
            self.search_result.selectRow(self.editor_model.rowCount() - 1)
            self.search_result.edit(
                self.editor_model.index(self.editor_model.rowCount() - 1, 0))

        def remove_editor_row(self, row):
            self.editor_model.remove_rows([row])

        def _remove_editor_rows(self):
            selection = self.search_result.selectionModel().selectedRows()
            if not selection:
                return
            rows = sorted({index.row() for index in selection}, reverse=True)
            self.editor_model.remove_rows(rows)

        def _add_editor_to_profile(self):
            profile = self._current_profile()
            if not profile:
                self.show_popup(xtr("create_profile_first"))
                return
            if core.is_steam_account_profile(profile):
                self.show_popup(i18n.tr("steam_profile_family_only"))
                return
            added = 0
            skipped = 0
            for row in self.editor_model.rows:
                app_id, name, app_type = row[0].strip(), row[1].strip(), row[2].strip()
                if not app_id or not name or not app_id.isdigit() or app_type not in ("Game", "DLC"):
                    skipped += 1
                    continue
                if len(profile.games) >= core.APPLIST_MAX_ENTRIES:
                    skipped += 1
                    continue
                if profile.add_game(core.Game(app_id, name, app_type)):
                    added += 1
            if not added:
                if len(profile.games) >= core.APPLIST_MAX_ENTRIES:
                    self.show_popup(xtr("profile_full", core.APPLIST_MAX_ENTRIES))
                else:
                    self.show_popup(xtr("fill_id_name"))
                return
            profile.export()
            self._show_profile_games(profile)
            self._sync_lua(profile)
            msg = xtr("entries_added", added)
            if skipped:
                msg += xtr("entries_skipped", skipped, core.APPLIST_MAX_ENTRIES)
            self.show_popup(msg)

        # ------------------------------------------------------------------
        # Settings / engine / launch
        # ------------------------------------------------------------------
        def _refresh_status(self):
            cfg = core.Config.load()
            self.settings_steam_path.setText(cfg.steam_path)
            self._refresh_update_checkbox_text()

        def _toggle_settings(self):
            if self.settings_window.isHidden():
                self._refresh_status()
                self._show_overlay(self.settings_window)
                return
            path = self.settings_steam_path.text().strip()
            if path:
                if not os.path.isdir(path) or not core.is_valid_steam_path(path):
                    self.show_popup(i18n.tr("steam_exe_not_found"))
                    return
                cfg = core.Config.load()
                cfg.steam_path = os.path.abspath(path)
                cfg.save()
                self.cfg = cfg
            self._hide_overlay(self.settings_window)

        def _cancel_settings(self):
            self._refresh_status()
            self._hide_overlay(self.settings_window)

        def _confirm_restore(self):
            self._hide_overlay(self.settings_window)
            self.show_popup(xtr("confirm_steam_restore"), self._do_restore, self._toggle_settings)

        def _do_restore(self):
            cfg = core.Config.load()
            if not cfg.steam_path:
                return
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                code = core.restore_steam(cfg.steam_path)
            except Exception as err:  # noqa: BLE001 - reported to the UI
                QApplication.restoreOverrideCursor()
                self.show_popup(xtr("steam_restore_failed", err))
                return
            QApplication.restoreOverrideCursor()
            if code == 0:
                self.show_popup(xtr("steam_restore_ok"))
            else:
                self.show_popup(xtr("steam_restore_failed", code))

        def _install_engine(self):
            cfg = core.Config.load()
            self.engine_install_btn.setEnabled(False)
            self.engine_install_status.setText(xtr("engine_installing"))
            QApplication.processEvents()
            try:
                code = core.install_engine(cfg.steam_path, on_output=logging.info)
            except Exception as err:  # noqa: BLE001 - reported to the UI
                code = -1
                logging.exception("engine install: %s", err)
            self.engine_install_btn.setEnabled(True)
            if code != 0:
                self.engine_install_status.setText(xtr("engine_failed"))
                return
            self.engine_install_status.setText(xtr("engine_installed"))
            self._hide_overlay(self.engine_install_window)
            self._launch()

        def _launch(self):
            cfg = core.Config.load()
            steam = cfg.steam_path
            if not steam or not core.is_valid_steam_path(steam):
                self.show_popup(xtr("invalid_steam_path"))
                return
            if not core.ensure_engine_installed(steam):
                self.engine_install_status.setText("")
                self.engine_install_btn.setEnabled(True)
                self._show_overlay(self.engine_install_window)
                return
            profile = self._current_profile()
            if not profile:
                self.show_popup(i18n.tr("no_steam_account"))
                return
            games = core.get_launch_games_for_profile(profile, self.manager)
            # A Steam account profile with no linked games still launches:
            # the 64-bit engine unlocks Steam Family sharing on its own.
            if not games and not core.is_steam_account_profile(profile):
                self.show_popup(i18n.tr("profile_no_entries"))
                return
            if len(games) > core.APPLIST_MAX_ENTRIES:
                self.show_popup(i18n.tr("profile_too_many_entries",
                                        len(games), core.APPLIST_MAX_ENTRIES))
                return
            if core.is_steam_running(steam):
                self._show_overlay(self.closing_steam)
                QApplication.processEvents()
                ok = core.stop_steam(steam)
                self._hide_overlay(self.closing_steam)
                if not ok:
                    self.show_popup(xtr("cannot_close_steam"))
                    return
            try:
                core.sync_onlinefix_launch_options(steam)
                core.write_lua(games, steam, profile.name)
                core.mark_session(steam)
                core.launch_steam(steam)
            except (OSError, RuntimeError) as err:
                logging.exception("launch: %s", err)
                self.show_popup(xtr("stealth_launch_failed"))
                return
            self._minimize_to_tray()

        # ------------------------------------------------------------------
        # Startup dialogs: Steam path, welcome, update check
        # ------------------------------------------------------------------
        def _startup_dialogs(self):
            cfg = core.Config.load()
            if not core.is_valid_steam_path(cfg.steam_path):
                self.show_popup(i18n.tr("steam_not_detected"), self._open_settings_for_path)
                return
            if not cfg.manager_msg:
                self.show_popup(xtr("welcome_popup", core.APP_NAME),
                                self._acknowledge_welcome, lambda: QApplication.quit())
                return
            self._maybe_check_updates()

        def _open_settings_for_path(self):
            if self.settings_window.isHidden():
                self._refresh_status()
                self._show_overlay(self.settings_window)

        def _acknowledge_welcome(self):
            cfg = core.Config.load()
            cfg.manager_msg = True
            cfg.save()
            self.cfg = cfg
            QTimer.singleShot(50, self._maybe_check_updates)

        def _maybe_check_updates(self):
            cfg = core.Config.load()
            if not cfg.check_update:
                return
            if self.update_thread is not None and self.update_thread.isRunning():
                return
            self.update_thread = UpdateCheckThread()
            self.update_thread.done.connect(self._on_update_checked)
            self.update_thread.start()

        def _on_update_checked(self, result):
            import webbrowser
            tag, url = result
            message = xtr("update_available_linux", tag, core.CURRENT_VERSION)
            self.show_popup(
                message,
                lambda: webbrowser.open(url) if url else None,
                lambda: None,
            )
            self.popup_btn1.setText(i18n.tr("update_download"))
            self.popup_btn2.setText(i18n.tr("update_later"))

    def _except_hook(type_, value, trace_back):
        logging.error("".join(traceback.format_exception(type_, value, trace_back)))
        QApplication.quit()

    sys.excepthook = _except_hook
    app = QApplication(sys.argv)
    app.setApplicationName("steamlunix")
    app.setApplicationDisplayName(core.APP_NAME)
    # Match the .desktop basename so KDE/Wayland links the window to the
    # launcher entry instead of creating a second taskbar entry at startup.
    app.setDesktopFileName("stealth-lunix")
    app.setQuitOnLastWindowClosed(False)
    os.makedirs(core.BASE_PATH, exist_ok=True)
    lock = QtCore.QLockFile(os.path.join(core.BASE_PATH, "stealthlunix.lock"))
    lock.setStaleLockTime(10000)
    if qt6:
        from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    else:
        from PyQt5.QtNetwork import QLocalServer, QLocalSocket
    server_name = "steamlunix-" + hashlib.sha256(
        os.path.realpath(core.BASE_PATH).encode("utf-8")).hexdigest()[:16]
    if not lock.tryLock(100):
        # Another instance owns the profile: ask it to show its window and
        # exit quietly instead of opening a second window or a dialog.
        socket = QLocalSocket()
        socket.connectToServer(server_name)
        if socket.waitForConnected(500):
            socket.write(b"show\n")
            socket.flush()
            socket.waitForBytesWritten(500)
            socket.disconnectFromServer()
        return 0
    local_server = QLocalServer()
    QLocalServer.removeServer(server_name)
    local_server.listen(server_name)
    apply_theme(app)
    startup_cfg = core.Config.load()
    if startup_cfg.steam_path:
        core.ensure_engine_installed(startup_cfg.steam_path)
    window = MainWindow()

    def _on_activate_request():
        while local_server.hasPendingConnections():
            connection = local_server.nextPendingConnection()
            if connection is None:
                continue
            connection.readAll()
            connection.disconnectFromServer()
            connection.deleteLater()
        window._show_from_tray()

    local_server.newConnection.connect(_on_activate_request)

    def _shutdown_server():
        local_server.close()
        QLocalServer.removeServer(server_name)

    app.aboutToQuit.connect(_shutdown_server)
    window.show()
    return app.exec()
