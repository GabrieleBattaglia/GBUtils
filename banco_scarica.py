"""Banco di prova di scarica, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.5, UltraCode).
Nato con la V318 e la issue 68, il 30 novembre 2026.
Non tocca internet: un server HTTP su 127.0.0.1, in un filo, risponde come
serve a ogni prova, con la lunghezza dichiarata e senza, troncato, a pezzi,
lento, con un errore. Si guarda che scarica dica sempre come e' andata, che
tenga quello che e' arrivato, che non porti l'indirizzo o le intestazioni
nell'esito, e che _scarica, quella di perform_update, si comporti come prima.
Si lancia con
  python banco_scarica.py
e stampa in fondo quante prove sono passate.
"""
import http.server
import itertools
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, "E:/git/mine/GBUtils")
import GBUtils
from GBUtils import EsitoScaricamento, scarica

passate = 0
totale = 0
CONTENUTO = bytes(range(256)) * 1200  # 307200 byte, quasi cinque blocchi
TOKEN = "segreto-del-banco"
ricevute = {}


def verifica(nome, condizione, ottenuto=None):
	global passate, totale
	totale += 1
	if condizione:
		passate += 1
		return
	print(f"SBAGLIATA: {nome}" + (f" -> {ottenuto!r}" if ottenuto is not None else ""))


class Gestore(http.server.BaseHTTPRequestHandler):
	protocol_version = "HTTP/1.1"

	def log_message(self, *_argomenti):
		pass

	def do_GET(self):
		percorso = self.path.split("?")[0]
		ricevute[percorso] = dict(self.headers.items())
		if percorso == "/intero":
			self._manda(CONTENUTO)
		elif percorso == "/senza_lunghezza":
			# HTTP/1.0 senza Content-Length: finisce quando chiude.
			self.protocol_version = "HTTP/1.0"
			self.send_response(200)
			self.send_header("Connection", "close")
			self.end_headers()
			self.wfile.write(CONTENUTO)
			self.close_connection = True
		elif percorso == "/troncato":
			self.send_response(200)
			self.send_header("Content-Length", str(len(CONTENUTO)))
			self.send_header("Connection", "close")
			self.end_headers()
			self.wfile.write(CONTENUTO[:100000])
			self.wfile.flush()
			self.close_connection = True
		elif percorso == "/a_pezzi_troncato":
			self.send_response(200)
			self.send_header("Transfer-Encoding", "chunked")
			self.send_header("Connection", "close")
			self.end_headers()
			for _volta in range(3):
				self.wfile.write(b"10000\r\n" + CONTENUTO[:65536] + b"\r\n")
			self.wfile.write(b"10000\r\n" + CONTENUTO[:1000])
			self.wfile.flush()
			self.close_connection = True
		elif percorso == "/lunghezza_storta":
			self._manda(CONTENUTO, lunghezza="tanti")
		elif percorso == "/lento":
			# Un blocco ogni decimo di secondo, per la durata massima e
			# l'intervallo dell'avanzamento.
			self.send_response(200)
			self.send_header("Content-Length", str(40 * 1000))
			self.end_headers()
			# Lo scaricamento scaduto chiude prima della fine: e' atteso.
			try:
				for _volta in range(40):
					self.wfile.write(b"x" * 1000)
					self.wfile.flush()
					time.sleep(0.1)
			except ConnectionError:
				self.close_connection = True
		elif percorso == "/fermo":
			# Dichiara e poi tace: per il timeout.
			self.send_response(200)
			self.send_header("Content-Length", "1000")
			self.end_headers()
			self.wfile.flush()
			time.sleep(3)
		elif percorso == "/vuoto":
			self._manda(b"")
		elif percorso in ("/arrivo_fuori", "/arrivo_dentro"):
			self._manda(CONTENUTO)
		elif percorso == "/rinvio_dentro":
			self.send_response(302)
			self.send_header("Location", "/arrivo_dentro")
			self.send_header("Content-Length", "0")
			self.end_headers()
		elif percorso == "/rinvio_fuori":
			# Un altro host: localhost al posto di 127.0.0.1.
			self.send_response(302)
			self.send_header("Location", f"http://localhost:{self.server.server_address[1]}/arrivo_fuori")
			self.send_header("Content-Length", "0")
			self.end_headers()
		elif percorso == "/chunked_zero":
			# Malformato: a pezzi e con Content-Length 0. Vale il corpo.
			self.send_response(200)
			self.send_header("Transfer-Encoding", "chunked")
			self.send_header("Content-Length", "0")
			self.end_headers()
			self.wfile.write(b"10\r\n" + b"z" * 16 + b"\r\n0\r\n\r\n")
		else:
			self.send_error(404)

	def _manda(self, dati, lunghezza=None):
		self.send_response(200)
		self.send_header("Content-Length", lunghezza if lunghezza is not None else str(len(dati)))
		self.end_headers()
		self.wfile.write(dati)


def prove(base, cartella):
	# 1. Su file, con la lunghezza dichiarata.
	percorso = os.path.join(cartella, "intero.bin")
	esito = scarica(base + "/intero", percorso)
	verifica("su file: riuscito", bool(esito) and esito.riuscito and esito.motivo is None, esito)
	with open(percorso, "rb") as file:
		verifica("su file: i byte giusti", file.read() == CONTENUTO)
	verifica("su file: arrivati e dichiarati", esito.arrivati == esito.dichiarati == len(CONTENUTO), esito)
	verifica("su file: dati e' None", esito.dati is None)
	verifica("e' un EsitoScaricamento", isinstance(esito, EsitoScaricamento))

	# 2. In memoria.
	esito = scarica(base + "/intero")
	verifica("in memoria: riuscito con i byte", esito and esito.dati == CONTENUTO, esito)

	# 3. Senza lunghezza dichiarata.
	esito = scarica(base + "/senza_lunghezza")
	verifica("senza lunghezza: riuscito", esito and esito.dichiarati is None and esito.dati == CONTENUTO, esito)

	# 4. Una lunghezza che non e' un numero vale come non detta.
	esito = scarica(base + "/lunghezza_storta")
	verifica("lunghezza storta: non detta, e riuscito", esito and esito.dichiarati is None, esito)

	# 5. Troncato con la lunghezza dichiarata: tiene il parziale.
	esito = scarica(base + "/troncato")
	verifica("troncato: motivo lunghezza", not esito and esito.motivo == "lunghezza" and esito.errore is None, esito)
	verifica("troncato: tiene i byte arrivati", esito.dati == CONTENUTO[:100000] and esito.arrivati == 100000, esito)
	percorso = os.path.join(cartella, "troncato.bin")
	esito = scarica(base + "/troncato", percorso)
	verifica("troncato su file: il file tiene il parziale", esito.motivo == "lunghezza" and os.path.getsize(percorso) == 100000, esito)

	# 6. A pezzi e troncato: la rete, col parziale.
	esito = scarica(base + "/a_pezzi_troncato")
	verifica("a pezzi troncato: motivo rete", esito.motivo == "rete" and esito.errore is not None, esito)
	verifica("a pezzi troncato: tiene i blocchi interi", esito.arrivati >= 3 * 65536 and esito.dati == CONTENUTO[:65536] * 3 + esito.dati[3 * 65536:], esito)

	# 7. Un errore HTTP: niente file, e il codice nell'errore.
	percorso = os.path.join(cartella, "mancante.bin")
	esito = scarica(base + "/mancante", percorso)
	verifica("404: motivo rete, con HTTPError 404", esito.motivo == "rete" and isinstance(esito.errore, urllib.error.HTTPError) and esito.errore.code == 404, esito)
	verifica("404: il file non nasce", not os.path.exists(percorso))
	verifica("404 in memoria: dati vuoti", scarica(base + "/mancante").dati == b"")

	# 8. Un indirizzo che non si capisce non solleva.
	esito = scarica("non e' un indirizzo")
	verifica("indirizzo storto: motivo rete, ValueError", esito.motivo == "rete" and isinstance(esito.errore, ValueError), esito)
	esito = scarica("http://127.0.0.1:1/niente", timeout=3)
	verifica("porta chiusa: motivo rete", esito.motivo == "rete" and isinstance(esito.errore, OSError), esito)

	# 9. La fermata, prima e a meta', con un Event e con una funzione.
	evento = threading.Event()
	evento.set()
	esito = scarica(base + "/intero", fermata=evento)
	verifica("fermata con Event gia' alzato: niente", esito.motivo == "fermato" and esito.arrivati == 0 and esito.dati == b"", esito)
	chiamate = []

	def dopo_due():
		chiamate.append(1)
		return len(chiamate) > 2

	esito = scarica(base + "/intero", fermata=dopo_due)
	verifica("fermata a meta': tiene quello che e' arrivato", esito.motivo == "fermato" and len(chiamate) == 3
		and 0 < esito.arrivati < len(CONTENUTO) and esito.dati == CONTENUTO[:esito.arrivati], esito)
	# Fermata dopo l'ultimo byte: e' arrivato tutto.
	esito = scarica(base + "/intero", fermata=lambda: False, durata_massima=0)
	verifica("durata zero: scaduto prima di leggere", esito.motivo == "scaduto" and esito.arrivati == 0, esito)

	# 10. La durata massima.
	inizio = time.monotonic()
	esito = scarica(base + "/lento", durata_massima=0.5)
	durata = time.monotonic() - inizio
	verifica("durata massima: scaduto col parziale", esito.motivo == "scaduto" and 0 < esito.arrivati < 40000, esito)
	verifica("durata massima: si ferma presto", durata < 1.5, durata)

	# 11. Il timeout del server muto.
	inizio = time.monotonic()
	esito = scarica(base + "/fermo", timeout=0.5)
	verifica("timeout: motivo rete", esito.motivo == "rete" and isinstance(esito.errore, OSError), esito)
	verifica("timeout: non aspetta il server", time.monotonic() - inizio < 2.5)

	# 12. L'avanzamento a punti percentuali.
	visti = []
	esito = scarica(base + "/intero", avanzamento=lambda a, d: visti.append((a, d)))
	punti = [a * 100 // d for a, d in visti]
	verifica("avanzamento: a punti sempre diversi, l'ultimo pieno",
		esito and punti == sorted(set(punti)) and visti[-1] == (len(CONTENUTO), len(CONTENUTO)), visti)
	visti.clear()
	scarica(base + "/senza_lunghezza", avanzamento=lambda a, d: visti.append((a, d)))
	verifica("avanzamento a punti senza lunghezza: mai chiamato", visti == [], visti)
	# Blocchi piccoli: cento per cento senza ripetere un punto.
	visti.clear()
	scarica(base + "/intero", avanzamento=lambda a, d: visti.append(a * 100 // d), blocco=1000)
	verifica("avanzamento a blocchi piccoli: un annuncio per punto", visti == sorted(set(visti)) and len(visti) <= 101 and visti[-1] == 100, visti[-3:])

	# 13. L'avanzamento a tempo, anche senza lunghezza.
	visti.clear()
	scarica(base + "/lento", avanzamento=lambda a, d: visti.append((time.monotonic(), a, d)), intervallo=0.5)
	tempi = [t for t, _a, _d in visti]
	verifica("avanzamento a tempo: qualche volta, non a ogni blocco", 4 <= len(visti) <= 9, len(visti))
	verifica("avanzamento a tempo: a mezzo secondo l'uno dall'altro", all(b - a >= 0.45 for a, b in itertools.pairwise(tempi)))
	verifica("avanzamento a tempo: con la lunghezza", all(d == 40000 for _t, _a, d in visti))
	visti.clear()
	scarica(base + "/senza_lunghezza", avanzamento=lambda a, d: visti.append(d), intervallo=0)
	verifica("avanzamento a tempo senza lunghezza: dichiarati None", visti and all(d is None for d in visti), visti)

	# 14. Le intestazioni, e niente di loro nell'esito.
	esito = scarica(base + "/intero?chiave=" + TOKEN, intestazioni={"Authorization": f"Bearer {TOKEN}", "User-Agent": "Banco"})
	arrivate = ricevute.get("/intero", {})
	verifica("intestazioni: arrivano al server", arrivate.get("Authorization") == f"Bearer {TOKEN}" and arrivate.get("User-Agent") == "Banco", arrivate)
	verifica("esito: niente token ne' indirizzo nella rappresentazione", TOKEN not in repr(esito) and "127.0.0.1" not in repr(esito), repr(esito))
	esito = scarica(base + "/mancante?chiave=" + TOKEN, intestazioni={"Authorization": f"Bearer {TOKEN}"})
	verifica("errore: niente token nella rappresentazione", TOKEN not in repr(esito), repr(esito))

	# 14 bis. I rinvii: il token resta con l'origine.
	segreti = {"Authorization": f"Bearer {TOKEN}", "Cookie": "sessione=1", "X-Altro": "resta"}
	esito = scarica(base + "/rinvio_fuori", intestazioni=segreti)
	arrivate = ricevute.get("/arrivo_fuori", {})
	verifica("rinvio verso un altro host: riuscito", esito and esito.dati == CONTENUTO, esito)
	verifica("rinvio verso un altro host: niente token ne' cookie", "Authorization" not in arrivate and "Cookie" not in arrivate, arrivate)
	verifica("rinvio verso un altro host: le altre intestazioni seguono", arrivate.get("X-Altro") == "resta", arrivate)
	esito = scarica(base + "/rinvio_dentro", intestazioni=segreti)
	arrivate = ricevute.get("/arrivo_dentro", {})
	verifica("rinvio sullo stesso host: il token segue", esito and arrivate.get("Authorization") == f"Bearer {TOKEN}", arrivate)

	# 14 ter. A pezzi con Content-Length 0: la lunghezza non vale.
	esito = scarica(base + "/chunked_zero")
	verifica("a pezzi con lunghezza zero: riuscito", esito and esito.dati == b"z" * 16 and esito.dichiarati is None, esito)
	verifica("_scarica a pezzi con lunghezza zero: riesce come prima", GBUtils._scarica(base + "/chunked_zero", os.path.join(cartella, "c.zip")) == 16)

	# 14 quater. L'errore HTTP ha la connessione chiusa, e il codice leggibile.
	esito = scarica(base + "/mancante")
	verifica("404: la HTTPError e' chiusa", getattr(esito.errore, "fp", None) is None or esito.errore.fp.closed, esito)
	verifica("404: codice e motivo leggibili", esito.errore.code == 404 and esito.errore.reason, esito)

	# 15. Una Request.
	richiesta = urllib.request.Request(base + "/intero", headers={"User-Agent": "Richiesta"})
	esito = scarica(richiesta, intestazioni={"X-Prova": "si"})
	arrivate = ricevute.get("/intero", {})
	verifica("Request: riuscita con le intestazioni sue e aggiunte", esito and arrivate.get("User-Agent") == "Richiesta" and arrivate.get("X-Prova") == "si", arrivate)

	# 16. Una risposta gia' aperta dal chiamante: la legge e la chiude.
	risposta = urllib.request.urlopen(base + "/intero", timeout=5)
	esito = scarica(risposta)
	verifica("risposta aperta: riuscita", esito and esito.dati == CONTENUTO, esito)
	verifica("risposta aperta: chiusa alla fine", risposta.isclosed())
	risposta = urllib.request.urlopen(base + "/intero", timeout=5)
	try:
		scarica(risposta, intestazioni={"A": "b"})
		verifica("risposta aperta con intestazioni: ValueError", False)
	except ValueError:
		verifica("risposta aperta con intestazioni: ValueError", True)
	finally:
		risposta.close()

	# 16 bis. Una risposta finta, con il solo read: arriva tutto in una
	# lettura lenta, e la durata scade dopo l'ultimo byte.
	class Finta:
		def __init__(self):
			self.headers = {"Content-Length": str(len(CONTENUTO))}
			self.chiusa = False
			self.letture = 0

		def read(self, _quanti):
			self.letture += 1
			if self.letture == 1:
				time.sleep(0.3)
				return CONTENUTO
			return b""

		def close(self):
			self.chiusa = True

	finta = Finta()
	esito = scarica(finta, durata_massima=0.2)
	verifica("finta col solo read: scaduta dopo l'ultimo byte, riuscita", esito and esito.dati == CONTENUTO, esito)
	verifica("finta col solo read: chiusa", finta.chiusa)

	# 17. Gli argomenti sbagliati sollevano.
	for nome, argomenti in (("fermata di tipo sbagliato", {"fermata": 3}), ("blocco a zero", {"blocco": 0})):
		try:
			scarica(base + "/intero", **argomenti)
			verifica(f"{nome}: solleva", False)
		except (TypeError, ValueError):
			verifica(f"{nome}: solleva", True)

	# 18. Una destinazione che non si scrive: motivo file, e la risposta chiusa.
	esito = scarica(base + "/intero", cartella)
	verifica("destinazione cartella: motivo file", esito.motivo == "file" and isinstance(esito.errore, OSError) and esito.dati is None, esito)

	# 19. Un corpo vuoto dichiarato vuoto e' riuscito.
	esito = scarica(base + "/vuoto")
	verifica("vuoto: riuscito", esito and esito.dati == b"" and esito.dichiarati == 0, esito)

	# 20. _scarica, quella di perform_update, come prima.
	percorso = os.path.join(cartella, "aggiornamento.zip")
	visti.clear()
	preso = GBUtils._scarica(base + "/intero", percorso, lambda a, d: visti.append((a, d)), 5)
	verifica("_scarica: restituisce i byte", preso == len(CONTENUTO) and os.path.getsize(percorso) == preso, preso)
	verifica("_scarica: l'avanzamento a punti con la dimensione", visti and visti[-1] == (len(CONTENUTO), len(CONTENUTO)), visti)
	try:
		GBUtils._scarica(base + "/mancante", os.path.join(cartella, "x.zip"))
		verifica("_scarica: 404 solleva HTTPError", False)
	except urllib.error.HTTPError as e:
		verifica("_scarica: 404 solleva HTTPError", e.code == 404)
	try:
		GBUtils._scarica(base + "/troncato", os.path.join(cartella, "t.zip"))
		verifica("_scarica: troncato solleva OSError", False)
	except OSError as e:
		verifica("_scarica: troncato solleva OSError col messaggio di prima", "download incompleto" in str(e) and "100000" in str(e), str(e))
	verifica("_scarica: senza lunghezza riesce", GBUtils._scarica(base + "/senza_lunghezza", os.path.join(cartella, "s.zip")) == len(CONTENUTO))


def main():
	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
	server.daemon_threads = True
	filo = threading.Thread(target=server.serve_forever, daemon=True)
	filo.start()
	base = f"http://127.0.0.1:{server.server_address[1]}"
	try:
		with tempfile.TemporaryDirectory() as cartella:
			prove(base, cartella)
	finally:
		server.shutdown()
		server.server_close()
	print(f"Prove {totale}, passate {passate}.")
	return 0 if passate == totale else 1


if __name__ == "__main__":
	sys.exit(main())
