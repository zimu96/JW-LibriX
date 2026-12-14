"""Il colore scelto per un appunto libero.

La tabella ``Note`` di JW Library non ha un colore (il colore e' delle
sottolineature, e un appunto libero non ne ha una): per non toccare il formato
del database, che deve restare apribile dal telefono, si tiene a parte in
``userData/colori_appunti.json``, legato al Guid dell'appunto.
"""
from __future__ import annotations

import json
import sqlite3

from Utility.Structures.Paths import Paths


def _file():
    return Paths.db_path.parent / "colori_appunti.json"


def _leggi() -> dict:
    try:
        dati = json.loads(_file().read_text(encoding="utf-8"))
        return dati if isinstance(dati, dict) else {}
    except (OSError, ValueError):
        return {}


def _guid() -> dict:
    """{NoteId: Guid} di tutti gli appunti."""
    try:
        connessione = sqlite3.connect(f"file:{Paths.db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    try:
        return dict(connessione.execute("SELECT NoteId, Guid FROM Note"))
    except sqlite3.Error:
        return {}
    finally:
        connessione.close()


def tutti() -> dict[int, int]:
    """{NoteId: colore 1..6}; chi non ha colore non c'e'."""
    colori = _leggi()
    return {i: int(colori[g]) for i, g in _guid().items() if g in colori}


def di(note_id: int) -> int:
    return tutti().get(note_id, 0)


def imposta(note_id: int, colore: int) -> None:
    """Colore 1..6; 0 = nessuno."""
    guid = _guid().get(note_id)
    if not guid:
        return
    colori = _leggi()
    if colore:
        colori[guid] = int(colore)
    else:
        colori.pop(guid, None)
    try:
        temporaneo = _file().with_suffix(".tmp")
        temporaneo.write_text(json.dumps(colori), encoding="utf-8")
        temporaneo.replace(_file())
    except OSError as errore:
        print(f"Errore scrittura colore ⚠️  {errore}")
