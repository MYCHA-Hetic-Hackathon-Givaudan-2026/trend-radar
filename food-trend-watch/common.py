"""
common.py — Petits outils partagés (aucun appel réseau ici).

    write_json_atomic : écrit dans un fichier temporaire puis le renomme (jamais de fichier à moitié écrit)
    normalize_text / normalize_keyword / keyword_problem : mots-clés compatibles Forecastro
    slug : la MÊME règle que Forecastro (forecastro/sources/apify.py) pour reconnaître un mot
    TokenBudget : rythme des appels Groq (limite gratuite en tokens par minute)
"""
import json
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path

import config


# ── Écriture sûre ─────────────────────────────────────────
def write_json_atomic(path, data) -> None:
    """Écrit `data` en JSON dans un fichier temporaire du même dossier, puis le renomme.
    Si le programme s'arrête pendant l'écriture, l'ancien fichier reste intact."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)   # remplacement atomique (même disque)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


# ── Mots-clés ─────────────────────────────────────────────
DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
QUOTES = dict.fromkeys(map(ord, "‘’‚‛′´`"), "'")


def normalize_text(s: str) -> str:
    """Tirets spéciaux (U+2010 à U+2015) → « - », apostrophes typographiques → « ' »."""
    return str(s).translate(DASHES).translate(QUOTES)


def normalize_keyword(k: str) -> str:
    """Comme Forecastro (cycle.plan) : minuscules, espaces simples ; + tirets/apostrophes."""
    return " ".join(normalize_text(k).lower().split())


def keyword_problem(k: str) -> str | None:
    """Pourquoi ce mot-clé n'est pas utilisable dans Google Trends / Forecastro, sinon None."""
    if not k:
        return "mot-clé vide"
    n = len(k.split())
    if n > config.KEYWORD_MAX_WORDS:
        return f"« {k} » fait {n} mots (maximum {config.KEYWORD_MAX_WORDS})"
    if not config.KEYWORD_RE.match(k):
        return f"« {k} » ne respecte pas le format attendu par Forecastro ({config.KEYWORD_RE.pattern})"
    if not slug(k):
        return f"« {k} » ne contient ni lettre ni chiffre"
    return None


def slug(s: str) -> str:
    """Copie exacte de forecastro/sources/apify.py : majuscules, accents, espaces et tirets
    ignorés (« Banana-Bread  Latte » = « banana bread latte »)."""
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


# ── Rythme Groq ───────────────────────────────────────────
def approx_tokens(s: str) -> int:
    return len(s) // 3 + 1   # estimation prudente (accents, JSON)


class TokenBudget:
    """Fenêtre glissante d'une minute : on attend avant de dépasser la limite."""
    def __init__(self, per_minute: int, sleep=None, clock=None):
        self.per_minute, self.log, self._sleep, self._clock = per_minute, [], sleep, clock

    def wait_for(self, tokens: int) -> None:
        sleep, clock = self._sleep or time.sleep, self._clock or time.time
        while True:
            now = clock()
            self.log = [(t, n) for t, n in self.log if now - t < 60]
            if not self.log or sum(n for _, n in self.log) + tokens <= self.per_minute:
                self.log.append((now, tokens))
                return
            sleep(max(1.0, 60 - (now - self.log[0][0]) + 0.5))
