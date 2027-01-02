from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import shutil
import sys
import unicodedata
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QEvent, QPoint, QRect, QSize, QTimer, Qt
from PySide6.QtGui import QAction, QColor, QContextMenuEvent, QFont, QIcon, QImage, QKeySequence, QPainter, QPalette, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.database.repository import MediaRepository
from app.models.media import MediaItem
from app.omdb.client import OmdbClient, apply_omdb_result
from app.scanner.name_cleaner import is_video_file
from app.scanner.video_scanner import category_for_path, scan_videos
from app.tmdb.client import TmdbClient, apply_tmdb_result
from app.utils.paths import CACHE_DIR, DATA_DIR, POSTERS_DIR, ensure_data_dirs, resource_path
from app.utils.folder_metadata import folder_cover, read_folder_description, write_folder_cover, write_folder_description
from app.utils.player import PLAYER_LABELS, get_available_players, open_media
from app.utils.macos_quit import allow_system_shutdown
from app.utils.background import run_in_background
from app.utils.thumbnails import ThumbnailLoader
from app.utils.text_search import matches_search, search_words
from app.utils.safe_files import atomic_write, atomic_copy
from app.utils.cache_cleanup import unused_images, remove_unused_images
from app.utils import source_compare
from app.ui.source_compare_dialog import SourceCompareDialog, SourcePairDialog
from app.ui import remote_bindings
from app.ui.remote_bindings import RemoteBindings, RemoteCaptureDialog
from app.version import APP_VERSION


ASSETS_DIR = resource_path("assets")
LOGO_PATH = ASSETS_DIR / "popcornana.png"
STARTUP_IMAGE_PATH = LOGO_PATH
APP_ICON_PATH = STARTUP_IMAGE_PATH
CATEGORY_LABELS = {
    "auto": "Auto",
    "movie": "Film unique",
    "movie_folder": "Dossier de films",
    "tv": "Série",
    "series_folder": "Dossier de séries",
    "ignore": "Ignorer",
}
CATEGORY_VALUES = {label: value for value, label in CATEGORY_LABELS.items()}
SCROLL_SPEED_MIN = 1
SCROLL_SPEED_MAX = 10
SCROLL_SPEED_DEFAULT = 3

THEMES = {
    "[Sombre] Midnight Garage": dict(
        BG="#151515", PANEL="#1F1F1F", FIELD="#2A2A2A",
        FG="#EAEAEA", FIELD_FG="#F0F0F0", ACCENT="#FF9800"
    ),
    "[Sombre] AIR-KLM Night flight": dict(
        BG="#0B1E2D", PANEL="#102A3D", FIELD="#16384F",
        FG="#EAF6FF", FIELD_FG="#FFFFFF", ACCENT="#00A1DE"
    ),
    "[Sombre] Café Serré": dict(
        BG="#1B120C", PANEL="#2A1C14", FIELD="#3A281D",
        FG="#F2E6D8", FIELD_FG="#FFF4E6", ACCENT="#C28E5C"
    ),
    "[Sombre] Matrix Déjà Vu": dict(
        BG="#000A00", PANEL="#001F00", FIELD="#003300",
        FG="#00FF66", FIELD_FG="#66FF99", ACCENT="#00FF00"
    ),
    "[Sombre] Miami Vice 1987": dict(
        BG="#14002E", PANEL="#2B0057", FIELD="#004D4D",
        FG="#FFF0FF", FIELD_FG="#FFFFFF", ACCENT="#00FFD5"
    ),
    "[Sombre] Cyber Licorne": dict(
        BG="#1A0026", PANEL="#2E004F", FIELD="#3D0066",
        FG="#F6E7FF", FIELD_FG="#FFFFFF", ACCENT="#FF2CF7"
    ),
    "[Clair] AIR-KLM Day flight": dict(
        BG="#EAF6FF", PANEL="#D6EEF9", FIELD="#FFFFFF",
        FG="#0B2A3F", FIELD_FG="#0B2A3F", ACCENT="#00A1DE"
    ),
    "[Clair] Matin Brumeux": dict(
        BG="#E6E7E8", PANEL="#D4D7DB", FIELD="#FFFFFF",
        FG="#1E1F22", FIELD_FG="#1E1F22", ACCENT="#6B7C93"
    ),
    "[Clair] Latte Vanille": dict(
        BG="#FAF6F1", PANEL="#EFE6DC", FIELD="#FFFFFF",
        FG="#3D2E22", FIELD_FG="#3D2E22", ACCENT="#D8B892"
    ),
    "[Clair] Miellerie La Divette": dict(
        BG="#E6B65C", PANEL="#F5E6CC", FIELD="#FFFFFF",
        FG="#50371A", FIELD_FG="#50371A", ACCENT="#F2B705"
    ),
    "[Pouêt] Chewing-gum Océan": dict(
        BG="#00A6C8", PANEL="#0083A1", FIELD="#00C7B7",
        FG="#082026", FIELD_FG="#082026", ACCENT="#FF4FD8"
    ),
    "[Pouêt] Pamplemousse": dict(
        BG="#FF4A1C", PANEL="#E63B10", FIELD="#FF7A00",
        FG="#1A0B00", FIELD_FG="#1A0B00", ACCENT="#00E5FF"
    ),
    "[Pouêt] Raisin Toxique": dict(
        BG="#7A00FF", PANEL="#5B00C9", FIELD="#B000FF",
        FG="#0F001A", FIELD_FG="#0F001A", ACCENT="#39FF14"
    ),
    "[Pouêt] Citron qui pique": dict(
        BG="#FFF200", PANEL="#E6D800", FIELD="#FFF7A6",
        FG="#1A1A00", FIELD_FG="#1A1A00", ACCENT="#0066FF"
    ),
    "[Pouêt] Barbie Apocalypse": dict(
        BG="#FF1493", PANEL="#004D40", FIELD="#1B5E20",
        FG="#E8FFF8", FIELD_FG="#FFFFFF", ACCENT="#FFEB3B"
    ),
    "[Pouêt] Compagnie Créole": dict(
        BG="#8B3A1A", PANEL="#F2C94C", FIELD="#FFFFFF",
        FG="#5A2E0C", FIELD_FG="#5A2E0C", ACCENT="#8B3A1A"
    ),
}
DEFAULT_THEME = "[Sombre] Midnight Garage"
PORTABLE_INFO_FILENAME = "Popinfo.txt"
PORTABLE_COVER_STEM = "cover"
PORTABLE_COVER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SOURCE_MARKER_FILENAME = ".popcornana-source"
HARMONISATION_JOURNAL_FILENAME = "harmonisations.json"
METADATA_FORMAT_VERSION = 1
# Touches de validation (clavier, pavé numérique, bouton OK des télécommandes).
VALIDATE_KEYS = (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Select)
BACK_KEYS = (Qt.Key_Back, Qt.Key_Escape, Qt.Key_Backspace)


@dataclass
class LibraryEntry:
    kind: str
    title: str
    items: list[MediaItem]
    folder_path: str | None = None
    folder_description: str = ""
    folder_poster: str | None = None


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        ensure_data_dirs()
        self.repository = MediaRepository()
        self.tmdb = TmdbClient()
        self.omdb = OmdbClient()
        self.items: list[MediaItem] = []
        self.source_roots: list[Path] = []
        self.folder_categories: dict[str, str] = {}
        self.folder_posters: dict[str, str] = {}
        self.current_item: MediaItem | None = None
        self.entries: list[LibraryEntry] = []
        self.current_entry: LibraryEntry | None = None
        self.current_series_title: str | None = None
        self.current_movie_folder_path: str | None = None
        self.library_zoom = 100
        self._scanning = False
        self._search_before_folder = ""
        self._maximized_before_fullscreen = False
        self.remote = RemoteBindings({
            "menu": self.open_current_context_menu,
            "home": self.go_library_home,
            "zoom_in": lambda: self.change_library_zoom(10),
            "zoom_out": lambda: self.change_library_zoom(-10),
            "fullscreen": self.toggle_fullscreen,
        }, self)
        self.remote.load(self.repository.get_setting(remote_bindings.SETTING_KEY))
        self.remote_labels: dict[str, QLabel] = {}

        self.setWindowTitle(f"Popcornana {APP_VERSION}")
        if APP_ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(APP_ICON_PATH)))
        self.resize(1180, 760)
        self._build_ui()
        self._load_saved_state()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self.remote)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._refresh_grid_layout)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_grid_layout()

    def _build_ui(self) -> None:
        def scrollable_panel(content: QWidget) -> QScrollArea:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            scroll.setWidget(content)
            return scroll

        page = QWidget()
        page.setObjectName("page")
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(18, 16, 18, 12)
        page_layout.setSpacing(12)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("mainTabs")
        fullscreen_shortcut = QShortcut(QKeySequence("F11"), self)
        fullscreen_shortcut.activated.connect(self.toggle_fullscreen)

        self.search_field = QLineEdit()
        self.search_field.setObjectName("librarySearch")
        self.search_field.setPlaceholderText("Rechercher un titre…")
        self.search_clear_action = self.search_field.addAction(QIcon(), QLineEdit.TrailingPosition)
        self.search_clear_action.setToolTip("Effacer la recherche")
        self.search_clear_action.setVisible(False)
        self.search_clear_action.triggered.connect(self.search_field.clear)
        self.search_field.textChanged.connect(lambda text: self.search_clear_action.setVisible(bool(text)))
        self.search_field.setFixedWidth(280)
        self.search_field.setToolTip("Ctrl+F : rechercher ; Entrée : aller aux résultats ; Échap : effacer")
        self.search_field.textChanged.connect(self.apply_library_search)
        self.search_field.installEventFilter(self)

        self.grid = QListWidget()
        self.grid.setObjectName("libraryGrid")
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setIconSize(QSize(144, 216))
        self.grid.setFlow(QListWidget.LeftToRight)
        self.grid.setWrapping(True)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setSpacing(14)
        self.grid.setUniformItemSizes(False)
        self.grid.setVerticalScrollMode(scroll_per_pixel_mode())
        self.grid.currentRowChanged.connect(self.select_item)
        self.grid.itemActivated.connect(self.activate_item)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.show_library_context_menu)
        self._library_right_press = QElapsedTimer()
        self._thumbnail_rows: dict[str, list[int]] = {}
        self._thumbnail_icons: dict[str, QIcon] = {}
        self.thumbnails = ThumbnailLoader(CACHE_DIR / "thumbnails", self)
        self.thumbnails.ready.connect(self._show_thumbnail)
        self._visible_thumbnails_timer = QTimer(self)
        self._visible_thumbnails_timer.setSingleShot(True)
        self._visible_thumbnails_timer.setInterval(60)
        self._visible_thumbnails_timer.timeout.connect(self._prioritize_visible_thumbnails)
        self.grid.verticalScrollBar().valueChanged.connect(lambda _value: self._visible_thumbnails_timer.start())
        self._library_right_position = QPoint()
        self.grid.viewport().installEventFilter(self)
        self.grid.installEventFilter(self)

        self.back_button = QPushButton("Retour")
        self.back_button.clicked.connect(self.close_library_folder)
        self.back_button.setVisible(False)

        self.library_context_label = QLabel("Médiathèque")
        self.library_context_label.setObjectName("sectionTitle")

        library_header = QWidget()
        library_header_layout = QHBoxLayout(library_header)
        library_header_layout.setContentsMargins(0, 0, 0, 0)
        library_header_layout.setSpacing(8)
        library_header_layout.addWidget(self.back_button)
        library_header_layout.addWidget(self.library_context_label)
        library_header_layout.addStretch()
        library_header_layout.addWidget(self.search_field)

        self.poster_label = QLabel()
        self.poster_label.setObjectName("posterLabel")
        self.poster_label.setFixedSize(180, 270)
        self.poster_label.setAlignment(Qt.AlignCenter)
        self.poster_label.setStyleSheet("background: #202124; color: #cfd2d6;")

        self.title_label = QLabel("Popcornana")
        self.title_label.setObjectName("titleLabel")
        self.title_label.setWordWrap(True)
        self.title_label.setStyleSheet("font-size: 24px; font-weight: 700;")

        self.meta_label = QLabel("")
        self.meta_label.setObjectName("metaLabel")
        self.meta_label.setStyleSheet("color: #6b7280;")

        self.overview_label = QLabel("Choisissez un dossier, scannez vos vidéos, puis enrichissez-les avec TMDb.")
        self.overview_label.setObjectName("overviewLabel")
        self.overview_label.setWordWrap(True)
        self.overview_label.setAlignment(Qt.AlignTop)

        overview_scroll = QScrollArea()
        overview_scroll.setObjectName("overviewScroll")
        overview_scroll.setWidgetResizable(True)
        overview_scroll.setFrameShape(QScrollArea.NoFrame)
        overview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        overview_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        overview_scroll.setWidget(self.overview_label)
        overview_scroll.setMinimumHeight(110)
        overview_scroll.setMaximumHeight(190)

        self.path_label = QLabel("")
        self.path_label.setObjectName("pathLabel")
        self.path_label.setWordWrap(True)
        self.path_label.setStyleSheet("color: #6b7280;")

        self.play_button = QPushButton("Visionner")
        self.play_button.clicked.connect(self.play_current)

        details = QWidget()
        details.setObjectName("detailsPanel")
        details.setMinimumWidth(260)
        details.setCursor(Qt.PointingHandCursor)
        details.installEventFilter(self)
        details_layout = QVBoxLayout(details)
        details_layout.setContentsMargins(18, 18, 18, 18)
        details_layout.setSpacing(8)
        details_layout.addWidget(self.poster_label, alignment=Qt.AlignHCenter)
        details_layout.addWidget(self.title_label)
        details_layout.addWidget(self.meta_label)
        details_layout.addWidget(overview_scroll)
        details_layout.addWidget(self.path_label)
        details_layout.addWidget(self.play_button)

        general_tab = QWidget()
        general_tab.setObjectName("generalTab")
        general_layout = QHBoxLayout(general_tab)
        general_layout.setContentsMargins(0, 0, 0, 0)
        general_layout.setSpacing(18)
        library_panel = QWidget()
        library_layout = QVBoxLayout(library_panel)
        library_layout.setContentsMargins(0, 0, 0, 0)
        library_layout.setSpacing(8)
        library_layout.addWidget(library_header)
        library_layout.addWidget(self.grid, stretch=1)
        library_panel.setMinimumWidth(240)
        self.library_splitter = QSplitter(Qt.Horizontal)
        self.library_splitter.setObjectName("librarySplitter")
        self.library_splitter.setChildrenCollapsible(False)
        self.library_splitter.setHandleWidth(10)
        self.library_splitter.addWidget(library_panel)
        details_scroll = scrollable_panel(details)
        details_scroll.setMinimumWidth(280)
        self.details_scroll = details_scroll
        self.library_splitter.addWidget(details_scroll)
        self.library_splitter.setStretchFactor(0, 1)
        self.library_splitter.setStretchFactor(1, 0)
        self.library_splitter.setSizes([730, 390])
        self.library_splitter.handle(1).setCursor(Qt.SplitHCursor)
        self.library_splitter.splitterMoved.connect(lambda _position, _index: self._refresh_grid_layout())
        general_layout.addWidget(self.library_splitter)
        for keys, step in (
            ("Ctrl++", 10), ("Ctrl+=", 10), ("Ctrl+-", -10),
            (Qt.Key_ZoomIn, 10), (Qt.Key_ZoomOut, -10),
        ):
            shortcut = QShortcut(QKeySequence(keys), general_tab)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda step=step: self.change_library_zoom(step))
        search_shortcut = QShortcut(QKeySequence("Ctrl+F"), general_tab)
        search_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        search_shortcut.activated.connect(self.focus_library_search)
        self.tabs.addTab(general_tab, "Général")
        for keys in (Qt.Key_Back, Qt.Key_Escape):
            shortcut = QShortcut(QKeySequence(keys), general_tab)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(self.navigate_library_back)

        options_tab = QWidget()
        options_tab.setObjectName("optionsTab")
        options_layout = QVBoxLayout(options_tab)
        options_layout.setContentsMargins(18, 18, 18, 18)
        options_layout.setSpacing(16)

        self.logo_label = QLabel()
        self.logo_label.setObjectName("logoLabel")
        self.logo_label.setAlignment(Qt.AlignCenter)
        self.logo_label.setFixedSize(320, 240)
        self._load_logo()
        options_layout.addWidget(self.logo_label, alignment=Qt.AlignHCenter)

        actions_section = QWidget()
        actions_section.setObjectName("optionSection")
        actions_layout = QVBoxLayout(actions_section)
        actions_layout.setContentsMargins(16, 16, 16, 16)
        actions_layout.setSpacing(10)

        actions_title = QLabel("Médiathèque")
        actions_title.setObjectName("sectionTitle")
        actions_layout.addWidget(actions_title)

        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)

        choose_button = QPushButton("Ajouter dossier")
        choose_button.clicked.connect(self.choose_folder)
        buttons_layout.addWidget(choose_button)

        sources_button = QPushButton("Gérer les sources")
        sources_button.clicked.connect(self.manage_sources)
        buttons_layout.addWidget(sources_button)

        refresh_button = QPushButton("Actualiser")
        refresh_button.clicked.connect(self.refresh_current_folder)
        buttons_layout.addWidget(refresh_button)

        categories_button = QPushButton("Gérer les catégories")
        categories_button.clicked.connect(self.manage_categories)
        buttons_layout.addWidget(categories_button)

        enrich_button = QPushButton("Mettre à jour les fiches")
        enrich_button.clicked.connect(self.update_metadata_with_progress)
        buttons_layout.addWidget(enrich_button)

        buttons_layout.addStretch()
        actions_layout.addLayout(buttons_layout)

        self.folder_label = QLabel("Aucune source ajoutée")
        self.folder_label.setObjectName("folderLabel")
        self.folder_label.setWordWrap(True)
        actions_layout.addWidget(self.folder_label)
        options_layout.addWidget(actions_section)

        advanced_section = QWidget()
        advanced_section.setObjectName("optionSection")
        advanced_layout = QVBoxLayout(advanced_section)
        advanced_layout.setContentsMargins(16, 16, 16, 16)
        advanced_layout.setSpacing(10)

        advanced_header_layout = QHBoxLayout()
        advanced_header_layout.setContentsMargins(0, 0, 0, 0)
        advanced_header_layout.setSpacing(12)

        advanced_title = QLabel("Options avancées")
        advanced_title.setObjectName("sectionTitle")
        advanced_header_layout.addWidget(advanced_title)

        source_hint = QLabel("Sources utilisées par Mettre à jour les fiches. Si les deux sont sélectionnées, TMDb est essayé en premier, OMDb sert de secours.")
        source_hint.setObjectName("hintLabel")
        source_hint.setWordWrap(True)
        advanced_header_layout.addWidget(source_hint, stretch=1)
        advanced_layout.addLayout(advanced_header_layout)

        self.tmdb_source_button = QPushButton("TMDb")
        self.tmdb_source_button.setObjectName("sourceButton")
        self.tmdb_source_button.setCheckable(True)
        self.tmdb_source_button.toggled.connect(self.save_source_preferences)
        self.tmdb_source_checkbox = QCheckBox()
        self.tmdb_source_checkbox.toggled.connect(self.tmdb_source_button.setChecked)
        self.tmdb_source_button.toggled.connect(self.tmdb_source_checkbox.setChecked)

        tmdb_key_layout = QHBoxLayout()
        tmdb_key_layout.setContentsMargins(0, 0, 0, 0)
        tmdb_key_layout.setSpacing(8)
        tmdb_key_layout.addWidget(self.tmdb_source_checkbox)
        tmdb_key_layout.addWidget(self.tmdb_source_button)
        tmdb_key_label = QLabel("Clé TMDb")
        tmdb_key_label.setObjectName("fieldLabel")
        self.tmdb_key_field = QLineEdit()
        self.tmdb_key_field.setObjectName("apiKeyField")
        self.tmdb_key_field.setEchoMode(QLineEdit.Password)
        self.tmdb_key_field.setPlaceholderText("TMDB_API_KEY")
        self.tmdb_key_field.setMinimumWidth(180)
        self.tmdb_key_field.setMaximumWidth(240)
        tmdb_key_layout.addWidget(tmdb_key_label)
        tmdb_key_layout.addWidget(self.tmdb_key_field)
        save_tmdb_key_button = QPushButton("Enregistrer la clé API TMDb")
        save_tmdb_key_button.clicked.connect(self.save_tmdb_api_key)
        tmdb_key_layout.addWidget(save_tmdb_key_button)
        tmdb_key_layout.addStretch()
        advanced_layout.addLayout(tmdb_key_layout)

        self.omdb_source_button = QPushButton("OMDb")
        self.omdb_source_button.setObjectName("sourceButton")
        self.omdb_source_button.setCheckable(True)
        self.omdb_source_button.toggled.connect(self.save_source_preferences)
        self.omdb_source_checkbox = QCheckBox()
        self.omdb_source_checkbox.toggled.connect(self.omdb_source_button.setChecked)
        self.omdb_source_button.toggled.connect(self.omdb_source_checkbox.setChecked)

        omdb_key_layout = QHBoxLayout()
        omdb_key_layout.setContentsMargins(0, 0, 0, 0)
        omdb_key_layout.setSpacing(8)
        omdb_key_layout.addWidget(self.omdb_source_checkbox)
        omdb_key_layout.addWidget(self.omdb_source_button)
        omdb_key_label = QLabel("Clé OMDb")
        omdb_key_label.setObjectName("fieldLabel")
        self.omdb_key_field = QLineEdit()
        self.omdb_key_field.setObjectName("apiKeyField")
        self.omdb_key_field.setEchoMode(QLineEdit.Password)
        self.omdb_key_field.setPlaceholderText("OMDB_API_KEY")
        self.omdb_key_field.setMinimumWidth(180)
        self.omdb_key_field.setMaximumWidth(240)
        omdb_key_layout.addWidget(omdb_key_label)
        omdb_key_layout.addWidget(self.omdb_key_field)
        save_omdb_key_button = QPushButton("Enregistrer la clé API OMDb")
        save_omdb_key_button.clicked.connect(self.save_omdb_api_key)
        omdb_key_layout.addWidget(save_omdb_key_button)
        omdb_key_layout.addStretch()
        advanced_layout.addLayout(omdb_key_layout)
        options_layout.addWidget(advanced_section)

        fullscreen_section = QWidget()
        fullscreen_section.setObjectName("optionSection")
        fullscreen_layout = QVBoxLayout(fullscreen_section)
        fullscreen_layout.setContentsMargins(16, 16, 16, 16)
        self.auto_fullscreen_checkbox = QCheckBox("Plein écran automatique à l’ouverture")
        self.auto_fullscreen_checkbox.setChecked(self.repository.get_setting("auto_fullscreen") != "0")
        self.auto_fullscreen_checkbox.toggled.connect(
            lambda checked: self.repository.set_setting("auto_fullscreen", "1" if checked else "0")
        )
        fullscreen_layout.addWidget(self.auto_fullscreen_checkbox)
        fullscreen_hint = QLabel("Appliqué au prochain démarrage. F11 permet de quitter ou d’activer le plein écran.")
        fullscreen_hint.setWordWrap(True)
        fullscreen_layout.addWidget(fullscreen_hint)
        options_layout.addWidget(fullscreen_section)

        player_section = QWidget()
        player_section.setObjectName("optionSection")
        player_layout = QHBoxLayout(player_section)
        player_layout.setContentsMargins(16, 16, 16, 16)
        player_layout.addWidget(QLabel("Lecteur vidéo :"))
        self.player_combo = QComboBox()
        for player in get_available_players():
            self.player_combo.addItem(PLAYER_LABELS[player], player)
        preference = self.repository.get_setting("video_player") or "auto"
        index = self.player_combo.findData(preference)
        self.player_combo.setCurrentIndex(index if index >= 0 else self.player_combo.findData("system"))
        self.player_combo.currentIndexChanged.connect(
            lambda _index: self.repository.set_setting("video_player", self.player_combo.currentData())
        )
        player_layout.addWidget(self.player_combo)
        player_layout.addStretch()
        options_layout.addWidget(player_section)

        details_section = QWidget()
        details_section.setObjectName("optionSection")
        details_options_layout = QVBoxLayout(details_section)
        details_options_layout.setContentsMargins(16, 16, 16, 16)
        self.show_details_checkbox = QCheckBox("Afficher la description du film (panneau de droite)")
        self.show_details_checkbox.setChecked(self.repository.get_setting("show_details_panel") != "0")
        self.details_scroll.setVisible(self.show_details_checkbox.isChecked())
        self.show_details_checkbox.toggled.connect(self.change_details_visibility)
        details_options_layout.addWidget(self.show_details_checkbox)
        options_layout.addWidget(details_section)

        theme_section = QWidget()
        theme_section.setObjectName("optionSection")
        theme_layout = QHBoxLayout(theme_section)
        theme_layout.setContentsMargins(16, 16, 16, 16)
        theme_layout.setSpacing(12)

        theme_label = QLabel("Thème")
        theme_label.setObjectName("sectionTitle")
        theme_layout.addWidget(theme_label)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(THEMES.keys())
        self.theme_combo.setMinimumWidth(260)
        self.theme_combo.currentTextChanged.connect(self.change_theme)
        theme_layout.addWidget(self.theme_combo)
        theme_layout.addStretch()

        scroll_label = QLabel("Défilement")
        scroll_label.setObjectName("sectionTitle")
        theme_layout.addWidget(scroll_label)

        self.scroll_speed_slider = QSlider(Qt.Horizontal)
        self.scroll_speed_slider.setMinimum(SCROLL_SPEED_MIN)
        self.scroll_speed_slider.setMaximum(SCROLL_SPEED_MAX)
        self.scroll_speed_slider.setSingleStep(1)
        self.scroll_speed_slider.setPageStep(1)
        self.scroll_speed_slider.setFixedWidth(180)
        self.scroll_speed_slider.valueChanged.connect(self.change_scroll_speed)
        theme_layout.addWidget(self.scroll_speed_slider)

        self.scroll_speed_value_label = QLabel("")
        self.scroll_speed_value_label.setObjectName("fieldLabel")
        self.scroll_speed_value_label.setMinimumWidth(44)
        theme_layout.addWidget(self.scroll_speed_value_label)
        options_layout.addWidget(theme_section)
        cache_section = QWidget()
        cache_section.setObjectName("optionSection")
        cache_layout = QVBoxLayout(cache_section)
        cache_layout.setContentsMargins(16, 16, 16, 16)
        cache_hint = QLabel("Supprime les images du cache qui ne sont plus utilisées. Les affiches des sources déconnectées et les fichiers des dossiers vidéo sont conservés.")
        cache_hint.setWordWrap(True)
        cache_layout.addWidget(cache_hint)
        cleanup_button = QPushButton("Nettoyer le cache inutilisé")
        cleanup_button.clicked.connect(self.clean_unused_cache)
        cache_layout.addWidget(cleanup_button)
        options_layout.addWidget(cache_section)
        compare_section = QWidget()
        compare_section.setObjectName("optionSection")
        compare_layout = QVBoxLayout(compare_section)
        compare_layout.setContentsMargins(16, 16, 16, 16)
        compare_title = QLabel("Comparer les sources")
        compare_title.setObjectName("sectionTitle")
        compare_layout.addWidget(compare_title)
        compare_hint = QLabel(
            "Retrouve les vidéos de taille identique dans deux sources et vous permet d’harmoniser, de l’une à l’autre, "
            "le nom du dossier, de la vidéo, des sous-titres et l’image cover. Aucun fichier n’est supprimé : "
            "les fichiers remplacés sont conservés en .bak et la dernière harmonisation peut être annulée."
        )
        compare_hint.setWordWrap(True)
        compare_layout.addWidget(compare_hint)
        compare_buttons = QHBoxLayout()
        compare_button = QPushButton("Comparer les sources…")
        compare_button.clicked.connect(self.compare_sources)
        compare_buttons.addWidget(compare_button)
        undo_compare_button = QPushButton("Annuler la dernière harmonisation")
        undo_compare_button.clicked.connect(self.undo_last_harmonisation)
        compare_buttons.addWidget(undo_compare_button)
        compare_buttons.addStretch()
        compare_layout.addLayout(compare_buttons)
        options_layout.addWidget(compare_section)
        options_layout.addWidget(self._build_remote_section())
        options_layout.addStretch()
        self.tabs.addTab(scrollable_panel(options_tab), "Options")

        help_tab = QWidget()
        help_tab.setObjectName("helpTab")
        help_layout = QVBoxLayout(help_tab)
        help_layout.setContentsMargins(18, 18, 18, 18)
        help_layout.setSpacing(16)

        self.help_logo_label = QLabel()
        self.help_logo_label.setObjectName("logoLabel")
        self.help_logo_label.setAlignment(Qt.AlignCenter)
        self.help_logo_label.setFixedSize(320, 240)
        self._load_logo_into(self.help_logo_label)
        help_layout.addWidget(self.help_logo_label, alignment=Qt.AlignHCenter)

        help_text = QTextBrowser()
        help_text.setObjectName("helpText")
        help_text.setOpenExternalLinks(True)
        help_text.setHtml(build_help_html())
        help_layout.addWidget(help_text)
        self.tabs.addTab(scrollable_panel(help_tab), "Aide")

        page_layout.addWidget(self.tabs, stretch=1)
        self.setCentralWidget(page)

        status_bar = QStatusBar()
        self.version_status_label = QLabel(f"v{APP_VERSION}")
        self.version_status_label.setObjectName("versionStatusLabel")
        status_bar.addPermanentWidget(self.version_status_label)
        self.setStatusBar(status_bar)
        self.show_media_count_status()

    def _cached_image_references(self) -> list[str | None]:
        references = list(self.repository.list_folder_posters().values())
        for item in self.repository.list_media():
            references.extend((item.poster_path, item.backdrop_path))
        return references

    def clean_unused_cache(self) -> None:
        try:
            preview = unused_images(POSTERS_DIR, self._cached_image_references())
            if not preview:
                QMessageBox.information(self, "Nettoyage du cache", "Aucune image inutilisée à supprimer.")
                return
            size = sum(identity[2] for identity in preview.values()) / (1024 * 1024)
            answer = QMessageBox.question(
                self, "Nettoyage du cache",
                f"Supprimer {len(preview)} image(s) inutilisée(s) ?\nEspace récupérable : {size:.2f} Mo.\n\nLes fichiers des dossiers vidéo ne seront pas modifiés.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
            count, freed, failed = remove_unused_images(POSTERS_DIR, self._cached_image_references(), preview)
        except OSError as error:
            QMessageBox.warning(self, "Nettoyage du cache", f"Nettoyage interrompu : {error}")
            return
        message = f"{count} image(s) supprimée(s), {freed / (1024 * 1024):.2f} Mo libérés."
        if failed:
            message += f"\n{failed} fichier(s) n’ont pas pu être supprimés."
        QMessageBox.information(self, "Nettoyage du cache", message)

    def compare_sources(self) -> None:
        title = "Comparer les sources"
        sources = [source for source in self.repository.list_media_sources() if Path(source).expanduser().exists()]
        if len(sources) < 2:
            QMessageBox.information(self, title, "Au moins deux sources disponibles sont nécessaires pour les comparer.")
            return
        chooser = SourcePairDialog(sources, self)
        if chooser.exec() != QDialog.Accepted:
            return
        left_root, right_root = chooser.selected()
        if (left_root == right_root or path_is_relative_to(left_root, right_root)
                or path_is_relative_to(right_root, left_root)):
            QMessageBox.warning(self, title, "Choisissez deux sources distinctes, dont aucune ne contient l’autre.")
            return
        not_allowed = [str(root) for root in (left_root, right_root) if not source_sync_allowed(root)]
        if not_allowed:
            QMessageBox.warning(
                self, title,
                "La comparaison modifie les dossiers des deux sources. Cochez d’abord « Synchro autorisée » "
                "dans Gérer les sources pour :\n\n" + "\n".join(not_allowed),
            )
            return
        if self.repository.get_setting("source_compare_confirmed") != "1":
            answer = QMessageBox.question(
                self, title,
                "Cette fonction peut renommer des dossiers, des vidéos et des sous-titres, et remplacer des images "
                "cover dans vos sources.\n\nAucun fichier n’est supprimé : chaque fichier remplacé est conservé en .bak, "
                "et la dernière harmonisation peut être annulée depuis Options.\n\nContinuer ?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
            self.repository.set_setting("source_compare_confirmed", "1")

        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage("Comparaison des sources en cours…")
        QApplication.processEvents()
        try:
            pairs, ambiguous = source_compare.find_pairs(left_root, right_root)
            to_review = []
            for left_video, right_video in pairs:
                try:
                    sides = source_compare.collect_pair(left_root, left_video, right_root, right_video)
                    if not source_compare.pair_is_identical(sides["left"], sides["right"]):
                        to_review.append(sides)
                except OSError:
                    continue
        except OSError as error:
            QMessageBox.warning(self, title, f"Comparaison impossible : {error}")
            return
        finally:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()

        summary = f"{len(pairs)} vidéo(s) de taille identique trouvée(s), {len(to_review)} avec des différences."
        if ambiguous:
            summary += f"\n{ambiguous} taille(s) partagée(s) par plusieurs vidéos ont été ignorées."
        if not to_review:
            QMessageBox.information(self, title, summary)
            return

        session = source_compare.new_session(left_root, right_root)
        journal_path = DATA_DIR / HARMONISATION_JOURNAL_FILENAME

        def apply_choices(sides, choices):
            operations = source_compare.build_operations(sides, choices)
            if not operations:
                return None
            conflicts = source_compare.check_conflicts(operations)
            if conflicts:
                return "Rien n’a été modifié : ces éléments existent déjà.\n\n" + "\n".join(conflicts)
            done, error = source_compare.apply_operations(operations)
            for old, new in source_compare.database_renames(done):
                self.repository.rename_path(old, new)
            if done:
                sessions = source_compare.load_journal(journal_path)
                if session["operations"]:
                    sessions[-1] = session  # même session : la dernière entrée du journal
                else:
                    sessions.append(session)
                session["operations"].extend(done)
                source_compare.save_journal(journal_path, sessions)
            if error:
                return f"Harmonisation interrompue : {error}\n\nLes opérations déjà faites peuvent être annulées depuis Options."
            return None

        dialog = SourceCompareDialog(to_review, THEMES.get(self.repository.get_setting("theme") or DEFAULT_THEME, THEMES[DEFAULT_THEME]), apply_choices, self)
        dialog.exec()
        self.refresh_library()
        self.statusBar().showMessage(f"Comparaison terminée : {dialog.saved} enregistrée(s), {dialog.skipped} passée(s).")

    def undo_last_harmonisation(self) -> None:
        title = "Annuler la dernière harmonisation"
        journal_path = DATA_DIR / HARMONISATION_JOURNAL_FILENAME
        sessions = source_compare.load_journal(journal_path)
        if not sessions:
            QMessageBox.information(self, title, "Aucune harmonisation à annuler.")
            return
        session = sessions[-1]
        operations = session.get("operations", [])
        answer = QMessageBox.question(
            self, title,
            f"Annuler l’harmonisation du {session.get('date', '')[:16].replace('T', ' à ')} (UTC) ?\n"
            f"{session.get('left', '')}\n{session.get('right', '')}\n\n{len(operations)} opération(s) seront annulées.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        failures = source_compare.undo_operations(operations)
        for old, new in reversed(source_compare.database_renames(operations)):
            self.repository.rename_path(new, old)
        sessions.pop()
        source_compare.save_journal(journal_path, sessions)
        self.refresh_library()
        if failures:
            QMessageBox.warning(self, title, "Certaines opérations n’ont pas pu être annulées :\n\n" + "\n".join(failures))
        else:
            QMessageBox.information(self, title, "La dernière harmonisation a été annulée.")

    def change_details_visibility(self, visible: bool) -> None:
        self.repository.set_setting("show_details_panel", "1" if visible else "0")
        self.details_scroll.setVisible(visible)
        QTimer.singleShot(0, self._refresh_grid_layout)

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            if self._maximized_before_fullscreen:
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self._maximized_before_fullscreen = self.isMaximized()
            self.showFullScreen()

    def eventFilter(self, watched, event) -> bool:
        if (
            watched is self.search_field and event.type() == QEvent.KeyPress
            and event.key() in (*VALIDATE_KEYS, Qt.Key_Down)
        ):
            if not event.isAutoRepeat() and not self.grid.isRowHidden(max(0, self.grid.currentRow())):
                self.grid.setFocus()
            return True
        if watched is self.grid and event.type() == QEvent.KeyPress and event.key() in VALIDATE_KEYS:
            # Sous macOS, Qt n'émet pas itemActivated sur Entrée : on active l'élément nous-mêmes.
            item = self.grid.currentItem()
            if item is not None and not event.isAutoRepeat():
                self.activate_item(item)
            return True
        if watched is self.grid and event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Menu, Qt.Key_HomePage):
            if not event.isAutoRepeat():
                if event.key() == Qt.Key_Menu:
                    self.open_current_context_menu()
                else:
                    self.go_library_home()
            return True
        if watched is self.grid and event.type() == QEvent.KeyPress and event.key() in BACK_KEYS:
            # Géré ici aussi : sous macOS, les raccourcis n'atteignent pas toujours la grille.
            if not event.isAutoRepeat():
                self.navigate_library_back()
            return True
        if watched in (self.grid, self.grid.viewport()) and event.type() in (
            QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
        ) and event.button() == Qt.BackButton:
            # Bouton Retour de la télécommande, vu par macOS comme un bouton « précédent » de souris.
            if event.type() == QEvent.MouseButtonRelease:
                self.navigate_library_back()
            return True
        if watched is self.grid.viewport():
            if event.type() == QEvent.Resize:
                # The viewport also changes when a hidden tab is shown or a panel is toggled.
                QTimer.singleShot(0, self._refresh_grid_layout)
            if event.type() == QEvent.ContextMenu and event.reason() == QContextMenuEvent.Mouse:
                # Mouse menus are opened on release so a long press can navigate back.
                return True
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.RightButton:
                self._library_right_position = event.position().toPoint()
                self._library_right_press.start()
                return True
            if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.RightButton:
                if self._library_right_press.isValid():
                    long_press = self._library_right_press.elapsed() >= 650
                    self._library_right_press.invalidate()
                    if long_press and (self.current_movie_folder_path or self.current_series_title):
                        self.navigate_library_back()
                    else:
                        self.show_library_context_menu(self._library_right_position)
                return True
        if (
            watched.objectName() == "detailsPanel"
            and event.type() == QEvent.Type.MouseButtonRelease
            and event.button() == Qt.LeftButton
        ):
            self.show_current_entry_fullscreen()
            return True
        return super().eventFilter(watched, event)

    def _load_saved_state(self) -> None:
        self.update_sources_label()
        self.load_source_preferences()
        self.load_api_keys()
        theme_name = self.repository.get_setting("theme") or DEFAULT_THEME
        if theme_name not in THEMES:
            theme_name = DEFAULT_THEME
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentText(theme_name)
        self.theme_combo.blockSignals(False)
        self.apply_theme(theme_name)
        self.load_scroll_speed()

    def _load_logo(self) -> None:
        self._load_logo_into(self.logo_label)

    def _load_logo_into(self, label: QLabel) -> None:
        if not LOGO_PATH.exists():
            return
        pixmap = QPixmap(str(LOGO_PATH)).scaled(320, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        label.setPixmap(pixmap)

    def change_theme(self, theme_name: str) -> None:
        if theme_name not in THEMES:
            return
        self.repository.set_setting("theme", theme_name)
        self.apply_theme(theme_name)

    def load_scroll_speed(self) -> None:
        speed_text = self.repository.get_setting("scroll_speed")
        try:
            speed = int(speed_text) if speed_text else SCROLL_SPEED_DEFAULT
        except ValueError:
            speed = SCROLL_SPEED_DEFAULT
        speed = max(SCROLL_SPEED_MIN, min(SCROLL_SPEED_MAX, speed))

        self.scroll_speed_slider.blockSignals(True)
        self.scroll_speed_slider.setValue(speed)
        self.scroll_speed_slider.blockSignals(False)
        self.apply_scroll_speed(speed)

    def change_scroll_speed(self, speed: int) -> None:
        self.repository.set_setting("scroll_speed", str(speed))
        self.apply_scroll_speed(speed)

    def apply_scroll_speed(self, speed: int) -> None:
        scroll_step = max(4, speed * 4)
        self.grid.verticalScrollBar().setSingleStep(scroll_step)
        self.grid.verticalScrollBar().setPageStep(scroll_step * 12)
        self.scroll_speed_value_label.setText(f"{speed}/10")

    def load_source_preferences(self) -> None:
        tmdb_enabled = self.repository.get_setting("metadata_source_tmdb") == "1"
        omdb_enabled = self.repository.get_setting("metadata_source_omdb")
        omdb_enabled = True if omdb_enabled is None else omdb_enabled == "1"

        self.tmdb_source_button.blockSignals(True)
        self.omdb_source_button.blockSignals(True)
        self.tmdb_source_checkbox.blockSignals(True)
        self.omdb_source_checkbox.blockSignals(True)
        self.tmdb_source_button.setChecked(tmdb_enabled)
        self.omdb_source_button.setChecked(omdb_enabled)
        self.tmdb_source_checkbox.setChecked(tmdb_enabled)
        self.omdb_source_checkbox.setChecked(omdb_enabled)
        self.tmdb_source_button.blockSignals(False)
        self.omdb_source_button.blockSignals(False)
        self.tmdb_source_checkbox.blockSignals(False)
        self.omdb_source_checkbox.blockSignals(False)

    def save_source_preferences(self, _checked: bool | None = None) -> None:
        self.repository.set_setting("metadata_source_tmdb", "1" if self.tmdb_source_button.isChecked() else "0")
        self.repository.set_setting("metadata_source_omdb", "1" if self.omdb_source_button.isChecked() else "0")

    def load_api_keys(self) -> None:
        omdb_key = self.repository.get_setting("omdb_api_key") or self.omdb.api_key or ""
        tmdb_key = self.repository.get_setting("tmdb_api_key") or self.tmdb.api_key or ""
        self.omdb_key_field.setText(omdb_key)
        self.tmdb_key_field.setText(tmdb_key)
        self.omdb.set_api_key(omdb_key)
        self.tmdb.set_api_key(tmdb_key)

    def save_omdb_api_key(self) -> None:
        omdb_key = self.omdb_key_field.text().strip()
        self.repository.set_setting("omdb_api_key", omdb_key)
        self.omdb.set_api_key(omdb_key)
        self.statusBar().showMessage("Clé API OMDb enregistrée.")

    def save_tmdb_api_key(self) -> None:
        tmdb_key = self.tmdb_key_field.text().strip()
        self.tmdb.set_api_key(tmdb_key)
        self.repository.set_setting("tmdb_api_key", tmdb_key)
        self.statusBar().showMessage("Clé API TMDb enregistrée.")

    def apply_theme(self, theme_name: str) -> None:
        theme = THEMES[theme_name]
        self.setStyleSheet(build_stylesheet(theme))
        self.search_clear_action.setIcon(cross_icon(theme["FIELD_FG"]))
        for checkbox in (self.auto_fullscreen_checkbox, self.show_details_checkbox):
            # Par la palette et non par la feuille de style, qui recolorerait aussi la coche.
            palette = checkbox.palette()
            palette.setColor(QPalette.WindowText, QColor(theme["FG"]))
            checkbox.setPalette(palette)
        self.poster_label.setStyleSheet(
            f"background: {theme['FIELD']}; color: {theme['FIELD_FG']}; border: 1px solid {theme['PANEL']};"
        )
        self.meta_label.setStyleSheet(f"color: {theme['ACCENT']};")
        self.path_label.setStyleSheet(f"color: {theme['FG']};")

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choisir un dossier de médias")
        if not folder:
            return
        self.repository.add_media_source(folder)
        self.update_sources_label()
        self.refresh_current_folder()

    def refresh_current_folder(self, *, interactive: bool = True, progress: StartupDialog | None = None) -> None:
        sources = self.repository.list_media_sources()
        if not sources:
            if interactive:
                QMessageBox.information(self, "Popcornana", "Ajoutez d'abord un dossier de médias.")
            return

        available_roots = [Path(source).expanduser() for source in sources if Path(source).expanduser().exists()]
        if not available_roots:
            self.refresh_library()
            self.update_sources_label()
            if interactive:
                QMessageBox.information(self, "Popcornana", "Aucune source n'est disponible pour le moment.")
            return

        if self._scanning:
            return
        self.folder_categories = self.repository.list_folder_categories()
        dialog = None
        if progress is None:
            theme_name = self.repository.get_setting("theme") or DEFAULT_THEME
            dialog = progress = StartupDialog(THEMES.get(theme_name, THEMES[DEFAULT_THEME]), self, cancellable=True)
            dialog.show_centered_over_parent()
        self._scanning = True
        try:
            message = run_in_background(
                lambda report, should_stop: self._scan_sources(available_roots, report, should_stop),
                progress.set_status, progress.is_cancel_requested,
            )
        finally:
            self._scanning = False
            if dialog is not None:
                dialog.close()
        self.refresh_library()
        self.update_sources_label()
        self.statusBar().showMessage(message)

    def _scan_sources(self, available_roots: list[Path], report, should_stop) -> str:
        """Analyse les sources hors du fil de l'interface : ne toucher ici à aucun élément graphique."""
        cancelled_message = "Analyse annulée : aucune vidéo n’a été retirée de la médiathèque."
        before_paths = {str(item.filepath) for item in self.repository.list_media()}
        scanned_count = 0
        imported_portable = 0
        removed = 0
        unreadable = 0
        for root in available_roots:
            errors: list[OSError] = []
            scanned = scan_videos(
                root, self.folder_categories,
                lambda count: report(f"{count} vidéo(s) trouvée(s)"), should_stop, errors,
            )
            for index, item in enumerate(scanned, start=1):
                if should_stop():
                    return cancelled_message
                report(f"lecture des fiches : {index}/{len(scanned)}")
                if import_portable_metadata(item):
                    imported_portable += 1
                self.repository.upsert_media(item, force_identity=item.category_forced)
            if should_stop():
                return cancelled_message
            scanned_paths = {str(item.filepath) for item in scanned}
            scanned_count += len(scanned)
            if errors:
                # Lecture incomplète (réseau coupé, par exemple) : ne rien retirer de cette source.
                unreadable += len(errors)
                continue
            removed += self.repository.delete_missing_media(root)
            removed += self.repository.delete_media_not_in_scan(root, scanned_paths)
        removed += self.repository.delete_ignored_media()
        after_paths = {str(item.filepath) for item in self.repository.list_media()}
        added = len(after_paths - before_paths)

        message = f"{scanned_count} média(s) scanné(s), {added} ajouté(s)"
        if imported_portable:
            message += f", {imported_portable} fiche(s) portable(s) lue(s)"
        if removed:
            message += f", {removed} retiré(s)"
        if unreadable:
            message += f", {unreadable} dossier(s) illisible(s)"
        return message + "."

    def update_sources_label(self) -> None:
        sources = self.repository.list_media_sources()
        if not sources:
            self.folder_label.setText("Aucune source ajoutée")
            return
        available = [source for source in sources if Path(source).expanduser().exists()]
        missing_count = len(sources) - len(available)
        sync_count = sum(1 for source in available if source_sync_allowed(Path(source).expanduser()))
        lines = [f"{len(available)} source(s) active(s), {missing_count} absente(s), {sync_count} synchro autorisée(s)"]
        lines.extend(f"- {source}" for source in available[:3])
        if len(available) > 3:
            lines.append(f"- ... {len(available) - 3} autre(s)")
        self.folder_label.setText("\n".join(lines))

    def manage_sources(self) -> None:
        dialog = MediaSourcesDialog(self.repository.list_media_sources(), self)
        if dialog.exec() != QDialog.Accepted:
            return
        for source in dialog.removed_sources():
            self.repository.remove_media_source(source)
        activated = []
        for source, allowed in dialog.sync_choices().items():
            root = Path(source).expanduser()
            was_allowed = source_sync_allowed(root)
            try:
                write_source_marker(root, allowed)
            except OSError as error:
                QMessageBox.warning(self, "Synchronisation", f"Impossible d'enregistrer l'autorisation pour {root} : {error}")
                continue
            if allowed and not was_allowed:
                activated.append(root)
        exported = 0
        for item in self.repository.list_media():
            if any(path_is_relative_to(item.filepath, root) for root in activated):
                exported += create_portable_metadata_files(item, force=True)
        for folder_path, poster_path in self.repository.list_folder_posters().items():
            folder = Path(folder_path)
            if any(path_is_relative_to(folder, root) for root in activated) and source_sync_allowed_for_path(folder):
                poster = local_poster_path(poster_path)
                if folder.exists() and not folder_cover(folder) and poster and poster.exists():
                    try:
                        write_folder_cover(folder, poster)
                    except OSError as error:
                        QMessageBox.warning(self, "Synchronisation", str(error))
        for folder_path in self.repository.list_folder_categories():
            folder = Path(folder_path)
            description = self.repository.get_setting("folder_description:" + folder_path)
            if (description is not None and folder.exists()
                    and any(path_is_relative_to(folder, root) for root in activated)
                    and source_sync_allowed_for_path(folder)
                    and not (folder / PORTABLE_INFO_FILENAME).exists()):
                try:
                    write_folder_description(folder, description)
                except OSError as error:
                    QMessageBox.warning(self, "Synchronisation", str(error))
        self.refresh_library()
        self.update_sources_label()
        self.statusBar().showMessage(f"Sources mises à jour. {exported} fichier(s) portable(s) ajouté(s).")

    def manage_categories(self) -> None:
        sources = self.repository.list_media_sources()
        available_sources = [source for source in sources if Path(source).expanduser().exists()]
        if not available_sources:
            QMessageBox.information(self, "Popcornana", "Ajoutez d'abord un dossier de médias disponible.")
            return

        dialog = FolderCategoriesDialog(
            Path(available_sources[0]).expanduser(),
            self.repository.list_folder_categories(),
            self,
        )
        if dialog.exec() != QDialog.Accepted:
            return

        for folder_path, category in dialog.selected_categories().items():
            self.repository.set_folder_category(folder_path, category)
        self.refresh_current_folder()

    def update_metadata_with_progress(self) -> None:
        self.tabs.setCurrentIndex(0)
        theme_name = self.repository.get_setting("theme") or DEFAULT_THEME
        progress = StartupDialog(
            THEMES.get(theme_name, THEMES[DEFAULT_THEME]),
            self,
            message="mise à jour des fiches",
            status="préparation...",
            cancellable=True,
        )
        progress.show_centered_over_parent()
        QApplication.processEvents()
        try:
            self.enrich_library_with_selected_sources(progress.set_status, progress.is_cancel_requested)
        finally:
            progress.close()

    def enrich_library_with_selected_sources(self, progress_callback=None, cancel_requested=None) -> None:
        use_tmdb = self.tmdb_source_button.isChecked()
        use_omdb = self.omdb_source_button.isChecked()
        if not use_tmdb and not use_omdb:
            QMessageBox.information(self, "Popcornana", "Sélectionnez au moins une source dans Options avancées.")
            return

        available_tmdb = use_tmdb and self.tmdb.is_configured
        available_omdb = use_omdb and self.omdb.is_configured
        if use_tmdb and not self.tmdb.is_configured:
            self.statusBar().showMessage("TMDb sélectionné, mais TMDB_API_KEY n'est pas configurée.")
        if use_omdb and not self.omdb.is_configured:
            self.statusBar().showMessage("OMDb sélectionné, mais OMDB_API_KEY n'est pas configurée.")
        if not available_tmdb and not available_omdb:
            QMessageBox.warning(self, "Métadonnées", "Aucune source sélectionnée n'est configurée dans le fichier .env.")
            return

        updated = 0
        portable_files_created = 0
        local_synced = 0
        skipped_locked = 0
        skipped_complete = 0
        cancelled = False
        source_roots = [Path(source).expanduser() for source in self.repository.list_media_sources()]
        items = self.repository.list_available_media(source_roots)
        total = len(items)
        for index, item in enumerate(items, start=1):
            if cancel_requested and cancel_requested():
                cancelled = True
                break
            if progress_callback:
                progress_callback(f"{index}/{total} - {item.title[:32]}")
                QApplication.processEvents()
            if cancel_requested and cancel_requested():
                cancelled = True
                break
            local_changed, created = synchronize_portable_metadata(item, items)
            if local_changed:
                self.repository.upsert_media(item)
                local_synced += 1
                portable_files_created += created
            if item.metadata_locked:
                portable_files_created += create_portable_metadata_files(item, force=True)
                skipped_locked += 1
                continue
            if not needs_metadata_update(item):
                portable_files_created += create_portable_metadata_files(item)
                skipped_complete += 1
                continue
            before = media_signature(item)
            try:
                enriched = item
                if available_tmdb:
                    enriched = self.tmdb.enrich_automatically(enriched)
                    if enriched.poster_path:
                        self.tmdb.download_poster(enriched.poster_path)

                tmdb_changed = media_signature(enriched) != before
                if available_omdb and not tmdb_changed:
                    enriched = self.omdb.enrich_automatically(enriched)

                if media_signature(enriched) != before:
                    self.repository.upsert_media(enriched)
                    updated += 1
                    portable_files_created += create_portable_metadata_files(enriched)
            except Exception as exc:
                self.statusBar().showMessage(f"Erreur métadonnées pour {item.title}: {exc}")

        self.refresh_library()
        sources = []
        if available_tmdb:
            sources.append("TMDb")
        if available_omdb:
            sources.append("OMDb")
        if cancelled:
            message = f"Mise à jour annulée. {updated} média(s) enrichi(s) avec {' + '.join(sources)}."
        else:
            message = f"{updated} média(s) enrichi(s) avec {' + '.join(sources)}."
        if skipped_complete:
            message += f" {skipped_complete} fiche(s) déjà complétée(s) ignorée(s)."
        if skipped_locked:
            message += f" {skipped_locked} média(s) verrouillé(s) ignoré(s)."
        if local_synced:
            message += f" {local_synced} fiche(s) synchronisée(s) localement."
        if portable_files_created:
            message += f" {portable_files_created} fichier(s) portable(s) créé(s)."
        self.statusBar().showMessage(message)

    def enrich_library(self) -> None:
        if not self.tmdb.is_configured:
            QMessageBox.warning(self, "TMDb", "Ajoutez TMDB_API_KEY dans un fichier .env pour récupérer les métadonnées.")
            return

        updated = 0
        for item in self.repository.list_media():
            if item.metadata_locked:
                continue
            if item.tmdb_id:
                continue
            try:
                enriched = self.tmdb.enrich_automatically(item)
                if enriched.poster_path:
                    self.tmdb.download_poster(enriched.poster_path)
                self.repository.upsert_media(enriched)
                create_portable_metadata_files(enriched)
                if enriched.tmdb_id:
                    updated += 1
            except Exception as exc:
                self.statusBar().showMessage(f"Erreur TMDb pour {item.title}: {exc}")
        self.refresh_library()
        self.statusBar().showMessage(f"{updated} média(s) enrichi(s) automatiquement.")

    def enrich_library_with_omdb(self) -> None:
        if not self.omdb.is_configured:
            QMessageBox.warning(self, "OMDb", "Ajoutez OMDB_API_KEY dans un fichier .env pour récupérer les métadonnées.")
            return

        updated = 0
        for item in self.repository.list_media():
            if item.metadata_locked:
                continue
            try:
                before = (
                    item.title,
                    item.year,
                    item.overview,
                    item.genres,
                    item.director,
                    item.runtime_minutes,
                    item.vote_average,
                    item.poster_path,
                )
                enriched = self.omdb.enrich_automatically(item)
                after = (
                    enriched.title,
                    enriched.year,
                    enriched.overview,
                    enriched.genres,
                    enriched.director,
                    enriched.runtime_minutes,
                    enriched.vote_average,
                    enriched.poster_path,
                )
                if after != before:
                    self.repository.upsert_media(enriched)
                    create_portable_metadata_files(enriched)
                    updated += 1
            except Exception as exc:
                self.statusBar().showMessage(f"Erreur OMDb pour {item.title}: {exc}")
        self.refresh_library()
        self.statusBar().showMessage(f"{updated} média(s) enrichi(s) avec OMDb.")

    def search_tmdb_current(self) -> None:
        if not self.current_item:
            return
        if not self.tmdb.is_configured:
            QMessageBox.warning(self, "TMDb", "Ajoutez TMDB_API_KEY dans un fichier .env pour lancer la recherche.")
            return
        try:
            results = self.tmdb.search(self.current_item)
        except Exception as exc:
            QMessageBox.critical(self, "TMDb", f"Recherche impossible: {exc}")
            return
        if not results:
            QMessageBox.information(self, "TMDb", "Aucun résultat trouvé.")
            return
        dialog = MetadataMatchDialog("TMDb", self.current_item, results, self)
        if dialog.exec() == QDialog.Accepted and dialog.selected_result:
            previous_poster = self.current_item.poster_path
            item = apply_tmdb_result(self.current_item, self.tmdb.with_director(dialog.selected_result))
            item.metadata_locked = True
            if item.poster_path:
                self.tmdb.download_poster(item.poster_path)
            self.repository.upsert_media(item)
            create_portable_metadata_files(item, force=True, update=True, replace_cover=item.poster_path != previous_poster)
            self.refresh_library()

    def search_omdb_current(self) -> None:
        if not self.current_item:
            return
        if not self.omdb.is_configured:
            QMessageBox.warning(self, "OMDb", "Ajoutez OMDB_API_KEY dans un fichier .env pour lancer la recherche.")
            return
        try:
            results = self.omdb.search(self.current_item)
        except Exception as exc:
            QMessageBox.critical(self, "OMDb", f"Recherche impossible: {exc}")
            return
        if not results:
            QMessageBox.information(self, "OMDb", "Aucun résultat trouvé.")
            return
        dialog = MetadataMatchDialog("OMDb", self.current_item, results, self)
        if dialog.exec() == QDialog.Accepted and dialog.selected_result:
            previous_poster = self.current_item.poster_path
            item = apply_omdb_result(self.current_item, dialog.selected_result)
            poster = self.omdb.download_poster(dialog.selected_result)
            if poster:
                item.poster_path = str(poster.relative_to(POSTERS_DIR))
            else:
                item.poster_path = previous_poster
            item.metadata_locked = True
            self.repository.upsert_media(item)
            create_portable_metadata_files(item, force=True, update=True, replace_cover=item.poster_path != previous_poster)
            self.refresh_library()

    def edit_metadata_current(self) -> None:
        if not self.current_item:
            return
        dialog = ManualMetadataDialog(self.current_item, self)
        if dialog.exec() != QDialog.Accepted:
            return
        item = self.current_item
        item.title = dialog.title
        item.year = dialog.year
        item.director = dialog.director
        item.overview = dialog.overview
        item.metadata_locked = True
        if dialog.poster_path:
            saved_poster = save_manual_poster(dialog.poster_path)
            item.poster_path = str(saved_poster.relative_to(POSTERS_DIR))
        self.repository.upsert_media(item)
        created = create_portable_metadata_files(item, force=True, update=True, replace_cover=bool(dialog.poster_path))
        self.refresh_library()
        if created:
            self.statusBar().showMessage(f"{created} fichier(s) portable(s) mis à jour.")
        elif not source_sync_allowed_for_path(item.filepath.parent):
            self.statusBar().showMessage("Fiche enregistrée. Synchronisation portable non autorisée pour cette source.")
        else:
            self.statusBar().showMessage("Fiche enregistrée. Popinfo.txt non modifié : il appartient à une autre vidéo du dossier ou n’est pas accessible en écriture.")

    def edit_series_current(self) -> None:
        if not self.current_entry or self.current_entry.kind != "series":
            return
        dialog = SeriesMetadataDialog(self.current_entry, self)
        if dialog.exec() != QDialog.Accepted:
            return

        poster_path = None
        if dialog.poster_path:
            saved_poster = save_manual_poster(dialog.poster_path)
            poster_path = str(saved_poster.relative_to(POSTERS_DIR))

        updated_count = len(self.current_entry.items)
        portable_files_created = 0
        for item in self.current_entry.items:
            item.year = dialog.year
            item.director = dialog.director
            item.overview = dialog.overview
            if poster_path:
                item.poster_path = poster_path
            item.metadata_locked = True
            self.repository.upsert_media(item)
            portable_files_created += create_portable_metadata_files(item, force=True, update=True, replace_cover=bool(dialog.poster_path))
        self.refresh_library()
        message = f"{updated_count} épisode(s) de la série mis à jour."
        if portable_files_created:
            message += f" {portable_files_created} fichier(s) portable(s) créé(s)."
        self.statusBar().showMessage(message)


    def refresh_library(self) -> None:
        self.source_roots = [Path(source).expanduser() for source in self.repository.list_media_sources()]
        self.items = self.repository.list_available_media(self.source_roots)
        self.folder_categories = self.repository.list_folder_categories()
        self.folder_posters = self.repository.list_folder_posters()
        if self.current_series_title and not self._series_items(self.current_series_title):
            self.current_series_title = None
        if self.current_movie_folder_path and not self._movie_folder_items(self.current_movie_folder_path):
            self.current_movie_folder_path = None
        self.entries = self._visible_entries()
        self.grid.clear()
        self._thumbnail_rows = {}
        placeholder = placeholder_icon()
        nested_title = self.current_series_title or self._current_movie_folder_title()
        self.back_button.setVisible(nested_title is not None)
        self.library_context_label.setText(nested_title or "Médiathèque")

        for index, entry in enumerate(self.entries):
            if entry.kind == "header":
                list_item = QListWidgetItem(entry.title)
                list_item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                header_font = QFont()
                header_font.setPointSize(44)
                header_font.setBold(True)
                list_item.setFont(header_font)
                list_item.setFlags(Qt.NoItemFlags)
                list_item.setSizeHint(QSize(self._header_item_width(), 104))
                list_item.setData(Qt.UserRole, None)
            else:
                poster = self._poster_for_entry(entry)
                if poster:
                    self._thumbnail_rows.setdefault(poster, []).append(index)
                icon = self._thumbnail_icons.get(poster, placeholder) if poster else placeholder
                list_item = QListWidgetItem(icon, self._label_for_entry(entry))
                list_item.setTextAlignment(Qt.AlignCenter)
                list_item.setData(Qt.UserRole, index)
                list_item.setSizeHint(self._library_item_size())
            self.grid.addItem(list_item)
        self._refresh_grid_layout()
        self._request_thumbnails()
        if self.entries:
            first_media_row = next((row for row, entry in enumerate(self.entries) if entry.kind != "header"), 0)
            self.grid.setCurrentRow(first_media_row)
        else:
            self._show_empty_details()
        if self.search_field.text():
            self.apply_library_search()

    def focus_library_search(self) -> None:
        self.search_field.setFocus()
        self.search_field.selectAll()

    def apply_library_search(self, _text: str | None = None) -> None:
        """Masque les fiches qui ne correspondent pas à la recherche, sans relire la médiathèque."""
        words = search_words(self.search_field.text())
        header_row: int | None = None
        found = 0
        first_row: int | None = None
        for row, entry in enumerate(self.entries):
            if entry.kind == "header":
                header_row = row
                self.grid.setRowHidden(row, bool(words))
                continue
            visible = not words or matches_search(words, search_candidates(entry))
            self.grid.setRowHidden(row, not visible)
            if visible:
                found += 1
                if header_row is not None:
                    self.grid.setRowHidden(header_row, False)
                if first_row is None:
                    first_row = row
        self._refresh_grid_layout()
        if first_row is None:
            if words:
                self.grid.setCurrentRow(-1)
                self._show_empty_details()
                self.title_label.setText("Aucun résultat")
                self.overview_label.setText("Aucun titre ne correspond à cette recherche.")
        elif words or self.grid.currentRow() < 0:
            self.grid.setCurrentRow(first_row)
            self.select_item(first_row)
        current = self.grid.currentItem()
        if current is not None:
            self.grid.scrollToItem(current)
        if words:
            self.statusBar().showMessage(f"{found} résultat(s) pour « {self.search_field.text().strip()} ».")
        else:
            self.show_media_count_status()

    def _set_search_text(self, text: str) -> None:
        """Change le texte cherché sans filtrer tout de suite : la grille va être reconstruite."""
        self.search_field.blockSignals(True)
        self.search_field.setText(text)
        self.search_field.blockSignals(False)
        self.search_clear_action.setVisible(bool(text))

    def _remember_search(self) -> None:
        if not (self.current_series_title or self.current_movie_folder_path):
            self._search_before_folder = self.search_field.text()
        self._set_search_text("")

    def _header_item_width(self) -> int:
        return max(1, self.grid.viewport().width() - 2 * self.grid.spacing())

    def _library_item_size(self) -> QSize:
        scale = self.library_zoom / 100
        return QSize(round(144 * scale) + 40, round(216 * scale) + 102)

    def change_library_zoom(self, step: int) -> None:
        zoom = max(50, min(200, self.library_zoom + step))
        if zoom == self.library_zoom:
            return
        self.library_zoom = zoom
        self.grid.setIconSize(QSize(round(144 * zoom / 100), round(216 * zoom / 100)))
        self._refresh_grid_layout()
        self._request_thumbnails()
        current = self.grid.currentItem()
        if current is not None:
            self.grid.scrollToItem(current)
        self.statusBar().showMessage(f"Zoom de la médiathèque : {zoom} %", 2000)

    def _refresh_grid_layout(self) -> None:
        if not hasattr(self, "grid"):
            return
        header_width = self._header_item_width()
        for row, entry in enumerate(getattr(self, "entries", [])):
            item = self.grid.item(row)
            if item is not None:
                item.setSizeHint(QSize(header_width, 104) if entry.kind == "header" else self._library_item_size())
        self.grid.doItemsLayout()
        self.grid.updateGeometries()
        self.grid.viewport().update()

    def show_media_count_status(self) -> None:
        self.statusBar().showMessage(f"{len(self.items)} média(s) trouvé(s).")

    def select_item(self, row: int) -> None:
        if row < 0 or row >= len(self.entries):
            self.current_item = None
            self.current_entry = None
            return
        entry = self.entries[row]
        self.current_entry = entry
        if entry.kind == "header":
            self.current_item = None
            return
        if entry.kind == "movie_folder":
            self._show_movie_folder_details(entry)
            return
        if entry.kind == "series":
            self._show_series_details(entry)
            return

        item = entry.items[0]
        self.current_item = item
        self.play_button.setText("Visionner")
        self.play_button.setEnabled(True)
        self.title_label.setText(item.title)
        meta = [media_type_label(item.media_type)]
        if item.year:
            meta.append(str(item.year))
        if item.runtime_minutes:
            meta.append(format_runtime(item.runtime_minutes))
        if item.vote_average:
            meta.append(f"{item.vote_average:.1f}/10")
        if item.director:
            meta.append(f"Réalisateur: {item.director}")
        if item.media_type == "tv" and item.season and item.episode:
            meta.append(f"S{item.season:02d}E{item.episode:02d}")
        self.meta_label.setText(" | ".join(meta))
        self.overview_label.setText(item.overview or "Résumé non disponible.")
        self.path_label.setText(str(item.filepath))
        self._set_detail_poster(item)

    def show_current_entry_fullscreen(self) -> None:
        if not self.current_entry or self.current_entry.kind == "header":
            return
        theme_name = self.repository.get_setting("theme") or DEFAULT_THEME
        dialog = FullscreenEntryDialog(self.current_entry, THEMES.get(theme_name, THEMES[DEFAULT_THEME]), self)
        dialog.exec()
        self.grid.setFocus()

    def play_current(self) -> None:
        if self.current_entry and self.current_entry.kind == "movie_folder":
            self.open_movie_folder(self.current_entry)
            return
        if self.current_entry and self.current_entry.kind == "series":
            self.open_series_folder(self.current_entry.title)
            return
        if not self.current_item:
            return
        self.play_video(self.current_item.filepath)

    def play_video(self, path: str | Path) -> None:
        try:
            open_media(path, self.repository.get_setting("video_player"))
        except OSError as error:
            QMessageBox.warning(self, "Lecture impossible", f"Impossible d’ouvrir la vidéo :\n{error}")

    def activate_item(self, _item: QListWidgetItem) -> None:
        if self.current_entry and self.current_entry.kind == "header":
            return
        if self.current_entry and self.current_entry.kind == "movie_folder":
            self.open_movie_folder(self.current_entry)
            return
        if self.current_entry and self.current_entry.kind == "series":
            self.open_series_folder(self.current_entry.title)
        else:
            self.show_current_entry_fullscreen()

    def show_library_context_menu(self, position: QPoint) -> None:
        list_item = self.grid.itemAt(position)
        if not list_item:
            return
        row = self.grid.row(list_item)
        if row < 0 or row >= len(self.entries):
            return
        self.grid.setCurrentRow(row)
        entry = self.entries[row]
        if entry.kind == "header":
            return
        if entry.kind == "movie_folder":
            menu = QMenu(self)
            open_folder_action = QAction("Ouvrir le dossier de films", self)
            open_folder_action.triggered.connect(lambda: self.open_movie_folder(entry))
            menu.addAction(open_folder_action)
            poster_action = QAction("Choisir un visuel", self)
            poster_action.triggered.connect(lambda: self.choose_movie_folder_poster(entry))
            menu.addAction(poster_action)
            description_action = QAction("Modifier la description", self)
            description_action.triggered.connect(lambda: self.edit_movie_folder_description(entry))
            menu.addAction(description_action)
            menu.exec(self.grid.mapToGlobal(position))
            return
        if entry.kind == "series":
            menu = QMenu(self)
            edit_series_action = QAction("Modifier la série", self)
            edit_series_action.triggered.connect(self.edit_series_current)
            menu.addAction(edit_series_action)
            menu.exec(self.grid.mapToGlobal(position))
            return

        menu = QMenu(self)
        tmdb_action = QAction("Recherche TMDb", self)
        tmdb_action.triggered.connect(self.search_tmdb_current)
        menu.addAction(tmdb_action)

        omdb_action = QAction("Recherche OMDb", self)
        omdb_action.triggered.connect(self.search_omdb_current)
        menu.addAction(omdb_action)

        manual_action = QAction("Recherche manuelle", self)
        manual_action.triggered.connect(self.edit_metadata_current)
        menu.addAction(manual_action)

        menu.exec(self.grid.mapToGlobal(position))

    def open_series_folder(self, title: str) -> None:
        self._remember_search()
        self.current_series_title = title
        self.current_movie_folder_path = None
        self.refresh_library()

    def open_movie_folder(self, entry: LibraryEntry) -> None:
        if not entry.folder_path:
            return
        self._remember_search()
        self.current_movie_folder_path = entry.folder_path
        self.current_series_title = None
        self.refresh_library()

    def choose_movie_folder_poster(self, entry: LibraryEntry) -> None:
        if not entry.folder_path:
            return
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Choisir un visuel de dossier",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if not filename:
            return
        try:
            saved_poster = (write_folder_cover(Path(entry.folder_path), Path(filename))
                            if source_sync_allowed_for_path(Path(entry.folder_path)) else save_manual_poster(Path(filename)))
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Visuel du dossier", f"Impossible d'enregistrer le visuel : {error}")
            return
        poster_path = str(saved_poster)
        self.repository.set_folder_poster(entry.folder_path, poster_path)
        self.refresh_library()
        self.statusBar().showMessage("Visuel du dossier de films enregistré.")

    def edit_movie_folder_description(self, entry: LibraryEntry) -> None:
        if not entry.folder_path:
            return
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Description du dossier")
        dialog.setLabelText("Résumé, biographie ou présentation :")
        dialog.setOption(QInputDialog.UsePlainTextEditForTextInput)
        dialog.setTextValue(entry.folder_description)
        dialog.resize(620, 520)
        if dialog.exec() != QDialog.Accepted:
            return
        description = dialog.textValue()
        try:
            self.repository.set_setting("folder_description:" + entry.folder_path, description.strip())
            if source_sync_allowed_for_path(Path(entry.folder_path)):
                write_folder_description(Path(entry.folder_path), description.strip())
        except OSError as error:
            QMessageBox.warning(self, "Description du dossier", f"Impossible d'enregistrer la description : {error}")
            return
        self.refresh_library()
        for row, candidate in enumerate(self.entries):
            if candidate.kind == "movie_folder" and candidate.folder_path == entry.folder_path:
                self.grid.setCurrentRow(row)
                break
        self.statusBar().showMessage("Description du dossier enregistrée.")

    def _build_remote_section(self) -> QWidget:
        section = QWidget()
        section.setObjectName("optionSection")
        layout = QVBoxLayout(section)
        layout.setContentsMargins(16, 16, 16, 16)
        title = QLabel("Télécommande")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        hint = QLabel(
            "Si votre télécommande ne fonctionne pas avec les boutons par défaut, assignez-lui ses propres boutons. "
            "Un bouton assigné s’ajoute aux boutons par défaut, qui restent actifs. Les boutons interceptés par le "
            "système (volume, touches multimédia…) ne peuvent pas être assignés. Ces réglages sont propres à cet ordinateur."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        for column, text in enumerate(("Action", "Par défaut", "Boutons assignés")):
            header = QLabel(f"<b>{text}</b>")
            grid.addWidget(header, 0, column)
        for row, (action, label, defaults) in enumerate(remote_bindings.ACTIONS, start=1):
            grid.addWidget(QLabel(label), row, 0)
            default_label = QLabel(defaults)
            default_label.setWordWrap(True)
            default_label.setStyleSheet("color: gray;")
            grid.addWidget(default_label, row, 1)
            assigned = QLabel()
            assigned.setWordWrap(True)
            self.remote_labels[action] = assigned
            grid.addWidget(assigned, row, 2)
            assign_button = QPushButton("Assigner…")
            assign_button.clicked.connect(lambda _=False, action=action: self.assign_remote_button(action))
            grid.addWidget(assign_button, row, 3)
            clear_button = QPushButton("Effacer")
            clear_button.clicked.connect(lambda _=False, action=action: self.clear_remote_buttons(action))
            grid.addWidget(clear_button, row, 4)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 2)
        layout.addLayout(grid)
        reset_row = QHBoxLayout()
        reset_button = QPushButton("Revenir aux boutons par défaut")
        reset_button.clicked.connect(lambda: self.clear_remote_buttons(None))
        reset_row.addWidget(reset_button)
        reset_row.addStretch()
        layout.addLayout(reset_row)
        self.refresh_remote_labels()
        return section

    def refresh_remote_labels(self) -> None:
        for action, label in self.remote_labels.items():
            names = [remote_bindings.describe(b) for b in self.remote.bindings.get(action, [])]
            label.setText(", ".join(names) if names else "—")

    def _save_remote_bindings(self) -> None:
        self.repository.set_setting(remote_bindings.SETTING_KEY, self.remote.dump())
        self.refresh_remote_labels()

    def assign_remote_button(self, action: str) -> None:
        label = remote_bindings.ACTION_LABELS[action]
        dialog = RemoteCaptureDialog(label, self)
        self.remote.paused = True
        try:
            accepted = dialog.exec() == QDialog.Accepted
        finally:
            self.remote.paused = False
        if not accepted or dialog.binding is None:
            return
        error = self.remote.add(action, dialog.binding)
        if error:
            QMessageBox.warning(self, "Télécommande", error)
            return
        self._save_remote_bindings()
        self.statusBar().showMessage(f"« {remote_bindings.describe(dialog.binding)} » assigné à « {label} ».")

    def clear_remote_buttons(self, action: str | None) -> None:
        if action is None and self.remote.bindings and QMessageBox.question(
            self, "Télécommande", "Effacer tous les boutons assignés et revenir aux boutons par défaut ?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        self.remote.clear(action)
        self._save_remote_bindings()

    def open_current_context_menu(self) -> None:
        if self.tabs.currentIndex() != 0:
            return
        item = self.grid.currentItem()
        if item is not None:
            self.show_library_context_menu(self.grid.visualItemRect(item).center())

    def go_library_home(self) -> None:
        self.tabs.setCurrentIndex(0)
        self._search_before_folder = ""
        if self.current_series_title or self.current_movie_folder_path:
            self.close_library_folder()
        self.search_field.clear()
        for row, entry in enumerate(self.entries):
            if entry.kind != "header":
                self.grid.setCurrentRow(row)
                break
        self.grid.scrollToTop()
        self.grid.setFocus()

    def navigate_library_back(self) -> None:
        in_folder = self.current_series_title or self.current_movie_folder_path
        if self.search_field.text() and (self.search_field.hasFocus() or not in_folder):
            self.search_field.clear()
        elif in_folder:
            self.close_library_folder()
        self.grid.setFocus()

    def close_library_folder(self) -> None:
        self.current_series_title = None
        self.current_movie_folder_path = None
        self._set_search_text(self._search_before_folder)
        self._search_before_folder = ""
        self.refresh_library()

    def _show_empty_details(self) -> None:
        self.current_item = None
        self.current_entry = None
        self.poster_label.setText("Aucune affiche")
        self.title_label.setText("Médiathèque vide")
        self.meta_label.setText("")
        self.overview_label.setText("Choisissez un dossier puis lancez un scan.")
        self.path_label.setText("")
        self.play_button.setText("Visionner")
        self.play_button.setEnabled(False)

    def _show_series_details(self, entry: LibraryEntry) -> None:
        self.current_item = None
        reference_item = entry.items[0]
        seasons = sorted({item.season for item in entry.items if item.season})
        meta = ["SERIE", f"{len(entry.items)} épisode(s)"]
        if reference_item.year:
            meta.append(str(reference_item.year))
        if seasons:
            meta.append(f"{len(seasons)} saison(s)")
        if reference_item.runtime_minutes:
            meta.append(format_runtime(reference_item.runtime_minutes))
        if reference_item.director:
            meta.append(f"Réalisateur: {reference_item.director}")
        self.title_label.setText(entry.title)
        self.meta_label.setText(" | ".join(meta))
        self.overview_label.setText(reference_item.overview or "Ouvrez la série pour afficher ses épisodes.")
        self.path_label.setText("")
        self.play_button.setText("Ouvrir la série")
        self.play_button.setEnabled(True)
        self._set_detail_poster(reference_item)

    def _show_movie_folder_details(self, entry: LibraryEntry) -> None:
        self.current_item = None
        reference_item = entry.items[0]
        movie_titles = "\n".join(f"- {item.title}" for item in entry.items[:20])
        if len(entry.items) > 20:
            movie_titles += f"\n- ... {len(entry.items) - 20} autre(s) film(s)"
        self.title_label.setText(entry.title)
        self.meta_label.setText(f"Dossier de films | {len(entry.items)} film(s)")
        self.overview_label.setText(entry.folder_description or movie_titles or "Aucun film dans ce dossier.")
        self.path_label.setText(entry.folder_path or "")
        self.play_button.setText("Ouvrir le dossier")
        self.play_button.setEnabled(True)
        self._set_detail_poster_for_movie_folder(entry, reference_item)

    def _visible_entries(self) -> list[LibraryEntry]:
        if self.current_series_title:
            return [
                LibraryEntry("episode", item.title, [item])
                for item in self._series_items(self.current_series_title)
            ]
        if self.current_movie_folder_path:
            return [
                LibraryEntry("movie", item.title, [item])
                for item in self._movie_folder_items(self.current_movie_folder_path)
            ]

        entries: list[LibraryEntry] = []
        movies: list[LibraryEntry] = []
        movie_folder_groups: dict[str, list[MediaItem]] = {}
        movie_folder_titles: dict[str, str] = {}
        series_groups: dict[str, list[MediaItem]] = {}
        series_titles: dict[str, str] = {}
        for item in self.items:
            if item.media_type == "tv":
                key = series_key(item.title)
                series_groups.setdefault(key, []).append(item)
                series_titles.setdefault(key, item.title)
            else:
                movie_folder = self._movie_folder_for_item(item)
                if movie_folder:
                    folder_path, folder_title = movie_folder
                    movie_folder_groups.setdefault(folder_path, []).append(item)
                    movie_folder_titles.setdefault(folder_path, folder_title)
                else:
                    movies.append(LibraryEntry("movie", item.title, [item]))

        series_entries: list[LibraryEntry] = []
        for key, group_items in series_groups.items():
            group_items.sort(key=episode_sort_key)
            series_entries.append(LibraryEntry("series", series_titles[key], group_items))

        movie_folder_entries: list[LibraryEntry] = []
        for folder_path, group_items in movie_folder_groups.items():
            group_items.sort(key=lambda item: item.title.casefold())
            portable_poster = folder_cover(Path(folder_path))
            local_description = self.repository.get_setting("folder_description:" + folder_path)
            movie_folder_entries.append(
                LibraryEntry(
                    "movie_folder", movie_folder_titles[folder_path], group_items, folder_path,
                    local_description if local_description is not None else read_folder_description(Path(folder_path)),
                    self.folder_posters.get(folder_path) or (str(portable_poster) if portable_poster else None),
                )
            )

        movie_entries = [*movie_folder_entries, *movies]
        movie_entries.sort(key=lambda entry: entry.title.casefold())
        series_entries.sort(key=lambda entry: entry.title.casefold())
        if movie_entries:
            entries.append(LibraryEntry("header", "Films", []))
            entries.extend(movie_entries)
        if series_entries:
            entries.append(LibraryEntry("header", "Séries", []))
            entries.extend(series_entries)
        return entries

    def _series_items(self, title: str) -> list[MediaItem]:
        key = series_key(title)
        episodes = [
            item for item in self.items
            if item.media_type == "tv" and series_key(item.title) == key
        ]
        return sorted(episodes, key=episode_sort_key)

    def _movie_folder_items(self, folder_path: str) -> list[MediaItem]:
        movies = [
            item for item in self.items
            if item.media_type != "tv" and self._movie_folder_path_for_item(item) == folder_path
        ]
        return sorted(movies, key=lambda item: item.title.casefold())

    def _movie_folder_for_item(self, item: MediaItem) -> tuple[str, str] | None:
        folder_path = self._movie_folder_path_for_item(item)
        if not folder_path:
            return None
        folder = Path(folder_path)
        return folder_path, folder.name or folder_path

    def _movie_folder_path_for_item(self, item: MediaItem) -> str | None:
        root = self._source_root_for_item(item)
        if not root:
            return None
        category, category_folder = category_for_path(root, item.filepath, self.folder_categories)
        if category != "movie_folder" or not category_folder:
            return None
        return str(category_folder)

    def _source_root_for_item(self, item: MediaItem) -> Path | None:
        roots = getattr(self, "source_roots", None) or [
            Path(source).expanduser() for source in self.repository.list_media_sources()
        ]
        matches = []
        for root in roots:
            try:
                item.filepath.expanduser().relative_to(root)
            except ValueError:
                continue
            matches.append(root)
        if not matches:
            return None
        return max(matches, key=lambda root: len(root.parts))

    def _current_movie_folder_title(self) -> str | None:
        if not self.current_movie_folder_path:
            return None
        folder = Path(self.current_movie_folder_path)
        return folder.name or self.current_movie_folder_path

    def _label_for_entry(self, entry: LibraryEntry) -> str:
        if entry.kind == "movie_folder":
            return f"{entry.title}\nDossier de films\n{len(entry.items)} film(s)"
        if entry.kind == "series":
            seasons = sorted({item.season for item in entry.items if item.season})
            season_label = f"{len(seasons)} saison(s)" if seasons else "Série"
            return f"{entry.title}\n{season_label}\n{len(entry.items)} épisode(s)"

        item = entry.items[0]
        label = item.title
        if item.year:
            label += f"\n{item.year}"
        if entry.kind == "episode" and item.season and item.episode:
            label += f"\nS{item.season:02d}E{item.episode:02d}"
        return label

    def _poster_for_entry(self, entry: LibraryEntry) -> str | None:
        if entry.kind == "movie_folder":
            poster = local_poster_path(entry.folder_poster)
            if poster and poster.exists():
                return str(poster)
        poster = local_poster_path(entry.items[0].poster_path)
        return str(poster) if poster else None

    def _request_thumbnails(self) -> None:
        ratio = self.devicePixelRatioF()
        size = QSize(round(self.grid.iconSize().width() * ratio), round(self.grid.iconSize().height() * ratio))
        self.thumbnails.request(list(self._thumbnail_rows), size)
        self._visible_thumbnails_timer.start()

    def _prioritize_visible_thumbnails(self) -> None:
        area = self.grid.viewport().rect()
        rows = {row for row in range(self.grid.count())
                if not self.grid.isRowHidden(row) and self.grid.visualItemRect(self.grid.item(row)).intersects(area)}
        self.thumbnails.prioritize([path for path, used in self._thumbnail_rows.items() if rows.intersection(used)])

    def _show_thumbnail(self, path: str, _size: QSize, image: QImage) -> None:
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(self.devicePixelRatioF())
        icon = QIcon(pixmap)
        self._thumbnail_icons[path] = icon
        for row in self._thumbnail_rows.get(path, ()):
            list_item = self.grid.item(row)
            if list_item is not None:
                list_item.setIcon(icon)

    def _detail_pixmap(self, poster: Path) -> QPixmap:
        image = self.thumbnails.cache.load(str(poster), self.poster_label.size())
        if image is not None:
            return QPixmap.fromImage(image)
        return QPixmap(str(poster))

    def closeEvent(self, event) -> None:
        self.thumbnails.stop()
        super().closeEvent(event)

    def _set_detail_poster(self, item: MediaItem) -> None:
        poster = local_poster_path(item.poster_path)
        if not poster or not poster.exists():
            self.poster_label.setText("Aucune affiche")
            self.poster_label.setPixmap(QPixmap())
            return
        pixmap = self._detail_pixmap(poster).scaled(self.poster_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.poster_label.setText("")
        self.poster_label.setPixmap(pixmap)

    def _set_detail_poster_for_movie_folder(self, entry: LibraryEntry, fallback_item: MediaItem) -> None:
        poster_path = entry.folder_poster
        poster = local_poster_path(poster_path)
        if poster and poster.exists():
            pixmap = self._detail_pixmap(poster).scaled(self.poster_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.poster_label.setText("")
            self.poster_label.setPixmap(pixmap)
            return
        self._set_detail_poster(fallback_item)


class StartupDialog(QDialog):
    def __init__(
        self,
        theme: dict[str, str],
        parent: QWidget | None = None,
        message: str = "actualisation de la bibliothèque",
        wait: str = "Merci de patienter",
        status: str = "scan en cours...",
        cancellable: bool = False,
    ) -> None:
        super().__init__(parent)
        self.theme = theme
        self.cancel_requested = False
        self.cancellable = cancellable
        self.setWindowTitle("Popcornana")
        self.setModal(True)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        image_width = 286
        image_height = 286
        margin = 22
        width = image_width + margin * 2
        height = image_height + (222 if cancellable else 172)
        self.setFixedSize(width, height)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(10)

        image_label = QLabel()
        image_label.setAlignment(Qt.AlignCenter)
        if STARTUP_IMAGE_PATH.exists():
            image = QPixmap(str(STARTUP_IMAGE_PATH)).scaled(
                image_width,
                image_height,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            image_label.setPixmap(image)
            image_width = image.width()
        image_label.setFixedSize(image_width, image_height)
        version_label = QLabel(f"v{APP_VERSION}", image_label)
        version_label.setObjectName("startupVersion")
        version_label.setAlignment(Qt.AlignCenter)
        displayed_image = image_label.pixmap()
        rendered_height = displayed_image.height() if not displayed_image.isNull() else image_height
        # Place the version below the program name in the left part of the logo.
        version_label.setGeometry(
            0, (image_height - rendered_height) // 2 + round(rendered_height * 0.44),
            round(image_width * 0.39), 16,
        )
        layout.addWidget(image_label, alignment=Qt.AlignHCenter)

        message_label = QLabel(message)
        message_label.setAlignment(Qt.AlignCenter)
        message_label.setObjectName("startupMessage")
        message_label.setWordWrap(True)
        message_label.setFixedSize(image_width, 42)
        layout.addWidget(message_label, alignment=Qt.AlignHCenter)

        wait_label = QLabel(wait)
        wait_label.setAlignment(Qt.AlignCenter)
        wait_label.setObjectName("startupWait")
        wait_label.setFixedWidth(image_width)
        layout.addWidget(wait_label, alignment=Qt.AlignHCenter)

        self.status_label = QLabel(status)
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setObjectName("startupStatus")
        self.status_label.setWordWrap(True)
        self.status_label.setFixedSize(image_width, 34)
        layout.addWidget(self.status_label, alignment=Qt.AlignHCenter)

        if cancellable:
            cancel_button = QPushButton("Annuler")
            cancel_button.setAutoDefault(False)
            cancel_button.clicked.connect(self.request_cancel)
            layout.addWidget(cancel_button, alignment=Qt.AlignHCenter)

        layout.addStretch()

        self.apply_theme()

    def apply_theme(self) -> None:
        version_color = QColor(self.theme["FG"])
        self.setStyleSheet(
            f"""
            QDialog {{
                background: {self.theme["BG"]};
                color: {self.theme["FG"]};
                border: 1px solid {self.theme["ACCENT"]};
            }}
            QLabel#startupVersion {{
                color: rgba({version_color.red()}, {version_color.green()}, {version_color.blue()}, 160);
                font-size: 10px;
                font-weight: 400;
                background: transparent;
            }}
            QLabel#startupMessage {{
                color: {self.theme["FG"]};
                font-size: 16px;
                font-weight: 700;
            }}
            QLabel#startupWait {{
                color: {self.theme["FG"]};
                font-size: 13px;
                font-weight: 600;
            }}
            QLabel#startupStatus {{
                color: {self.theme["ACCENT"]};
                font-size: 12px;
                font-weight: 600;
            }}
            """
        )

    def show_centered_over_parent(self) -> None:
        parent = self.parentWidget()
        if parent:
            parent_geometry = parent.frameGeometry()
            position = parent_geometry.center() - self.rect().center()
            position.setY(max(parent_geometry.top() + 24, position.y() - 90))
            self.move(position)
        self.show()

    def keyPressEvent(self, event) -> None:
        # Échap fermerait la fenêtre alors que le travail continue : il demande l'annulation quand elle est possible.
        if event.key() in (Qt.Key_Escape, Qt.Key_Back):
            if self.cancellable:
                self.request_cancel()
            return
        super().keyPressEvent(event)

    def set_status(self, message: str) -> None:
        if not self.cancel_requested:
            self.status_label.setText(message)

    def request_cancel(self) -> None:
        self.status_label.setText("annulation demandée...")
        self.cancel_requested = True

    def is_cancel_requested(self) -> bool:
        return self.cancel_requested


class FullscreenEntryDialog(QDialog):
    def __init__(self, entry: LibraryEntry, theme: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry = entry
        self.theme = theme
        self.setWindowTitle(entry.title)
        self.setModal(True)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

        screen = QApplication.primaryScreen()
        screen_geometry = screen.availableGeometry() if screen else None
        screen_width = screen_geometry.width() if screen_geometry else 1280
        screen_height = screen_geometry.height() if screen_geometry else 800
        window_width = max(736, int(screen_width * 0.575)) // 2
        window_height = round(max(672, int(screen_height * 0.96)) * 2 / 3)
        text_width = window_width - 32
        self.resize(window_width, window_height)
        self._center_on_screen()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)

        poster_label = QLabel()
        poster_label.setObjectName("fullscreenPoster")
        poster_label.setFixedSize(72, 108)
        poster_label.setAlignment(Qt.AlignCenter)
        poster = local_poster_path(entry.folder_poster or (entry.items[0].poster_path if entry.items else None))
        if poster and poster.exists():
            pixmap = QPixmap(str(poster)).scaled(72, 108, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            poster_label.setPixmap(pixmap)
        else:
            poster_label.setText("Aucune affiche")
        layout.addWidget(poster_label, alignment=Qt.AlignHCenter)
        layout.addSpacing(0)

        title_label = QLabel(wrap_long_title(entry.title))
        title_label.setObjectName("fullscreenTitle")
        title_label.setWordWrap(True)
        title_label.setAlignment(Qt.AlignLeft)
        title_label.setFixedWidth(text_width - 18)
        title_scroll = QScrollArea()
        title_scroll.setObjectName("fullscreenTitleScroll")
        title_scroll.setFrameShape(QScrollArea.NoFrame)
        title_scroll.setWidgetResizable(True)
        title_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        title_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        title_scroll.setFixedWidth(text_width)
        title_scroll.setMinimumHeight(36)
        title_scroll.setMaximumHeight(54)
        title_scroll.setWidget(title_label)
        layout.addWidget(title_scroll, alignment=Qt.AlignHCenter)

        meta_label = QLabel(fullscreen_meta_text(entry))
        meta_label.setObjectName("fullscreenMeta")
        meta_label.setWordWrap(True)
        meta_label.setAlignment(Qt.AlignLeft)
        meta_label.setFixedWidth(text_width)
        meta_scroll = QScrollArea()
        meta_scroll.setObjectName("fullscreenMetaScroll")
        meta_scroll.setFrameShape(QScrollArea.NoFrame)
        meta_scroll.setWidgetResizable(True)
        meta_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        meta_scroll.setFixedSize(text_width, 48)
        meta_scroll.setWidget(meta_label)
        layout.addWidget(meta_scroll, alignment=Qt.AlignHCenter)

        overview_label = QLabel(fullscreen_overview_text(entry))
        overview_label.setObjectName("fullscreenOverview")
        overview_label.setWordWrap(True)
        overview_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        overview_label.setContentsMargins(0, 0, 28, 0)
        overview_label.setFixedWidth(text_width - 28)
        overview_scroll = QScrollArea()
        overview_scroll.setObjectName("fullscreenOverviewScroll")
        overview_scroll.setWidgetResizable(True)
        overview_scroll.setFrameShape(QScrollArea.NoFrame)
        overview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        overview_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        overview_scroll.setFixedWidth(text_width)
        overview_scroll.setMinimumHeight(60)
        overview_scroll.setWidget(overview_label)
        layout.addWidget(overview_scroll, stretch=1, alignment=Qt.AlignHCenter)

        button_row = QHBoxLayout()
        button_row.setContentsMargins(0, 0, 0, 0)
        button_row.setSpacing(8)
        return_button = QPushButton("Retour à la liste")
        self.return_button = return_button
        return_button.setFixedHeight(64)
        return_button.clicked.connect(self.accept)
        back_shortcut = QShortcut(QKeySequence(Qt.Key_Back), self)
        back_shortcut.setAutoRepeat(False)
        back_shortcut.activated.connect(self.accept)
        watch_button = QPushButton("Ouvrir le dossier" if entry.kind == "movie_folder" else "Visionner")
        watch_button.setFixedHeight(64)
        watch_button.setEnabled(bool(entry.items))
        self.watch_button = watch_button
        watch_button.setDefault(True)
        watch_button.clicked.connect(self.watch_entry)
        button_row.addWidget(return_button, stretch=1)
        button_row.addWidget(watch_button, stretch=1)
        layout.addLayout(button_row)

        self.apply_theme()
        self._apply_reading_fonts(title_label, meta_label, overview_label, return_button, watch_button)
        self._fit_scroll_label(title_scroll, title_label, text_width - 18, 36, 54)
        self._fit_wrapped_label(meta_label, text_width)
        for widget in [self, *self.findChildren(QWidget)]:
            widget.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Left, Qt.Key_Right):
            # Le bouton par défaut sert d'état : sous macOS, les boutons n'ont pas toujours le focus clavier.
            current = self.return_button if self.return_button.isDefault() else self.watch_button
            target = self.return_button if current is self.watch_button else self.watch_button
            if target.isEnabled():
                target.setFocus(Qt.OtherFocusReason)
                target.setDefault(True)
            return True
        if event.type() == QEvent.KeyPress and event.key() in VALIDATE_KEYS:
            if not event.isAutoRepeat():
                button = self.return_button if self.return_button.isDefault() else self.watch_button
                if button.isEnabled():
                    button.click()
            return True
        if event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            if event.button() in (Qt.RightButton, Qt.BackButton):
                if event.type() == QEvent.MouseButtonRelease:
                    self.accept()
                return True
        if event.type() == QEvent.ContextMenu:
            return True
        return super().eventFilter(watched, event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._center_on_screen()
        QTimer.singleShot(0, self._center_on_screen)
        QTimer.singleShot(0, lambda: self.watch_button.setFocus(Qt.OtherFocusReason))

    def _center_on_screen(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if not screen:
            return
        frame = self.frameGeometry()
        frame.moveCenter(screen.availableGeometry().center())
        self.move(frame.topLeft())

    def watch_entry(self) -> None:
        if self.entry.kind == "movie_folder":
            self.accept()
            self.parent().open_movie_folder(self.entry)
            return
        if not self.entry.items:
            return
        self.parent().play_video(self.entry.items[0].filepath)

    def _fit_wrapped_label(self, label: QLabel, width: int) -> None:
        bounds = label.fontMetrics().boundingRect(
            QRect(0, 0, width, 2000),
            Qt.TextWordWrap | Qt.AlignLeft,
            label.text(),
        )
        label.setMinimumHeight(bounds.height() + 10)

    def _fit_scroll_label(
        self,
        scroll_area: QScrollArea,
        label: QLabel,
        width: int,
        minimum_height: int,
        maximum_height: int,
    ) -> None:
        bounds = label.fontMetrics().boundingRect(
            QRect(0, 0, width, 2000),
            Qt.TextWordWrap | Qt.AlignLeft,
            label.text(),
        )
        content_height = bounds.height() + 12
        label.setMinimumHeight(content_height)
        scroll_area.setFixedHeight(max(minimum_height, min(content_height, maximum_height)))

    def _apply_reading_fonts(
        self,
        title_label: QLabel,
        meta_label: QLabel,
        overview_label: QLabel,
        return_button: QPushButton,
        watch_button: QPushButton,
    ) -> None:
        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title_label.setFont(title_font)

        meta_font = QFont()
        meta_font.setPointSize(11)
        meta_font.setBold(True)
        meta_label.setFont(meta_font)

        overview_font = QFont()
        overview_font.setPointSize(12)
        overview_label.setFont(overview_font)

        button_font = QFont()
        button_font.setPointSize(11)
        button_font.setBold(True)
        return_button.setFont(button_font)
        watch_button.setFont(button_font)

    def apply_theme(self) -> None:
        self.setStyleSheet(
            f"""
            QDialog {{
                background: {self.theme["BG"]};
                color: {self.theme["FG"]};
            }}
            QLabel#fullscreenPoster {{
                background: {self.theme["FIELD"]};
                color: {self.theme["FIELD_FG"]};
                border: 1px solid {self.theme["PANEL"]};
            }}
            QLabel#fullscreenTitle {{
                color: {self.theme["FG"]};
                font-size: 22px;
                font-weight: 800;
            }}
            QScrollArea#fullscreenTitleScroll, QScrollArea#fullscreenMetaScroll,
            QScrollArea#fullscreenMetaScroll > QWidget,
            QScrollArea#fullscreenMetaScroll > QWidget > QWidget {{
                background: transparent;
                border: none;
            }}
            QLabel#fullscreenMeta {{
                color: {self.theme["ACCENT"]};
                font-size: 14px;
                font-weight: 700;
            }}
            QLabel#fullscreenOverview {{
                color: {self.theme["FG"]};
                font-size: 16px;
                line-height: 130%;
            }}
            QScrollArea#fullscreenOverviewScroll {{
                background: transparent;
                border: none;
            }}
            QPushButton {{
                background: {self.theme["FIELD"]};
                color: {self.theme["FIELD_FG"]};
                border: 1px solid {self.theme["ACCENT"]};
                border-radius: 6px;
                padding: 6px 8px;
                min-height: 50px;
                max-height: 50px;
                font-size: 14px;
                font-weight: 700;
            }}
            QPushButton:hover, QPushButton:focus {{
                background: {self.theme["ACCENT"]};
                color: {self.theme["BG"]};
            }}
            """
        )


class MetadataMatchDialog(QDialog):
    def __init__(self, source_name: str, item: MediaItem, results: list, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.selected_result = None
        self.results = results
        self.setWindowTitle(f"Validation {source_name}")
        self.resize(560, 420)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Fichier: {item.filepath.name}"))

        self.list_widget = QListWidget()
        for index, result in enumerate(results):
            year = f" ({result.year})" if result.year else ""
            score = f" - score {result.score:.0f}" if result.score is not None else ""
            row = QListWidgetItem(f"{result.title}{year}{score}")
            row.setData(Qt.UserRole, index)
            self.list_widget.addItem(row)
        if results:
            self.list_widget.setCurrentRow(0)
        layout.addWidget(self.list_widget)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Ignore | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.Ignore).clicked.connect(self.reject)
        layout.addWidget(buttons)

    def accept(self) -> None:
        row = self.list_widget.currentRow()
        if row >= 0:
            self.selected_result = self.results[row]
        super().accept()


class MediaSourcesDialog(QDialog):
    def __init__(self, sources: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._removed_sources: set[str] = set()
        self.sync_checkboxes: dict[str, QCheckBox] = {}
        self.setWindowTitle("Gérer les sources")
        self.resize(860, 460)

        layout = QVBoxLayout(self)
        self.table = QTableWidget(len(sources), 4)
        self.table.setHorizontalHeaderLabels(["Source", "Etat", "Synchro autorisée", "Format"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().resizeSection(0, 500)
        self.table.horizontalHeader().resizeSection(1, 100)
        self.table.horizontalHeader().resizeSection(2, 150)
        self.table.horizontalHeader().resizeSection(3, 80)
        layout.addWidget(self.table)

        for row, source in enumerate(sources):
            self._add_source_row(row, source)

        footer_layout = QHBoxLayout()
        sync_hint = QLabel(
            "<b>ATTENTION:</b> Cochez <b>Synchro autorisée</b> si vous souhaitez que Popcornana "
            "enregistre les affiches et descriptions dans les dossiers sources."
        )
        sync_hint.setWordWrap(True)
        footer_layout.addWidget(sync_hint, stretch=1)
        controls_layout = QVBoxLayout()
        actions_layout = QHBoxLayout()
        actions_layout.addStretch()
        remove_button = QPushButton("Supprimer la source")
        remove_button.clicked.connect(self.remove_selected_sources)
        actions_layout.addWidget(remove_button)
        controls_layout.addLayout(actions_layout)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        controls_layout.addWidget(buttons)
        footer_layout.addLayout(controls_layout)
        layout.addLayout(footer_layout)

    def _add_source_item(self, source: str) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self._add_source_row(row, source)

    def _add_source_row(self, row: int, source: str) -> None:
        source_path = Path(source).expanduser()
        marker = read_source_marker(source_path)
        available = source_path.exists()

        source_item = QTableWidgetItem(source)
        source_item.setData(Qt.UserRole, source)
        source_item.setFlags(source_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        status_item = QTableWidgetItem("disponible" if available else "absente")
        status_item.setFlags(status_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        format_value = marker.get("metadata_format_version") if marker else ""
        format_item = QTableWidgetItem(f"v{format_value}" if format_value else "")
        format_item.setFlags(format_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

        checkbox = QCheckBox()
        checkbox.setChecked(source_sync_allowed(source_path))
        checkbox.setEnabled(available)
        self.sync_checkboxes[source] = checkbox

        self.table.setItem(row, 0, source_item)
        self.table.setItem(row, 1, status_item)
        self.table.setCellWidget(row, 2, checkbox)
        self.table.setItem(row, 3, format_item)

    def remove_selected_sources(self) -> None:
        selected_rows = sorted(
            {index.row() for index in self.table.selectionModel().selectedRows()},
            reverse=True,
        )
        for row in selected_rows:
            item = self.table.item(row, 0)
            if item is None:
                continue
            source = item.data(Qt.UserRole)
            if source:
                self._removed_sources.add(str(source))
                self.sync_checkboxes.pop(str(source), None)
            self.table.removeRow(row)

    def removed_sources(self) -> list[str]:
        return sorted(self._removed_sources)

    def sync_choices(self) -> dict[str, bool]:
        return {
            source: checkbox.isChecked()
            for source, checkbox in self.sync_checkboxes.items()
            if Path(source).expanduser().exists()
            and (checkbox.isChecked() or read_source_marker(Path(source).expanduser()))
        }


class FolderCategoriesDialog(QDialog):
    def __init__(self, root: Path, categories: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.root = root
        self.rows = discover_video_directories(root)
        self.category_combos: dict[str, QComboBox] = {}
        self.setWindowTitle("Gérer les catégories")
        self.resize(760, 520)

        layout = QVBoxLayout(self)

        self.table = QTableWidget(len(self.rows), 3)
        self.table.setHorizontalHeaderLabels(["Répertoire", "Vidéos", "Catégorie"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().resizeSection(0, 470)
        self.table.horizontalHeader().resizeSection(1, 80)
        self.table.horizontalHeader().resizeSection(2, 150)

        for row_index, (folder_path, video_count) in enumerate(self.rows):
            folder_label = "Dossier racine" if folder_path == "." else folder_path
            folder_item = QTableWidgetItem(folder_label)
            folder_item.setFlags(folder_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            count_item = QTableWidgetItem(str(video_count))
            count_item.setFlags(count_item.flags() & ~Qt.ItemFlag.ItemIsEditable)

            combo = QComboBox()
            combo.addItems(CATEGORY_VALUES.keys())
            combo.setCurrentText(CATEGORY_LABELS.get(categories.get(folder_path, "auto"), "Auto"))

            self.table.setItem(row_index, 0, folder_item)
            self.table.setItem(row_index, 1, count_item)
            self.table.setCellWidget(row_index, 2, combo)
            self.category_combos[folder_path] = combo

        layout.addWidget(self.table)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_categories(self) -> dict[str, str]:
        return {
            folder_path: CATEGORY_VALUES[combo.currentText()]
            for folder_path, combo in self.category_combos.items()
        }


class SeriesMetadataDialog(QDialog):
    def __init__(
        self,
        entry: LibraryEntry,
        parent: QWidget | None = None,
        title: str = "Modifier la série",
        label: str = "Série",
        count_label: str = "épisode(s) concernés",
    ) -> None:
        super().__init__(parent)
        reference_item = entry.items[0]
        self.poster_path: Path | None = None
        self.year = reference_item.year
        self.director = reference_item.director
        self.overview = reference_item.overview
        self.setWindowTitle(title)
        self.resize(620, 470)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"{label}: {entry.title}"))
        layout.addWidget(QLabel(f"{len(entry.items)} {count_label}"))

        year_layout = QHBoxLayout()
        year_layout.setContentsMargins(0, 0, 0, 0)
        year_layout.setSpacing(8)
        year_layout.addWidget(QLabel("Année"))
        self.year_field = QLineEdit(str(reference_item.year) if reference_item.year else "")
        self.year_field.setPlaceholderText("ex: 1999")
        year_layout.addWidget(self.year_field, stretch=1)
        layout.addLayout(year_layout)

        director_layout = QHBoxLayout()
        director_layout.setContentsMargins(0, 0, 0, 0)
        director_layout.setSpacing(8)
        director_layout.addWidget(QLabel("Réalisateur"))
        self.director_field = QLineEdit(reference_item.director or "")
        director_layout.addWidget(self.director_field, stretch=1)
        layout.addLayout(director_layout)

        layout.addWidget(QLabel("Résumé général"))
        self.overview_field = QTextEdit()
        self.overview_field.setPlainText(reference_item.overview or "")
        layout.addWidget(self.overview_field, stretch=1)

        poster_layout = QHBoxLayout()
        poster_layout.setContentsMargins(0, 0, 0, 0)
        poster_layout.setSpacing(8)
        self.poster_label_field = QLineEdit()
        self.poster_label_field.setReadOnly(True)
        self.poster_label_field.setPlaceholderText("Affiche actuelle conservée")
        browse_button = QPushButton("Parcourir")
        browse_button.clicked.connect(self.choose_poster)
        poster_layout.addWidget(QLabel("Affiche"))
        poster_layout.addWidget(self.poster_label_field, stretch=1)
        poster_layout.addWidget(browse_button)
        layout.addLayout(poster_layout)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose_poster(self) -> None:
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Choisir une affiche",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if not filename:
            return
        self.poster_path = Path(filename)
        self.poster_label_field.setText(filename)

    def accept(self) -> None:
        year_text = self.year_field.text().strip()
        year = None
        if year_text:
            if not year_text.isdigit() or len(year_text) != 4:
                QMessageBox.warning(self, "Modifier la série", "L'année doit contenir 4 chiffres.")
                return
            year = int(year_text)

        self.year = year
        self.director = self.director_field.text().strip() or None
        self.overview = self.overview_field.toPlainText().strip() or None
        super().accept()


class ManualMetadataDialog(QDialog):
    def __init__(self, item: MediaItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.poster_path: Path | None = None
        self.initial_poster_dir = item.filepath.parent if item.filepath.parent.exists() else Path.home()
        self.title = item.title
        self.year = item.year
        self.director = item.director
        self.overview = item.overview
        self.setWindowTitle("Recherche manuelle")
        self.resize(620, 520)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Fichier: {item.filepath.name}"))

        title_layout = QHBoxLayout()
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(8)
        title_layout.addWidget(QLabel("Titre"))
        self.title_field = QLineEdit(item.title)
        title_layout.addWidget(self.title_field, stretch=1)
        layout.addLayout(title_layout)

        year_layout = QHBoxLayout()
        year_layout.setContentsMargins(0, 0, 0, 0)
        year_layout.setSpacing(8)
        year_layout.addWidget(QLabel("Année"))
        self.year_field = QLineEdit(str(item.year) if item.year else "")
        self.year_field.setPlaceholderText("ex: 1999")
        year_layout.addWidget(self.year_field, stretch=1)
        layout.addLayout(year_layout)

        director_layout = QHBoxLayout()
        director_layout.setContentsMargins(0, 0, 0, 0)
        director_layout.setSpacing(8)
        director_layout.addWidget(QLabel("Réalisateur"))
        self.director_field = QLineEdit(item.director or "")
        director_layout.addWidget(self.director_field, stretch=1)
        layout.addLayout(director_layout)

        layout.addWidget(QLabel("Résumé"))
        self.overview_field = QTextEdit()
        self.overview_field.setPlainText(item.overview or "")
        layout.addWidget(self.overview_field, stretch=1)

        poster_layout = QHBoxLayout()
        poster_layout.setContentsMargins(0, 0, 0, 0)
        poster_layout.setSpacing(8)
        self.poster_label_field = QLineEdit()
        self.poster_label_field.setReadOnly(True)
        self.poster_label_field.setPlaceholderText("Aucune nouvelle affiche choisie")
        browse_button = QPushButton("Parcourir")
        browse_button.clicked.connect(self.choose_poster)
        poster_layout.addWidget(QLabel("Affiche"))
        poster_layout.addWidget(self.poster_label_field, stretch=1)
        poster_layout.addWidget(browse_button)
        layout.addLayout(poster_layout)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose_poster(self) -> None:
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Choisir une affiche",
            str(self.initial_poster_dir),
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if not filename:
            return
        self.poster_path = Path(filename)
        self.initial_poster_dir = self.poster_path.parent
        self.poster_label_field.setText(filename)

    def accept(self) -> None:
        title = self.title_field.text().strip()
        if not title:
            QMessageBox.warning(self, "Recherche manuelle", "Le titre ne peut pas être vide.")
            return

        year_text = self.year_field.text().strip()
        year = None
        if year_text:
            if not year_text.isdigit() or len(year_text) != 4:
                QMessageBox.warning(self, "Recherche manuelle", "L'année doit contenir 4 chiffres.")
                return
            year = int(year_text)

        self.title = title
        self.year = year
        self.director = self.director_field.text().strip() or None
        self.overview = self.overview_field.toPlainText().strip() or None
        super().accept()


def local_poster_path(poster_path: str | None) -> Path | None:
    if not poster_path:
        return None
    if poster_path.startswith(("http://", "https://")):
        return None
    path = Path(poster_path)
    if path.is_absolute():
        return path
    return POSTERS_DIR / poster_path.lstrip("/")


def create_portable_metadata_files(item: MediaItem, force: bool = False, *, update: bool = False, replace_cover: bool = False) -> int:
    if not item.filepath.exists() or (not force and not has_portable_metadata(item)):
        return 0
    if not source_sync_allowed_for_path(item.filepath.parent):
        return 0

    created = 0
    folder = item.filepath.parent
    info_path = folder / PORTABLE_INFO_FILENAME
    try:
        existing_text = info_path.read_text(encoding="utf-8") if info_path.exists() else ""
    except OSError:
        return created
    folder_only = bool(existing_text) and all(
        not line.strip() or line.startswith("folder_description:") for line in existing_text.splitlines()
    )
    if not info_path.exists() or folder_only or update:
        try:
            headers = existing_text.split("\nsynopsis:", 1)[0].splitlines()
            prefix = "".join(line + "\n" for line in headers if line.startswith("folder_description:"))
            # A shared folder can hold several episodes: do not overwrite another file's sheet.
            owner = parse_portable_info(folder).get("file")
            if folder_only or portable_sheet_writable_by(folder, owner, item):
                atomic_write(info_path, (prefix + portable_info_text(item)).encode("utf-8"))
                created += 1
        except OSError:
            return created

    if not existing_portable_cover(folder) or replace_cover:
        poster = local_poster_path(item.poster_path)
        if poster and poster.exists():
            suffix = poster.suffix.lower()
            if suffix not in PORTABLE_COVER_EXTENSIONS:
                suffix = ".jpg"
            try:
                target = folder / f"{PORTABLE_COVER_STEM}{suffix}"
                old_cover = existing_portable_cover(folder)
                atomic_copy(poster, target)
                if replace_cover and old_cover and old_cover != target:
                    atomic_copy(old_cover, old_cover.with_name(old_cover.name + ".bak"))
                    old_cover.unlink()
                created += 1
            except OSError:
                return created
    return created


def portable_sheet_writable_by(folder: Path, owner: str | None, item: MediaItem) -> bool:
    """Protect another video's sheet only when that video is still present in the folder."""
    if not owner:
        return True
    if same_file_name(owner, item.filepath.name):
        return True
    # A sheet copied from a duplicate or left by a renamed file names a video absent from this folder.
    owner_path = folder / owner
    if owner_path.exists() and is_video_file(owner_path):
        return False
    try:
        return not any(
            is_video_file(candidate) and same_file_name(candidate.name, owner)
            for candidate in folder.iterdir()
        )
    except OSError:
        return False


def path_is_relative_to(path: Path, root: Path) -> bool:
    """Path.is_relative_to() n'existe qu'à partir de Python 3.9 (Catalina : 3.8)."""
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def same_file_name(left: str, right: str) -> bool:
    return unicodedata.normalize("NFC", left).casefold() == unicodedata.normalize("NFC", right).casefold()


def read_source_marker(source: Path) -> dict[str, str]:
    marker = source / SOURCE_MARKER_FILENAME
    if not marker.exists():
        return {}
    values: dict[str, str] = {}
    try:
        for line in marker.read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    except OSError:
        return {}
    return values


def write_source_marker(source: Path, sync_allowed: bool) -> None:
    if not source.exists():
        return
    previous = read_source_marker(source)
    now = datetime.now(timezone.utc).isoformat()
    created_at = previous.get("created_at") or now
    created_with = previous.get("created_with") or APP_VERSION
    text = "\n".join(
        [
            "# Popcornana source marker",
            f"sync_metadata_allowed={'true' if sync_allowed else 'false'}",
            f"metadata_format_version={METADATA_FORMAT_VERSION}",
            f"created_with={created_with}",
            f"updated_with={APP_VERSION}",
            f"created_at={created_at}",
            f"updated_at={now}",
            "write_scope=metadata_files_only",
            "",
        ]
    )
    atomic_write(source / SOURCE_MARKER_FILENAME, text.encode("utf-8"))


def source_sync_allowed(source: Path) -> bool:
    return read_source_marker(source).get("sync_metadata_allowed", "").casefold() == "true"


def source_sync_allowed_for_path(path: Path) -> bool:
    for candidate in (path, *path.parents):
        marker = candidate / SOURCE_MARKER_FILENAME
        if marker.exists():
            return read_source_marker(candidate).get("sync_metadata_allowed", "").casefold() == "true"
    return False


def parse_portable_info(folder: Path) -> dict[str, str]:
    info_path = folder / PORTABLE_INFO_FILENAME
    if not info_path.exists():
        return {}
    values: dict[str, str] = {}
    current_key: str | None = None
    synopsis_lines: list[str] = []
    try:
        lines = info_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    for line in lines:
        if line == "synopsis:":
            current_key = "synopsis"
            continue
        if current_key == "synopsis":
            synopsis_lines.append(line)
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        values[key.strip()] = value.strip()
    if synopsis_lines:
        values["synopsis"] = "\n".join(synopsis_lines).strip()
    return values


def import_portable_metadata(item: MediaItem) -> bool:
    folder = item.filepath.parent
    values = parse_portable_info(folder)
    cover = existing_portable_cover(folder)
    if not values and not cover:
        return False

    before = media_signature(item)
    apply_portable_info(item, values, cover)
    return media_signature(item) != before or item.metadata_locked


def apply_portable_info(item: MediaItem, values: dict[str, str], cover: Path | None) -> MediaItem:
    item.title = values.get("title") or item.title
    item.media_type = values.get("media_type") or item.media_type
    item.original_title = values.get("original_title") or item.original_title
    item.year = _parse_int(values.get("year")) or item.year
    item.director = values.get("director") or item.director
    item.genres = values.get("genres") or item.genres
    item.runtime_minutes = _parse_int(values.get("runtime_minutes")) or item.runtime_minutes
    item.vote_average = _parse_float(values.get("vote_average")) or item.vote_average
    item.tmdb_id = _parse_int(values.get("tmdb_id")) or item.tmdb_id
    item.overview = values.get("synopsis") or item.overview
    item.season = _parse_int(values.get("season")) or item.season
    item.episode = _parse_int(values.get("episode")) or item.episode
    item.metadata_locked = _parse_bool(values.get("metadata_locked")) or item.metadata_locked
    if cover:
        item.poster_path = str(cover)
    return item


def synchronize_portable_metadata(item: MediaItem, items: list[MediaItem]) -> tuple[bool, int]:
    if not item.filepath.exists():
        return False, 0

    folder = item.filepath.parent
    values = parse_portable_info(folder)
    cover = existing_portable_cover(folder)
    changed = False
    created = 0

    if values or cover:
        before = media_signature(item)
        apply_portable_info(item, values, cover)
        changed = media_signature(item) != before

    missing_info = not (folder / PORTABLE_INFO_FILENAME).exists()
    missing_cover = existing_portable_cover(folder) is None
    if not (missing_info or missing_cover):
        return changed, created
    if not source_sync_allowed_for_path(folder):
        return changed, created

    duplicate = find_portable_duplicate(item, items)
    if not duplicate:
        return changed, created

    duplicate_folder = duplicate.filepath.parent
    duplicate_info = duplicate_folder / PORTABLE_INFO_FILENAME
    duplicate_cover = existing_portable_cover(duplicate_folder)

    if missing_info and duplicate_info.exists():
        try:
            atomic_copy(duplicate_info, folder / PORTABLE_INFO_FILENAME)
        except OSError:
            return changed, created
        values = parse_portable_info(folder)
        created += 1
    if missing_cover and duplicate_cover:
        target_cover = folder / f"{PORTABLE_COVER_STEM}{duplicate_cover.suffix.lower()}"
        try:
            atomic_copy(duplicate_cover, target_cover)
        except OSError:
            return changed, created
        cover = target_cover
        created += 1

    if values or cover:
        before = media_signature(item)
        apply_portable_info(item, values, cover)
        changed = changed or media_signature(item) != before
    return changed or created > 0, created


def find_portable_duplicate(item: MediaItem, items: list[MediaItem]) -> MediaItem | None:
    matches = []
    for candidate in items:
        if candidate.filepath == item.filepath or not candidate.filepath.exists():
            continue
        candidate_folder = candidate.filepath.parent
        if not (candidate_folder / PORTABLE_INFO_FILENAME).exists() and not existing_portable_cover(candidate_folder):
            continue
        if portable_match_is_reliable(item, candidate):
            matches.append(candidate)
    return matches[0] if len(matches) == 1 else None


def portable_match_is_reliable(left: MediaItem, right: MediaItem) -> bool:
    left_folder = normalize_match_text(left.filepath.parent.name)
    right_folder = normalize_match_text(right.filepath.parent.name)
    if left_folder and left_folder == right_folder:
        return True
    left_title = normalize_match_text(left.title)
    right_title = normalize_match_text(right.title)
    if not left_title or left_title != right_title:
        return False
    return not left.year or not right.year or left.year == right.year


def normalize_match_text(value: str) -> str:
    return "".join(char.casefold() for char in value if char.isalnum())


def format_runtime(minutes: int) -> str:
    hours, remaining_minutes = divmod(minutes, 60)
    if hours and remaining_minutes:
        return f"{hours}h{remaining_minutes:02d}"
    if hours:
        return f"{hours}h"
    return f"{remaining_minutes} min"


def has_portable_metadata(item: MediaItem) -> bool:
    useful_fields = (
        item.original_title if item.original_title != item.title else None,
        item.year,
        item.overview,
        item.genres,
        item.director,
        item.runtime_minutes,
        item.vote_average,
        item.poster_path,
        item.tmdb_id,
    )
    return any(useful_fields)


def existing_portable_cover(folder: Path) -> Path | None:
    if not folder.exists():
        return None
    for candidate in folder.iterdir():
        if (
            candidate.is_file()
            and candidate.stem.casefold() == PORTABLE_COVER_STEM
            and candidate.suffix.lower() in PORTABLE_COVER_EXTENSIONS
        ):
            return candidate
    return None


def portable_info_text(item: MediaItem) -> str:
    lines = [
        f"title: {item.title}",
        f"media_type: {item.media_type}",
    ]
    if item.metadata_locked:
        lines.append("metadata_locked: true")
    if item.original_title and item.original_title != item.title:
        lines.append(f"original_title: {item.original_title}")
    if item.year:
        lines.append(f"year: {item.year}")
    if item.director:
        lines.append(f"director: {item.director}")
    if item.genres:
        lines.append(f"genres: {item.genres}")
    if item.runtime_minutes:
        lines.append(f"runtime_minutes: {item.runtime_minutes}")
    if item.vote_average:
        lines.append(f"vote_average: {item.vote_average:.1f}")
    if item.tmdb_id:
        lines.append(f"tmdb_id: {item.tmdb_id}")
        lines.append("source: tmdb")
    if item.season and item.episode:
        lines.append(f"season: {item.season}")
        lines.append(f"episode: {item.episode}")
    lines.append(f"file: {item.filepath.name}")
    if item.overview:
        lines.extend(["", "synopsis:", item.overview])
    return "\n".join(lines).strip() + "\n"


def _parse_int(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def _parse_float(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _parse_bool(value: str | None) -> bool:
    return value.casefold() in {"1", "true", "yes", "oui"} if value else False


def wrap_long_title(title: str, max_token_length: int = 22) -> str:
    wrapped_lines: list[str] = []
    for line in title.splitlines() or [""]:
        wrapped_tokens: list[str] = []
        for token in line.split(" "):
            if len(token) <= max_token_length:
                wrapped_tokens.append(token)
                continue
            chunks = [
                token[index:index + max_token_length]
                for index in range(0, len(token), max_token_length)
            ]
            wrapped_tokens.append("\n".join(chunks))
        wrapped_lines.append(" ".join(wrapped_tokens))
    return "\n".join(wrapped_lines)


def discover_video_directories(root: Path) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for path in sorted(root.rglob("*")):
        if not is_video_file(path):
            continue
        try:
            relative_parent = path.parent.relative_to(root)
        except ValueError:
            continue
        for directory in (relative_parent, *relative_parent.parents):
            key = "." if str(directory) == "." else directory.as_posix()
            counts[key] = counts.get(key, 0) + 1

    return sorted(counts.items(), key=lambda item: (item[0] != ".", item[0].casefold()))


def save_manual_poster(source: Path) -> Path:
    target_dir = POSTERS_DIR / "manual"
    target_dir.mkdir(parents=True, exist_ok=True)
    suffix = source.suffix.lower() or ".jpg"
    base_name = "".join(char if char.isalnum() else "_" for char in source.stem).strip("_") or "poster"
    target = target_dir / f"{base_name}{suffix}"
    counter = 1
    while target.exists():
        target = target_dir / f"{base_name}_{counter}{suffix}"
        counter += 1
    shutil.copy2(source, target)
    return target


def media_signature(item: MediaItem) -> tuple:
    return (
        item.media_type,
        item.title,
        item.original_title,
        item.year,
        item.overview,
        item.genres,
        item.director,
        item.runtime_minutes,
        item.vote_average,
        item.poster_path,
        item.backdrop_path,
        item.tmdb_id,
        item.season,
        item.episode,
        item.metadata_locked,
    )


def needs_metadata_update(item: MediaItem) -> bool:
    useful_fields = (
        item.overview,
        item.director,
        item.poster_path,
        item.runtime_minutes,
        item.vote_average,
        item.tmdb_id,
    )
    return not any(useful_fields)


def fullscreen_meta_text(entry: LibraryEntry) -> str:
    if entry.kind == "movie_folder":
        return f"Dossier de films | {len(entry.items)} film(s)"
    if entry.kind == "series":
        reference_item = entry.items[0]
        seasons = sorted({item.season for item in entry.items if item.season})
        meta = ["SERIE", f"{len(entry.items)} épisode(s)"]
        if reference_item.year:
            meta.append(str(reference_item.year))
        if seasons:
            meta.append(f"{len(seasons)} saison(s)")
        if reference_item.runtime_minutes:
            meta.append(format_runtime(reference_item.runtime_minutes))
        if reference_item.director:
            meta.append(f"Réalisateur: {reference_item.director}")
        return " | ".join(meta)

    item = entry.items[0]
    meta = [media_type_label(item.media_type)]
    if item.year:
        meta.append(str(item.year))
    if item.runtime_minutes:
        meta.append(format_runtime(item.runtime_minutes))
    if item.vote_average:
        meta.append(f"{item.vote_average:.1f}/10")
    if item.director:
        meta.append(f"Réalisateur: {item.director}")
    if item.media_type == "tv" and item.season and item.episode:
        meta.append(f"S{item.season:02d}E{item.episode:02d}")
    return " | ".join(meta)


def fullscreen_overview_text(entry: LibraryEntry) -> str:
    if entry.kind == "movie_folder":
        return entry.folder_description or "\n".join(f"- {item.title}" for item in entry.items) or "Aucun film dans ce dossier."
    if not entry.items:
        return "Résumé non disponible."
    return entry.items[0].overview or "Résumé non disponible."


def media_type_label(media_type: str) -> str:
    if media_type == "movie":
        return "Film"
    if media_type == "tv":
        return "Série"
    return media_type.capitalize()


def build_help_html() -> str:
    return """
    <h1>Popcornana</h1>
    <p>
        Popcornana est une application locale pour organiser une médiathèque de films et de séries.
        Elle scanne les dossiers sources disponibles, affiche les vidéos sous forme de grille, enrichit les fiches avec
        des métadonnées et lance la lecture avec VLC quand il est disponible.
    </p>

    <h2>Utilisation rapide</h2>
    <ul>
        <li><b>Ajouter dossier</b> ajoute une source à la médiathèque sans remplacer les autres.</li>
        <li><b>Gérer les sources</b> affiche les sources connues, permet de les retirer et d'autoriser la synchronisation locale.</li>
        <li><b>Actualiser</b> scanne les sources disponibles, ajoute les nouveaux fichiers, lit les fiches portables <code>Popinfo.txt</code>/<code>cover.*</code> et retire de la base les vidéos disparues de ces sources, sans supprimer de fichiers sur le disque.</li>
        <li><b>Mettre à jour les fiches</b> enrichit les médias avec TMDb et/ou OMDb selon les sources cochées.</li>
        <li>Quand une fiche est enrichie, Popcornana crée <b>cover.*</b> et <b>Popinfo.txt</b> dans le dossier du film si la source autorise la synchro.</li>
        <li><b>Gérer les catégories</b> permet de forcer un dossier en Auto, Film unique, Dossier de films, Série, Dossier de séries ou Ignorer.</li>
        <li>Dans l'onglet Général, cliquez sur le panneau détail à droite pour ouvrir la fiche de lecture. Vous pouvez aussi activer un film dans la grille avec OK/Entrée.</li>
    </ul>

    <h2>Films, séries et corrections manuelles</h2>
    <p>
        La détection automatique reconnaît les épisodes à partir de noms comme <code>S01E02</code>,
        <code>1x02</code> ou des dossiers de saison. Quand une structure est ambiguë, utilisez
        <b>Gérer les catégories</b> pour corriger le dossier concerné.
    </p>
    <ul>
        <li><b>Auto</b> laisse Popcornana décider.</li>
        <li><b>Film unique</b> force les vidéos du dossier à utiliser le nom du dossier comme titre du film.</li>
        <li><b>Dossier de films</b> affiche le dossier comme une entrée navigable tout en gardant chaque film indépendant.</li>
        <li><b>Série</b> regroupe les vidéos sous le nom du dossier choisi.</li>
        <li><b>Dossier de séries</b> regroupe les saisons et sous-dossiers d'une même série.</li>
        <li><b>Ignorer</b> exclut le dossier de la médiathèque.</li>
    </ul>
    <p>
        Un clic droit sur une fiche permet de lancer une recherche TMDb/OMDb ou une édition manuelle.
        Un clic droit sur une série permet de modifier les métadonnées communes de la série :
        affiche, résumé général, réalisateur et année. Les titres des épisodes ne sont pas modifiés.
        Un clic droit sur un dossier de films permet de l'ouvrir, de choisir son visuel ou de modifier sa description sans toucher aux fiches des films contenus.
    </p>

    <h2>Affichage et navigation</h2>
    <ul>
        <li>Au démarrage, la bibliothèque est actualisée automatiquement et le focus est placé sur les films : les flèches permettent de naviguer directement dans la grille.</li>
        <li><b>Rechercher un titre…</b> (ou <b>Ctrl+F</b>) filtre la grille pendant la frappe, sans tenir compte des accents ni des majuscules. <b>Entrée</b> passe aux résultats, <b>Échap</b> ou <b>Retour</b> efface la recherche.</li>
        <li>Faites glisser la séparation verticale pour ajuster la largeur de la grille et du panneau de droite.</li>
        <li><b>Ctrl + / Ctrl −</b> ou les boutons <b>Zoom + / Zoom −</b> de la télécommande règlent la taille des affiches, de 50 % à 200 %. Les titres de section restent au-dessus des fiches.</li>
        <li><b>F11</b> active ou quitte le plein écran. Dans Options, <b>Plein écran automatique à l’ouverture</b> est coché par défaut ; décoché, le programme démarre maximisé. Ce choix est enregistré pour le prochain démarrage.</li>
        <li><b>Afficher la description du film (panneau de droite)</b>, activé par défaut dans Options, permet de masquer ce panneau et de laisser toute la largeur à la grille. Le choix est enregistré et s’applique immédiatement.</li>
        <li>La fenêtre peut être réduite ; les panneaux défilent lorsque l’espace disponible est insuffisant.</li>
    </ul>

    <h2>Fiche de lecture</h2>
    <h3>Popcornana est utilisable avec la souris, le clavier ou avec une télécommande USB.</h3>
    <ul>
        <li>La fiche compacte conserve les longs textes dans des zones défilantes et propose deux grands boutons.</li>
        <li><b>Visionner</b> est présélectionné : <b>OK/Entrée</b> lance le film. Pour un dossier, le bouton permet de l’ouvrir.</li>
        <li>Les flèches <b>gauche/droite</b> alternent en boucle entre <b>Visionner</b> et <b>Retour à la liste</b>. OK/Entrée active le bouton sélectionné.</li>
        <li><b>Retour</b>, Échap ou un clic droit ferme la fiche.</li>
    </ul>

    <h2>Télécommande</h2>
    <p>
        La plupart des télécommandes USB se comportent comme un clavier ou une souris : elles fonctionnent sans réglage.
        Les boutons par défaut sont les suivants.
    </p>
    <table cellspacing="0" cellpadding="4" border="1">
        <tr><th align="left">Action</th><th align="left">Boutons par défaut</th><th align="left">Effet</th></tr>
        <tr><td>Flèches</td><td>Flèches</td><td>Se déplacer dans la grille ; gauche/droite changent de bouton dans la fiche.</td></tr>
        <tr><td>Valider</td><td>OK, Entrée, Entrée du pavé numérique, Select</td><td>Ouvre la fiche, puis lance le film ou ouvre le dossier.</td></tr>
        <tr><td>Retour</td><td>Retour, Échap, Effacement arrière, bouton souris Précédent</td><td>Ferme la fiche ; dans la grille, quitte le dossier ouvert.</td></tr>
        <tr><td>Menu d’édition</td><td>Clic droit, touche Menu</td><td>Recherche TMDb/OMDb, édition manuelle, visuel de dossier…</td></tr>
        <tr><td>Accueil</td><td>Touche Accueil</td><td>Revient au début de la bibliothèque en quittant le dossier ouvert.</td></tr>
        <tr><td>Pages</td><td>Page précédente / Page suivante</td><td>Fait défiler la grille plus vite.</td></tr>
        <tr><td>Zoom</td><td>Ctrl + / Ctrl −, Zoom + / Zoom −</td><td>Règle la taille des affiches.</td></tr>
        <tr><td>Plein écran</td><td>F11</td><td>Active ou quitte le plein écran.</td></tr>
    </table>
    <ul>
        <li>Si le bouton Retour de votre télécommande émule un <b>clic droit</b> : dans la grille, un appui court ouvre le menu d’édition ; un appui long d’environ <b>0,7 seconde</b>, puis relâchement, revient à la liste principale depuis un dossier. Dans une fiche ouverte, ce bouton ferme la fiche.</li>
    </ul>
    <h3>Assigner les boutons d’une autre télécommande</h3>
    <ol>
        <li>Dans <b>Options › Télécommande</b>, cliquez sur <b>Assigner…</b> en face de l’action voulue.</li>
        <li>Appuyez sur le bouton de la télécommande : son nom s’affiche dans la colonne <b>Boutons assignés</b>.</li>
        <li><b>Effacer</b> retire les boutons assignés à une action ; <b>Revenir aux boutons par défaut</b> les retire tous.</li>
    </ol>
    <ul>
        <li>Un bouton assigné s’ajoute aux boutons par défaut, qui restent toujours actifs. Plusieurs boutons peuvent être assignés à la même action.</li>
        <li>Un bouton déjà utilisé, par défaut ou par une autre action, est refusé. Le clic gauche reste réservé à la souris.</li>
        <li>Dans un champ de saisie, les boutons assignés gardent leur fonction normale pour permettre d’écrire.</li>
        <li>Ces réglages sont propres à chaque ordinateur ; ils ne sont pas copiés dans les sources.</li>
        <li>Les boutons gérés directement par le système (volume, lecture/pause et autres touches multimédia) ne peuvent pas être assignés.</li>
    </ul>
    <h3>Pendant la lecture</h3>
    <p>
        Le film est lu par VLC ou MPV : ce sont leurs propres raccourcis qui s’appliquent, pas ceux de Popcornana.
        Sous macOS, VLC traite les boutons ⏪ / ⏩ comme ⏮ / ⏭ (piste précédente / suivante) : c’est un comportement
        de VLC pour macOS, que Popcornana ne peut pas modifier. Sous Linux, ils avancent et reculent dans le film.
    </p>

    <h2>Fiches portables et synchronisation</h2>
    <p>
        Dans <b>Gérer les sources</b>, cochez <b>Synchro autorisée</b> si vous souhaitez que Popcornana enregistre
        les affiches et descriptions dans les dossiers sources. Sans cette autorisation, même les éditions manuelles
        restent dans les données locales de Popcornana : c’est adapté à un disque emprunté ou à une consultation ponctuelle.
    </p>
    <ul>
        <li>Activer la synchro puis valider avec <b>OK</b> exporte les fiches déjà connues vers cette source en créant les fichiers manquants, sans écraser les fichiers existants.</li>
        <li><code>Popinfo.txt</code> conserve notamment le titre, l’année, le réalisateur et le résumé ; <code>cover.*</code> conserve l’affiche.</li>
        <li>Une édition manuelle met à jour la fiche portable sur une source autorisée. L’affiche est remplacée seulement si elle a été changée, et la description propre au dossier est préservée.</li>
        <li>Les enrichissements automatiques complètent les fichiers manquants sans écraser les fiches portables existantes.</li>
        <li>Avant un remplacement, la version précédente est conservée dans un fichier <code>.bak</code>. Le nouveau fichier est préparé avant de remplacer l’ancien ; il n’est pas nécessaire d’attendre la fermeture du programme.</li>
        <li>Dans un dossier contenant plusieurs vidéos, un <code>Popinfo.txt</code> identifié comme appartenant à une autre vidéo est préservé.</li>
        <li>La description d’un dossier de films utilise le champ <code>folder_description</code> de <code>Popinfo.txt</code> ; son visuel utilise <code>repocover.*</code>, séparément de l’affiche du film.</li>
    </ul>

    <h2>Comparer les sources</h2>
    <p>
        Dans <b>Options</b>, <b>Comparer les sources…</b> permet de reproduire sur une source le rangement fait sur une autre,
        par exemple entre un disque interne et un disque externe.
    </p>
    <ul>
        <li>Les deux sources doivent avoir <b>Synchro autorisée</b> dans <b>Gérer les sources</b>.</li>
        <li>Deux vidéos sont considérées comme le même film lorsque leurs fichiers ont <b>exactement la même taille</b>, à l’octet près. Les tailles partagées par plusieurs vidéos, les séries et les dossiers contenant plusieurs vidéos sont ignorés.</li>
        <li>Pour chaque film présentant des différences, la fenêtre affiche côte à côte le fichier vidéo, le dossier, les sous-titres (un par langue) et l’image <code>cover</code> avec son aperçu.</li>
        <li>Cliquez sur la version à conserver : un liseré l’entoure. Les éléments déjà identiques sont encadrés des deux côtés. <b>Renommer…</b> permet de corriger un nom ; l’extension est conservée.</li>
        <li><b>Enregistrer</b> applique les choix aux deux sources puis passe au film suivant. <b>Passer</b> ignore ce film, <b>Fermer</b> arrête la comparaison.</li>
        <li>Choisir une image copie aussi le <code>Popinfo.txt</code> du même côté. Le nom de la vidéo indiqué dans <code>Popinfo.txt</code> suit les renommages.</li>
        <li>Aucun fichier n’est supprimé et aucune vidéo n’est copiée ni déplacée. Un sous-titre ou une image remplacé est conservé en <code>.bak</code>. Si un nom visé existe déjà, rien n’est modifié pour ce film.</li>
        <li>À la première utilisation, une confirmation rappelle que des fichiers de vos sources vont être renommés ou remplacés.</li>
        <li>Les films déjà identiques des deux côtés ne sont pas présentés ; le compteur <b>Comparaison 1 / n</b> indique le nombre de films restant à examiner.</li>
        <li><b>Annuler la dernière harmonisation</b> remet en place tous les fichiers de la dernière comparaison. Le journal des harmonisations (20 dernières) est conservé dans <code>harmonisations.json</code>, dans le dossier de données de Popcornana.</li>
    </ul>

    <h2>Vignettes</h2>
    <p>
        Popcornana garde sur l’ordinateur une copie réduite de chaque affiche, pour que la médiathèque défile sans attendre
        un disque réseau. Ces vignettes sont préparées en arrière-plan à la première ouverture, puis refaites si l’affiche change.
        Les affiches d’origine ne sont pas modifiées.
    </p>

    <h2>Nettoyage du cache</h2>
    <p>
        Tout en bas des Options, <b>Nettoyer le cache inutilisé</b> indique le nombre d’images inutilisées et l’espace
        récupérable avant de demander confirmation. Seules les images du cache qui ne sont plus référencées sont supprimées.
        Les affiches encore utilisées, y compris celles des sources déconnectées et des dossiers personnalisés, sont conservées.
        Aucun fichier des dossiers vidéo, notamment <code>cover.*</code>, <code>repocover.*</code> ou <code>Popinfo.txt</code>, n’est supprimé.
    </p>
    <p>
        Si une vidéo disparaît d’une source accessible, l’actualisation retire sa fiche de la base mais ne nettoie pas
        automatiquement son image en cache. Si la source entière est déconnectée, ses fiches sont conservées et masquées jusqu’à sa reconnexion.
    </p>

    <h2>Clés API</h2>
    <p>
        Avant les appels Internet, Popcornana cherche un doublon local fiable dans les autres sources.
        Si un dossier équivalent possède déjà <code>cover.*</code> ou <code>Popinfo.txt</code>, les fichiers manquants
        sont copiés vers la source cible uniquement quand <b>Synchro autorisée</b> est cochée dans <b>Gérer les sources</b>.
    </p>
    <p>
        Cette autorisation est mémorisée dans <code>.popcornana-source</code> à la racine de la source. Le fichier indique
        aussi la version du format de métadonnées et limite l'écriture aux fichiers portables de Popcornana.
    </p>
    <p>
        Les clés API servent à récupérer titres, résumés, affiches, années, durées, notes et réalisateurs.
        Les vidéos restent sur votre machine ; seules les recherches de métadonnées appellent les services externes.
    </p>
    <ul>
        <li>TMDb : <a href="https://www.themoviedb.org/settings/api">https://www.themoviedb.org/settings/api</a></li>
        <li>OMDb : <a href="https://www.omdbapi.com/apikey.aspx">https://www.omdbapi.com/apikey.aspx</a></li>
    </ul>
    <p>
        Après avoir obtenu une clé, collez-la dans <b>Options avancées</b>, enregistrez-la, puis cochez la source voulue.
        Si TMDb et OMDb sont cochés, Popcornana essaie TMDb en premier puis utilise OMDb en secours.
    </p>

    <h2>Conseils pratiques</h2>
    <ul>
        <li>Pour les séries, privilégiez des noms contenant saison et épisode, par exemple <code>S02E05</code>.</li>
        <li>Pour les sagas ou dossiers de réalisateurs, forcez le dossier en <b>Dossier de films</b> si la détection hésite.</li>
        <li>Pour personnaliser un dossier de films, utilisez <b>Choisir un visuel</b> plutôt qu'une recherche de métadonnées.</li>
        <li>Pour les bonus, making-of ou fichiers temporaires, utilisez <b>Ignorer</b>.</li>
        <li>Une fiche modifiée manuellement est protégée contre les enrichissements automatiques suivants.</li>
    </ul>

    <h2>Pour les développeurs</h2>
    <h3>Explications rapides</h3>
    <p>
        Popcornana est une application desktop PySide6. L'interface lit et écrit dans une base SQLite locale.
        Les fichiers vidéo ne sont jamais déplacés : la base conserve leurs chemins, les métadonnées récupérées
        et les réglages utilisateur.
    </p>
    <ul>
        <li><b>Scan</b> : le scanner parcourt récursivement les sources disponibles et filtre les extensions vidéo connues.</li>
        <li><b>Parsing</b> : les noms de fichiers sont nettoyés, puis comparés à des motifs d'épisodes et d'années.</li>
        <li><b>Catégories</b> : les règles par dossier sont stockées en SQLite. La règle la plus proche du fichier gagne.</li>
        <li><b>Dossiers de films</b> : le regroupement est visuel. Les films restent indépendants en base, tandis que le visuel du dossier est stocké séparément.</li>
        <li><b>Enrichissement</b> : TMDb et OMDb renvoient des résultats scorés. Le titre et l'année aident à choisir le meilleur candidat.</li>
        <li><b>Synchronisation locale</b> : avant TMDb/OMDb, Popcornana peut copier <code>cover.*</code> et <code>Popinfo.txt</code> depuis un doublon fiable vers une source autorisée.</li>
        <li><b>Images</b> : les affiches téléchargées, choisies manuellement ou associées aux dossiers sont mises en cache dans le dossier de données.</li>
        <li><b>Verrouillage</b> : une édition manuelle active un verrou pour éviter qu'un futur enrichissement automatique écrase la fiche.</li>
        <li><b>Build</b> : les releases sont générées avec PyInstaller. Les artefacts Linux incluent aussi une AppImage.</li>
    </ul>
    <p>
        🛠️ En résumé : le scanner construit une liste de médias, les règles utilisateur corrigent les ambiguïtés,
        SQLite garde l'état local, le scan importe les fiches portables trouvées dans les dossiers, puis les clients TMDb/OMDb enrichissent les fiches quand une source est activée.
    </p>

    <h3>Explications approfondies</h3>
    <p>
        Les données locales dépendent du mode de lancement : depuis les sources (<code>.venv/bin/python main.py</code>),
        elles sont conservées dans <code>data/</code> à la racine du projet. L’application installée et l’AppImage utilisent
        le dossier de données utilisateur : sous Linux, <code>$XDG_DATA_HOME/Popcornana</code> ou, par défaut,
        <code>~/.local/share/Popcornana/</code>. Ces bases et caches distincts peuvent donc afficher des fiches différentes
        pour les mêmes vidéos. Les fichiers portables permettent de retrouver les informations lors d’un scan.
    </p>
    <p>
        Le code est organisé autour d'un flux simple : scanner le disque, normaliser les noms, persister les fiches,
        construire des entrées de médiathèque, puis enrichir ou lire les médias selon l'action utilisateur.
        Les modules principaux sont volontairement séparés pour garder l'application lisible.
    </p>
    <ul>
        <li><b><code>main.py</code></b> : point d'entrée. Il initialise l'application Qt, affiche la fenêtre de démarrage, prépare les dossiers de données et ouvre <code>MainWindow</code>.</li>
        <li><b><code>app/ui/main_window.py</code></b> : couche interface. Elle construit les onglets, la grille, le panneau détail, le zoom fiche, les dialogues et les actions utilisateur.</li>
        <li><b><code>app/database/repository.py</code></b> : accès SQLite. Le repository centralise les réglages, les fiches médias, les catégories de dossiers et les visuels dédiés aux dossiers de films.</li>
        <li><b><code>app/models/media.py</code></b> : modèle <code>MediaItem</code>, qui transporte chemin, titre, année, résumé, réalisateur, affiche, saison, épisode et verrou manuel.</li>
        <li><b><code>app/scanner/video_scanner.py</code></b> : scan récursif. Il applique les catégories forcées, ignore les dossiers exclus, détecte films/séries et crée les <code>MediaItem</code> de base.</li>
        <li><b><code>app/scanner/name_cleaner.py</code></b> : nettoyage et parsing des noms. Il retire les tags techniques et reconnaît les motifs d'épisodes.</li>
        <li><b><code>app/tmdb/client.py</code></b> et <b><code>app/omdb/client.py</code></b> : clients de métadonnées. Ils cherchent, scorent et appliquent les résultats aux fiches.</li>
        <li><b><code>app/utils/player.py</code></b> : lancement vidéo. Il applique le choix du lecteur dans les Options (automatique, MPV, VLC ou système), ajoute le sous-titre trouvé pour MPV/VLC et utilise le lecteur système en secours.</li>
        <li><b><code>app/utils/folder_metadata.py</code></b> : description et visuel portables des dossiers de films.</li>
        <li><b><code>app/utils/safe_files.py</code></b> : préparation des écritures et sauvegarde de la version précédente avant remplacement.</li>
        <li><b><code>app/utils/cache_cleanup.py</code></b> : identification des images inutilisées, puis nouvelle vérification des références et des fichiers avant suppression, sans suivre les liens symboliques.</li>
        <li><b><code>scripts/build_release.py</code></b> : build PyInstaller et packaging des artefacts macOS, Windows, Linux tar.gz et Linux AppImage.</li>
    </ul>
    <p>
        La base SQLite contient plusieurs responsabilités distinctes. La table <code>media</code> décrit les vidéos,
        <code>settings</code> conserve les préférences, <code>folder_categories</code> mémorise les corrections de
        type par dossier, et <code>folder_posters</code> stocke uniquement les visuels des dossiers de films.
        Ce dernier point évite de confondre un dossier de navigation avec les fiches des films qu'il contient.
    </p>
    <p>
        Dans l'interface, la grille ne montre pas directement les lignes SQLite. Elle construit d'abord des
        <code>LibraryEntry</code> : <code>movie</code>, <code>episode</code>, <code>series</code>,
        <code>movie_folder</code> ou <code>header</code>. C'est cette couche qui regroupe les épisodes, affiche les
        dossiers de films comme entrées navigables, trie les films et séries, puis choisit l'icône à afficher.
    </p>
    <p>
        Les fiches modifiées manuellement passent <code>metadata_locked=True</code>. Les enrichissements globaux
        sautent ces fiches pour éviter d'écraser un choix utilisateur. Les catégories forcées peuvent toutefois
        corriger l'identité technique d'une fiche, par exemple son type film/série, afin que la médiathèque reste
        cohérente après un changement manuel de catégorie.
    </p>
    <p>
        Le zoom fiche est un <code>QDialog</code> dédié. Il utilise une largeur calculée sur l'écran, une affiche
        fixe, des libellés plus grands et une zone <code>QScrollArea</code> pour les longs résumés. Le but est de
        rendre la lecture confortable sans déplacer l'affiche ni les boutons quand le texte devient long.
    </p>
    <p>
        Pour ajouter une évolution proprement, le plus sûr est de respecter ces frontières : le scanner découvre,
        le repository persiste, les clients enrichissent, et <code>MainWindow</code> orchestre l'expérience sans
        déplacer les fichiers vidéo. Les changements de structure de données doivent passer par
        <code>repository.py</code>, et les comportements d'affichage par les <code>LibraryEntry</code>.
    </p>
    """


def cross_icon(color: str) -> QIcon:
    """Croix d'effacement à la couleur du thème : celle de Qt est invisible avec les thèmes sombres."""
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(color), 3, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(9, 9, 23, 23)
    painter.drawLine(23, 9, 9, 23)
    painter.end()
    return QIcon(pixmap)


def search_candidates(entry: LibraryEntry) -> list[str]:
    """Textes dans lesquels chercher : titre, titre original, année, et films contenus pour un dossier."""
    candidates = [entry.title]
    for item in entry.items:
        candidates.append(" ".join(str(value) for value in (item.title, item.original_title, item.year) if value))
        if entry.kind == "episode":
            candidates.append(item.filepath.stem)
    return candidates


def series_key(title: str) -> str:
    return " ".join(title.casefold().split())


def placeholder_icon() -> QIcon:
    pixmap = QPixmap(144, 216)
    pixmap.fill(Qt.darkGray)
    return QIcon(pixmap)


def scroll_per_pixel_mode():
    scroll_mode = getattr(QAbstractItemView, "ScrollMode", QAbstractItemView)
    return getattr(scroll_mode, "ScrollPerPixel")


def episode_sort_key(item: MediaItem) -> tuple:
    return (
        item.season if item.season is not None else 999,
        item.episode if item.episode is not None else 999,
        item.title.casefold(),
        str(item.filepath).casefold(),
    )


def build_stylesheet(theme: dict[str, str]) -> str:
    return f"""
        QMainWindow, QWidget#page {{
            background: {theme["BG"]};
            color: {theme["FG"]};
        }}
        QWidget#generalTab, QWidget#optionsTab, QWidget#helpTab {{
            background: {theme["BG"]};
        }}
        QWidget#detailsPanel, QWidget#optionSection {{
            background: {theme["PANEL"]};
            border-radius: 8px;
        }}
        QSplitter#librarySplitter::handle:horizontal {{
            background: {theme["PANEL"]};
            margin: 4px 2px;
            border-radius: 3px;
        }}
        QSplitter#librarySplitter::handle:horizontal:hover {{
            background: {theme["ACCENT"]};
        }}
        QTabWidget#mainTabs::pane {{
            background: {theme["BG"]};
            border: none;
            top: -1px;
        }}
        QTabWidget#mainTabs::tab-bar {{
            alignment: left;
        }}
        QTabBar::tab {{
            background: {theme["PANEL"]};
            color: {theme["FG"]};
            border: 1px solid {theme["PANEL"]};
            border-top-left-radius: 8px;
            border-top-right-radius: 8px;
            padding: 9px 18px;
            margin-right: 6px;
            font-weight: 700;
        }}
        QTabBar::tab:selected {{
            background: {theme["ACCENT"]};
            color: {theme["BG"]};
            border-color: {theme["ACCENT"]};
        }}
        QTabBar::tab:hover:!selected {{
            border-color: {theme["ACCENT"]};
        }}
        QStatusBar {{
            background: {theme["PANEL"]};
            color: {theme["FG"]};
            border: none;
        }}
        QLabel#versionStatusLabel {{
            color: {theme["ACCENT"]};
            font-weight: 700;
            padding: 0 8px;
        }}
        QLabel {{
            color: {theme["FG"]};
            background: transparent;
        }}
        QLabel#folderLabel, QLabel#pathLabel {{
            color: {theme["FG"]};
        }}
        QLabel#hintLabel {{
            color: {theme["FG"]};
        }}
        QLabel#fieldLabel {{
            color: {theme["FG"]};
            min-width: 72px;
            font-weight: 700;
        }}
        QLabel#themeLabel, QLabel#metaLabel, QLabel#sectionTitle {{
            color: {theme["ACCENT"]};
            font-weight: 700;
        }}
        QPushButton {{
            background: {theme["FIELD"]};
            color: {theme["FIELD_FG"]};
            border: 1px solid {theme["PANEL"]};
            border-radius: 6px;
            padding: 8px 12px;
            min-height: 24px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background: {theme["ACCENT"]};
            color: {theme["BG"]};
            border-color: {theme["ACCENT"]};
        }}
        QPushButton:pressed {{
            background: {theme["PANEL"]};
            color: {theme["FG"]};
        }}
        QPushButton#sourceButton {{
            border: 2px solid {theme["PANEL"]};
            min-width: 88px;
        }}
        QPushButton#sourceButton:checked {{
            border: 2px solid {theme["ACCENT"]};
            color: {theme["ACCENT"]};
        }}
        QPushButton#sourceButton:checked:hover {{
            background: {theme["FIELD"]};
            color: {theme["ACCENT"]};
        }}
        QComboBox {{
            background: {theme["FIELD"]};
            color: {theme["FIELD_FG"]};
            border: 1px solid {theme["PANEL"]};
            border-radius: 6px;
            padding: 8px 10px;
            min-height: 24px;
            font-weight: 600;
        }}
        QComboBox:hover {{
            border-color: {theme["ACCENT"]};
        }}
        QLineEdit#apiKeyField, QLineEdit#librarySearch {{
            background: {theme["FIELD"]};
            color: {theme["FIELD_FG"]};
            border: 1px solid {theme["PANEL"]};
            border-radius: 6px;
            padding: 8px 10px;
            min-height: 24px;
            font-weight: 600;
        }}
        QLineEdit#apiKeyField:hover, QLineEdit#apiKeyField:focus,
        QLineEdit#librarySearch:hover, QLineEdit#librarySearch:focus {{
            border-color: {theme["ACCENT"]};
        }}
        QTextBrowser#helpText {{
            background: {theme["FIELD"]};
            color: {theme["FIELD_FG"]};
            border: 1px solid {theme["PANEL"]};
            border-radius: 6px;
            padding: 14px;
            font-size: 14px;
        }}
        QComboBox QAbstractItemView {{
            background: {theme["FIELD"]};
            color: {theme["FIELD_FG"]};
            selection-background-color: {theme["ACCENT"]};
            selection-color: {theme["BG"]};
            outline: none;
        }}
        QListWidget#libraryGrid {{
            background: {theme["BG"]};
            color: {theme["FG"]};
            border: none;
        }}
        QListWidget#libraryGrid::item {{
            background: {theme["PANEL"]};
            color: {theme["FG"]};
            border: 1px solid transparent;
            border-radius: 8px;
            padding: 8px;
        }}
        QListWidget#libraryGrid::item:disabled {{
            background: transparent;
            color: {theme["FG"]};
            border: none;
            padding: 0;
        }}
        QListWidget#libraryGrid::item:selected {{
            background: {theme["ACCENT"]};
            color: {theme["BG"]};
            border-color: {theme["ACCENT"]};
        }}
        QLabel#posterLabel {{
            background: {theme["FIELD"]};
            color: {theme["FIELD_FG"]};
            border: 1px solid {theme["FIELD"]};
            border-radius: 4px;
        }}
        QScrollArea#overviewScroll {{
            background: transparent;
            border: none;
        }}
        QScrollArea#overviewScroll > QWidget > QWidget {{
            background: transparent;
        }}
        QScrollBar:vertical {{
            background: {theme["PANEL"]};
            width: 12px;
        }}
        QScrollBar::handle:vertical {{
            background: {theme["ACCENT"]};
            border-radius: 6px;
        }}
        QMessageBox, QDialog {{
            background: {theme["BG"]};
            color: {theme["FG"]};
        }}
    """


def run() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Popcornana")
    allow_system_shutdown()
    window = MainWindow()
    theme_name = window.repository.get_setting("theme") or DEFAULT_THEME
    startup = StartupDialog(THEMES.get(theme_name, THEMES[DEFAULT_THEME]), window)
    startup_elapsed = QElapsedTimer()

    def apply_startup_window_state() -> None:
        if window.auto_fullscreen_checkbox.isChecked():
            window._maximized_before_fullscreen = True
            window.showFullScreen()
        else:
            window.showMaximized()
        window.raise_()
        window.activateWindow()

    def finish_startup() -> None:
        remaining_ms = 3000 - startup_elapsed.elapsed()
        if remaining_ms > 0:
            QTimer.singleShot(remaining_ms, finish_startup)
            return
        startup.close()
        apply_startup_window_state()
        QTimer.singleShot(0, lambda: window.grid.setFocus(Qt.OtherFocusReason))

    def refresh_during_startup() -> None:
        startup.set_status("scan en cours...")
        QApplication.processEvents()
        try:
            window.refresh_current_folder(interactive=False, progress=startup)
            startup.set_status("Bibliothèque actualisée.")
        finally:
            finish_startup()

    window.show()
    startup.show_centered_over_parent()
    startup_elapsed.start()
    QTimer.singleShot(0, apply_startup_window_state)
    QTimer.singleShot(100, refresh_during_startup)
    sys.exit(app.exec())
