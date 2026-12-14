#
#  PersonalStudyView.py
#  JWLibrary  (porting Swift -> Python/PyQt6 per Linux)
#
#  Creato da Dario Ragusa il 29/07/21.
#

"""Le Ricerche: sottolineature, segnalibri e appunti.

TRE COSE NELLO STESSO POSTO
---------------------------
Sono tutte cose che l'utente ha lasciato nel testo per ritrovarle: una
sottolineatura perche' quel passo gli interessa, un segnalibro perche' e'
arrivato fin li', un appunto perche' l'ha scritto.  Tenerle in tre schermate
diverse vorrebbe dire sapere in quale delle tre si trova una cosa, e
ricordarselo.

Le sottolineature e i segnalibri si leggono dal database e portano con se'
titolo e testo: restano nell'elenco anche quando la pubblicazione e' stata
cancellata dal disco.  Cliccandone uno si chiede alla finestra di aprire quel
punto; se il file non c'e' piu', e' la finestra a proporre di scaricarlo.

GLI APPUNTI SI LEGGONO, NON SI SCRIVONO
----------------------------------------
Arrivano dal telefono dentro ``user_data.db``.  L'app non ne ha uno di
scrittura, come nel progetto originale: i pulsanti per scriverli non c'erano
e non si inventano qui.

IL VELO
-------
Cliccando un appunto si apre sopra tutto, con il resto scurito.  Il velo e'
un riquadro nero semitrasparente che copre la griglia e si chiude con un
clic.
"""
from __future__ import annotations

from html import escape

from PyQt6.QtCore import QEvent, Qt, pyqtSignal as Signal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from Utility.Structures.Generals import SavedItem
from Utility import tema
from Utility.Stuff import control_background_color, highlight_color
from Utility.UserData.BookmarkManager import BookmarkManager
from Utility.UserData.HighlightManager import HighlightManager
from Utility.UserData import TestoSegni
from Utility.UserData import AppuntiSegnalibri
from Utility.UserData import ColoriAppunti
from Utility.UserData.NoteManager import NoteManager
from Utility.UserData.SegniDocumento import colore_scritta
from Utility.UserData import TagManager
from SubViews.AppuntoSegnalibro import togli_segnalibro
from SubViews.Conferma import ConfermaApp
from SubViews.DialoghiNote import DialogoEtichette, DialogoNota, menu_etichette_nota

# L'altezza fissa di ogni appunto nella griglia, come nell'originale
# (minHeight: 200, maxHeight: 200).
ALTEZZA_NOTA = 200
# Le sottolineature e i segnalibri sono piu' corti: c'e' un testo di
# anteprima, non un appunto intero.
ALTEZZA_SEGNO = 130
COLONNE = 2
SPAZIO = 10
#: Quante card si disegnano per gruppo; le altre si chiedono con «Mostra altre».
#: Un backup puo' avere ventimila sottolineature: disegnarle tutte blocca la finestra.
PAGINA = 30

MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]


def _data(testo: str) -> tuple[str, str]:
    """(anno, «28 mag 2017») da una data ISO; vuoti se non si legge."""
    from datetime import datetime
    try:
        d = datetime.fromisoformat((testo or "").replace("Z", "+00:00"))
    except ValueError:
        return "", ""
    return str(d.year), f"{d.day} {MESI[d.month - 1]} {d.year}"


class _TrePuntini(QToolButton):
    """I tre puntini nell'angolo in alto a destra di una card.

    Si mettono rispetto al bordo della card e non al suo spazio interno, cosi'
    stanno in linea su tutte anche se lo spazio per il testo e' diverso.
    """

    def __init__(self, scheda: QLabel, azione) -> None:
        super().__init__(scheda)
        self.setText("\u22ee")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QToolButton { background: transparent; border: none;"
                           " padding: 0; font-size: 20px; font-weight: 700; }")
        self.setFixedSize(26, 26)
        self.clicked.connect(lambda _=False: azione())
        scheda.installEventFilter(self)
        self._metti(scheda)

    def _metti(self, scheda) -> None:
        self.move(scheda.width() - self.width() - 14, 14)

    def eventFilter(self, scheda, evento) -> bool:  # noqa: N802 - nome di Qt
        if evento.type() == QEvent.Type.Resize:
            self._metti(scheda)
        return False


class PersonalStudyView(QWidget):
    """Sottolineature, segnalibri e appunti, in tre gruppi."""

    #: Un segno e' stato premuto: la finestra apra quel punto del testo.
    posizioneScelta = Signal(object)
    #: Il pulsante «Playlist» e' stato premuto
    playlistRichieste = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.notes = []
        self.show_note = False
        #: l'etichetta con cui si filtrano gli appunti, o None (tutti)
        self._filtro_tag: int | None = None
        self._nota_aperta = None
        self._visibili = {"Sottolineature": PAGINA, "Segnalibri": PAGINA, "Appunti": PAGINA}

        griglia_esterna = QVBoxLayout(self)
        griglia_esterna.setContentsMargins(0, 0, 0, 0)

        barra = QHBoxLayout()
        barra.setContentsMargins(18, 10, 18, 0)
        self.pulsante_playlist = QPushButton("Playlist", self)
        self.pulsante_playlist.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pulsante_playlist.clicked.connect(lambda _=False: self.playlistRichieste.emit())
        barra.addWidget(self.pulsante_playlist)
        nuova_nota = QPushButton("+ Aggiungi appunto", self)
        nuova_nota.setCursor(Qt.CursorShape.PointingHandCursor)
        nuova_nota.clicked.connect(lambda _=False: self._nuova_nota())
        barra.addWidget(nuova_nota)
        self.pulsante_etichette = QPushButton("Etichette", self)
        self.pulsante_etichette.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pulsante_etichette.clicked.connect(lambda _=False: self._menu_filtro())
        barra.addWidget(self.pulsante_etichette)
        barra.addStretch(1)
        griglia_esterna.addLayout(barra)

        self.scorribile = QScrollArea(self)
        self.scorribile.setWidgetResizable(True)
        griglia_esterna.addWidget(self.scorribile)

        # Il riquadro di lettura, sopra tutto, nascosto fino a un clic.
        self.velo = QWidget(self)
        self.velo.setStyleSheet("background-color: rgba(0, 0, 0, 128);")
        self.velo.setVisible(False)
        self.velo_layout = QHBoxLayout(self.velo)
        self.velo_layout.setContentsMargins(30, 30, 30, 30)
        c = tema.colori(tema.tema_attivo())
        self.foglio = QFrame(self.velo)
        self.foglio.setObjectName("foglio")
        self.foglio.setMaximumWidth(680)
        # Un clic sul foglio non deve chiudere: chiude solo il velo attorno.
        self.foglio.mousePressEvent = lambda evento: evento.accept()
        interno = QVBoxLayout(self.foglio)
        interno.setContentsMargins(0, 0, 0, 0)
        interno.setSpacing(0)

        self.testata_nota = QFrame(self.foglio)
        self.testata_nota.setObjectName("testataNota")
        alto = QHBoxLayout(self.testata_nota)
        alto.setContentsMargins(22, 12, 12, 12)
        parole = QVBoxLayout()
        parole.setSpacing(2)
        self.titolo_nota = QLabel("", self.testata_nota)
        self.data_nota = QLabel("", self.testata_nota)
        for etichetta in (self.titolo_nota, self.data_nota):
            etichetta.setWordWrap(True)
            parole.addWidget(etichetta)
        alto.addLayout(parole, 1)
        self.puntini_nota = QToolButton(self.testata_nota)
        self.puntini_nota.setText("\u22ee")
        self.puntini_nota.setToolTip("Modifica, copia, colore, etichette, elimina")
        self.puntini_nota.clicked.connect(
            lambda _=False: self._nota_aperta and self._menu_nota(self._nota_aperta))
        chiudi = QToolButton(self.testata_nota)
        chiudi.setText("\u2715")
        chiudi.clicked.connect(lambda _=False: self._chiudi(None))
        for bottone in (self.puntini_nota, chiudi):
            bottone.setFixedSize(34, 34)
            bottone.setCursor(Qt.CursorShape.PointingHandCursor)
            alto.addWidget(bottone, 0, Qt.AlignmentFlag.AlignTop)
        interno.addWidget(self.testata_nota)

        scorri = QScrollArea(self.foglio)
        scorri.setWidgetResizable(True)
        scorri.setFrameShape(QFrame.Shape.NoFrame)
        scorri.setStyleSheet("background: transparent;")
        self.testo_nota = QLabel("")
        self.testo_nota.setWordWrap(True)
        self.testo_nota.setTextFormat(Qt.TextFormat.PlainText)
        self.testo_nota.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.testo_nota.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.testo_nota.setContentsMargins(22, 16, 22, 16)
        self.testo_nota.setStyleSheet(f"color: {c['testo']}; font-size: 15px;")
        scorri.setWidget(self.testo_nota)
        interno.addWidget(scorri, 1)

        basso = QHBoxLayout()
        basso.setContentsMargins(22, 0, 22, 16)
        basso.addStretch(1)
        self.pulsante_testo = QPushButton("Vai al testo \u203a", self.foglio)
        self.pulsante_testo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pulsante_testo.setStyleSheet(
            f"background: {tema.ACCENTO}; color: #ffffff; border: none;"
            " border-radius: 17px; padding: 8px 22px; font-weight: 700;")
        self.pulsante_testo.clicked.connect(lambda _=False: self._vai_al_testo())
        basso.addWidget(self.pulsante_testo)
        interno.addLayout(basso)
        self.velo_layout.addStretch(1)
        self.velo_layout.addWidget(self.foglio, 8)
        self.velo_layout.addStretch(1)
        self.velo.mousePressEvent = self._chiudi

        self.aggiorna()

    # ------------------------------------------------------------------
    # LA COSTRUZIONE
    # ------------------------------------------------------------------

    def showEvent(self, evento) -> None:  # noqa: N802 - nome di Qt
        """Ogni volta che si torna nelle Ricerche l'elenco si rilegge.

        La sezione si costruisce una volta sola e poi resta viva: senza questo
        un segnalibro o una sottolineatura messi leggendo (online o offline)
        non comparivano qui finche' non si riavviava il programma.
        La prima volta l'ha gia' costruita `__init__`; e un `show` che arriva
        dal sistema (la finestra rimessa su dalla barra) non e' un ritorno.
        """
        super().showEvent(evento)
        if not getattr(self, "_mostrata", False):
            self._mostrata = True
            return
        if not evento.spontaneous():
            self.aggiorna()

    def aggiorna(self) -> None:
        """Rilegge tutto e rifa' i tre gruppi, tenendo la posizione di scorrimento.

        Si chiama quando si apre la sezione e dopo aver aggiunto un segno:
        cosi' una sottolineatura fatta un minuto fa si vede subito, senza
        chiudere e riaprire il programma.
        """
        posizione = self.scorribile.verticalScrollBar().value()
        # Gli appunti dei segnalibri stanno sulla card del segnalibro, e non
        # una seconda volta fra gli appunti.
        self._dei_segnalibri = AppuntiSegnalibri.tutti()
        sui_segnalibri = {a["id"] for a in self._dei_segnalibri.values()}
        self.notes = [n for n in NoteManager.get_notes() if n.ID not in sui_segnalibri]
        sottolineature = HighlightManager.get_all_highlights()
        segnalibri = BookmarkManager.get_bookmarks()

        vecchio = self.scorribile.takeWidget()
        if vecchio is not None:
            vecchio.deleteLater()

        interno = QWidget()
        contenuto = QVBoxLayout(interno)
        contenuto.setContentsMargins(12, 12, 12, 12)
        contenuto.setSpacing(6)

        self._gruppo(contenuto, interno, "Sottolineature", sottolineature,
                     "Nessuna sottolineatura salvata.")
        self._gruppo(contenuto, interno, "Segnalibri", segnalibri,
                     "Nessun segnalibro salvato.")
        self._gruppo_appunti(contenuto, interno)

        contenuto.addStretch(1)
        self.scorribile.setWidget(interno)
        # il contenuto ha la sua altezza solo dopo il primo giro di eventi
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self.scorribile.verticalScrollBar().setValue(posizione))

    def _altre(self, contenuto: QVBoxLayout, chiave: str, totale: int) -> None:
        """Il pulsante «Mostra altre» sotto un gruppo che non e' tutto visibile."""
        if totale <= self._visibili[chiave]:
            return
        resto = totale - self._visibili[chiave]
        pulsante = QPushButton(f"Mostra altre {min(PAGINA, resto)}  ({resto} nascoste)")
        pulsante.setCursor(Qt.CursorShape.PointingHandCursor)
        pulsante.clicked.connect(lambda _=False: self._mostra_altre(chiave))
        contenuto.addWidget(pulsante)

    def _mostra_altre(self, chiave: str) -> None:
        self._visibili[chiave] += PAGINA
        self.aggiorna()

    def _intestazione(self, contenuto: QVBoxLayout, testo: str,
                      quante: int = 0) -> None:
        scritta = testo if not quante else f"{testo}  ({quante})"
        etichetta = QLabel(scritta)
        etichetta.setStyleSheet(
            "font-size: 13px; font-weight: 700; letter-spacing: 1px;"
            " padding-top: 14px; padding-bottom: 4px;")
        contenuto.addWidget(etichetta)

    def _gruppo(self, contenuto: QVBoxLayout, padre: QWidget, titolo: str,
                elementi: list[SavedItem], vuoto: str) -> None:
        self._intestazione(contenuto, titolo.upper(), len(elementi))
        if not elementi:
            avviso = QLabel(vuoto)
            avviso.setStyleSheet("padding: 8px;")
            contenuto.addWidget(avviso)
            return

        griglia = QGridLayout()
        griglia.setSpacing(SPAZIO)
        for posizione, elemento in enumerate(elementi[:self._visibili[titolo]]):
            TestoSegni.completa(elemento)
            scheda = self._scheda_segno(elemento, padre)
            griglia.addWidget(scheda, posizione // COLONNE,
                              posizione % COLONNE)
        griglia.setAlignment(Qt.AlignmentFlag.AlignTop)
        contenuto.addLayout(griglia)
        self._altre(contenuto, titolo, len(elementi))

    def _scheda_segno(self, elemento: SavedItem, padre: QWidget) -> QLabel:
        """La card di una sottolineatura o di un segnalibro.

        Il colore sta sul bordo sinistro e non su tutta la card: il testo deve
        restare leggibile, e una fila di riquadri pieni di colore diventa
        rumore.  Il bordo dice di che colore e' il segno senza nascondere le
        parole.  Se la pubblicazione non e' scaricata lo dice la card: aprirla
        chiede se scaricarla, non va in rete da sola.
        """
        scheda = QLabel(padre)
        scheda.setTextFormat(Qt.TextFormat.RichText)
        scheda.setWordWrap(True)
        scheda.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        scheda.setFixedHeight(ALTEZZA_SEGNO)
        colore = highlight_color(elemento.color)
        sfondo = control_background_color(self)
        scheda.setStyleSheet(
            f"background-color: {sfondo.name()};"
            f" border-radius: 10px;"
            f" border-left: 6px solid {colore.name()};"
            f" padding: 10px;"
        )
        if elemento.snippet:
            testo = escape(elemento.snippet)
        elif elemento.scaricato:
            testo = "<i>Testo non trovato nel documento.</i>"
        else:
            testo = "<i>Pubblicazione non scaricata.</i>"
        sotto = (f"<br><span style='font-size:11px; color:#8a8a8a'>"
                 f"{escape(elemento.sottotitolo)}</span>") if elemento.sottotitolo else ""
        avviso = ("" if elemento.scaricato else
                  "<br><span style='font-size:11px; color:#a77bd0'>"
                  "\u2601 Non scaricata \u2014 premi per scaricarla</span>")
        appunto = (self._dei_segnalibri.get(elemento.ID)
                   if elemento.kind == "segnalibro" else None)
        scritto = ""
        if appunto:
            breve = " ".join(appunto["testo"].split())
            breve = breve[:140] + "…" if len(breve) > 140 else breve
            scritto = (f"<span style='color:{colore_scritta(elemento.color)}'>"
                       f"\U0001F4DD <b>{escape(breve)}</b></span><br>")
            # Con l'appunto la card cresce, cosi' si legge tutto.
            scheda.setFixedHeight(ALTEZZA_SEGNO + 60)
        scheda.setText(f"<b>{escape(elemento.title)}</b>{sotto}<br>{scritto}{testo}{avviso}")
        scheda.setCursor(Qt.CursorShape.PointingHandCursor)

        def premuta(evento, segno=elemento) -> None:
            # Tasto destro su un segnalibro: cambia colore o toglilo.
            if (evento.button() == Qt.MouseButton.RightButton
                    and segno.kind == "segnalibro"):
                self._menu_segnalibro(segno)
                return
            self.posizioneScelta.emit(segno)

        scheda.mousePressEvent = premuta
        if elemento.kind == "segnalibro":
            scheda.setToolTip("Tasto destro o tre puntini: appunto, colore, togli")
            _TrePuntini(scheda, lambda s=elemento: self._menu_segnalibro(s))
        return scheda

    def _menu_segnalibro(self, segno: SavedItem) -> None:
        """Il menu' di un segnalibro: il colore (gli stessi delle sottolineature) e togli."""
        from PyQt6.QtGui import QCursor
        from PyQt6.QtWidgets import QMenu
        from Utility.UserData.SegniDocumento import icona_colore, riempi_menu_colori

        menu = QMenu(self)
        cambia = menu.addMenu(icona_colore(segno.color), "Cambia colore")

        def ricolora(colore: int) -> None:
            if BookmarkManager.set_color(segno.ID, colore):
                self.aggiorna()

        def togli() -> None:
            togli_segnalibro(self.window(), segno, self.aggiorna)

        appunto = AppuntiSegnalibri.di(segno.ID)
        menu.addAction("Modifica l'appunto" if appunto else "Scrivi un appunto").triggered.connect(
            lambda _=False: self._scrivi_sul_segnalibro(segno))
        if appunto:
            menu.addAction("Copia l'appunto").triggered.connect(
                lambda _=False: self._copia(segno.sottolineato, appunto["testo"]))

            def solo_appunto() -> None:
                AppuntiSegnalibri.elimina(segno.ID)
                self.aggiorna()

            menu.addAction("Elimina solo l'appunto").triggered.connect(
                lambda _=False: solo_appunto())
        menu.addSeparator()

        riempi_menu_colori(cambia, ricolora, attuale=segno.color)
        menu.addSeparator()
        menu.addAction("Elimina segnalibro e appunto" if appunto else "Togli il segnalibro"
                       ).triggered.connect(lambda _=False: togli())
        menu.exec(QCursor.pos())

    def _scrivi_sul_segnalibro(self, segno: SavedItem) -> None:
        appunto = AppuntiSegnalibri.di(segno.ID) or {}
        dialogo = DialogoNota(self, "", appunto.get("testo", ""), senza_titolo=True,
                              tinta=segno.color)
        if dialogo.exec() and dialogo.risultato:
            AppuntiSegnalibri.salva(segno.ID, segno.sottolineato, dialogo.risultato[1])
            self.aggiorna()

    def _copia(self, titolo: str, testo: str) -> None:
        from PyQt6.QtWidgets import QApplication
        QApplication.clipboard().setText("\n".join(x for x in (titolo, testo) if x))

    def _gruppo_appunti(self, contenuto: QVBoxLayout, padre: QWidget) -> None:
        note = self.notes
        if self._filtro_tag is not None:
            ammesse = TagManager.note_del_tag(self._filtro_tag)
            note = [n for n in note if n.ID in ammesse]
        etichette = TagManager.nomi_per_nota()
        self._intestazione(contenuto, "APPUNTI", len(note))
        if not note:
            avviso = QLabel("Nessun appunto salvato." if self._filtro_tag is None
                            else "Nessun appunto con questa etichetta.")
            avviso.setStyleSheet("padding: 8px;")
            contenuto.addWidget(avviso)
            return

        sfondo = control_background_color(self)
        colori = ColoriAppunti.tutti()
        griglia = None
        anno_corrente = None
        posizione = 0
        for nota in note[:self._visibili["Appunti"]]:
            anno, data = _data(nota.date)
            # un'intestazione per anno, dal piu' recente: l'ordine e' cronologico
            if griglia is None or anno != anno_corrente:
                if griglia is not None:
                    griglia.setAlignment(Qt.AlignmentFlag.AlignTop)
                    contenuto.addLayout(griglia)
                anno_corrente = anno
                if anno:
                    anno_label = QLabel(anno)
                    anno_label.setStyleSheet(
                        "font-size: 12px; font-weight: 700; color: #8a8a8a;"
                        " padding-top: 8px;")
                    contenuto.addWidget(anno_label)
                griglia = QGridLayout()
                griglia.setSpacing(SPAZIO)
                posizione = 0
            nomi = etichette.get(nota.ID)
            coda = f"<br><br>\U0001F3F7 {escape(', '.join(nomi))}" if nomi else ""
            contesto = self._contesto_nota(nota)
            riga_data = " \u00b7 ".join(x for x in (data, contesto) if x)
            intestazione = (f"<span style='font-size:11px; color:#8a8a8a'>{escape(riga_data)}"
                            "</span><br>") if riga_data else ""
            scheda = QLabel(padre)
            scheda.setTextFormat(Qt.TextFormat.RichText)
            scheda.setText(f"<b>{escape(nota.title)}</b><br>{intestazione}"
                           f"{escape(nota.content).replace(chr(10), '<br>')}{coda}")
            scheda.setWordWrap(True)
            scheda.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            scheda.setFixedHeight(ALTEZZA_NOTA)
            colore = colori.get(nota.ID, 0)
            bordo = (f" border-left: 6px solid {highlight_color(colore).name()};"
                     if colore else "")
            scheda.setStyleSheet(
                f"background-color: {sfondo.name()};"
                f" border-radius: 10px;{bordo} padding: 10px 34px 10px 10px;"
            )
            scheda.setCursor(Qt.CursorShape.PointingHandCursor)

            def premuta(evento, n=nota) -> None:
                if evento.button() == Qt.MouseButton.RightButton:
                    self._menu_nota(n)
                else:
                    self._apri(n)

            scheda.mousePressEvent = premuta
            _TrePuntini(scheda, lambda n=nota: self._menu_nota(n))
            griglia.addWidget(scheda, posizione // COLONNE, posizione % COLONNE)
            posizione += 1
        if griglia is not None:
            griglia.setAlignment(Qt.AlignmentFlag.AlignTop)
            contenuto.addLayout(griglia)
        self._altre(contenuto, "Appunti", len(note))

    @staticmethod
    def _contesto_nota(nota) -> str:
        """Il documento a cui l'appunto e' attaccato, se si conosce senza rete."""
        if not (nota.documentId or (nota.bookNumber and nota.chapterNumber)):
            return ""
        r = TestoSegni.risolvi(nota.keySymbol, nota.mepsLanguageId, nota.issueTagNumber,
                               nota.documentId, nota.bookNumber, nota.chapterNumber, 0)
        return r["titolo"] if r["scaricato"] else (r["titolo"] + " (non scaricata)")

    # ------------------------------------------------------------------

    def _apri(self, nota) -> None:
        self._nota_aperta = nota
        self.pulsante_testo.setVisible(bool(nota.documentId or (nota.bookNumber and nota.chapterNumber)))
        _anno, data = _data(nota.date)
        c = tema.colori(tema.tema_attivo())
        colore = ColoriAppunti.di(nota.ID)
        fondo = highlight_color(colore).name() if colore else tema.ACCENTO
        scritta = "#1f1f1f" if colore else "#ffffff"
        self.foglio.setStyleSheet(
            f"#foglio {{ background: {c['pannello']}; border: 1px solid {c['bordo']};"
            " border-radius: 14px; }"
            f" #testataNota {{ background: {fondo}; border-top-left-radius: 13px;"
            " border-top-right-radius: 13px; }"
            f" #testataNota QLabel {{ color: {scritta}; background: transparent; }}"
            f" #testataNota QToolButton {{ color: {scritta}; background: transparent;"
            " border: none; border-radius: 17px; padding: 0; font-size: 19px; }"
            " #testataNota QToolButton:hover { background: rgba(0, 0, 0, 40); }")
        self.titolo_nota.setStyleSheet("font-size: 17px; font-weight: 700;")
        self.data_nota.setStyleSheet("font-size: 11px;")
        self.titolo_nota.setText(nota.title)
        self.data_nota.setText(data)
        self.testo_nota.setText(nota.content)
        self.velo.setGeometry(self.rect())
        self.velo.raise_()
        self.velo.setVisible(True)

    def _vai_al_testo(self) -> None:
        nota = self._nota_aperta
        if nota is None:
            return
        self._chiudi(None)
        self.posizioneScelta.emit(SavedItem(
            kind="appunto", ID=nota.ID, title=nota.title, snippet="", color=1,
            identifier=nota.identifier, keySymbol=nota.keySymbol,
            mepsLanguageId=nota.mepsLanguageId, issueTagNumber=nota.issueTagNumber,
            documentId=nota.documentId, bookNumber=nota.bookNumber,
            chapterNumber=nota.chapterNumber))

    def _chiudi(self, _evento) -> None:
        self.velo.setVisible(False)
        self._nota_aperta = None
        self.titolo_nota.setText("")
        self.testo_nota.setText("")

    # ------------------------------------------------------------------
    # SCRIVERE E ORGANIZZARE LE NOTE
    # ------------------------------------------------------------------

    def _nuova_nota(self) -> None:
        dialogo = DialogoNota(self, colore=0)
        if dialogo.exec() and dialogo.risultato:
            nuova = NoteManager.crea(*dialogo.risultato)
            if nuova is not None:
                ColoriAppunti.imposta(nuova, dialogo.colore)
            self.aggiorna()

    def _dopo_nota(self, note_id: int) -> None:
        """Un appunto e' cambiato: rifa' l'elenco e, se era aperto, il riquadro."""
        aperta = self._nota_aperta is not None and not self.velo.isHidden()
        self.aggiorna()
        if not aperta:
            return
        nota = next((n for n in self.notes if n.ID == note_id), None)
        if nota is None:
            self._chiudi(None)
        else:
            self._apri(nota)

    def _menu_nota(self, nota) -> None:
        """I tre puntini di un appunto."""
        from PyQt6.QtGui import QCursor
        from PyQt6.QtWidgets import QMenu
        from Utility.UserData.SegniDocumento import icona_colore, riempi_menu_colori

        attuale = ColoriAppunti.di(nota.ID)
        menu = QMenu(self)
        menu.addAction("Modifica").triggered.connect(lambda _=False: self._modifica_nota(nota))
        menu.addAction("Copia").triggered.connect(
            lambda _=False: self._copia(nota.title, nota.content))
        cambia = menu.addMenu(icona_colore(attuale), "Colore") if attuale else menu.addMenu("Colore")

        def colora(colore: int) -> None:
            ColoriAppunti.imposta(nota.ID, colore)
            self._dopo_nota(nota.ID)

        cambia.addAction("Nessun colore").triggered.connect(lambda _=False: colora(0))
        cambia.addSeparator()
        riempi_menu_colori(cambia, colora, attuale=attuale)
        menu.addAction("Etichette\u2026").triggered.connect(
            lambda _=False: menu_etichette_nota(self, nota.ID,
                                                lambda: self._dopo_nota(nota.ID)))
        menu.addSeparator()
        menu.addAction("Elimina").triggered.connect(lambda _=False: self._elimina_nota(nota))
        menu.exec(QCursor.pos())

    def _modifica_nota(self, nota) -> None:
        dialogo = DialogoNota(self, nota.title, nota.content,
                              colore=ColoriAppunti.di(nota.ID))
        if dialogo.exec() and dialogo.risultato:
            NoteManager.modifica(nota.ID, *dialogo.risultato)
            ColoriAppunti.imposta(nota.ID, dialogo.colore)
            self._dopo_nota(nota.ID)

    def _elimina_nota(self, nota) -> None:
        def elimina() -> None:
            ColoriAppunti.imposta(nota.ID, 0)
            NoteManager.elimina(nota.ID)
            self._chiudi(None)
            self.aggiorna()

        ConfermaApp.chiedi(self.window(), "Elimina appunto",
                           f"Elimino l'appunto «{nota.title}»?", "Elimina", elimina)

    def _menu_filtro(self) -> None:
        """Le etichette: filtra gli appunti, oppure gestiscile."""
        from PyQt6.QtGui import QCursor
        from PyQt6.QtWidgets import QMenu

        menu = QMenu(self)
        tutte = menu.addAction("Tutti gli appunti")
        tutte.setCheckable(True)
        tutte.setChecked(self._filtro_tag is None)
        tutte.triggered.connect(lambda _=False: self._imposta_filtro(None))
        for e in TagManager.etichette():
            azione = menu.addAction(f"{e['nome']}  ({e['note']})")
            azione.setCheckable(True)
            azione.setChecked(self._filtro_tag == e["id"])
            azione.triggered.connect(lambda _=False, i=e["id"]: self._imposta_filtro(i))
        menu.addSeparator()
        gestisci = menu.addAction("Gestisci le etichette…")
        gestisci.triggered.connect(lambda _=False: self._gestisci_etichette())
        menu.exec(QCursor.pos())

    def _imposta_filtro(self, tag_id: int | None) -> None:
        self._filtro_tag = tag_id
        self.aggiorna()

    def _gestisci_etichette(self) -> None:
        DialogoEtichette(self).exec()
        if self._filtro_tag not in {e["id"] for e in TagManager.etichette()}:
            self._filtro_tag = None
        self.aggiorna()

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self.velo.setGeometry(self.rect())
