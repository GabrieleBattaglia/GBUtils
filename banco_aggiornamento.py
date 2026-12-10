"""Banco di prova di gestisci_aggiornamento, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5, modalità auto).
Nato con la V159 e la issue 21, il 14 settembre 2026; ampliato con la V172
il 28 settembre 2026 da ClaudIA (Claude Opus 5.5, UltraCode).
La funzione conduce da sola la conversazione dell'aggiornamento, e dalla V1.2.0
sa anche tacere: quando il chiamante passa proponi, cioe' quando ha una
finestra sua, spariscono le frasi di cortesia che in un'interfaccia grafica
diventerebbero tre o quattro finestre modali a ogni avvio.
Qui non si aggiorna niente e non si tocca la rete: update_checker e
perform_update vengono sostituite da due finte che rispondono quello che serve
alla prova e segnano come sono state chiamate. Cosi' si guarda la cosa che
conta davvero, cioe' chi parla, quando, e quante volte.
La meta' delle prove verifica il silenzio: sono quelle che contano, perche' un
messaggio di troppo in una interfaccia grafica e' una finestra da chiudere.
L'altra meta' verifica che la conversazione da console sia rimasta identica a
prima, perche' sei applicazioni la usano cosi'.
Dalla V172 le prove dal 13 in poi guardano l'attesa della domanda, due
minuti di serie, e l'ordine fra la frase che dice che il programma si chiude
e l'avvio dello script di sostituzione: la prova 17 usa la perform_update
vera, con lo scaricamento e l'avvio dello script sostituiti, quindi non
scarica e non avvia niente.
Si lancia con
  python banco_aggiornamento.py
e stampa in fondo quante prove sono passate.
"""
import sys

sys.path.insert(0, "E:/git/mine/GBUtils")
import GBUtils
from GBUtils import gestisci_aggiornamento

passate = 0
totale = 0

def verifica(nome, condizione, ottenuto=None):
	global passate, totale
	totale += 1
	if condizione:
		passate += 1
		return
	print(f"SBAGLIATA: {nome}" + (f" -> {ottenuto!r}" if ottenuto is not None else ""))

NOTE = "Prima novita'.\nSeconda novita'."
API = "https://api.github.com/repos/GabrieleBattaglia/Finta/releases/latest"

class Scena:
	"""Il mondo finto in cui la funzione si muove: che cosa risponde il
	controllo, se lo scaricamento riesce, e il registro di chi ha parlato."""

	def __init__(self, esito_controllo, scaricamento=True, blocchi=()):
		self.esito_controllo = esito_controllo
		self.scaricamento = scaricamento
		self.blocchi = blocchi
		self.detti = []
		self.proposte = []
		self.avanzamenti = []
		self.avanzamento_ricevuto = "mai chiamata"
		self.scaricato = False

	def __enter__(self):
		self.vero_controllo = GBUtils.update_checker
		self.vero_scarico = GBUtils.perform_update
		GBUtils.update_checker = self.finto_controllo
		GBUtils.perform_update = self.finto_scarico
		return self

	def __exit__(self, *_guai):
		GBUtils.update_checker = self.vero_controllo
		GBUtils.perform_update = self.vero_scarico
		return False

	def finto_controllo(self, *_argomenti, **_chiavi):
		return self.esito_controllo

	def finto_scarico(self, _indirizzo, _app, avanzamento=None, prima_di_sostituire=None, **_chiavi):
		self.scaricato = True
		self.avanzamento_ricevuto = avanzamento
		for preso, quanti in self.blocchi:
			if avanzamento:
				avanzamento(preso, quanti)
		if self.scaricamento and prima_di_sostituire is not None:
			prima_di_sostituire()
		# Il momento in cui la perform_update vera avvierebbe lo script.
		if self.scaricamento:
			self.detti.append("<script avviato>")
		return self.scaricamento

	# Le tre porte che il chiamante puo' passare.
	def avvisa(self, testo):
		self.detti.append(testo)

	def proponi_si(self, attuale, nuova, note):
		self.proposte.append((attuale, nuova, note))
		return True

	def proponi_no(self, attuale, nuova, note):
		self.proposte.append((attuale, nuova, note))
		return False

	def avanzamento(self, preso, quanti):
		self.avanzamenti.append((preso, quanti))

# Un megabyte alla volta fino a cinque: quel che basta a far scattare gli
# annunci a percentuale, che vengono uno ogni venti.
BLOCCHI = tuple((n * 1048576, 5 * 1048576) for n in range(1, 6))
CE_NE_UNO = (True, "2.0.0", "https://esempio/App.zip", NOTE)
NIENTE_DA_FARE = (False, "1.0.0", None, None)
CONTROLLO_FALLITO = (False, None, None, None)
SENZA_PACCHETTO = (True, "2.0.0", None, NOTE)

def main():
	# 1. Da sorgente non si fa niente, ed e' il caso di tutte le prove che
	# seguono: passano solo_se_compilato=False per poter andare avanti.
	with Scena(CE_NE_UNO) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa)
	verifica("da sorgente: risponde di no", esito is False)
	verifica("da sorgente: non dice niente", scena.detti == [], scena.detti)

	# 2. La conversazione da console, quella di sempre: annuncio, versioni,
	# novita', domanda. Qui la domanda risponde sempre di si'.
	with Scena(CE_NE_UNO, blocchi=BLOCCHI) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
									   chiedi=lambda _t: True, solo_se_compilato=False)
	verifica("console: risponde di si'", esito is True)
	verifica("console: annuncia il controllo", scena.detti[0] == "Controllo aggiornamenti.")
	verifica("console: dice la versione nuova", "2.0.0" in scena.detti[1])
	verifica("console: dice quella attuale", "1.0.0" in scena.detti[2])
	verifica("console: mostra le novita'", NOTE in scena.detti)
	verifica("console: annuncia lo scaricamento", "Scarico l'aggiornamento." in scena.detti)
	verifica("console: gli annunci a percentuale ci sono",
			 [d for d in scena.detti if " MB su " in d] != [], scena.detti)
	verifica("console: uno ogni venti per cento",
			 [d.split("%")[0] for d in scena.detti if "%" in d] == ["20", "40", "60", "80", "100"],
			 [d for d in scena.detti if "%" in d])
	verifica("console: chiude dicendo che si chiude",
			 scena.detti[-2:] == ["Aggiornamento pronto, il programma si chiude per applicarlo.", "<script avviato>"],
			 scena.detti[-2:])

	# 3. Da console, senza niente da fare, si parla lo stesso: e' una console,
	# e chi ha lanciato il programma sta guardando.
	with Scena(NIENTE_DA_FARE) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa, solo_se_compilato=False)
	verifica("console: senza aggiornamenti risponde di no", esito is False)
	verifica("console: senza aggiornamenti dice due cose", len(scena.detti) == 2, scena.detti)
	verifica("console: dice che sei aggiornato", "Hai gia' l'ultima versione, 1.0.0." in scena.detti)

	# 4. Con proponi e niente da fare: silenzio assoluto, che e' la ragione per
	# cui la issue 21 esiste.
	with Scena(NIENTE_DA_FARE) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
									   proponi=scena.proponi_si, solo_se_compilato=False)
	verifica("finestra: senza aggiornamenti risponde di no", esito is False)
	verifica("finestra: senza aggiornamenti non apre niente", scena.detti == [], scena.detti)
	verifica("finestra: senza aggiornamenti non propone niente", scena.proposte == [])

	# 5. Nemmeno quando il controllo fallisce si disturba l'utente: e' un guaio
	# di rete, e finisce nel log.
	with Scena(CONTROLLO_FALLITO) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
									   proponi=scena.proponi_si, solo_se_compilato=False)
	verifica("finestra: controllo fallito, risponde di no", esito is False)
	verifica("finestra: controllo fallito, non apre niente", scena.detti == [], scena.detti)

	# 6. C'e' un aggiornamento: una proposta sola, con dentro i tre dati, e
	# nessuna finestra prima di lei.
	with Scena(CE_NE_UNO, blocchi=BLOCCHI) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
									   proponi=scena.proponi_si, solo_se_compilato=False)
	verifica("finestra: risponde di si'", esito is True)
	verifica("finestra: una proposta sola", len(scena.proposte) == 1, scena.proposte)
	verifica("finestra: la proposta porta i tre dati",
			 scena.proposte[0] == ("1.0.0", "2.0.0", NOTE), scena.proposte)
	verifica("finestra: una sola cosa detta, l'esito, prima dello script",
			 scena.detti == ["Aggiornamento pronto, il programma si chiude per applicarlo.", "<script avviato>"],
			 scena.detti)
	verifica("finestra: senza avanzamento lo scaricamento e' muto",
			 scena.avanzamento_ricevuto is None, scena.avanzamento_ricevuto)

	# 7. L'utente dice non adesso: si smette, senza commentare la sua scelta.
	with Scena(CE_NE_UNO) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
									   proponi=scena.proponi_no, solo_se_compilato=False)
	verifica("non adesso: risponde di no", esito is False)
	verifica("non adesso: non commenta", scena.detti == [], scena.detti)
	verifica("non adesso: non scarica niente", scena.scaricato is False)

	# 8. Lo scaricamento non riesce: questo si' che va detto, ed e' l'unica
	# cosa detta.
	with Scena(CE_NE_UNO, scaricamento=False) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
									   proponi=scena.proponi_si, solo_se_compilato=False)
	verifica("scaricamento fallito: risponde di no", esito is False)
	verifica("scaricamento fallito: lo dice una volta sola",
			 scena.detti == ["Aggiornamento non riuscito, si prosegue con questa versione."], scena.detti)

	# 9. La release c'e' ma il pacchetto non e' ancora stato caricato: si dice
	# anche a chi ha la finestra, perche' senza spiegazione l'utente resterebbe
	# con una versione vecchia e nessuna idea del perche'.
	with Scena(SENZA_PACCHETTO) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
									   proponi=scena.proponi_si, solo_se_compilato=False)
	verifica("pacchetto assente: risponde di no", esito is False)
	verifica("pacchetto assente: lo dice una volta sola", len(scena.detti) == 1, scena.detti)
	verifica("pacchetto assente: non propone niente", scena.proposte == [])

	# 10. Chi vuole seguire lo scaricamento a modo suo passa avanzamento, e le
	# percentuali a parole non si fanno vedere.
	with Scena(CE_NE_UNO, blocchi=BLOCCHI) as scena:
		gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
							   proponi=scena.proponi_si, avanzamento=scena.avanzamento,
							   solo_se_compilato=False)
	verifica("avanzamento: arriva tutto e in ordine", scena.avanzamenti == list(BLOCCHI), scena.avanzamenti)
	verifica("avanzamento: niente percentuali a parole",
			 [d for d in scena.detti if "%" in d] == [], scena.detti)

	# 11. Anche da console si puo' passare avanzamento: prende il posto degli
	# annunci, non si aggiunge a loro.
	with Scena(CE_NE_UNO, blocchi=BLOCCHI) as scena:
		gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa, chiedi=lambda _t: True,
							   avanzamento=scena.avanzamento, solo_se_compilato=False)
	verifica("console con avanzamento: arriva tutto", scena.avanzamenti == list(BLOCCHI))
	verifica("console con avanzamento: niente percentuali a parole",
			 [d for d in scena.detti if "%" in d] == [], scena.detti)

	# 12. traduci vale anche per le frasi che restano, e non tocca le novita'
	# della release, che sono il testo scritto da chi ha pubblicato.
	with Scena(CE_NE_UNO) as scena:
		gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa, proponi=scena.proponi_si,
							   traduci=lambda t: f"[{t}]", solo_se_compilato=False)
	verifica("traduci: l'esito passa di li'", scena.detti[0].startswith("["), scena.detti)
	verifica("traduci: le note restano quelle dell'autore", scena.proposte[0][2] == NOTE)

	# 13. La proposta che dichiara attesa riceve i due minuti di serie, o il
	# tempo chiesto; quella che non lo dichiara e' chiamata come prima, ed e'
	# il caso delle prove 4-12.
	ricevute = []

	def proponi_con_attesa(attuale, nuova, note, attesa=None):
		ricevute.append(attesa)
		return False

	with Scena(CE_NE_UNO) as scena:
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa,
									   proponi=proponi_con_attesa, solo_se_compilato=False)
	verifica("attesa: la proposta riceve due minuti", ricevute == [120], ricevute)
	verifica("attesa: la risposta no vale come sempre", esito is False and scena.scaricato is False)
	ricevute.clear()
	with Scena(CE_NE_UNO) as scena:
		gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa, proponi=proponi_con_attesa,
							   attesa_risposta=None, solo_se_compilato=False)
	verifica("attesa: None vuol dire senza limite", ricevute == [None], ricevute)

	# 14. Anche chiedi riceve il tempo, se lo dichiara, e anche con **chiavi.
	chieste = []

	def chiedi_con_chiavi(testo, **chiavi):
		chieste.append(chiavi.get("attesa"))
		return False

	with Scena(CE_NE_UNO) as scena:
		gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa, chiedi=chiedi_con_chiavi,
							   attesa_risposta=45, solo_se_compilato=False)
	verifica("attesa: chiedi la riceve", chieste == [45], chieste)
	verifica("attesa: chiedi che dice no rimanda", "Aggiornamento rimandato." in scena.detti, scena.detti)

	# 15. Da console la scadenza di enter_escape vale come non adesso, e lo si
	# dice: nessuna risposta, aggiornamento rimandato.
	vera_enter_escape = GBUtils.enter_escape
	attese = []

	def enter_escape_che_scade(prompt="", guida="", attesa=None):
		# Senza risposta, come enter_escape alla scadenza: None.
		attese.append(attesa)

	GBUtils.enter_escape = enter_escape_che_scade
	try:
		with Scena(CE_NE_UNO) as scena:
			esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa, solo_se_compilato=False)
	finally:
		GBUtils.enter_escape = vera_enter_escape
	verifica("console: la domanda aspetta due minuti", attese == [120], attese)
	verifica("console: la scadenza risponde di no", esito is False)
	verifica("console: la scadenza non scarica", scena.scaricato is False)
	verifica("console: la scadenza si dice",
			 scena.detti[-2:] == ["Nessuna risposta.", "Aggiornamento rimandato."], scena.detti)

	# 16. Un Invio da console, dopo le modifiche, resta un si'.
	GBUtils.enter_escape = lambda prompt="", guida="", attesa=None: True
	try:
		with Scena(CE_NE_UNO) as scena:
			esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=scena.avvisa, solo_se_compilato=False)
	finally:
		GBUtils.enter_escape = vera_enter_escape
	verifica("console: Invio aggiorna", esito is True and scena.scaricato is True)

	# 17. La perform_update vera: la frase arriva prima che lo script parta. Lo
	# scaricamento scrive un archivio finto, l'avvio dello script si annota
	# soltanto; l'eseguibile e' finto, in una cartella temporanea.
	import os
	import subprocess
	import tempfile
	import zipfile

	eventi = []
	cartella = tempfile.mkdtemp(prefix="banco_v172_")
	vero_scarica = GBUtils._scarica
	vero_popen = subprocess.Popen
	vero_frozen = getattr(sys, "frozen", None)
	vero_eseguibile = sys.executable

	def scarica_finto(_indirizzo, destinazione, *_argomenti, **_chiavi):
		with zipfile.ZipFile(destinazione, "w") as z:
			z.writestr("App.exe", "finto")
		eventi.append("scaricato")
		return 5

	scritto = []

	def popen_finto(comando, **_chiavi):
		eventi.append("script avviato")
		with open(comando[0], encoding="utf-8") as f:
			scritto.append(f.read())

	GBUtils._scarica = scarica_finto
	subprocess.Popen = popen_finto
	sys.frozen = True
	sys.executable = os.path.join(cartella, "App.exe")
	try:
		riuscito = GBUtils.perform_update("https://esempio/App.zip", "BancoV172", cartella_log=cartella,
										  prima_di_sostituire=lambda: eventi.append("frase"))
	finally:
		GBUtils._scarica = vero_scarica
		subprocess.Popen = vero_popen
		sys.executable = vero_eseguibile
		if vero_frozen is None:
			del sys.frozen
		else:
			sys.frozen = vero_frozen
		import shutil
		shutil.rmtree(cartella, ignore_errors=True)
		for nome in ("update_BancoV172_estratto",):
			shutil.rmtree(os.path.join(tempfile.gettempdir(), nome), ignore_errors=True)
		for nome in ("update_BancoV172.zip", "updater_BancoV172.bat"):
			percorso = os.path.join(tempfile.gettempdir(), nome)
			if os.path.exists(percorso):
				os.remove(percorso)
	verifica("perform_update: riesce", riuscito is True)
	verifica("perform_update: la frase prima dello script",
			 eventi == ["scaricato", "frase", "script avviato"], eventi)
	# Lo script aspetta questo processo per numero, non per nome: fino alla
	# V332 aspettava ogni processo chiamato come l'eseguibile (issue 71).
	verifica("perform_update: lo script aspetta il numero di questo processo",
			 len(scritto) == 1 and f'"PID eq {os.getpid()}" /FI "IMAGENAME eq App.exe"' in scritto[0], scritto)

	prove_del_controllo_vero()
	prove_dell_impronta()
	prove_dell_archivio_lzma()

	print()
	print(f"Prove {totale}, passate {passate}.")
	return 0 if passate == totale else 1


def prove_dell_archivio_lzma():
	"""La prova 23, nata con la V335 e la issue 73: perform_update vera
	estrae un archivio compresso in LZMA quando il pacchetto ha il modulo
	lzma. Quando non ce l'ha, e qui lo si finge togliendolo a zipfile, risponde
	di no e lo scrive nel log, senza avviare lo script: e' quello che succede
	a una versione installata senza _lzma davanti a una release in LZMA."""
	import io
	import os
	import shutil
	import subprocess
	import tempfile
	import zipfile

	memoria = io.BytesIO()
	with zipfile.ZipFile(memoria, "w", zipfile.ZIP_LZMA) as z:
		z.writestr("App.exe", "finto")
	contenuto = memoria.getvalue()
	indirizzo = "https://esempio/BancoV335.zip"
	cartella = tempfile.mkdtemp(prefix="banco_v335_")
	temporanea = tempfile.gettempdir()
	estratto = os.path.join(temporanea, "update_BancoV335_estratto")
	veri = (GBUtils._scarica, subprocess.Popen, GBUtils._write_update_log, getattr(sys, "frozen", None), sys.executable,
			zipfile.lzma)
	eventi, scritti = [], []

	def scarica_finto(_indirizzo, destinazione, *_argomenti, **_chiavi):
		with open(destinazione, "wb") as f:
			f.write(contenuto)
		return len(contenuto)

	def giro():
		eventi.clear()
		scritti.clear()
		riuscito = GBUtils.perform_update(indirizzo, "BancoV335", cartella_log=cartella)
		return riuscito, list(eventi), " ".join(scritti)

	GBUtils._scarica = scarica_finto
	subprocess.Popen = lambda _comando, **_chiavi: eventi.append("script avviato")
	GBUtils._write_update_log = lambda testo, *_argomenti, **_chiavi: scritti.append(testo)
	sys.frozen = True
	sys.executable = os.path.join(cartella, "App.exe")
	try:
		con_il_modulo = giro()
		estratta = os.path.isfile(os.path.join(estratto, "App.exe"))
		zipfile.lzma = None
		senza_il_modulo = giro()
	finally:
		zipfile.lzma = veri[5]
		GBUtils._scarica, subprocess.Popen, GBUtils._write_update_log = veri[:3]
		sys.executable = veri[4]
		if veri[3] is None:
			del sys.frozen
		else:
			sys.frozen = veri[3]
		shutil.rmtree(cartella, ignore_errors=True)
		shutil.rmtree(estratto, ignore_errors=True)
		for nome in ("update_BancoV335.zip", "updater_BancoV335.bat"):
			if os.path.exists(os.path.join(temporanea, nome)):
				os.remove(os.path.join(temporanea, nome))
	verifica("archivio LZMA, pacchetto con lzma: estratto e aggiornamento avviato",
			 con_il_modulo == (True, ["script avviato"], "") and estratta, con_il_modulo)
	verifica("archivio LZMA, pacchetto senza lzma: perform_update risponde di no e lo script non parte",
			 senza_il_modulo[:2] == (False, []), senza_il_modulo)
	verifica("archivio LZMA, pacchetto senza lzma: il log nomina il modulo che manca",
			 "lzma" in senza_il_modulo[2], senza_il_modulo[2])


def prove_dell_impronta():
	"""La prova 22, nata con la V334 e la issue 72: perform_update vera
	controlla l'archivio con la sua impronta SHA-256 prima di estrarlo. Lo
	scaricamento scrive un archivio finto dal contenuto noto, l'eseguibile e'
	finto, lo script si annota soltanto e il log finisce in una lista."""
	import hashlib
	import io
	import os
	import shutil
	import subprocess
	import tempfile
	import zipfile

	memoria = io.BytesIO()
	with zipfile.ZipFile(memoria, "w") as z:
		z.writestr("App.exe", "finto")
	contenuto = memoria.getvalue()
	giusta = hashlib.sha256(contenuto).hexdigest()
	sbagliata = "0" * 64
	indirizzo = "https://esempio/BancoV334.zip"
	cartella = tempfile.mkdtemp(prefix="banco_v334_")
	temporanea = tempfile.gettempdir()
	archivio = os.path.join(temporanea, "update_BancoV334.zip")
	estratto = os.path.join(temporanea, "update_BancoV334_estratto")
	veri = (GBUtils._scarica, subprocess.Popen, GBUtils._write_update_log, getattr(sys, "frozen", None), sys.executable)
	eventi, scritti = [], []

	def scarica_finto(_indirizzo, destinazione, *_argomenti, **_chiavi):
		with open(destinazione, "wb") as f:
			f.write(contenuto)
		return len(contenuto)

	def giro(ricordata=None, **chiavi):
		"""Un aggiornamento finto: che cosa ha risposto perform_update, se lo
		script e' partito, che cosa e' rimasto e che cosa dice il log."""
		eventi.clear()
		scritti.clear()
		GBUtils._IMPRONTE_DEGLI_ALLEGATI.clear()
		if ricordata is not None:
			GBUtils._IMPRONTE_DEGLI_ALLEGATI[indirizzo] = ricordata
		riuscito = GBUtils.perform_update(indirizzo, "BancoV334", cartella_log=cartella, **chiavi)
		return riuscito, list(eventi), os.path.exists(archivio), os.path.isdir(estratto), " ".join(scritti)

	GBUtils._scarica = scarica_finto
	subprocess.Popen = lambda _comando, **_chiavi: eventi.append("script avviato")
	GBUtils._write_update_log = lambda testo, *_argomenti, **_chiavi: scritti.append(testo)
	sys.frozen = True
	sys.executable = os.path.join(cartella, "App.exe")
	try:
		buona = giro(ricordata=giusta)
		guasta = giro(ricordata=sbagliata)
		senza = giro()
		passata = giro(impronta="SHA256:" + giusta.upper())
		passata_vince = giro(ricordata=giusta, impronta=sbagliata)
		non_riconosciuta = giro(ricordata=sbagliata, impronta="sha512:" + "ab" * 64)
	finally:
		GBUtils._scarica, subprocess.Popen, GBUtils._write_update_log = veri[:3]
		sys.executable = veri[4]
		if veri[3] is None:
			del sys.frozen
		else:
			sys.frozen = veri[3]
		GBUtils._IMPRONTE_DEGLI_ALLEGATI.clear()
		shutil.rmtree(cartella, ignore_errors=True)
		shutil.rmtree(estratto, ignore_errors=True)
		for nome in ("update_BancoV334.zip", "updater_BancoV334.bat"):
			if os.path.exists(os.path.join(temporanea, nome)):
				os.remove(os.path.join(temporanea, nome))
	verifica("impronta giusta: l'aggiornamento parte", buona[:2] == (True, ["script avviato"]) and buona[4] == "", buona)
	verifica("impronta sbagliata: perform_update risponde di no e lo script non parte", guasta[:2] == (False, []), guasta)
	verifica("impronta sbagliata: archivio e cartella di estrazione tolti", guasta[2:4] == (False, False), guasta)
	verifica("impronta sbagliata: il log dice le due impronte",
			 "Archivio scartato" in guasta[4] and giusta in guasta[4] and sbagliata in guasta[4], guasta[4])
	verifica("senza impronta: si procede come prima", senza[:2] == (True, ["script avviato"]) and senza[4] == "", senza)
	verifica("impronta passata, nella forma di GitHub e in maiuscolo: vale", passata[:2] == (True, ["script avviato"]), passata)
	verifica("impronta passata: vince su quella ricordata", passata_vince[:2] == (False, []), passata_vince)
	verifica("impronta passata che non e' una SHA-256: lo dice il log e si procede",
			 non_riconosciuta[:2] == (True, ["script avviato"]) and "non riconosciuta" in non_riconosciuta[4], non_riconosciuta)
	verifica("le cifre di un'impronta: forma di GitHub, sole cifre, e None per il resto",
			 GBUtils._impronta_sha256("sha256:" + "AB" * 32) == "ab" * 32 and GBUtils._impronta_sha256(" " + "ab" * 32 + "\n") == "ab" * 32
			 and all(GBUtils._impronta_sha256(v) is None for v in (None, "", 7, "sha256:" + "ab" * 31, "sha512:" + "ab" * 32, "md5:abc")))

class _Risposta:
	"""La risposta finta di GitHub, con il tag e gli allegati che servono alla prova."""

	def __init__(self, tag, allegati=(), impronte=None):
		self.tag = tag
		self.allegati = allegati
		self.impronte = impronte or {}

	def raise_for_status(self):
		return None

	def json(self):
		return {"tag_name": self.tag, "body": NOTE,
				"assets": [{"name": nome, "browser_download_url": f"https://esempio/{nome}",
							**({"digest": self.impronte[nome]} if nome in self.impronte else {})}
						   for nome in self.allegati]}


def prove_del_controllo_vero():
	"""Le prove dalla 18 alla 21 usano update_checker vera, con un requests finto in
	sys.modules: non si tocca la rete, e il log finisce in una lista invece
	che accanto al banco. La 18 e la 19 sono nate con la V284 e la issue 64,
	la 20 con la V330 e la issue 70, la 21 con la V334 e la issue 72."""
	import types
	guasti = types.SimpleNamespace(**{nome: type(nome, (Exception,), {})
									   for nome in ("SSLError", "ConnectionError", "Timeout", "HTTPError")})
	tag = ["v-illeggibile"]
	allegati = [()]
	impronte = [{}]
	finto = types.ModuleType("requests")
	finto.exceptions = guasti
	finto.get = lambda *_argomenti, **_chiavi: _Risposta(tag[0], allegati[0], impronte[0])
	vero_requests = sys.modules.get("requests")
	vero_log = GBUtils._write_update_log
	vera_pulizia = GBUtils.pulisci_residui
	scritti = []
	sys.modules["requests"] = finto
	GBUtils._write_update_log = lambda testo, *_argomenti, **_chiavi: scritti.append(testo)
	try:
		# 18. Una versione pubblicata che non si legge non si annuncia come
		# l'ultima: fino alla V283 update_checker restituiva il tag anche
		# senza confronto, e da console si sentiva Hai gia' l'ultima versione.
		illeggibile = GBUtils.update_checker("1.0.0", API)
		tag[0] = "1.0.0"
		uguale = GBUtils.update_checker("1.0.0", API)
		tag[0] = "v-illeggibile"
		detti = []
		esito = gestisci_aggiornamento("App", "1.0.0", API, avvisa=detti.append, solo_se_compilato=False)
		# 19. Un guasto di pulisci_residui non ferma il controllo: fino alla
		# V283 la chiamata stava fuori da ogni try, e l'eccezione arrivava al
		# programma senza nemmeno una riga di log.
		def rotta(**_chiavi):
			raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "byte non valido")
		GBUtils.pulisci_residui = rotta
		tag[0] = "2.0.0"
		scritti_prima = len(scritti)
		try:
			con_la_pulizia_rotta = GBUtils.update_checker("1.0.0", API)
		except Exception as errore:  # noqa: BLE001 - la prova vuole vedere qualunque guasto
			con_la_pulizia_rotta = errore
		GBUtils.pulisci_residui = vera_pulizia
		# 20. Senza uno zip non si prende un altro allegato: fino alla V329
		# update_checker ripiegava sul primo, e una release con
		# l'installatore gia' caricato e lo zip non ancora proponeva di
		# scaricare l'installatore come se fosse lo zip (issue 70).
		allegati[0] = ("App-Setup.exe",)
		solo_installatore = GBUtils.update_checker("1.0.0", API)
		detti_senza_zip = []
		esito_senza_zip = gestisci_aggiornamento("App", "1.0.0", API, avvisa=detti_senza_zip.append,
											  chiedi=lambda _t: True, solo_se_compilato=False)
		allegati[0] = ("App-Setup.exe", "manuale.txt", "App.ZIP")
		con_lo_zip = GBUtils.update_checker("1.0.0", API)
		# 21. L'impronta SHA-256 che GitHub dichiara per lo zip si ricorda
		# per indirizzo, senza cambiare i quattro valori restituiti; se al
		# controllo seguente manca, o non e' una SHA-256, si dimentica
		# (V334, issue 72).
		allegati[0] = ("App-Setup.exe", "App.zip")
		impronte[0] = {"App-Setup.exe": "sha256:" + "cd" * 32, "App.zip": "sha256:" + "AB" * 32}
		con_impronta = GBUtils.update_checker("1.0.0", API)
		ricordata = GBUtils._IMPRONTE_DEGLI_ALLEGATI.get("https://esempio/App.zip")
		impronte[0] = {"App.zip": "sha512:" + "ab" * 64}
		GBUtils.update_checker("1.0.0", API)
		con_un_altro_algoritmo = GBUtils._IMPRONTE_DEGLI_ALLEGATI.get("https://esempio/App.zip", "assente")
		impronte[0] = {"App.zip": "sha256:" + "ab" * 32}
		GBUtils.update_checker("1.0.0", API)
		impronte[0] = {}
		GBUtils.update_checker("1.0.0", API)
		senza_il_campo = GBUtils._IMPRONTE_DEGLI_ALLEGATI.get("https://esempio/App.zip", "assente")
	finally:
		GBUtils._IMPRONTE_DEGLI_ALLEGATI.clear()
		GBUtils.pulisci_residui = vera_pulizia
		GBUtils._write_update_log = vero_log
		if vero_requests is None:
			sys.modules.pop("requests", None)
		else:
			sys.modules["requests"] = vero_requests
	verifica("versione illeggibile: nessun tag", illeggibile == (False, None, None, None), illeggibile)
	verifica("versione illeggibile: lo scrive nel log",
			 any("Versione non riconosciuta" in s for s in scritti), scritti)
	verifica("versione uguale: il tag resta", uguale == (False, "1.0.0", None, None), uguale)
	verifica("versione illeggibile: risponde di no", esito is False, esito)
	verifica("versione illeggibile: non dice di essere aggiornato",
			 not any("ultima versione" in d for d in detti), detti)
	verifica("versione illeggibile: dice che il controllo non e' riuscito",
			 "Controllo non riuscito, si prosegue." in detti, detti)
	verifica("pulizia rotta: il controllo arriva in fondo",
			 con_la_pulizia_rotta == (True, "2.0.0", None, NOTE), con_la_pulizia_rotta)
	verifica("pulizia rotta: lo scrive nel log",
			 any("pulizia" in s.lower() for s in scritti[scritti_prima:]), scritti[scritti_prima:])
	verifica("solo l'installatore: aggiornamento senza indirizzo",
			 solo_installatore == (True, "2.0.0", None, NOTE), solo_installatore)
	verifica("solo l'installatore: non si scarica niente",
			 esito_senza_zip is False and not any("Scarico" in d for d in detti_senza_zip), (esito_senza_zip, detti_senza_zip))
	verifica("lo zip si sceglie per nome, anche dopo altri allegati e in maiuscolo",
			 con_lo_zip == (True, "2.0.0", "https://esempio/App.ZIP", NOTE), con_lo_zip)
	verifica("impronta: i valori restituiti restano quattro",
			 con_impronta == (True, "2.0.0", "https://esempio/App.zip", NOTE), con_impronta)
	verifica("impronta: si ricorda quella dello zip, in minuscolo", ricordata == "ab" * 32, ricordata)
	verifica("impronta: un altro algoritmo non si ricorda", con_un_altro_algoritmo == "assente", con_un_altro_algoritmo)
	verifica("impronta: senza il campo si dimentica quella di prima", senza_il_campo == "assente", senza_il_campo)


if __name__ == "__main__":
	sys.exit(main())
