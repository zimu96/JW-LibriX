"""L'appunto scritto su un segnalibro.

E' una riga della tabella ``Note`` (quella del formato JW Library, quindi un
backup la porta con se') messa sullo stesso punto del segnalibro: stessa
``Location``, stesso paragrafo o versetto, nessuna sottolineatura.

Un segnalibro **nato da una sottolineatura** porta le parole nel suo titolo
(``Documento — «parole»``), e il suo appunto ha quelle parole per titolo: cosi'
due segnalibri sullo stesso paragrafo tengono appunti distinti.
"""
from __future__ import annotations

import re
import sqlite3
import uuid

from Utility.Structures.Paths import Paths

_STESSO_PUNTO = ("Note.LocationId = Bookmark.LocationId"
                 " AND Note.BlockIdentifier IS Bookmark.BlockIdentifier"
                 " AND Note.UserMarkId IS NULL")


_DA_SOTTOLINEATURA = re.compile(r" — «(.*)»$", re.S)


def titolo_con(documento: str, parole: str) -> str:
    """Il titolo di un segnalibro nato sottolineando ``parole``."""
    parole = " ".join((parole or "").split())
    return f"{documento} — «{parole}»" if parole else documento


def parole_del_titolo(titolo: str) -> str:
    """Le parole sottolineate dentro il titolo, o "" se non ce ne sono."""
    trovate = _DA_SOTTOLINEATURA.search(titolo or "")
    return trovate.group(1) if trovate else ""


def titolo_automatico(testo: str) -> str:
    """La prima riga del testo, tagliata a una parola intera."""
    riga = next((r.strip() for r in (testo or "").splitlines() if r.strip()), "")
    if len(riga) <= 50:
        return riga
    taglio = riga[:50].rsplit(" ", 1)[0].rstrip(" ,;:.")
    return (taglio or riga[:50]) + "…"


def _connetti() -> sqlite3.Connection:
    Paths.prepare()
    return sqlite3.connect(str(Paths.db_path), timeout=30)


def tutti() -> dict[int, dict]:
    """{numero del segnalibro: {"id", "titolo", "testo"}} di chi ha un appunto."""
    try:
        c = _connetti()
        try:
            righe = c.execute(
                "SELECT Bookmark.BookmarkId, Bookmark.Title, Note.NoteId, Note.Title,"
                f" Note.Content FROM Bookmark JOIN Note ON {_STESSO_PUNTO}"
                " ORDER BY Note.LastModified, Note.NoteId;").fetchall()
        finally:
            c.close()
    except sqlite3.Error as errore:
        print(f"Errore lettura appunti ⚠️  {errore}")
        return {}
    # Le parole dei segnalibri di ogni appunto: il suo, se ha quel titolo, non
    # va agli altri segnalibri dello stesso punto.
    prese: dict[int, set] = {}
    for _, segno, nota, _, _ in righe:
        prese.setdefault(nota, set()).add(parole_del_titolo(segno))
    fuori: dict[int, dict] = {}
    for numero, segno, nota, titolo, testo in righe:
        parole = parole_del_titolo(segno)
        titolo = titolo or ""
        if (titolo == parole) if parole else (titolo not in prese[nota]):
            # Se ce n'e' piu' d'uno (da un backup del telefono) resta l'ultimo.
            fuori[numero] = {"id": nota, "titolo": titolo, "testo": testo or ""}
    return fuori


def di(segnalibro: int) -> dict | None:
    return tutti().get(int(segnalibro))


def salva(segnalibro: int, titolo: str, testo: str) -> None:
    """Scrive l'appunto del segnalibro; senza testo, lo toglie."""
    titolo, testo = titolo.strip(), testo.rstrip()
    if not testo.strip():
        elimina(segnalibro)
        return
    titolo = titolo or titolo_automatico(testo)
    esistente = di(segnalibro)
    try:
        c = _connetti()
        try:
            if esistente:
                c.execute(
                    "UPDATE Note SET Title = ?, Content = ?, LastModified ="
                    " strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE NoteId = ?",
                    (titolo, testo, esistente["id"]))
            else:
                c.execute(
                    "INSERT INTO Note (Guid, LocationId, Title, Content, BlockType,"
                    " BlockIdentifier) SELECT ?, LocationId, ?, ?, BlockType,"
                    " BlockIdentifier FROM Bookmark WHERE BookmarkId = ?",
                    (str(uuid.uuid4()), titolo, testo, int(segnalibro)))
            c.commit()
        finally:
            c.close()
    except sqlite3.Error as errore:
        print(f"Errore scrittura appunto ⚠️  {errore}")


def elimina(segnalibro: int) -> None:
    """Toglie l'appunto e lascia il segnalibro."""
    from Utility.UserData.NoteManager import NoteManager

    while (appunto := di(segnalibro)) is not None:
        NoteManager.elimina(appunto["id"])
        if di(segnalibro) == appunto:       # il database non si lascia scrivere
            return
