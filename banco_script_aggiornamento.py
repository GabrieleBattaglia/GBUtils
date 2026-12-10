"""Banco di prova dello script dell'aggiornamento, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Fable 5.2).
Nato il 10 dicembre 2026 con la V333 e la issue 71.
Qui lo script batch che sostituisce un'installazione si esegue per davvero,
ma in una cartella temporanea e su un programma finto: nessuna installazione
vera viene toccata. Il programma finto e' un file App.cmd che, quando parte,
scrive in avviato.txt quale versione e'; il processo da aspettare e' un ping
di sistema, che dura i secondi che gli si chiedono.
Le domande sono quelle della issue. Lo script aspetta il processo che ha
chiesto l'aggiornamento, per numero, senza confondersi con un altro processo
dello stesso nome? Alla scadenza dell'attesa riavvia il programma invece di
lasciarlo chiuso? E in piu': aspetta due processi, come serve ai pacchetti
in un file solo; non aspetta un numero che ora e' di un altro programma;
vede un eseguibile dal nome lungo; regge un percorso con il segno di
percentuale; e quando la copia fallisce rimette tutto a posto.
Si lancia con
  python banco_script_aggiornamento.py
e dura meno di un minuto. A ogni riavvio del programma finto si apre e si
chiude da sola una finestra di console. Stampa in fondo quante prove sono
passate.
Con
  python banco_script_aggiornamento.py --pacchetto-vero
si aggiunge il giro completo su due pacchetti veri, costruiti li' per li'
con PyInstaller in una cartella temporanea, uno in un file solo e uno a
cartella: il programma chiama perform_update su un archivio locale, si
chiude, e lo script lo sostituisce e lo riavvia. Ogni pacchetto fa il giro
due volte, con l'archivio in deflate e con l'archivio in LZMA, scritti da
crea_archivio_release: e' la prova che un programma compilato apre davvero
uno zip LZMA (V335, issue 73). Dura un paio di minuti in piu', e a ogni
giro si apre per qualche secondo la finestra dello script.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

import GBUtils

SENZA_FINESTRA = 0x08000000
SISTEMA = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
PING = os.path.join(SISTEMA, "ping.exe")
totale = passate = 0


def prova(titolo, condizione, visto=""):
	global totale, passate
	totale += 1
	if condizione:
		passate += 1
	else:
		print(f"SBAGLIATA: {titolo} -> {visto}")


def scrivi(percorso, testo):
	os.makedirs(os.path.dirname(percorso), exist_ok=True)
	with open(percorso, "w", encoding="utf-8", newline="\r\n") as f:
		f.write(testo)


def leggi(percorso):
	try:
		with open(percorso, encoding="utf-8", errors="replace") as f:
			return f.read()
	except OSError:
		return None


def programma_finto(versione):
	"""Il testo di App.cmd: scrive la sua versione accanto a se' ed esce."""
	return f'@echo {versione}>>"%~dp0avviato.txt"\n@exit\n'


def dorme(secondi, eseguibile=PING):
	"""Un processo che vive per circa i secondi chiesti, e poi esce da solo."""
	return subprocess.Popen([eseguibile, "-n", str(int(secondi) + 1), "127.0.0.1"], creationflags=SENZA_FINESTRA,
							stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Scena:
	"""Un'installazione finta con la sua versione nuova gia' estratta."""

	def __init__(self, base, nome):
		self.radice = os.path.join(base, nome)
		self.installata = os.path.join(self.radice, "installata")
		self.estratto = os.path.join(self.radice, "estratto")
		self.pacchetto = os.path.join(self.estratto, "App")
		self.archivio = os.path.join(self.radice, "update_App.zip")
		self.log = os.path.join(self.installata, "auto_updater_error.log")
		# Lo script sta fuori dalla scena, come quello vero sta nella cartella
		# temporanea: il suo percorso passa dalla riga di comando di cmd.
		self.script = os.path.join(base, f"updater_{len(os.listdir(base))}.bat")
		scrivi(os.path.join(self.installata, "App.cmd"), programma_finto("vecchia"))
		scrivi(os.path.join(self.installata, "_internal", "vecchio.txt"), "della versione vecchia")
		scrivi(os.path.join(self.installata, "salvataggio.txt"), "dell'utente")
		scrivi(os.path.join(self.pacchetto, "App.cmd"), programma_finto("nuova"))
		scrivi(os.path.join(self.pacchetto, "_internal", "nuovo.txt"), "della versione nuova")
		scrivi(self.archivio, "archivio finto")

	def esegui(self, processi, nome_eseguibile="PING.EXE", attesa_massima=20, sorgente=None):
		"""Compone lo script, lo esegue e aspetta che il programma finto sia
		ripartito. Restituisce i secondi che lo script ha impiegato."""
		testo = GBUtils._script_aggiornamento(
			app_name="App", exe_name=nome_eseguibile, processi=processi,
			current_exe=os.path.join(self.installata, "App.cmd"), current_dir=self.installata,
			source_dir=self.pacchetto if sorgente is None else sorgente, temp_dir=self.estratto,
			zip_path=self.archivio, log_path=self.log, pulisci_internal=True, attesa_massima=attesa_massima)
		with open(self.script, "w", encoding="utf-8") as f:
			f.write(testo)
		inizio = time.monotonic()
		subprocess.run([os.path.join(SISTEMA, "cmd.exe"), "/c", self.script], creationflags=SENZA_FINESTRA,
					   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
					   timeout=180, check=False)
		durata = time.monotonic() - inizio
		scadenza = time.monotonic() + 15
		while self.avviata() is None and time.monotonic() < scadenza:
			time.sleep(0.2)
		return durata

	def avviata(self):
		"""Quale versione e' ripartita, o None se non e' ripartito niente."""
		testo = leggi(os.path.join(self.installata, "avviato.txt"))
		return None if testo is None else testo.split()

	def c_e(self, *pezzi):
		return os.path.exists(os.path.join(self.installata, *pezzi))

	def aggiornata(self):
		return (self.avviata() == ["nuova"] and self.c_e("_internal", "nuovo.txt")
				and not self.c_e("_internal", "vecchio.txt") and not self.c_e("_internal_vecchio")
				and leggi(os.path.join(self.installata, "salvataggio.txt")) == "dell'utente")

	def intatta(self):
		return (self.avviata() == ["vecchia"] and self.c_e("_internal", "vecchio.txt")
				and not self.c_e("_internal", "nuovo.txt") and not self.c_e("_internal_vecchio")
				and leggi(os.path.join(self.installata, "salvataggio.txt")) == "dell'utente")

	def stato(self):
		return {"avviata": self.avviata(), "installata": sorted(os.listdir(self.installata)),
				"internal": sorted(os.listdir(os.path.join(self.installata, "_internal"))) if self.c_e("_internal") else None,
				"log": leggi(self.log)}


def prove_dello_script(base):
	# 1. La chiusura normale: il processo esce dopo qualche secondo, e solo
	# allora l'installazione si sostituisce e la versione nuova riparte.
	scena = Scena(base, "normale")
	processo = dorme(3)
	durata = scena.esegui([processo.pid])
	prova("chiusura normale: ha aspettato il processo", durata >= 2.0, durata)
	prova("chiusura normale: versione nuova al suo posto e ripartita", scena.aggiornata(), scena.stato())
	prova("chiusura normale: archivio, cartella estratta e script tolti",
		  not os.path.exists(scena.archivio) and not os.path.exists(scena.estratto) and not os.path.exists(scena.script),
		  os.listdir(scena.radice))
	prova("chiusura normale: niente nel log", leggi(scena.log) is None, leggi(scena.log))
	# 2. Il primo difetto della issue: un altro processo con lo stesso nome
	# resta aperto, come una copia portatile o il lettore di rete appeso. Lo
	# script di prima lo scambiava per il programma e aspettava fino alla
	# scadenza; ora guarda soltanto il numero di chi ha chiesto.
	scena = Scena(base, "stesso_nome")
	estraneo = dorme(60)
	try:
		processo = dorme(2)
		durata = scena.esegui([processo.pid], attesa_massima=25)
		prova("stesso nome: l'altro processo e' ancora vivo", estraneo.poll() is None, estraneo.poll())
		prova("stesso nome: non ha aspettato la scadenza", durata < 12.0, durata)
		prova("stesso nome: aggiornamento applicato", scena.aggiornata(), scena.stato())
	finally:
		estraneo.kill()
	# 3. Il secondo difetto: alla scadenza non si tocca niente, ma il
	# programma riparte. Prima restava chiuso, con una riga di log.
	scena = Scena(base, "scadenza")
	processo = dorme(40)
	try:
		durata = scena.esegui([processo.pid], attesa_massima=3)
		prova("scadenza: il processo e' ancora vivo", processo.poll() is None, processo.poll())
		prova("scadenza: la versione di prima riparte, intatta", scena.intatta(), scena.stato())
		prova("scadenza: archivio e cartella estratta restano",
			  os.path.exists(scena.archivio) and os.path.isdir(scena.pacchetto), os.listdir(scena.radice))
		prova("scadenza: lo dice il log", "ancora in esecuzione dopo 3 secondi" in (leggi(scena.log) or ""), leggi(scena.log))
		prova("scadenza: lo script si toglie", not os.path.exists(scena.script), os.listdir(scena.radice))
	finally:
		processo.kill()
	# 4. Due processi, come nei pacchetti in un file solo: il programma e il
	# suo avviatore, che esce qualche secondo dopo. Si aspettano tutti e due.
	scena = Scena(base, "due_processi")
	primo, secondo = dorme(1), dorme(6)
	durata = scena.esegui([primo.pid, secondo.pid])
	prova("due processi: ha aspettato anche il secondo", durata >= 4.5 and secondo.poll() is not None, (durata, secondo.poll()))
	prova("due processi: aggiornamento applicato", scena.aggiornata(), scena.stato())
	# 5. Un numero che ora e' di un altro programma non si aspetta: il filtro
	# vuole il numero e il nome insieme.
	scena = Scena(base, "numero_di_un_altro")
	processo = dorme(40)
	try:
		durata = scena.esegui([processo.pid], nome_eseguibile="NonSonoIo.exe", attesa_massima=25)
		prova("numero di un altro: non lo aspetta", durata < 10.0 and processo.poll() is None, (durata, processo.poll()))
		prova("numero di un altro: aggiornamento applicato", scena.aggiornata(), scena.stato())
	finally:
		processo.kill()
	# 6. Un eseguibile dal nome piu' lungo di 25 caratteri, che tasklist
	# tronca nella risposta: lo script di prima cercava il nome intero, non lo
	# trovava e partiva subito con la copia, a programma ancora aperto.
	scena = Scena(base, "nome_lungo")
	lungo = os.path.join(scena.radice, "Un_Programma_Dal_Nome_Molto_Lungo.exe")
	shutil.copyfile(PING, lungo)
	processo = dorme(4, lungo)
	try:
		durata = scena.esegui([processo.pid], nome_eseguibile=os.path.basename(lungo))
		prova("nome lungo: ha aspettato il processo", durata >= 2.5, durata)
		prova("nome lungo: aggiornamento applicato", scena.aggiornata(), scena.stato())
	finally:
		processo.kill()
	# 7. La copia che fallisce: la cartella della versione nuova non c'e'.
	# La _internal messa da parte torna al suo posto e riparte la versione
	# di prima. Il processo indicato e' gia' uscito.
	scena = Scena(base, "copia_fallita")
	processo = dorme(0)
	processo.wait(10)
	scena.esegui([processo.pid], sorgente=os.path.join(scena.radice, "non_esiste"))
	prova("copia fallita: la versione di prima riparte, intatta", scena.intatta(), scena.stato())
	prova("copia fallita: l'archivio resta e il log lo dice",
		  os.path.exists(scena.archivio) and "non e' andata a buon fine" in (leggi(scena.log) or ""), leggi(scena.log))
	# 8. Un percorso con due segni di percentuale: senza il raddoppio cmd
	# prenderebbe quello che sta in mezzo per il nome di una variabile, lo
	# toglierebbe, e lo script lavorerebbe su una cartella che non c'e'.
	# Niente nome di variabile vera, per esempio TEMP, perche' il programma
	# finto e' un file cmd, e la riga di comando con cui riparte la
	# sostituirebbe: con un eseguibile vero non succede.
	scena = Scena(base, "al 100% e al 50% buono")
	processo = dorme(1)
	scena.esegui([processo.pid])
	prova("percentuale: aggiornamento applicato nella cartella giusta", scena.aggiornata(), scena.stato())
	prova("percentuale: archivio, cartella estratta e script tolti",
		  not os.path.exists(scena.archivio) and not os.path.exists(scena.estratto) and not os.path.exists(scena.script),
		  os.listdir(scena.radice))


def prove_dei_processi():
	# Il percorso dell'eseguibile di un processo, e None per uno che non c'e'.
	mio = GBUtils._eseguibile_del_processo(os.getpid())
	prova("eseguibile del processo: il mio e' questo Python", bool(mio) and os.path.samefile(mio, sys.executable), mio)
	prova("eseguibile del processo: None per un numero senza processo",
		  GBUtils._eseguibile_del_processo(0xFFFFFFF0) is None)
	# Chi si aspetta: sempre questo processo; il padre soltanto quando e' lo
	# stesso eseguibile, come l'avviatore di un pacchetto in un file solo.
	vero_eseguibile, vero_padre = GBUtils._eseguibile_del_processo, os.getppid
	os.getppid = lambda: 4242
	try:
		GBUtils._eseguibile_del_processo = lambda _numero: sys.executable.upper()
		stesso = GBUtils._processi_da_aspettare(sys.executable)
		GBUtils._eseguibile_del_processo = lambda _numero: PING
		diverso = GBUtils._processi_da_aspettare(sys.executable)
		GBUtils._eseguibile_del_processo = lambda _numero: None
		ignoto = GBUtils._processi_da_aspettare(sys.executable)
	finally:
		GBUtils._eseguibile_del_processo, os.getppid = vero_eseguibile, vero_padre
	prova("padre con lo stesso eseguibile: si aspettano tutti e due", stesso == [os.getpid(), 4242], stesso)
	prova("padre con un altro eseguibile: solo questo processo", diverso == [os.getpid()], diverso)
	prova("padre che non si legge: solo questo processo", ignoto == [os.getpid()], ignoto)
	prova("il segno di percentuale si raddoppia", GBUtils._per_batch("al 100% di %TEMP%") == "al 100%% di %%TEMP%%")
	# La versione di un processo passa ancora dal suo eseguibile.
	prova("versione del processo: None per un numero senza processo", GBUtils._versione_processo(0xFFFFFFF0) is None)


PROGRAMMA_VERO = '''"""Il programma di prova del banco: con aggiorna e un archivio chiede
l'aggiornamento e si chiude; senza argomenti scrive quale versione e'."""
import os
import shutil
import sys

import GBUtils

QUI = os.path.dirname(sys.executable)


def main():
	if len(sys.argv) > 2 and sys.argv[1] == "aggiorna":
		archivio = sys.argv[2]

		def scarica_locale(_indirizzo, destinazione, *_argomenti, **_chiavi):
			shutil.copyfile(archivio, destinazione)
			return os.path.getsize(destinazione)

		vero = GBUtils._script_aggiornamento

		def spia(**chiavi):
			with open(os.path.join(QUI, "processi.txt"), "w", encoding="utf-8") as f:
				f.write(" ".join(str(p) for p in chiavi["processi"]) + f" io {os.getpid()} padre {os.getppid()}")
			return vero(**chiavi)

		GBUtils._scarica = scarica_locale
		GBUtils._script_aggiornamento = spia
		riuscito = GBUtils.perform_update("https://esempio.invalid/BancoAgg.zip", "BancoAggVero", cartella_log=QUI)
		with open(os.path.join(QUI, "esito.txt"), "w", encoding="utf-8") as f:
			f.write(str(riuscito))
		return 0
	with open(os.path.join(QUI, "versione.txt"), encoding="utf-8") as f:
		versione = f.read().strip()
	with open(os.path.join(QUI, "avviato.txt"), "a", encoding="utf-8") as f:
		# La variabile con cui lo script chiede un avvio indipendente non
		# deve restare nell'ambiente del programma, o la erediterebbero i
		# suoi processi figli.
		resto = " con_la_variabile" if os.environ.get("PYINSTALLER_RESET_ENVIRONMENT") else ""
		f.write(versione + resto + "\\n")
	return 0


if __name__ == "__main__":
	sys.exit(main())
'''


def costruisci(base, modo):
	"""Costruisce il programma di prova con PyInstaller e restituisce la
	cartella che contiene BancoAgg.exe, o None se la costruzione non riesce."""
	sorgente = os.path.join(base, "BancoAgg.py")
	scrivi(sorgente, PROGRAMMA_VERO)
	lavoro = os.path.join(base, f"costruzione_{modo}")
	comando = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--noconsole", f"--{modo}", "--name", "BancoAgg",
			   "--paths", os.path.dirname(os.path.abspath(GBUtils.__file__)), "--distpath", os.path.join(lavoro, "dist"),
			   "--workpath", os.path.join(lavoro, "build"), "--specpath", lavoro, "--log-level", "ERROR"]
	# Cio' che GBUtils importa dentro le sue funzioni e che qui non serve:
	# senza, il pacchetto si porterebbe dietro numpy e scipy.
	for modulo in ("numpy", "scipy", "sounddevice", "requests", "certifi", "send2trash"):
		comando += ["--exclude-module", modulo]
	finito = subprocess.run([*comando, sorgente], stdin=subprocess.DEVNULL, capture_output=True, text=True,
							timeout=900, check=False)
	prodotto = os.path.join(lavoro, "dist") if modo == "onefile" else os.path.join(lavoro, "dist", "BancoAgg")
	if finito.returncode != 0 or not os.path.isfile(os.path.join(prodotto, "BancoAgg.exe")):
		print(f"Costruzione {modo} non riuscita: {(finito.stdout + finito.stderr)[-600:]}")
		return None
	return prodotto


def prova_con_il_pacchetto(base, modo, quanti_processi):
	"""Il giro completo, due volte con lo stesso pacchetto: il programma vero
	chiede l'aggiornamento e si chiude, lo script vero lo sostituisce e lo
	riavvia. La prima volta l'archivio e' in deflate, la seconda in LZMA, che
	il programma compilato apre solo se porta con se' il modulo _lzma (V335,
	issue 73)."""
	prodotto = costruisci(base, modo)
	prova(f"pacchetto {modo}: costruito", prodotto is not None)
	if prodotto is None:
		return
	if modo == "onedir":
		prova("pacchetto onedir: PyInstaller ci ha messo _lzma.pyd",
			  os.path.isfile(os.path.join(prodotto, "_internal", "_lzma.pyd")), os.listdir(os.path.join(prodotto, "_internal")))
	for compressione in ("deflate", "lzma"):
		giro_con_il_pacchetto(base, modo, quanti_processi, prodotto, compressione)


def giro_con_il_pacchetto(base, modo, quanti_processi, prodotto, compressione):
	"""Un giro di aggiornamento con il pacchetto gia' costruito e l'archivio
	nella compressione indicata, scritto da crea_archivio_release."""
	radice = os.path.join(base, f"vera_{modo}_{compressione}")
	installata = os.path.join(radice, "BancoAgg")
	nuova = os.path.join(radice, "nuova", "BancoAgg")
	shutil.copytree(prodotto, installata)
	shutil.copytree(prodotto, nuova)
	scrivi(os.path.join(installata, "versione.txt"), "vecchia")
	scrivi(os.path.join(nuova, "versione.txt"), "nuova")
	archivio = os.path.join(radice, "BancoAgg.zip")
	GBUtils.crea_archivio_release("BancoAgg", cartella_dist=nuova, archivio=archivio, silenzioso=True,
								  compressione=compressione)
	with zipfile.ZipFile(archivio) as z:
		metodi = {i.compress_type for i in z.infolist()}
	modo = f"{modo}, archivio {compressione}"
	prova(f"pacchetto {modo}: l'archivio e' tutto in quella compressione",
		  metodi == {zipfile.ZIP_LZMA if compressione == "lzma" else zipfile.ZIP_DEFLATED}, metodi)
	avviato = os.path.join(installata, "avviato.txt")
	try:
		subprocess.run([os.path.join(installata, "BancoAgg.exe"), "aggiorna", archivio], stdin=subprocess.DEVNULL,
					   timeout=120, check=False)
		scadenza = time.monotonic() + 90
		while leggi(avviato) is None and time.monotonic() < scadenza:
			time.sleep(0.3)
		time.sleep(1.0)
		processi = (leggi(os.path.join(installata, "processi.txt")) or "").split()
		prova(f"pacchetto {modo}: perform_update ha avviato lo script",
			  leggi(os.path.join(installata, "esito.txt")) == "True", leggi(os.path.join(installata, "auto_updater_error.log")))
		prova(f"pacchetto {modo}: i processi aspettati sono {quanti_processi}",
			  "io" in processi and processi.index("io") == quanti_processi and processi[0] == processi[processi.index("io") + 1]
			  and (quanti_processi == 1 or processi[1] == processi[-1]), processi)
		prova(f"pacchetto {modo}: la versione nuova e' al suo posto ed e' ripartita",
			  (leggi(avviato) or "").split() == ["nuova"] and (leggi(os.path.join(installata, "versione.txt")) or "").strip() == "nuova",
			  (leggi(avviato), leggi(os.path.join(installata, "versione.txt")), leggi(os.path.join(installata, "auto_updater_error.log"))))
		prova(f"pacchetto {modo}: niente nel log e niente _internal messa da parte",
			  leggi(os.path.join(installata, "auto_updater_error.log")) is None
			  and not os.path.exists(os.path.join(installata, "_internal_vecchio")), os.listdir(installata))
	finally:
		temporanea = tempfile.gettempdir()
		shutil.rmtree(os.path.join(temporanea, "update_BancoAggVero_estratto"), ignore_errors=True)
		for nome in ("update_BancoAggVero.zip", "updater_BancoAggVero.bat"):
			if os.path.exists(os.path.join(temporanea, nome)):
				os.remove(os.path.join(temporanea, nome))


def main():
	prove_dei_processi()
	base = tempfile.mkdtemp(prefix="banco_script_agg_")
	try:
		prove_dello_script(base)
		if "--pacchetto-vero" in sys.argv:
			# In un file solo il programma gira in due processi, l'avviatore e
			# il programma vero; a cartella in uno.
			prova_con_il_pacchetto(base, "onefile", 2)
			prova_con_il_pacchetto(base, "onedir", 1)
	finally:
		# Le finestre dei programmi finti si chiudono da sole in un momento.
		time.sleep(1.0)
		shutil.rmtree(base, ignore_errors=True)
	print(f"Prove {totale}, passate {passate}.")
	return 0 if passate == totale else 1


if __name__ == "__main__":
	sys.exit(main())
