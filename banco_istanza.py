"""Banco di prova di IstanzaUnica, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Fable 5.2).
Nato con la V327, il 5 dicembre 2026.
Quasi tutto in questo processo: una IstanzaUnica ascolta, un'altra le manda i
messaggi. La variabile d'ambiente di prova da' a pipe e mutex un nome col
numero di questo processo, cosi' il banco non parla con un programma vero.
Si provano i nomi, il messaggio consegnato, la seconda copia che non puo'
ascoltare, chi si presenta con la chiave sbagliata o con un messaggio che
non e' un dizionario, il mutex che c'e' e poi non c'e' piu', ferma che
libera il nome, e la riapertura: gli argomenti, l'attesa di un processo
finito e di uno vivo, e la riga di comando. riapri si prova con un Popen
finto: per quella il banco non lancia niente.
Dalla V336, con la issue 69, si prova l'avvio delle copie partite insieme:
avvia, l'ascolto che tiene da parte i messaggi finche' consegna_a non dice a
chi darli, e manda che rinuncia quando chi tiene la pipe tace. Qui il banco
lancia davvero dei processi, se stesso con --copia: otto copie partono
nello stesso istante, ognuna col suo file, come quando Esplora risorse apre
piu' file insieme, e i file devono arrivare tutti all'unica che resta. Con
l'uso raccomandato fino alla V335 se ne perdevano da uno a cinque a giro.
Si lancia con
  python banco_istanza.py
dura una ventina di secondi e stampa in fondo quante prove sono passate.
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


def copia_della_gara(cartella, numero, partenza, copie):
    """Una copia della gara, lanciata dal banco con --copia: aspetta
    l'istante convenuto, chiama avvia col suo file e scrive com'e' andata.
    Se resta lei, raccoglie i file delle altre finche' non li ha tutti, o
    per otto secondi al piu', e poi si chiude da sola."""
    import json
    unica = IstanzaUnica("Banco")
    while (resto := partenza - time.time()) > 0:
        if resto > 0.03:
            time.sleep(resto - 0.02)
    ricevuti = []
    prima = unica.avvia({"apri": [numero]})
    attiva = unica.attiva
    if prima:
        ricevuti.extend(unica.consegna_a(ricevuti.append))
        scadenza = time.monotonic() + 8
        while len(ricevuti) < copie - 1 and time.monotonic() < scadenza:
            time.sleep(0.02)
        unica.ferma()
    with open(os.path.join(cartella, f"{numero}.json"), "w", encoding="utf-8") as file:
        json.dump({"prima": prima, "attiva": attiva, "ricevuti": [m["apri"][0] for m in ricevuti]}, file)
    return 0


if len(sys.argv) > 1 and sys.argv[1] == "--copia":
    sys.exit(copia_della_gara(sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5])))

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

# L'avvio delle copie partite insieme (V336, issue 69).
def aspetta_che(condizione, secondi=ATTESA):
    scadenza = time.monotonic() + secondi
    while not condizione() and time.monotonic() < scadenza:
        time.sleep(0.01)
    return bool(condizione())


prova("le costanti dell'avvio", (IstanzaUnica.ATTESA_DELLA_PRIMA, IstanzaUnica.PASSO_DELL_ATTESA,
                                  IstanzaUnica.TEMPO_DELLA_STRETTA) == (5.0, 0.05, 3.0))
os.environ["BANCO_ISTANZA"] = f"{proprio}-avvio"
prima, seconda, terza, quarta, raccolta = (IstanzaUnica("Banco"), IstanzaUnica("Banco"), IstanzaUnica("Banco"),
                                           IstanzaUnica("Banco"), Raccolta())
try:
    prova("avvia, nessuno ascolta: e' la prima, ascolta e tiene il mutex",
          prima.avvia({"apri": ["mio.mp3"]}) is True and prima.attiva and mutex_presente(prima.nome_del_mutex()))
    prova("avvia due volte: resta la prima e non parla con se stessa",
          prima.avvia({"apri": ["mio.mp3"]}) is True and not aspetta_che(lambda: prima._in_attesa, 0.3))
    prova("avvia, un'altra ascolta: consegna ed esce", seconda.avvia({"apri": ["a.mp3"]}) is False and not seconda.attiva)
    prova("anche la terza consegna", terza.avvia({"apri": ["b.mp3"]}) is False)
    prova("senza ricevi i messaggi aspettano", aspetta_che(lambda: len(prima._in_attesa) == 2) and raccolta.messaggi == [])
    prova("consegna_a li restituisce nell'ordine d'arrivo",
          prima.consegna_a(raccolta.ricevi) == [{"apri": ["a.mp3"]}, {"apri": ["b.mp3"]}])
    prova("consegna_a li dimentica", prima.consegna_a(raccolta.ricevi) == [])
    prova("da consegna_a in poi i messaggi vanno a ricevi",
          seconda.manda({"apri": ["c.mp3"]}) is True and raccolta.aspetta(1) and raccolta.messaggi == [{"apri": ["c.mp3"]}])
    # La gara persa, passo per passo: la copia chiede quando nessuno risponde
    # ancora, e un istante dopo la pipe e' gia' dell'altra. Il primo manda
    # della quarta e' finto e dice di no, come se la prima non ascoltasse
    # ancora; il resto e' vero.
    vera_manda, chiamate = quarta.manda, []

    def manda_in_ritardo(messaggio=None, limite=None):
        chiamate.append(limite)
        return False if len(chiamate) == 1 else vera_manda(messaggio, limite)
    quarta.manda = manda_in_ritardo
    esce = quarta.manda({"apri": ["perso.mp3"]}) or not quarta.ascolta(lambda _m: None)
    prova("l'uso di prima, nella gara persa: la copia esce senza consegnare",
          esce is True and not quarta.attiva and not aspetta_che(lambda: len(raccolta.messaggi) > 1, 0.3))
    chiamate.clear()
    prova("avvia, nella gara persa: riprova e consegna", quarta.avvia({"apri": ["d.mp3"]}) is False and len(chiamate) == 2
          and raccolta.aspetta(2) and raccolta.messaggi[1] == {"apri": ["d.mp3"]})
    prova("avvia, nella gara persa: la stretta del secondo tentativo ha un limite",
          chiamate[1] is not None and 0 < chiamate[1] <= IstanzaUnica.TEMPO_DELLA_STRETTA)
    prima.ferma()
    quinta, raccolta_pronta = IstanzaUnica("Banco"), Raccolta()
    prova("avvia con ricevi: i messaggi le arrivano subito", quinta.avvia(None, raccolta_pronta.ricevi) is True
          and seconda.manda({"apri": ["e.mp3"]}) is True and raccolta_pronta.aspetta(1) and quinta.consegna_a(raccolta_pronta.ricevi) == [])
    quinta.ferma()
    prova("un ascolto nuovo comincia senza messaggi da parte", prima.ascolta() is True and seconda.manda({"x": 1}) is True
          and aspetta_che(lambda: len(prima._in_attesa) == 1) and prima.ferma() is None and prima.ascolta() is True
          and prima.consegna_a(None) == [])
finally:
    for istanza in (prima, seconda, terza, quarta):
        istanza.ferma()
    os.environ.pop("BANCO_ISTANZA", None)

# Chi tiene la pipe e tace: un Listener che non accetta nessuno, come una
# prima copia bloccata. Fino alla V335 manda restava ad aspettare la sfida
# per sempre. La stretta qui dura 0,4 secondi invece di 3, per non
# allungare il banco.
from multiprocessing.connection import Listener

os.environ["BANCO_ISTANZA"] = f"{proprio}-muta"
muta = Listener(rf"\\.\pipe\{proprio}-muta", family="AF_PIPE")
copia = IstanzaUnica("Banco")
copia.TEMPO_DELLA_STRETTA = 0.4
try:
    inizio = time.perf_counter()
    esito = copia.manda({"apri": ["x.mp3"]}, limite=0.4)
    durata = time.perf_counter() - inizio
    prova("chi tiene la pipe tace: manda rinuncia alla scadenza", esito is False and 0.3 <= durata < 1.5)
    inizio = time.perf_counter()
    esito = copia.avvia({"apri": ["x.mp3"]}, attesa=0.6)
    durata = time.perf_counter() - inizio
    prova("chi tiene la pipe tace: avvia torna vero, senza ascolto", esito is True and not copia.attiva)
    prova("chi tiene la pipe tace: avvia dura al piu' stretta piu' attesa", 0.9 <= durata < 0.4 + 0.6 + 0.8)
    muta.close()
    muta = None
    prova("quando la pipe torna libera, avvia la prende", copia.avvia({"apri": ["x.mp3"]}) is True and copia.attiva)
finally:
    if muta is not None:
        muta.close()
    copia.ferma()
    os.environ.pop("BANCO_ISTANZA", None)

# La gara vera: otto copie di questo banco partono nello stesso istante,
# ognuna col suo file.
import json
import shutil
import tempfile

COPIE = 8
for giro in (1, 2):
    cartella = tempfile.mkdtemp(prefix="banco_istanza_")
    ambiente = {**os.environ, "BANCO_ISTANZA": f"{proprio}-gara{giro}"}
    partenza = time.time() + 2.5
    processi = [subprocess.Popen([sys.executable, os.path.abspath(__file__), "--copia", cartella, str(numero), repr(partenza), str(COPIE)],
                                 env=ambiente, stdin=subprocess.DEVNULL) for numero in range(COPIE)]
    esiti = {}
    try:
        for processo in processi:
            processo.wait(timeout=40)
        for numero in range(COPIE):
            with open(os.path.join(cartella, f"{numero}.json"), encoding="utf-8") as file:
                esiti[numero] = json.load(file)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        for processo in processi:
            if processo.poll() is None:
                processo.kill()
    finally:
        shutil.rmtree(cartella, ignore_errors=True)
    prime = [numero for numero, esito in esiti.items() if esito["prima"]]
    prova(f"gara {giro}: tutte le copie hanno finito", len(esiti) == COPIE)
    prova(f"gara {giro}: una copia sola resta, e ascolta", len(prime) == 1 and esiti[prime[0]]["attiva"])
    prova(f"gara {giro}: le altre sette hanno consegnato e sono uscite",
          sum(1 for esito in esiti.values() if not esito["prima"]) == COPIE - 1)
    prova(f"gara {giro}: alla copia rimasta arrivano tutti i file",
          len(prime) == 1 and sorted([*esiti[prime[0]]["ricevuti"], prime[0]]) == list(range(COPIE)))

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
