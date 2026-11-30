# Banco di cestino_disponibile e nel_cestino, V306; l'elenco di percorsi dalla V320 e dalla issue 67.
# Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.5, modalita' auto e UltraCode).

"""Prove che non toccano il cestino vero: il disco dei file temporanei ha il
cestino, una cartella di rete no, un percorso che non esiste non si manda da
nessuna parte, e una cartella di rete inventata non si cancella. Lo
spostamento vero nel cestino lo provano i programmi nei loro collaudi.
Dalla V320 si prova l'elenco di percorsi con una SHFileOperationW finta, che
legge l'elenco come lo legge la Shell, fino ai due caratteri nulli, e
cancella i file al posto del cestino: si guarda che la Shell sia chiamata una
volta sola, il cestino controllato una volta per disco, e che la risposta
dica quali percorsi non sono finiti nel cestino.
Con --cestino-vero manda nel cestino vero due file vuoti creati apposta,
banco_cestino_vero_1.txt e banco_cestino_vero_2.txt: e' la prova della
SHFileOperationW vera con un elenco, da fare a mano."""

import ctypes
import os
import pathlib
import shutil
import sys
import tempfile

import GBUtils
from GBUtils import cestino_disponibile, nel_cestino

prove = []


def prova(nome, esito, ottenuto=None):
	prove.append((nome, bool(esito)))
	print(("ok  " if esito else "NO  ") + nome + ("" if esito or ottenuto is None else f" -> {ottenuto!r}"))


class ShellFinta:
	"""Al posto di SHFileOperationW: legge pFrom fino ai due nulli, segna
	l'elenco e i flag, e cancella i percorsi se cancella e' vero."""

	def __init__(self, cancella=True, esito=0):
		self.chiamate = []
		self.cancella = cancella
		self.esito = esito

	def __call__(self, riferimento):
		operazione = riferimento._obj
		indirizzo = operazione.pFrom
		caratteri = []
		while True:
			carattere = ctypes.wstring_at(indirizzo + 2 * len(caratteri), 1)
			if carattere == "\0" and caratteri and caratteri[-1] == "\0":
				break
			caratteri.append(carattere)
		elenco = "".join(caratteri[:-1]).split("\0")
		self.chiamate.append((elenco, operazione.fFlags, operazione.hwnd))
		if self.cancella:
			for percorso in elenco:
				if os.path.isdir(percorso):
					shutil.rmtree(percorso)
				elif os.path.exists(percorso):
					os.remove(percorso)
		return self.esito


class Sostituisci:
	"""Mette la Shell finta e, se serve, un cestino_disponibile finto."""

	def __init__(self, shell, cestino=None):
		self.shell = shell
		self.cestino = cestino

	def __enter__(self):
		self.libreria = ctypes.windll.shell32
		self.vera = self.libreria.SHFileOperationW
		self.libreria.SHFileOperationW = self.shell
		self.cestino_vero = GBUtils.cestino_disponibile
		if self.cestino is not None:
			GBUtils.cestino_disponibile = self.cestino
		return self

	def __exit__(self, *_errore):
		self.libreria.SHFileOperationW = self.vera
		GBUtils.cestino_disponibile = self.cestino_vero


def crea(cartella, *nomi):
	percorsi = []
	for nome in nomi:
		percorso = os.path.join(cartella, nome)
		with open(percorso, "w", encoding="utf-8") as file:
			file.write(nome)
		percorsi.append(percorso)
	return percorsi


prova("il disco dei temporanei ha il cestino", cestino_disponibile(tempfile.gettempdir()))
prova("una cartella di rete non ha il cestino", not cestino_disponibile(r"\\server-che-non-esiste\condivisa\file.txt"))
prova("un file che non esiste non va nel cestino", not nel_cestino(os.path.join(tempfile.gettempdir(), "banco_cestino_inesistente_306.txt")))
if sys.platform == "win32" and "--cestino-vero" not in sys.argv:
	with tempfile.TemporaryDirectory() as cartella:
		# Un percorso solo, come prima: una chiamata, un nome, i flag di sempre.
		uno, = crea(cartella, "uno.txt")
		shell = ShellFinta()
		with Sostituisci(shell):
			esito = nel_cestino(uno, 1234)
		prova("un percorso: vero", esito is True, esito)
		prova("un percorso: la Shell riceve il suo nome", shell.chiamate and shell.chiamate[0][0] == [os.path.abspath(uno)], shell.chiamate)
		prova("un percorso: i flag di sempre e la finestra", shell.chiamate and shell.chiamate[0][1] == 0x4454 and shell.chiamate[0][2] == 1234, shell.chiamate)
		due, = crea(cartella, "due.txt")
		with Sostituisci(ShellFinta()):
			prova("un percorso come pathlib.Path: vero", nel_cestino(pathlib.Path(due)) is True)
		tre, = crea(cartella, "tre.txt")
		with Sostituisci(ShellFinta(cancella=False)):
			prova("un percorso che resta: falso", nel_cestino(tre) is False)

		# Un elenco: una chiamata sola, i nomi separati dal nullo.
		a, b, c = crea(cartella, "a.txt", "b b.txt", "c.txt")
		sotto = os.path.join(cartella, "sotto")
		os.makedirs(sotto)
		crea(sotto, "dentro.txt")
		mancante = os.path.join(cartella, "mancante.txt")
		shell = ShellFinta()
		conti = []

		def cestino_contato(percorso):
			conti.append(percorso)
			return True

		with Sostituisci(shell, cestino_contato):
			rimasti = nel_cestino([a, mancante, b, sotto, c, a])
		prova("elenco: la Shell chiamata una volta", len(shell.chiamate) == 1, shell.chiamate)
		prova("elenco: tutti i presenti, una volta sola, nell'ordine", shell.chiamate and shell.chiamate[0][0] == [os.path.abspath(x) for x in (a, b, sotto, c)], shell.chiamate)
		prova("elenco: il cestino controllato una volta per il disco", len(conti) == 1, conti)
		prova("elenco: risponde solo il mancante", rimasti == [mancante], rimasti)
		prova("elenco: la cartella e' sparita", not os.path.exists(sotto))

		# Il percorso vuoto non diventa la cartella di lavoro.
		x, = crea(cartella, "x.txt")
		prima = os.getcwd()
		os.chdir(cartella)
		try:
			shell = ShellFinta(cancella=False)
			with Sostituisci(shell):
				rimasti = nel_cestino(["x.txt", "", b""])
				da_solo = nel_cestino("")
		finally:
			os.chdir(prima)
		prova("percorso vuoto in un elenco: la cartella di lavoro non va alla Shell",
			shell.chiamate and shell.chiamate[0][0] == [os.path.abspath(x)] and len(shell.chiamate) == 1, shell.chiamate)
		prova("percorso vuoto: resta fra i non riusciti, e da solo e' falso", rimasti == ["x.txt", "", b""] and da_solo is False, (rimasti, da_solo))
		# I bytes valgono come il testo.
		y, z = crea(cartella, "y.txt", "z.txt")
		shell = ShellFinta()
		with Sostituisci(shell):
			rimasti = nel_cestino([os.fsencode(y)])
			da_solo = nel_cestino(os.fsencode(z))
		prova("bytes: nel cestino, da soli e in un elenco", rimasti == [] and da_solo is True and len(shell.chiamate) == 2, (rimasti, da_solo, shell.chiamate))

		# Un elenco vuoto non chiama la Shell.
		shell = ShellFinta()
		with Sostituisci(shell):
			rimasti = nel_cestino([])
		prova("elenco vuoto: lista vuota, Shell mai chiamata", rimasti == [] and shell.chiamate == [], (rimasti, shell.chiamate))

		# Un generatore va bene come una lista.
		d, e = crea(cartella, "d.txt", "e.txt")
		with Sostituisci(ShellFinta()):
			rimasti = nel_cestino(x for x in (d, e))
		prova("generatore: tutti nel cestino", rimasti == [], rimasti)

		# Un disco senza cestino: niente Shell, tutti restano.
		f, g = crea(cartella, "f.txt", "g.txt")
		shell = ShellFinta()
		with Sostituisci(shell, lambda _percorso: False):
			rimasti = nel_cestino([f, g])
		prova("senza cestino: la Shell non si chiama", shell.chiamate == [], shell.chiamate)
		prova("senza cestino: restano tutti, come dati", rimasti == [f, g] and os.path.exists(f) and os.path.exists(g), rimasti)

		# La Shell che non sposta niente e risponde un errore.
		with Sostituisci(ShellFinta(cancella=False, esito=2)):
			rimasti = nel_cestino([f, g])
		prova("Shell in errore: restano tutti", rimasti == [f, g], rimasti)

		# Due dischi, uno con il cestino e uno senza: il controllo per disco.
		altra = None
		for radice in ("E:\\git\\tmp", "E:\\"):
			if os.path.isdir(radice) and os.path.splitdrive(radice)[0].lower() != os.path.splitdrive(cartella)[0].lower():
				try:
					altra = tempfile.mkdtemp(prefix="banco_cestino_", dir=radice)
					break
				except OSError:
					altra = None
		if altra is None:
			prova("due dischi: saltata, non c'e' un secondo disco scrivibile", True)
		else:
			try:
				h, = crea(cartella, "h.txt")
				fuori, = crea(altra, "fuori.txt")
				disco_senza = os.path.splitdrive(altra)[0].lower()
				conti.clear()

				def cestino_per_disco(percorso):
					conti.append(os.path.splitdrive(os.path.abspath(percorso))[0].lower())
					return os.path.splitdrive(os.path.abspath(percorso))[0].lower() != disco_senza

				shell = ShellFinta()
				with Sostituisci(shell, cestino_per_disco):
					rimasti = nel_cestino([fuori, h, os.path.join(altra, "..", os.path.basename(altra), "fuori.txt")])
				prova("due dischi: un controllo per disco", sorted(conti) == sorted(set(conti)) and len(conti) == 2, conti)
				prova("due dischi: la Shell solo col disco che ha il cestino", shell.chiamate and shell.chiamate[0][0] == [os.path.abspath(h)], shell.chiamate)
				prova("due dischi: restano quelli del disco senza cestino", len(rimasti) == 2 and rimasti[0] == fuori and os.path.exists(fuori), rimasti)
			finally:
				shutil.rmtree(altra, ignore_errors=True)
if "--cestino-vero" in sys.argv:
	with tempfile.TemporaryDirectory() as cartella:
		vero = crea(cartella, "banco_cestino_vero_1.txt", "banco_cestino_vero_2.txt")
		rimasti = nel_cestino(vero)
		prova("cestino vero: due file con una chiamata, nessuno resta", rimasti == [] and not any(os.path.exists(x) for x in vero), rimasti)
falliti = [nome for nome, esito in prove if not esito]
print(f"{len(prove) - len(falliti)} prove su {len(prove)}")
sys.exit(1 if falliti else 0)
