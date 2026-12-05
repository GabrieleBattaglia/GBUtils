"""Banco di prova di IstanzaUnica, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Fable 5.2).
Nato con la V327, il 5 dicembre 2026.
Tutto in questo processo: una IstanzaUnica ascolta, un'altra le manda i
messaggi. La variabile d'ambiente di prova da' a pipe e mutex un nome col
numero di questo processo, cosi' il banco non parla con un programma vero.
Si provano i nomi, il messaggio consegnato, la seconda copia che non puo'
ascoltare, chi si presenta con la chiave sbagliata o con un messaggio che
non e' un dizionario, il mutex che c'e' e poi non c'e' piu', ferma che
libera il nome, e la riapertura: gli argomenti, l'attesa di un processo
finito e di uno vivo, e la riga di comando. riapri si prova con un Popen
finto: il banco non lancia niente.
Si lancia con
  python banco_istanza.py
e stampa in fondo quante prove sono passate.
"""
import ctypes
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from GBUtils import IstanzaUnica

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenMutexW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.OpenMutexW.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
SYNCHRONIZE = 0x00100000
ATTESA = 3

passate, fallite = 0, 0


def prova(descrizione, esito):
    global passate, fallite
    if esito:
        passate += 1
    else:
        fallite += 1
        print("FALLITA:", descrizione)


def mutex_presente(nome):
    maniglia = kernel32.OpenMutexW(SYNCHRONIZE, False, nome)
    if maniglia:
        kernel32.CloseHandle(maniglia)
    return bool(maniglia)


class Raccolta:
    """I messaggi che l'ascolto consegna, con un'attesa a tempo."""

    def __init__(self):
        self.messaggi = []
        self._arrivato = threading.Condition()

    def ricevi(self, messaggio):
        with self._arrivato:
            self.messaggi.append(messaggio)
            self._arrivato.notify_all()

    def aspetta(self, quanti):
        with self._arrivato:
            return self._arrivato.wait_for(lambda: len(self.messaggi) >= quanti, timeout=ATTESA)


proprio = f"BancoIstanza-{os.getpid()}"
os.environ.pop("BANCO_ISTANZA", None)
vera = IstanzaUnica("Banco")
prova("variabile di prova predefinita", vera.variabile_di_prova == "BANCO_ISTANZA")
prova("pipe per utente", vera.nome_della_pipe() == rf"\\.\pipe\Banco-{os.environ.get('USERNAME', 'utente')}")
prova("mutex col nome del programma", vera.nome_del_mutex() == "Banco")
prova("variabile di prova scelta", IstanzaUnica("Banco", "ALTRA").variabile_di_prova == "ALTRA")
os.environ["BANCO_ISTANZA"] = proprio
prima, seconda, raccolta = IstanzaUnica("Banco"), IstanzaUnica("Banco"), Raccolta()
try:
    prova("pipe di prova", prima.nome_della_pipe() == rf"\\.\pipe\{proprio}")
    prova("mutex di prova", prima.nome_del_mutex() == f"Banco-{proprio}")
    prova("nessuno ascolta: manda e' falso", seconda.manda({"mostra": True}) is False)
    prova("prima dell'ascolto il mutex non c'e'", not mutex_presente(prima.nome_del_mutex()))
    prova("la prima ascolta", prima.ascolta(raccolta.ricevi) is True and prima.attiva)
    prova("ascolta due volte resta vero", prima.ascolta(raccolta.ricevi) is True)
    prova("il mutex c'e'", mutex_presente(prima.nome_del_mutex()))
    prova("la seconda non puo' ascoltare", seconda.ascolta(lambda _m: None) is False and not seconda.attiva)
    prova("la seconda manda", seconda.manda({"apri": ["a.mp3", "b.mp3"]}) is True)
    prova("il messaggio arriva", raccolta.aspetta(1) and raccolta.messaggi[0] == {"apri": ["a.mp3", "b.mp3"]})
    prova("senza messaggio arriva un dizionario vuoto", seconda.manda() is True and raccolta.aspetta(2) and raccolta.messaggi[1] == {})
    pipe = prima.nome_della_pipe()
    try:
        Client(pipe, family="AF_PIPE", authkey=b"un'altra chiave").close()
        rifiutata = False
    except (AuthenticationError, OSError, EOFError):
        rifiutata = True
    prova("chi non ha la chiave resta fuori", rifiutata)
    with Client(pipe, family="AF_PIPE", authkey=prima._chiave(pipe)) as connessione:
        connessione.send_bytes(b"[1, 2, 3]")
    with Client(pipe, family="AF_PIPE", authkey=prima._chiave(pipe)) as connessione:
        connessione.send_bytes(b"non e' JSON")
    prova("dopo gli intrusi l'ascolto c'e' ancora", seconda.manda({"mostra": True}) is True and raccolta.aspetta(3))
    prova("liste e byte guasti non arrivano", raccolta.messaggi[2:] == [{"mostra": True}])
    un_altro_nome = IstanzaUnica("AltroBanco", "BANCO_ISTANZA")
    prova("un programma con un altro nome non ha la chiave", un_altro_nome.manda({"mostra": True}) is False)
    inizio = time.perf_counter()
    prima.ferma()
    prova("ferma finisce entro due secondi e mezzo", time.perf_counter() - inizio < 2.5)
    prova("dopo ferma non e' attiva", not prima.attiva)
    prova("dopo ferma il mutex non c'e' piu'", not mutex_presente(prima.nome_del_mutex()))
    prova("dopo ferma nessuno ascolta", seconda.manda() is False)
    prova("ferma due volte non fa danni", prima.ferma() is None)
    # Il nome e' libero: la seconda diventa la prima, e si ferma da dentro ricevi.
    fermata = threading.Event()

    def ricevi_e_ferma(_messaggio):
        seconda.ferma()
        fermata.set()
    prova("il nome e' di nuovo libero", seconda.ascolta(ricevi_e_ferma) is True)
    prova("ferma chiamata da ricevi non si blocca", prima.manda() is True and fermata.wait(ATTESA))
finally:
    prima.ferma()
    seconda.ferma()
    os.environ.pop("BANCO_ISTANZA", None)

prova("da_attendere senza l'argomento", IstanzaUnica.da_attendere(["programma"]) is None)
prova("da_attendere col numero", IstanzaUnica.da_attendere(["programma", "--attendi", "1234"]) == 1234)
prova("da_attendere senza numero", IstanzaUnica.da_attendere(["programma", "--attendi"]) is None)
prova("da_attendere con altro al posto del numero", IstanzaUnica.da_attendere(["programma", "--attendi", "-5"]) is None)
finito = subprocess.Popen(["cmd", "/c", "exit"])
finito.wait(ATTESA)
prova("un processo finito non si aspetta", IstanzaUnica.aspetta_l_uscita(finito.pid, 1) is True)
inizio = time.perf_counter()
prova("un processo vivo, questo, fa scadere l'attesa", IstanzaUnica.aspetta_l_uscita(os.getpid(), 0.2) is False)
prova("l'attesa dura quanto chiesto", 0.15 <= time.perf_counter() - inizio < 1.5)
script = os.path.abspath(__file__)
prova("comando da sorgente", IstanzaUnica.comando_di_riapertura(script, 77) == [sys.executable, script, "--attendi", "77"])
try:
    IstanzaUnica.comando_di_riapertura()
    prova("da sorgente senza script e' un errore", False)
except ValueError:
    prova("da sorgente senza script e' un errore", True)
lanci = []


class ProcessoFinto:
    pid = 0


def popen_finto(comando, **opzioni):
    lanci.append((comando, opzioni))
    return ProcessoFinto()


vero_popen, subprocess.Popen = subprocess.Popen, popen_finto
try:
    processo = IstanzaUnica.riapri(script)
finally:
    subprocess.Popen = vero_popen
prova("riapri lancia il comando di riapertura", isinstance(processo, ProcessoFinto) and len(lanci) == 1
      and lanci[0][0] == [sys.executable, script, "--attendi", str(os.getpid())])
prova("riapri parte dalla cartella dello script", lanci and lanci[0][1] == {"cwd": os.path.dirname(script), "close_fds": True})
sys.frozen = True
try:
    prova("comando dal programma compilato", IstanzaUnica.comando_di_riapertura(pid=77) == [sys.executable, "--attendi", "77"])
finally:
    del sys.frozen

print(f"Prove passate: {passate} su {passate + fallite}.")
sys.exit(1 if fallite else 0)
