"""Banco di prova della voce di Windows di GBsintesi, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.5, modalita' auto).
Nato il 12 novembre 2026 per la issue 61.
Non fa parlare niente. Le prime prove sostituiscono COM e accessible_output2
con delle finte; l'ultima apre la voce di Windows vera, senza farla parlare,
in un processo a parte che tiene la cache gen_py di win32com in una cartella
temporanea, cosi' quella vera non si tocca.
La domanda e' se la voce di Windows si apra senza passare dalla cache dei
moduli generati: quando una generazione resta a meta', per un programma chiuso
mentre generava, a ogni apertura win32com lo diceva in console.
Si lancia con
  python banco_sintesi.py
e stampa in fondo quante prove sono passate.
"""
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

import GBsintesi
import win32com.client.dynamic

QUI = os.path.dirname(os.path.abspath(__file__))
totale = passate = 0

def prova(titolo, condizione, visto=""):
	global totale, passate
	totale += 1
	if condizione:
		passate += 1
		print(f"{titolo}: ok")
	else:
		print(f"{titolo}: FALLITA {visto}")

print("Banco della voce di Windows di GBsintesi. Nessuna voce parla.")

# 1. La voce di Windows non passa da accessible_output2.
caricati = []
importa_vero = GBsintesi.importlib.import_module
dispatch_vero = win32com.client.dynamic.Dispatch
detti = []

class VoceFinta:
	def Speak(self, testo, segni):
		detti.append((testo, segni))

def importa_finto(nome):
	caricati.append(nome)
	raise RuntimeError("accessible_output2 finto, che non si apre")

GBsintesi.importlib.import_module = importa_finto
win32com.client.dynamic.Dispatch = lambda nome: VoceFinta() if nome == "SAPI.SpVoice" else None
try:
	voce = GBsintesi._crea("sapi5")
	prova("la voce di Windows si apre con _VoceDiWindows", type(voce).__name__ == "_VoceDiWindows", type(voce).__name__)
	prova("senza chiedere niente ad accessible_output2", caricati == [], caricati)
	voce.speak("ciao")
	voce.speak("basta", interrupt=True)
	prova("parla in modo asincrono, e con interrupt svuota prima", detti == [("ciao", 1), ("basta", 3)], detti)
	prova("non ha il braille ed e' sempre attiva", voce.braille("x") is False and voce.is_active())
	prova("le altre uscite passano ancora da accessible_output2", GBsintesi._crea("nvda") is None and caricati == ["accessible_output2.outputs.nvda"],
		  caricati)
	win32com.client.dynamic.Dispatch = lambda nome: (_ for _ in ()).throw(OSError("niente SAPI"))
	prova("se SAPI non risponde, nessuna uscita invece di una caduta", GBsintesi._crea("sapi5") is None)
	uscita = object()
	GBsintesi.importlib.import_module = lambda nome: type("Modulo", (), {"Jaws": lambda: uscita})
	prova("uno screen reader che si apre torna com'e'", GBsintesi._crea("jaws") is uscita)
finally:
	GBsintesi.importlib.import_module = importa_vero
	win32com.client.dynamic.Dispatch = dispatch_vero

# 2. La voce vera, in un processo a parte, con la cache gen_py in una
#    cartella vuota: dopo l'apertura deve essere ancora vuota.
PROVA = '''import json, os, sys
cartella = sys.argv[1]
sys.path.insert(0, sys.argv[2])
import win32com
win32com.__gen_path__ = cartella
import win32com.gen_py
win32com.gen_py.__path__ = [cartella]
import GBsintesi
voce = GBsintesi._crea("sapi5")
contenuto = sorted(n for n in os.listdir(cartella) if n not in ("dicts.dat", "__init__.py"))
print(json.dumps({"tipo": type(voce).__name__, "contenuto": contenuto}))
'''
with tempfile.TemporaryDirectory() as cartella:
	cache = os.path.join(cartella, "gen_py")
	os.makedirs(cache)
	script = os.path.join(cartella, "apri_la_voce.py")
	with open(script, "w", encoding="utf-8") as f:
		f.write(PROVA)
	esito = subprocess.run([sys.executable, script, cache, QUI], capture_output=True, text=True, timeout=120,
						   stdin=subprocess.DEVNULL, check=False)
	try:
		visto = json.loads(esito.stdout.strip().splitlines()[-1])
	except (IndexError, ValueError):
		visto = {"tipo": None, "contenuto": None, "errore": esito.stderr[-400:]}
	prova("la voce vera si apre", visto["tipo"] == "_VoceDiWindows", visto)
	# __init__.py e dicts.dat li crea win32com da se', appena lo si importa:
	# non sono moduli generati. Il modulo della voce si chiamerebbe con il
	# codice della sua libreria dei tipi, C866CA3A-32F7-11D2-9602-00C04F8EE628.
	prova("e nella cache gen_py non nasce nessun modulo", visto["contenuto"] == [], visto)
	prova("e in console non scrive niente della cache", "Rebuilding cache" not in esito.stdout + esito.stderr, esito.stdout[-200:])

# 3. Il caso della issue 61, dalla revisione del 13 novembre 2026: nella cache
#    c'e' la cartella di una generazione rimasta a meta', e manca l'indice,
#    dicts.dat. Importare win32com.client lo ricostruisce, e lo dice in
#    console: lo si vede importandolo direttamente. GBsintesi dalla 1.0.3 lo
#    importa con la console muta.
MEZZA = "C866CA3A-32F7-11D2-9602-00C04F8EE628x0x5x4"
DIRETTO = '''import sys
cartella = sys.argv[1]
import win32com
win32com.__gen_path__ = cartella
import win32com.gen_py
win32com.gen_py.__path__ = [cartella]
import win32com.client.dynamic
print("importato")
'''
for chi, testo in (("diretto", DIRETTO), ("GBsintesi", PROVA)):
	with tempfile.TemporaryDirectory() as cartella:
		cache = os.path.join(cartella, "gen_py")
		os.makedirs(os.path.join(cache, MEZZA))
		script = os.path.join(cartella, "apri_la_voce.py")
		with open(script, "w", encoding="utf-8") as f:
			f.write(testo)
		esito = subprocess.run([sys.executable, script, cache, QUI], capture_output=True, text=True, timeout=120,
							   stdin=subprocess.DEVNULL, check=False)
		detto = "Rebuilding cache" in esito.stdout + esito.stderr
		if chi == "diretto":
			prova("con una generazione a meta', win32com importato direttamente ricostruisce e lo dice", detto, esito.stdout[-200:])
		else:
			prova("da GBsintesi la voce si apre lo stesso", '"_VoceDiWindows"' in esito.stdout, (esito.stdout[-200:], esito.stderr[-300:]))
			prova("e in console non scrive niente della ricostruzione", not detto, esito.stdout[-300:])
			prova("e l'indice della cache e' stato ricostruito", os.path.isfile(os.path.join(cache, "dicts.dat")))

# 4. Dalla seconda revisione, GBsintesi 1.0.5: un modulo che un altro filo
#    sta ancora importando, come fa StellaTerm per scaldare
#    accessible_output2, deve tornare intero. Nella 1.0.3 tornava a meta', e
#    l'uscita non si apriva per tutta la sessione.
LENTO = "modulo_lento_del_banco_sintesi"
with tempfile.TemporaryDirectory() as cartella:
	with open(os.path.join(cartella, f"{LENTO}.py"), "w", encoding="utf-8") as f:
		f.write("import time\ntime.sleep(1.0)\nPRONTO = True\n")
	sys.path.insert(0, cartella)
	try:
		filo = threading.Thread(target=lambda: importlib.import_module(LENTO), daemon=True)
		filo.start()
		inizio = time.monotonic()
		while LENTO not in sys.modules and time.monotonic() - inizio < 5:
			time.sleep(0.01)
		modulo = GBsintesi._importa_in_silenzio(LENTO)
		prova("un modulo che un altro filo sta importando torna intero, dopo averne aspettato la fine",
			  getattr(modulo, "PRONTO", False) is True, sorted(n for n in vars(modulo) if not n.startswith("__")))
		filo.join(5)
	finally:
		sys.path.remove(cartella)
		sys.modules.pop(LENTO, None)

# 5. Dalla terza revisione, GBsintesi 1.0.6: due fili tutti e due dentro
#    _importa_in_silenzio, sullo stesso modulo lento o sul figlio di un
#    pacchetto lento, come accessible_output2.outputs. Alla fine la console
#    deve essere quella di prima, e le stampe dell'import mute. Nella 1.0.5
#    ogni filo rimetteva lo stdout che aveva trovato, e la console restava
#    muta per tutta la sessione.
LENTO2 = "modulo_lento_due_del_banco_sintesi"
PACCHETTO = "pacchetto_lento_del_banco_sintesi"
with tempfile.TemporaryDirectory() as cartella:
	with open(os.path.join(cartella, f"{LENTO2}.py"), "w", encoding="utf-8") as f:
		f.write("import time\nprint('rumore del banco')\ntime.sleep(1.0)\nPRONTO = True\n")
	os.mkdir(os.path.join(cartella, PACCHETTO))
	with open(os.path.join(cartella, PACCHETTO, "__init__.py"), "w", encoding="utf-8") as f:
		f.write("import time\nprint('rumore del banco')\ntime.sleep(1.0)\nfrom . import figlio\n")
	with open(os.path.join(cartella, PACCHETTO, "figlio.py"), "w", encoding="utf-8") as f:
		f.write("PRONTO = True\n")
	sys.path.insert(0, cartella)
	try:
		for nome, primo in ((LENTO2, LENTO2), (f"{PACCHETTO}.figlio", PACCHETTO)):
			cattura, vero_stdout = io.StringIO(), sys.stdout
			sys.stdout = cattura
			try:
				filo = threading.Thread(target=GBsintesi._importa_in_silenzio, args=(nome,), daemon=True)
				filo.start()
				inizio = time.monotonic()
				while primo not in sys.modules and time.monotonic() - inizio < 5:
					time.sleep(0.01)
				modulo = GBsintesi._importa_in_silenzio(nome)
				filo.join(5)
				rimesso = sys.stdout is cattura
				print("riga stampata dopo")
			finally:
				sys.stdout = vero_stdout
			visto = cattura.getvalue()
			prova(f"con due fili dentro _importa_in_silenzio, su {nome}, la console torna quella di prima",
				  rimesso and "riga stampata dopo" in visto and "rumore" not in visto and getattr(modulo, "PRONTO", False) is True,
				  (rimesso, visto))
	finally:
		sys.path.remove(cartella)
		for nome in (LENTO2, PACCHETTO, f"{PACCHETTO}.figlio"):
			sys.modules.pop(nome, None)

# 6. Dalla 1.0.7, issue 65: la console e' muta soltanto per il filo che
#    importa. Un altro filo, come quello che in Orologic scrive sullo
#    schermo della finestra, continua a scrivere mentre l'import dura, e le
#    sue righe arrivano; quelle del filo che importa no. Alla fine lo stdout
#    torna quello di prima, e uno stdout che il programma mette nel
#    frattempo resta il suo.
LENTO3 = "modulo_lento_tre_del_banco_sintesi"
with tempfile.TemporaryDirectory() as cartella:
	with open(os.path.join(cartella, f"{LENTO3}.py"), "w", encoding="utf-8") as f:
		f.write("import time\nprint('rumore del banco')\ntime.sleep(0.6)\nprint('altro rumore')\nPRONTO = True\n")
	sys.path.insert(0, cartella)
	try:
		cattura, vero_stdout = io.StringIO(), sys.stdout
		sys.stdout = cattura
		try:
			filo = threading.Thread(target=GBsintesi._importa_in_silenzio, args=(LENTO3,), daemon=True)
			filo.start()
			inizio = time.monotonic()
			while LENTO3 not in sys.modules and time.monotonic() - inizio < 5:
				time.sleep(0.01)
			time.sleep(0.1)
			filtrato = sys.stdout is not cattura
			print("riga di un altro filo, durante l'import")
			sys.stdout.writelines(["seconda riga\n"])
			sys.stdout.flush()
			filo.join(5)
			rimesso = sys.stdout is cattura
		finally:
			sys.stdout = vero_stdout
		visto = cattura.getvalue()
		prova("durante l'import lo stdout e' il filtro", filtrato, visto)
		prova("le righe di un altro filo arrivano durante l'import",
			  "riga di un altro filo, durante l'import" in visto and "seconda riga" in visto, visto)
		prova("quelle del filo che importa no, e alla fine lo stdout torna", "rumore" not in visto and rimesso, (visto, rimesso))
	finally:
		sys.path.remove(cartella)
		sys.modules.pop(LENTO3, None)

# Il programma che mette un suo stdout mentre la console e' muta: resta il suo.
cattura, vero_stdout = io.StringIO(), sys.stdout
sys.stdout = cattura
try:
	finestra = io.StringIO()
	with GBsintesi._console_muta():
		print("muto")
		sys.stdout = finestra
	rimasto = sys.stdout is finestra
finally:
	sys.stdout = vero_stdout
prova("uno stdout messo dal programma durante il silenzio resta", rimasto and "muto" not in cattura.getvalue())
# Lo stesso filo entra due volte: esce dalla seconda e resta muto.
cattura = io.StringIO()
sys.stdout = cattura
try:
	with GBsintesi._console_muta():
		with GBsintesi._console_muta():
			pass
		print("ancora muto")
	print("di nuovo in console")
	rimesso = sys.stdout is cattura
finally:
	sys.stdout = vero_stdout
prova("lo stesso filo dentro due volte: muto fino all'ultima uscita",
	  rimesso and "ancora muto" not in cattura.getvalue() and "di nuovo in console" in cattura.getvalue(), cattura.getvalue())
# Senza console, stdout None: il filtro scarta tutto e alla fine torna None.
sys.stdout = None
try:
	with GBsintesi._console_muta():
		print("nel vuoto")
		resta_none = sys.stdout is None
	rimesso = sys.stdout is None
finally:
	sys.stdout = vero_stdout
prova("senza console, stdout None: niente filtro, e si torna a None", resta_none and rimesso)

print(f"Prove {totale}, passate {passate}.")
sys.exit(0 if passate == totale else 1)
