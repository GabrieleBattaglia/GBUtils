"""Banco di prova di grazia_invio e GuardiaInvio di GBwx, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.5, UltraCode).
Nato con la V317 e la issue 66, il 30 novembre 2026.
Non apre finestre: la guardia lavora sul tempo e su IsAutoRepeat, e qui
riceve eventi finti. Le prove sul tasto vero, dentro finestra_mail, stanno
in banco_pub.
Si lancia con
  python banco_guardia_invio.py
e stampa in fondo quante prove sono passate.
"""
import sys
import time

sys.path.insert(0, "E:/git/mine/GBUtils")
import GBwx
from GBwx import GuardiaInvio, grazia_invio

passate = 0
totale = 0


def verifica(nome, condizione, ottenuto=None):
	global passate, totale
	totale += 1
	if condizione:
		passate += 1
		return
	print(f"SBAGLIATA: {nome}" + (f" -> {ottenuto!r}" if ottenuto is not None else ""))


class Tasto:
	"""Un wx.KeyEvent finto, con la sola ripetizione di Windows."""

	def __init__(self, ripetuto=False):
		self.ripetuto = ripetuto

	def IsAutoRepeat(self):
		return self.ripetuto


def main():
	# grazia_invio: un numero sensato, uguale al calcolo privato.
	grazia = grazia_invio()
	verifica("grazia_invio: fra 0,4 e 1,2 secondi", 0.4 <= grazia <= 1.2, grazia)
	verifica("grazia_invio: uguale a _grazia_invio", grazia == GBwx._grazia_invio(), grazia)
	verifica("la guardia di serie prende grazia_invio", GuardiaInvio().grazia == grazia)

	# Il banco che sostituisce _grazia_invio vale anche per le due pubbliche.
	vera = GBwx._grazia_invio
	GBwx._grazia_invio = lambda: 0.123
	try:
		verifica("_grazia_invio sostituita: grazia_invio la segue", grazia_invio() == 0.123)
		verifica("_grazia_invio sostituita: la guardia la segue", GuardiaInvio().grazia == 0.123)
	finally:
		GBwx._grazia_invio = vera

	# Il tempo dalla nascita e fra un Invio e l'altro.
	guardia = GuardiaInvio(0.2)
	verifica("Invio appena nata: non vale", guardia.vale(Tasto()) is False)
	time.sleep(0.25)
	verifica("Invio dopo la grazia: vale", guardia.vale(Tasto()) is True)
	verifica("Invio subito dopo: non vale", guardia.vale(Tasto()) is False)
	# Tenuto giu' come lo manda NVDA: pressioni nuove ogni decimo di
	# secondo, per sette decimi; ognuna sposta la grazia.
	valse = []
	for _volta in range(7):
		time.sleep(0.1)
		valse.append(guardia.vale(Tasto()))
	verifica("tenuto giu', pressioni ravvicinate: nessuna vale", valse == [False] * 7, valse)
	time.sleep(0.25)
	verifica("lasciato e ripremuto: vale", guardia.vale(Tasto()) is True)

	# La ripetizione segnata da Windows non vale mai.
	time.sleep(0.25)
	verifica("IsAutoRepeat dopo la grazia: non vale", guardia.vale(Tasto(ripetuto=True)) is False)
	time.sleep(0.25)
	verifica("senza evento conta solo il tempo", guardia.vale() is True)

	# riparti fa ricominciare la grazia.
	time.sleep(0.25)
	guardia.riparti()
	verifica("dopo riparti: il primo Invio non vale", guardia.vale(Tasto()) is False)

	# Grazia zero: vale ogni Invio che non sia una ripetizione.
	guardia = GuardiaInvio(0)
	verifica("grazia zero: vale subito", guardia.vale(Tasto()) is True and guardia.vale(Tasto()) is True)
	verifica("grazia zero: la ripetizione no", guardia.vale(Tasto(ripetuto=True)) is False)
	print(f"Prove {totale}, passate {passate}.")
	return 0 if passate == totale else 1


if __name__ == "__main__":
	sys.exit(main())
