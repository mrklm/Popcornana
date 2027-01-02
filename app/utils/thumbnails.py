"""Vignettes de la médiathèque : copies réduites des affiches, gardées sur l'ordinateur et chargées en arrière-plan."""
from __future__ import annotations

import hashlib
import os
import threading
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QSize, Qt, Signal
from PySide6.QtGui import QImage, QImageReader

# Deux fois la vignette normale (144 x 216) : suffisant pour le zoom maximal et le panneau de détail.
THUMBNAIL_SIZE = QSize(288, 432)


def read_scaled(source: Path | bytes, size: QSize) -> QImage:
    """Décode une image directement à la taille voulue, sans l'agrandir."""
    if isinstance(source, bytes):
        buffer = QBuffer()
        buffer.setData(QByteArray(source))
        buffer.open(QIODevice.ReadOnly)
        reader = QImageReader(buffer)
    else:
        reader = QImageReader(str(source))
    reader.setDecideFormatFromContent(True)
    original = reader.size()
    if original.isValid() and (original.width() > size.width() or original.height() > size.height()):
        reader.setScaledSize(original.scaled(size, Qt.KeepAspectRatio))
    image = reader.read()
    if not image.isNull() and (image.width() > size.width() or image.height() > size.height()):
        image = image.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return image


class ThumbnailCache:
    """Un fichier par affiche, nommé d'après son chemin, sa taille et sa date : une affiche modifiée est refaite."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._names: dict[str, str] | None = None
        self._lock = threading.Lock()

    @staticmethod
    def _key(path: str) -> str:
        return hashlib.sha1(path.encode("utf-8", "surrogatepass")).hexdigest()

    def _index(self) -> dict[str, str]:
        if self._names is None:
            try:
                self._names = {name.split("-", 1)[0]: name for name in os.listdir(self.directory)
                               if not name.startswith(".")}
            except OSError:
                self._names = {}
        return self._names

    def load(self, path: str, size: QSize) -> QImage | None:
        """Vignette déjà prête, sans consulter l'affiche d'origine."""
        with self._lock:
            name = self._index().get(self._key(path))
        if name is None:
            return None
        image = read_scaled(self.directory / name, size)
        return None if image.isNull() else image

    def update(self, path: str) -> bool:
        """Crée ou refait la vignette si l'affiche a changé. Renvoie True si la vignette est nouvelle."""
        status = os.stat(path)
        key = self._key(path)
        name = f"{key}-{status.st_size}-{status.st_mtime_ns}"
        with self._lock:
            previous = self._index().get(key)
        if previous == name:
            return False
        image = read_scaled(Path(path).read_bytes(), THUMBNAIL_SIZE)
        if image.isNull():
            raise ValueError("Image illisible.")
        self.directory.mkdir(parents=True, exist_ok=True)
        staged = self.directory / f".{name}"
        # Le PNG garde la transparence, que le JPEG remplacerait par du noir.
        saved = image.save(str(staged), "PNG") if image.hasAlphaChannel() else image.save(str(staged), "JPEG", 88)
        if not saved:
            staged.unlink(missing_ok=True)
            raise OSError("Vignette non enregistrée.")
        os.replace(staged, self.directory / name)
        if previous:
            (self.directory / previous).unlink(missing_ok=True)
        with self._lock:
            self._index()[key] = name
        return True


class ThumbnailLoader(QObject):
    """Charge les vignettes dans un fil séparé : d'abord celles déjà prêtes, puis les manquantes, puis les contrôles."""

    ready = Signal(str, QSize, QImage)

    def __init__(self, directory: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.cache = ThumbnailCache(directory)
        self._size = THUMBNAIL_SIZE
        self._cached: OrderedDict[str, None] = OrderedDict()
        self._missing: OrderedDict[str, None] = OrderedDict()
        self._to_check: OrderedDict[str, None] = OrderedDict()
        self._condition = threading.Condition()
        self._stopping = False
        self._thread: threading.Thread | None = None

    def request(self, paths: list[str], size: QSize) -> None:
        """Remplace la liste des vignettes attendues."""
        with self._condition:
            self._size = QSize(size)
            self._cached = OrderedDict.fromkeys(paths)
            self._missing.clear()
            self._to_check.clear()
            self._stopping = False
            if paths and (self._thread is None or not self._thread.is_alive()):
                self._thread = threading.Thread(target=self._work, name="vignettes", daemon=True)
                self._thread.start()
            self._condition.notify()

    def prioritize(self, paths: list[str]) -> None:
        with self._condition:
            for path in reversed(paths):
                for queue in (self._cached, self._missing):
                    if path in queue:
                        queue.move_to_end(path, last=False)

    def stop(self) -> None:
        with self._condition:
            self._stopping = True
            self._condition.notify()
            thread = self._thread
        if thread is not None:
            thread.join(2)

    def _next(self) -> tuple[str, str, QSize] | None:
        with self._condition:
            while not self._stopping:
                for kind, queue in (("cached", self._cached), ("missing", self._missing), ("check", self._to_check)):
                    if queue:
                        return kind, queue.popitem(last=False)[0], QSize(self._size)
                self._condition.wait()
        return None

    def _work(self) -> None:
        while True:
            job = self._next()
            if job is None:
                return
            kind, path, size = job
            try:
                if kind != "cached" and not self.cache.update(path):
                    continue
                image = self.cache.load(path, size)
            except (OSError, ValueError):
                # Affiche absente, illisible ou NAS injoignable : l'image déjà affichée est conservée.
                continue
            if kind == "cached":
                with self._condition:
                    if size == self._size:
                        (self._missing if image is None else self._to_check)[path] = None
            if image is None:
                continue
            try:
                self.ready.emit(path, size, image)
            except RuntimeError:
                return  # fenêtre déjà détruite
