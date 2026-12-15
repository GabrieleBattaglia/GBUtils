"""Banco di prova dell'ordine per frequenza di menu, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.5, modalita' auto).
Nato con la V5.4.0 di menu, il 15 dicembre 2026, per la issue 76.
I tasti arrivano da sorgente_dei_tasti e le scelte da sorgente_delle_scelte,
con l'uscita catturata: niente console. Controlla l'ordine, il conteggio sul
posto, l'invecchiamento a 0,97, la pulizia sotto 0,05, cio' che non conta, le
chiavi che non sono testo e i valori rovinati, e alla fine i numeri promessi
nella docstring: dimezzamento, tetto, cambio di abitudine e pulizia.
Si lancia con
  python banco_frequenze.py
e stampa in fondo quante prove sono passate.
"""
import contextlib
import io
import json
import sys

import GBUtils
from GBUtils import menu, sorgente_dei_tasti, sorgente_delle_scelte

risultati = []
TRE = {"alfa": "Primo", "beta": "Secondo", "gamma": "Terzo"}


def prova(nome, ottenuto, atteso):
	esito = ottenuto == atteso
	risultati.append(esito)
	print(f"{'ok' if esito else 'NO'} {nome}: {ottenuto!r}" + ("" if esito else f", atteso {atteso!r}"))


class Tasti:
	def __init__(self, *tasti):
		self.tasti = list(tasti)

	def __call__(self, _attesa):
		if not self.tasti:
			raise EOFError("tasti finiti")
		return self.tasti.pop(0)


def con_tasti(tasti, *argomenti, **opzioni):
	"""Chiama menu con i tasti dati e l'uscita catturata; restituisce la
	scelta e cio' che e' stato stampato."""
	sorgente_dei_tasti(Tasti(*tasti))
	uscita = io.StringIO()
	try:
		with contextlib.redirect_stdout(uscita):
			valore = menu(*argomenti, **opzioni)
	finally:
		sorgente_dei_tasti(None)
	return valore, uscita.getvalue()


def elenco(*argomenti, **opzioni):
	"""Le righe dell'elenco che show_only stampa, senza il conteggio."""
	return con_tasti([], *argomenti, show_only=True, **opzioni)[1].splitlines()[:-1]


def main():
	# L'ordine.
	vuoti = {}
	prova("contatori vuoti: l'ordine alfabetico", elenco(TRE, ordered=vuoti), ["alfa: Primo", "beta: Secondo", "gamma: Terzo"])
	prova("show_only non conta", vuoti, {})
	contatori = {"gamma": 5, "beta": 1}
	prova("dal punteggio piu' alto, poi le voci senza", elenco(TRE, ordered=contatori), ["gamma: Terzo", "beta: Secondo", "alfa: Primo"])
	prova("a parita' l'ordine alfabetico, maiuscole comprese", elenco({"b": "", "a": "", "C": "", "M9": "", "m9": ""}, ordered={"C": 2, "b": 2}),
		["b", "C", "a", "M9", "m9"])
	prova("la chiave 3 e il testo 3 sono la stessa voce", elenco({3: "tre", 1: "uno", 2: "due"}, numbered=True, ordered={"3": 1, "2": 0.5}),
		["1. tre", "2. due", "3. uno"])
	prova("ordered falso resta l'ordine del dizionario", elenco({"b": "", "a": ""}, ordered=False), ["b", "a"])
	prova("ordered vero resta alfabetico", elenco({"b": "", "a": ""}, ordered=True), ["a", "b"])
	# Il conteggio sul posto.
	contatori = {}
	stesso = contatori
	valore, _ = con_tasti(["b"], TRE, ordered=contatori)
	prova("b sceglie beta", valore, "beta")
	prova("e la conta", contatori, {"beta": 1.0})
	prova("nello stesso dizionario", stesso is contatori, True)
	contatori = {"gamma": 5.0, "beta": 1.0}
	con_tasti(["a"], TRE, ordered=contatori)
	prova("gli altri invecchiano di 0,97", contatori, {"gamma": 4.85, "alfa": 1.0, "beta": 0.97})
	prova("e il dizionario va dal piu' usato", list(contatori), ["gamma", "alfa", "beta"])
	contatori = {"10": 5.0}
	valore, _ = con_tasti(["1", "\r"], {"10": "", "100": ""}, ordered=contatori)
	prova("Invio sul nome intero sceglie e conta", (valore, contatori), ("10", {"10": 5.85}))
	prova("il dizionario passa dal JSON", json.loads(json.dumps(contatori)), contatori)
	# Cio' che non conta.
	contatori = {"gamma": 5.0}
	prova("Esc non conta", (con_tasti(["\x1b"], TRE, ordered=contatori)[0], contatori), (None, {"gamma": 5.0}))
	prova("Invio a vuoto non conta", (con_tasti(["\r"], TRE, ordered=contatori, empty_enter="vuoto")[0], contatori), ("vuoto", {"gamma": 5.0}))
	prova("una voce sola non conta", (con_tasti([], {"solo": ""}, ordered=contatori)[0], contatori), ("solo", {"gamma": 5.0}))
	prova("il dizionario vuoto non conta", (con_tasti([], {}, ordered=contatori)[0], contatori), (None, {"gamma": 5.0}))
	# Numerato.
	contatori = {"gamma": 2.0}
	valore, stampato = con_tasti(["1"], TRE, numbered=True, ordered=contatori)
	prova("numerato, il numero 1 e' la voce piu' usata", "1. Terzo" in stampato, True)
	prova("e restituisce la chiave vera, contata", (valore, contatori), ("gamma", {"gamma": 2.94}))
	contatori = {"10": 3}
	valore, _ = con_tasti(["1"], {100: "cento", 2: "due", 10: "dieci"}, numbered=True, ordered=contatori)
	prova("chiavi numeriche: si conta il testo della chiave", (valore, contatori), (10, {"10": 3.91}))
	# Valori rovinati: valgono zero ed escono, senza fermare menu.
	contatori = {"beta": "x", "gamma": float("nan"), "alfa": -2, "delta": 0.04, "eta": None, "zeta": float("inf")}
	prova("i valori rovinati valgono zero", elenco(TRE, ordered=contatori), ["alfa: Primo", "beta: Secondo", "gamma: Terzo"])
	con_tasti(["b"], TRE, ordered=contatori)
	prova("e alla prima scelta escono", contatori, {"beta": 1.0})
	contatori = {3: 1.0, "3": 1.0}
	con_tasti(["1"], {3: "tre", 4: "quattro"}, numbered=True, ordered=contatori)
	prova("3 e il testo 3 si sommano", contatori, {"3": 2.94})
	# La sorgente delle scelte.
	risposte = []
	def sorgente(_tipo, voci, _prompt, _vuoto):
		risposte.append([k for k, _d in voci])
		return risposte_da_dare.pop(0)
	precedente = sorgente_delle_scelte(sorgente)
	try:
		contatori = {"gamma": 1.0}
		risposte_da_dare = ["beta"]
		uscita = io.StringIO()
		with contextlib.redirect_stdout(uscita):
			valore = menu(TRE, ordered=contatori, empty_enter="vuoto")
		prova("la sorgente riceve le voci in ordine di frequenza", risposte[-1], ["gamma", "alfa", "beta"])
		prova("e la sua scelta conta", (valore, contatori), ("beta", {"beta": 1.0, "gamma": 0.97}))
		for risposta in (None, "vuoto", "inesistente", ["lista"]):
			risposte_da_dare = [risposta]
			contatori = {"gamma": 1.0}
			with contextlib.redirect_stdout(io.StringIO()):
				valore = menu(TRE, ordered=contatori, empty_enter="vuoto")
			prova(f"dalla sorgente {risposta!r} torna com'e' e non conta", (valore, contatori), (risposta, {"gamma": 1.0}))
	finally:
		sorgente_delle_scelte(precedente)
	# I numeri promessi nella docstring.
	conta = GBUtils._conta_la_scelta
	contatori = {}
	for _ in range(300):
		conta(contatori, "a")
	prova("una voce usata sempre si ferma intorno a 33", round(contatori["a"]), 33)
	for scelte in range(1, 60):
		conta(contatori, "b")
		if contatori["b"] > contatori["a"]:
			break
	prova("il cambio di abitudine si compie in circa 23 scelte", scelte, 23)
	contatori = {"vecchia": 1.0}
	for scelte in range(1, 200):
		conta(contatori, "nuova")
		if "vecchia" not in contatori:
			break
	prova("una voce usata una volta sparisce dopo circa 100 scelte", 95 <= scelte <= 105, True)
	contatori = {"vecchia": 33.333}
	for scelte in range(1, 400):
		conta(contatori, "nuova")
		if "vecchia" not in contatori:
			break
	prova("una voce al tetto sparisce dopo circa 210 scelte", 200 <= scelte <= 220, True)
	contatori = {f"voce{i}": 1.0 for i in range(500)}
	for _ in range(150):
		conta(contatori, "unica")
	prova("il dizionario non cresce: restano le voci vive", list(contatori), ["unica"])
	passate = sum(risultati)
	print(f"Prove passate: {passate} di {len(risultati)}.")
	return 0 if passate == len(risultati) else 1


if __name__ == "__main__":
	sys.exit(main())
