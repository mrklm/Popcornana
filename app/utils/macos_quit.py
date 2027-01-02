"""Laisse macOS s'éteindre quand Popcornana est ouverte.

À une demande d'arrêt, Qt ferme l'application mais répond « annulé » à macOS, qui interrompt alors
l'extinction, le redémarrage ou la fermeture de session. On remplace cette réponse par « d'accord ».
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import platform

NS_TERMINATE_NOW = 1

# Gardées en mémoire : macOS les appelle bien après la fin de la fonction d'installation.
_callbacks: list = []


def allow_system_shutdown() -> bool:
    """À appeler après la création de QApplication. Sans effet hors de macOS."""
    if platform.system() != "Darwin":
        return False
    try:
        return _install()
    except (OSError, AttributeError, TypeError):
        # Le comportement de Qt reste alors inchangé.
        return False


def _install() -> bool:
    objc = ctypes.CDLL(ctypes.util.find_library("objc"))
    libc = ctypes.CDLL(None)
    objc.objc_getClass.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = [ctypes.c_char_p]
    objc.sel_registerName.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    objc.class_getInstanceMethod.restype = ctypes.c_void_p
    objc.class_getInstanceMethod.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    objc.method_setImplementation.restype = ctypes.c_void_p

    delegate = objc.objc_getClass(b"QCocoaApplicationDelegate")
    if not delegate:
        return False
    method = objc.class_getInstanceMethod(
        delegate, objc.sel_registerName(b"applicationShouldTerminate:")
    )
    if not method:
        return False

    exit_type = ctypes.CFUNCTYPE(None)
    should_terminate_type = ctypes.CFUNCTYPE(
        ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
    )
    libc.atexit.argtypes = [exit_type]
    objc.method_setImplementation.argtypes = [ctypes.c_void_p, should_terminate_type]

    # macOS termine lui-même le processus : on sort sans détruire les objets Qt encore utilisés.
    # La base SQLite est validée à chaque écriture, rien ne reste à enregistrer.
    leave = exit_type(lambda: os._exit(0))

    def should_terminate(_self, _command, _sender):
        libc.atexit(leave)
        return NS_TERMINATE_NOW

    implementation = should_terminate_type(should_terminate)
    _callbacks.extend((leave, implementation))
    objc.method_setImplementation(method, implementation)
    return True
