"""La casella dell'appunto di un segnalibro, nel riquadro di destra."""
from __future__ import annotations

from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal as Signal
from PyQt6.QtWidgets import QApplication, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from SubViews.Conferma import ConfermaApp
from Utility import tema
from Utility.UserData import AppuntiSegnalibri
from Utility.UserData.BookmarkManager import BookmarkManager
from Utility.UserData.SegniDocumento import colore_hex, colore_scritta


def togli_segnalibro(padre, segno, dopo) -> None:
    """Toglie il segnalibro; se ha un appunto, prima lo chiede."""
    def via() -> None:
        if not condiviso:
            AppuntiSegnalibri.elimina(segno.ID)
        BookmarkManager.remove_bookmark(segno.ID)
        dopo()

    # Un appunto usato anche da un altro segnalibro dello stesso punto resta.
    appunti = AppuntiSegnalibri.tutti()
    mio = appunti.get(segno.ID)
    condiviso = mio is not None and any(
        a["id"] == mio["id"] for n, a in appunti.items() if n != segno.ID)
    if mio is None or condiviso:
        via()
        return
    ConfermaApp.chiedi(padre, "Segnalibro con appunto",
                       "Elimino sia il segnalibro sia l'appunto?", "Elimina entrambi", via)


class AppuntoSegnalibro(QWidget):
    """Si scrive e si salva da solo."""

    #: L'appunto e' stato scritto o tolto
    cambiato = Signal()
    #: Si vuole tornare al punto del segnalibro: (il segnalibro)
    vaiRichiesto = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.segno = None
        self._sporco = False

        # Il titolo del segnalibro: le parole sottolineate, se ce ne sono.
        self.punto = QLabel(self)
        self.punto.setWordWrap(True)
        self.punto.setTextFormat(Qt.TextFormat.PlainText)
        self.punto.setCursor(Qt.CursorShape.PointingHandCursor)
        self.punto.setToolTip("Vai al segnalibro")
        self.punto.installEventFilter(self)
        self.testo = QPlainTextEdit(self)
        self.testo.setPlaceholderText("Scrivi qui il tuo appunto…")
        nota = QLabel("Si salva da solo.", self)
        nota.setObjectName("piedeAppunto")

        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(12, 12, 12, 12)
        colonna.setSpacing(8)
        colonna.addWidget(self.punto)
        colonna.addWidget(self.testo, 1)
        colonna.addWidget(nota)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self.salva)
        self.testo.textChanged.connect(self._scritto)

    def eventFilter(self, oggetto, evento) -> bool:
        if (oggetto is self.punto and evento.type() == QEvent.Type.MouseButtonRelease
                and self.segno is not None):
            self.vaiRichiesto.emit(self.segno)
        return super().eventFilter(oggetto, evento)

    def _scritto(self, *_) -> None:
        self._sporco = True
        self._timer.start()

    def apri(self, segno) -> None:
        self.salva()
        self.segno = segno
        c = tema.colori(tema.tema_attivo())
        pieno, scritta = colore_hex(segno.color), colore_scritta(segno.color)
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: {c['pannello']}; color: {scritta};"
            f" border: 2px solid {pieno}; border-radius: 6px; padding: 6px; }}"
            f" QLabel {{ color: {c['grigio']}; }}")
        self.punto.setStyleSheet(
            f"color: {scritta}; font-weight: 700; font-size: 14px;"
            f" border-left: 5px solid {pieno}; padding-left: 8px;")
        appunto = AppuntiSegnalibri.di(segno.ID) or {}
        self.punto.setText(segno.sottolineato)
        self.punto.setVisible(bool(segno.sottolineato))
        self.testo.blockSignals(True)
        self.testo.setPlainText(appunto.get("testo", ""))
        self.testo.blockSignals(False)
        self._sporco = False

    def salva(self) -> None:
        self._timer.stop()
        if not self._sporco or self.segno is None:
            return
        self._sporco = False
        AppuntiSegnalibri.salva(self.segno.ID, self.segno.sottolineato, self.testo.toPlainText())
        self.cambiato.emit()

    def lascia(self) -> None:
        self.salva()
        self.segno = None

    def copia(self) -> None:
        sottolineato = self.segno.sottolineato if self.segno else ""
        QApplication.clipboard().setText("\n".join(
            x for x in (sottolineato, self.testo.toPlainText().strip()) if x))

    def elimina_appunto(self) -> None:
        if self.segno is None:
            return
        self._timer.stop()
        self._sporco = False
        AppuntiSegnalibri.elimina(self.segno.ID)
        self.apri(self.segno)
        self.cambiato.emit()
