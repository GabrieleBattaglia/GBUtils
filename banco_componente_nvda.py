"""Banco di prova di ComponenteNVDA, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.5, modalità auto).
Nato con la V325, il 4 dicembre 2026.
Una finestra STATIC invisibile, creata e distrutta qui, fa da controllo wx:
basta che abbia GetHandle. Si prova il segno del programma, il segno del
componente con un processo vivo, questo, e con uno che non c'e', l'avviso,
e il pacchetto fatto da un finto componente in una cartella temporanea.
Niente NVDA vero e niente installazione: installa non si chiama.
Si lancia con
  python banco_componente_nvda.py
e stampa in fondo quante prove sono passate.
"""
import ctypes
import os
import sys
import tempfile
import zipfile
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from GBUtils import ComponenteNVDA

user32 = ctypes.WinDLL("user32")
user32.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = (wintypes.HWND,)
user32.GetPropW.argtypes = (wintypes.HWND, wintypes.LPCWSTR)
user32.GetPropW.restype = wintypes.HANDLE
user32.SetPropW.argtypes = (wintypes.HWND, wintypes.LPCWSTR, wintypes.HANDLE)

passate, fallite = 0, 0


def prova(descrizione, esito):
    global passate, fallite
    if esito:
        passate += 1
    else:
        fallite += 1
        print("FALLITA:", descrizione)


class Controllo:
    def __init__(self, finestra):
        self.finestra = finestra

    def GetHandle(self):
        return self.finestra


class Distrutto:
    def GetHandle(self):
        raise RuntimeError("wrapped C/C++ object has been deleted")


finestra = user32.CreateWindowExW(0, "STATIC", "banco", 0, 0, 0, 10, 10, None, None, None, None)
prova("finestra creata", bool(finestra))
controllo = Controllo(finestra)
try:
    componente = ComponenteNVDA("Banco")
    prova("nomi delle proprieta'", (componente.proprieta, componente.presenza) == ("Banco.area", "Banco.nvda"))
    componente.segna(controllo, 2)
    prova("segno del programma", user32.GetPropW(finestra, "Banco.area") == 2)
    prova("senza componente non e' attivo", not componente.attivo(controllo))
    user32.SetPropW(finestra, "Banco.nvda", os.getpid())
    prova("componente vivo", componente.attivo(controllo))
    # Un numero di processo che non esiste: i pid di Windows sono multipli di 4.
    user32.SetPropW(finestra, "Banco.nvda", 4 * 0x3FFFFFF)
    prova("componente caduto", not componente.attivo(controllo))
    componente.avvisa(controllo)
    prova("avviso senza errori", True)
    componente.togli_il_segno(controllo)
    prova("segni tolti", not user32.GetPropW(finestra, "Banco.area") and not user32.GetPropW(finestra, "Banco.nvda"))
    for chiamata in (componente.segna, componente.avvisa, componente.togli_il_segno):
        chiamata(Distrutto(), *((1,) if chiamata == componente.segna else ()))
    prova("controllo distrutto: niente", not componente.attivo(Distrutto()))
finally:
    user32.DestroyWindow(finestra)

with tempfile.TemporaryDirectory() as cartella:
    sorgente = os.path.join(cartella, "componente")
    os.makedirs(os.path.join(sorgente, "globalPlugins", "__pycache__"))
    with open(os.path.join(sorgente, "manifest.ini"), "w", encoding="utf-8") as file:
        file.write('name = banco\nsummary = "Banco"\nversion = 1.2.3\n')
    with open(os.path.join(sorgente, "globalPlugins", "banco.py"), "w", encoding="utf-8") as file:
        file.write("# vuoto\n")
    with open(os.path.join(sorgente, "globalPlugins", "__pycache__", "banco.pyc"), "wb") as file:
        file.write(b"\0")
    componente = ComponenteNVDA("Banco", sorgente)
    prova("versione dal manifesto", componente.versione() == "1.2.3")
    pacchetto = componente.crea_il_pacchetto(os.path.join(cartella, "uscita"))
    prova("nome del pacchetto", os.path.basename(pacchetto) == "banco-1.2.3.nvda-addon")
    with zipfile.ZipFile(pacchetto) as archivio:
        prova("contenuto del pacchetto", archivio.namelist() == ["manifest.ini", "globalPlugins/banco.py"])

print(f"Prove passate: {passate} su {passate + fallite}.")
sys.exit(1 if fallite else 0)
