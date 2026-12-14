#
#  DialoghiNote.py
#  JWLibrary  (porting Swift -> Python/PyQt6 per Linux)
#

"""I popup per scrivere una nota e per gestire le etichette.

Tutti senza cornice e senza barra del titolo, come gli altri popup dell'app.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
)

from SubViews.PlaylistView import chiedi_testo
from Utility import tema
from Utility.UserData import TagManager
from Utility.UserData.AppuntiSegnalibri import titolo_automatico
from Utility.UserData.SegniDocumento import NOMI_COLORI, colore_hex


def _senza_cornice(finestra) -> None:
    finestra.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)


class DialogoNota(QDialog):
    """Titolo e testo di una nota.  ``risultato`` = (titolo, testo) se si salva.

    Con ``colore`` diverso da None si sceglie anche il colore (0 = nessuno), che
    resta in ``self.colore``.  ``tinta`` e' un colore fisso per la testata (quello
    del segnalibro).
    """

    def __init__(self, padre, titolo: str = "", testo: str = "",
                 senza_titolo: bool = False, colore: int | None = None,
                 tinta: int = 0) -> None:
        super().__init__(padre)
        _senza_cornice(self)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.risultato: tuple[str, str] | None = None
        self.colore = colore or 0
        self._tinta = tinta
        c = tema.colori(tema.tema_attivo())

        esterno = QVBoxLayout(self)
        esterno.setContentsMargins(0, 0, 0, 0)
        scheda = QFrame(self)
        scheda.setObjectName("foglio")
        esterno.addWidget(scheda)
        scheda.setStyleSheet(
            f"#foglio {{ background: {c['pannello']}; border: 1px solid {c['bordo']};"
            " border-radius: 14px; }"
            f" QLineEdit, QPlainTextEdit {{ background: {c['sfondo']}; color: {c['testo']};"
            f" border: 1px solid {c['bordo']}; border-radius: 8px; padding: 8px; }}"
            f" QLineEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {tema.ACCENTO}; }}"
            " #annulla, #salva { border: none; border-radius: 17px; padding: 8px 22px;"
            " font-weight: 700; }"
            f" #annulla {{ background: transparent; color: {c['testo']}; }}"
            f" #salva {{ background: {tema.ACCENTO}; color: #ffffff; }}")

        colonna = QVBoxLayout(scheda)
        colonna.setContentsMargins(0, 0, 0, 16)
        colonna.setSpacing(10)
        self.testata = QLabel("Modifica l'appunto" if (titolo or testo)
                              else "Nuovo appunto", scheda)
        colonna.addWidget(self.testata)
        corpo = QVBoxLayout()
        corpo.setContentsMargins(18, 4, 18, 0)
        corpo.setSpacing(10)
        colonna.addLayout(corpo)
        self.titolo = QLineEdit(titolo, scheda)
        self.titolo.setPlaceholderText("Titolo (se vuoto lo prende dal testo)")
        corpo.addWidget(self.titolo)
        self.titolo.setVisible(not senza_titolo)
        self.testo = QPlainTextEdit(testo, scheda)
        self.testo.setPlaceholderText("Scrivi l'appunto…")
        self.testo.setMinimumHeight(180)
        corpo.addWidget(self.testo)

        self._pallini: list[QToolButton] = []
        if colore is not None:
            fila = QHBoxLayout()
            fila.setSpacing(8)
            fila.addWidget(QLabel("Colore", scheda))
            for indice, nome in enumerate(("Nessun colore",) + NOMI_COLORI):
                pallino = QToolButton(scheda)
                pallino.setFixedSize(26, 26)
                pallino.setToolTip(nome)
                pallino.setCursor(Qt.CursorShape.PointingHandCursor)
                pallino.clicked.connect(lambda _=False, i=indice: self._scegli(i))
                self._pallini.append(pallino)
                fila.addWidget(pallino)
            fila.addStretch(1)
            corpo.addLayout(fila)

        riga = QHBoxLayout()
        riga.addStretch(1)
        annulla = QPushButton("Annulla", scheda)
        annulla.setObjectName("annulla")
        salva = QPushButton("Salva", scheda)
        salva.setObjectName("salva")
        salva.setDefault(True)
        for bottone in (annulla, salva):
            bottone.setCursor(Qt.CursorShape.PointingHandCursor)
            riga.addWidget(bottone)
        corpo.addLayout(riga)
        annulla.clicked.connect(self.reject)
        salva.clicked.connect(self._salva)
        self.setMinimumWidth(460)
        self._scegli(self.colore)
        self.testo.setFocus()

    def _scegli(self, indice: int) -> None:
        """Segna il pallino scelto e tinge la testata."""
        self.colore = indice
        c = tema.colori(tema.tema_attivo())
        for i, pallino in enumerate(self._pallini):
            pieno = colore_hex(i) if i else "transparent"
            bordo = f"3px solid {c['testo']}" if i == indice else f"1px solid {c['bordo']}"
            pallino.setStyleSheet(
                f"QToolButton {{ background: {pieno}; border: {bordo};"
                " border-radius: 13px; }")
        scelto = indice or self._tinta
        fondo = colore_hex(scelto) if scelto else tema.ACCENTO
        scritta = "#1f1f1f" if scelto else "#ffffff"
        self.testata.setStyleSheet(
            f"background: {fondo}; color: {scritta}; font-size: 15px; font-weight: 700;"
            " padding: 13px 18px; border-top-left-radius: 13px;"
            " border-top-right-radius: 13px;")

    def _salva(self) -> None:
        titolo, testo = self.titolo.text().strip(), self.testo.toPlainText().strip()
        if not titolo and not testo:
            self.reject()
            return
        self.risultato = (titolo or titolo_automatico(testo), testo)
        self.accept()


class DialogoEtichette(QDialog):
    """Elenco delle etichette: nuova, rinomina, elimina."""

    def __init__(self, padre) -> None:
        super().__init__(padre)
        _senza_cornice(self)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(20, 16, 20, 16)
        colonna.setSpacing(8)
        intestazione = QLabel("Etichette", self)
        intestazione.setStyleSheet("font-weight: 600;")
        colonna.addWidget(intestazione)
        self.elenco = QListWidget(self)
        self.elenco.setMinimumHeight(180)
        colonna.addWidget(self.elenco)
        riga = QHBoxLayout()
        for testo, azione in (("Nuova", self._nuova), ("Rinomina", self._rinomina),
                              ("Elimina", self._elimina)):
            b = QPushButton(testo, self)
            b.clicked.connect(lambda _=False, a=azione: a())
            riga.addWidget(b)
        riga.addStretch(1)
        chiudi = QPushButton("Chiudi", self)
        chiudi.setDefault(True)
        chiudi.clicked.connect(self.accept)
        riga.addWidget(chiudi)
        colonna.addLayout(riga)
        self.setMinimumWidth(380)
        self._riempi()

    def _riempi(self) -> None:
        self.elenco.clear()
        for e in TagManager.etichette():
            voce = QListWidgetItem(f"{e['nome']}  ({e['note']})")
            voce.setData(Qt.ItemDataRole.UserRole, e)
            self.elenco.addItem(voce)

    def _scelta(self) -> dict | None:
        voce = self.elenco.currentItem()
        return voce.data(Qt.ItemDataRole.UserRole) if voce else None

    def _nuova(self) -> None:
        nome = chiedi_testo(self, "Nome della nuova etichetta")
        if nome:
            TagManager.crea(nome)
            self._riempi()

    def _rinomina(self) -> None:
        e = self._scelta()
        if e is None:
            return
        nome = chiedi_testo(self, "Nuovo nome", e["nome"])
        if nome:
            TagManager.rinomina(e["id"], nome)
            self._riempi()

    def _elimina(self) -> None:
        e = self._scelta()
        if e is None:
            return
        domanda = QMessageBox(self)
        domanda.setText(f"Elimino l'etichetta «{e['nome']}»?\n\nLe note restano.")
        domanda.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        domanda.setDefaultButton(QMessageBox.StandardButton.No)
        _senza_cornice(domanda)
        if domanda.exec() == QMessageBox.StandardButton.Yes:
            TagManager.elimina(e["id"])
            self._riempi()


def menu_etichette_nota(padre, note_id: int, dopo) -> None:
    """Il menu per mettere e togliere le etichette a una nota."""
    from PyQt6.QtGui import QCursor

    menu = QMenu(padre)
    attive = set(TagManager.della_nota(note_id))
    for e in TagManager.etichette():
        azione = menu.addAction(e["nome"])
        azione.setCheckable(True)
        azione.setChecked(e["id"] in attive)
        azione.triggered.connect(
            lambda stato, i=e["id"]: (TagManager.imposta(note_id, i, bool(stato)), dopo()))
    if menu.actions():
        menu.addSeparator()
    nuova = menu.addAction("Nuova etichetta…")

    def crea() -> None:
        nome = chiedi_testo(padre, "Nome della nuova etichetta")
        tag_id = TagManager.crea(nome) if nome else None
        if tag_id is not None:
            TagManager.imposta(note_id, tag_id, True)
            dopo()

    nuova.triggered.connect(crea)
    menu.exec(QCursor.pos())
