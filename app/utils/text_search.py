"""Recherche de titres, sans tenir compte des accents, des majuscules ni de la ponctuation."""
from __future__ import annotations

import re
import unicodedata


def search_words(text: str) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", text.replace("œ", "oe").replace("Œ", "oe"))
    plain = "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()
    # Les apostrophes sont retirées : « dont » trouve « Don't ».
    plain = re.sub(r"['’]", "", plain)
    return re.sub(r"[\W_]+", " ", plain).split()


def matches_search(words: list[str], candidates: list[str]) -> bool:
    """Vrai si un même candidat contient tous les mots cherchés."""
    for candidate in candidates:
        haystack = " ".join(search_words(candidate))
        if all(word in haystack for word in words):
            return True
    return False
