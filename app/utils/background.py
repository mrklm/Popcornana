"""Exécution d'un travail long hors du fil de l'interface, pour que la fenêtre reste vivante."""
from __future__ import annotations

import threading
from typing import Any, Callable

from PySide6.QtCore import QEventLoop, QTimer

POLL_MS = 100


def run_in_background(
    work: Callable[[Callable[[str], None], Callable[[], bool]], Any],
    on_status: Callable[[str], None] | None = None,
    cancel_requested: Callable[[], bool] | None = None,
) -> Any:
    """Lance work(report, should_stop) dans un fil et attend sa fin en laissant l'interface répondre.

    Le travail ne doit toucher à aucun élément graphique : il transmet son avancement par report().
    """
    outcome: dict[str, Any] = {}
    latest: dict[str, str] = {}
    stop = threading.Event()

    def target() -> None:
        try:
            outcome["result"] = work(lambda text: latest.__setitem__("status", text), stop.is_set)
        except BaseException as error:  # transmis au fil de l'interface
            outcome["error"] = error

    thread = threading.Thread(target=target, daemon=True)
    loop = QEventLoop()
    timer = QTimer()

    def poll() -> None:
        status = latest.pop("status", None)
        if status is not None and on_status:
            on_status(status)
        if cancel_requested and cancel_requested():
            stop.set()
        if not thread.is_alive():
            loop.quit()

    timer.timeout.connect(poll)
    thread.start()
    timer.start(POLL_MS)
    loop.exec()
    timer.stop()
    # La boucle peut aussi s'arrêter parce que l'application se ferme.
    stop.set()
    thread.join()
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("result")
