#!/usr/bin/env python3
"""Fenêtre de contrôle (Qt / PySide6) pour la Nordlux Harlow.  usage: python gui.py"""
import asyncio, os, sys, threading
# Qt en X11/XWayland par défaut : le mode Wayland natif a coïncidé avec un plantage de gnome-shell.
# Pour forcer Wayland : QT_QPA_PLATFORM=wayland python gui.py
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
from PySide6.QtCore import Qt, QTimer, Signal, QObject
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                               QSlider, QLabel, QColorDialog, QGroupBox)
from mesh import Mesh
from harlow import ctl, rgb, T_MIN, T_MAX, HOLD_BRI, HOLD_T


class Backend(QObject):
    """Boucle asyncio dans un thread, connexion mesh persistante, reconnexion automatique."""
    status = Signal(str)
    state = Signal(object)      # (allumée, mode, luminosité %, température 0-100)

    def __init__(self):
        super().__init__()
        self.loop = asyncio.new_event_loop()
        self.m = None
        self.lock = None
        self.mode = None            # "white", "rgb" ou None (inconnu)
        threading.Thread(target=self.loop.run_forever, daemon=True).start()

    def submit(self, coro_fn, *a):
        asyncio.run_coroutine_threadsafe(self._guard(coro_fn, *a), self.loop)

    async def _connect(self):
        if self.lock is None:
            self.lock = asyncio.Lock()
        if self.m is None:
            self.status.emit("Connexion à la lampe…")
            m = Mesh()
            await m.__aenter__()
            self.m = m
            self.status.emit("Connecté")

    async def _guard(self, fn, *a):
        if self.lock is None:
            self.lock = asyncio.Lock()
        async with self.lock:
            for attempt in (1, 2):
                try:
                    await self._connect()
                    await fn(*a)
                    self.m.save()
                    return
                except Exception as e:
                    self.status.emit(f"Erreur : {str(e)[:80]}" + (" — nouvel essai…" if attempt == 1 else ""))
                    try:
                        if self.m: await self.m.__aexit__()
                    except Exception:
                        pass
                    self.m = None

    # --- commandes (exécutées dans la boucle asyncio) ---
    async def _send(self, payload):
        await self.m.send_access(self.m.st["unicast"], payload)

    def _tid(self): return self.m.next_seq() & 0xFF

    async def power(self, on):
        await self._send(ctl(0, 10000 if on else 15000, self._tid(), 0))
        if on: self.mode = "white"

    async def to_white(self):
        await self.power(False); await asyncio.sleep(2)
        await self.power(True); await asyncio.sleep(2)

    async def white(self, bri, temp):
        if self.mode != "white":
            await self.to_white()
        await self._send(ctl(bri, T_MIN + temp * (T_MAX - T_MIN) // 100, self._tid()))
        self.mode = "white"

    async def color(self, r, g, b, bri):
        await self._send(rgb(r, g, b, bri))
        self.mode = "rgb"

    async def read_state(self):
        a = self.m.st["unicast"]
        c = await self.m.request(a, b"\x82\x5d", b"\x82\x60", timeout=5)
        o = await self.m.request(a, b"\x82\x01", b"\x82\x04", timeout=5)
        lum, t = int.from_bytes(c[2:4], "little"), int.from_bytes(c[4:6], "little")
        mode = "rgb" if t > T_MAX else "white"
        self.mode = mode
        pct = max(0, min(100, round((t - T_MIN) * 100 / (T_MAX - T_MIN))))
        self.state.emit((bool(o[2]), mode, lum, pct))
        self.status.emit("Connecté — état lu : " + ("allumée" if o[2] else "éteinte") + f", mode {'RVB' if mode == 'rgb' else 'blanc'}")

    async def close(self):
        if self.m:
            await self.m.__aexit__()
            self.m = None


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Nordlux Harlow")
        self.be = Backend()
        self.color = QColor(255, 255, 255)
        self.picked = False             # la couleur de la lampe n'est pas relisible : bouton neutre tant qu'on n'a rien choisi
        v = QVBoxLayout(self)

        row = QHBoxLayout()
        for text, on in (("Allumer", True), ("Éteindre", False)):
            b = QPushButton(text); b.clicked.connect(lambda _=False, o=on: self.be.submit(self.be.power, o)); row.addWidget(b)
        v.addLayout(row)

        g = QGroupBox("Blanc"); gl = QVBoxLayout(g)
        self.bri = self._slider(gl, "Luminosité", 1, 100, 100, "faible", "max")
        self.tmp = self._slider(gl, "Température", 0, 100, 0, "chaud", "froid")
        bw = QPushButton("Passer en mode blanc"); bw.clicked.connect(self.send_white); gl.addWidget(bw)
        v.addWidget(g)

        g2 = QGroupBox("Couleur"); cl = QVBoxLayout(g2)
        self.cbtn = QPushButton("Choisir la couleur…"); self.cbtn.clicked.connect(self.pick); cl.addWidget(self.cbtn)
        self.cbri = self._slider(cl, "Luminosité", 0, 100, 100, "0", "100", slot=self.send_color)
        v.addWidget(g2)

        self.lbl = QLabel("Prêt"); v.addWidget(self.lbl)
        self.be.status.connect(self.lbl.setText)
        self.be.state.connect(self.apply_state)
        self._wt = QTimer(self, singleShot=True, interval=250, timeout=self.send_white)
        self._ct = QTimer(self, singleShot=True, interval=250, timeout=self.send_color)
        self.bri.valueChanged.connect(lambda _: self._wt.start())
        self.tmp.valueChanged.connect(lambda _: self._wt.start())
        self.cbri.valueChanged.connect(lambda _: self._ct.start())
        self.update_color_button()
        self.be.submit(self.be.read_state)      # lit l'état de la lampe au démarrage

    def apply_state(self, st):
        on, mode, lum, pct = st
        if mode == "white":                 # en RVB, la couleur n'est pas relisible : curseurs inchangés
            for s, v in ((self.bri, max(1, min(100, lum))), (self.tmp, pct)):
                s.blockSignals(True); s.setValue(v); s.blockSignals(False)

    def _slider(self, layout, name, lo, hi, val, left, right, slot=None):
        h = QHBoxLayout()
        h.addWidget(QLabel(name)); h.addWidget(QLabel(left))
        s = QSlider(Qt.Horizontal); s.setRange(lo, hi); s.setValue(val); h.addWidget(s, 1)
        h.addWidget(QLabel(right)); layout.addLayout(h)
        return s

    def update_color_button(self):
        if not self.picked:
            self.cbtn.setStyleSheet(""); self.cbtn.setText("Choisir la couleur… (actuelle inconnue)"); return
        self.cbtn.setText("Choisir la couleur…")
        c = self.color
        self.cbtn.setStyleSheet(f"background-color: {c.name()}; color: {'black' if c.lightness() > 128 else 'white'};")

    def pick(self):
        c = QColorDialog.getColor(self.color, self, "Couleur")
        if c.isValid():
            self.color = c; self.picked = True; self.update_color_button(); self.send_color()

    def send_white(self):
        self.be.submit(self.be.white, self.bri.value(), self.tmp.value())

    def send_color(self):
        c = self.color
        self.be.submit(self.be.color, c.red(), c.green(), c.blue(), self.cbri.value())

    def closeEvent(self, e):
        self.hide()                       # la fenêtre disparaît tout de suite ;
        QApplication.processEvents()      # la déconnexion BLE (quelques s) se fait ensuite
        fut = asyncio.run_coroutine_threadsafe(self.be.close(), self.be.loop)
        try: fut.result(5)
        except Exception: pass
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("harlow")                  # WM_CLASS = « harlow » : associe la fenêtre au lanceur
    app.setDesktopFileName("harlow")
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    app.setWindowIcon(QIcon(os.path.join(base, "assets", "harlow.svg")))
    w = Window(); w.resize(460, 330); w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
