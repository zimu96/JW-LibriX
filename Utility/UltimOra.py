"""L'«ULTIM’ORA» di jw.org: l'avviso che il sito mette in cima alla home.

Il sito la chiede a ``b.jw-cdn.org/apis/alerts/list?...&context=homePage``, con
lo stesso token della ricerca.  Quando il sito la toglie, l'elenco torna vuoto.

Funzioni di rete: da un thread, mai dal main thread.
"""
from __future__ import annotations

import re
import urllib.parse
from html import escape
from html.parser import HTMLParser

from Utility import RicercaWeb
from Utility.Extensions.Ext_String import pulito_html

#: La pagina del sito che mostra l'avviso per intero.
PAGINA = "https://www.jw.org/it/news/#newsAlerts"

#: L'ultimo avviso ricevuto, per lingua: una Home ricostruita lo mostra subito.
ricordato: dict[str, dict] = {}


class _Ripulisci(HTMLParser):
    """Del testo dell'avviso restano paragrafi, grassetti, corsivi e link."""

    TENUTI = {"p", "strong", "em", "b", "i", "br", "ul", "li"}

    def __init__(self, lingua: str) -> None:
        super().__init__(convert_charrefs=True)
        self.lingua = lingua
        self.pezzi: list[str] = []
        self.titoli: dict[str, str] = {}
        self._link = ""

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = indirizzo_nella_lingua(dict(attrs).get("href") or "", self.lingua)
            if href:
                self._link = href
                self.titoli[href] = ""
                self.pezzi.append('<a class="link-articolo" href="#" '
                                  f'data-href="{escape(href)}">')
        elif tag in self.TENUTI:
            self.pezzi.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag == "a" and self._link:
            self._link = ""
            self.pezzi.append("</a>")
        elif tag in self.TENUTI and tag != "br":
            self.pezzi.append(f"</{tag}>")

    def handle_data(self, data):
        if self._link:
            self.titoli[self._link] += data
        self.pezzi.append(escape(data))


def indirizzo_nella_lingua(href: str, lingua: str) -> str:
    """Il link completo; a quelli ``finder`` si dice in che lingua aprirsi."""
    if not href.startswith(("http://", "https://")):
        return ""
    parti = urllib.parse.urlsplit(href)
    if parti.path == "/finder" and "wtlocale=" not in parti.query:
        query = f"{parti.query}&wtlocale={lingua}&prefer=content"
        href = urllib.parse.urlunsplit(("https", parti.netloc, parti.path, query, ""))
    return href


def versetto(href: str) -> tuple[int, int, int] | None:
    """(libro, capitolo, versetto) di un link ``jw.org/bible?ranges=45015005``."""
    m = re.search(r"jw\.org/bible\?ranges=(\d{7,8})", href)
    if not m:
        return None
    numero = int(m.group(1))
    return numero // 1_000_000, numero // 1000 % 1000, numero % 1000


def voce(dati: dict, lingua: str) -> dict:
    """L'avviso nella risposta dell'API, o {} se non ce n'e'."""
    avvisi = dati.get("alerts") or []
    if not avvisi:
        return {}
    titolo = pulito_html(avvisi[0].get("title") or "").strip()
    if not titolo:
        return {}
    # «ULTIM’ORA | Eritrea: ...»: l'etichetta del sito e il titolo vero.
    etichetta, separatore, resto = titolo.partition("|")
    if not separatore:
        etichetta, resto = "", titolo
    ripulito = _Ripulisci(lingua)
    ripulito.feed(avvisi[0].get("body") or "")
    ripulito.close()
    return {"etichetta": etichetta.strip(), "titolo": resto.strip(),
            "testo": "".join(ripulito.pezzi), "link": ripulito.titoli}


def leggi(lingua: str) -> dict:
    """L'avviso di adesso, {} se il sito non ne mostra.  Solleva se non arriva."""
    try:
        dati = RicercaWeb._chiedi(
            "/apis/alerts/list?type=news&limit=1&context=homePage"
            f"&lang={urllib.parse.quote(lingua)}")
    except Exception:
        RicercaWeb._token[0] = ""       # forse era il token scaduto
        raise
    ricordato[lingua] = voce(dati, lingua)
    return ricordato[lingua]
