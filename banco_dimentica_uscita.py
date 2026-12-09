"""Banco di prova di Acusticator.dimentica_uscita, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.5, UltraCode).
Nato il 9 dicembre 2026 con la V331 e la issue 74.
Le prove di partenza non aprono la scheda audio: il mixer condiviso riceve
una scelta finta e un chiudi finto che conta le chiamate. Con
  python banco_dimentica_uscita.py --scheda-vera
si aggiunge una prova sulla scheda vera, che suona soltanto zeri: non si
sente niente, e il volume generale non si tocca.
Stampa in fondo quante prove sono passate.
"""
import sys
import threading
import time

import GBUtils

totale = passate = 0

def prova(titolo, condizione, visto=""):
	global totale, passate
	totale += 1
	if condizione:
		passate += 1
	else:
		print(f"SBAGLIATA: {titolo} -> {visto}")


def prove_senza_scheda():
	acu = GBUtils.Acusticator
	mixer = GBUtils._mixer_condiviso()
	vero_chiudi = mixer.chiudi
	chiusure = []
	mixer.chiudi = lambda *_a, **_k: chiusure.append(1)
	prima = (mixer._device, mixer._nome_api)
	try:
		# Una scelta fatta si dimentica, e lo stream si chiude.
		mixer._device, mixer._nome_api = 7, "Windows WASAPI"
		esito = acu.dimentica_uscita()
		prova("dimentica: dispositivo a None", mixer._device is None, mixer._device)
		prova("dimentica: interfaccia a None", mixer._nome_api is None, mixer._nome_api)
		prova("dimentica: chiude lo stream una volta", len(chiusure) == 1, chiusure)
		prova("dimentica: restituisce le impostazioni, uscita a None",
			  esito.get("device") is None and esito.get("interfaccia") is None and "volume" in esito, esito)
		prova("dimentica: le stesse chiavi di setup", set(esito) == set(acu.setup()), sorted(esito))
		# Senza una scelta non c'e' niente da chiudere.
		chiusure.clear()
		acu.dimentica_uscita()
		prova("senza scelta: non chiude niente", chiusure == [], chiusure)
		# Basta una delle due meta' per dire che una scelta c'era.
		mixer._device, mixer._nome_api = None, "MME"
		acu.dimentica_uscita()
		prova("solo l'interfaccia: si dimentica anche quella",
			  mixer._nome_api is None and len(chiusure) == 1, (mixer._nome_api, chiusure))
		# setup senza device continua a lasciare l'uscita com'e'.
		mixer._device, mixer._nome_api = 3, "MME"
		chiusure.clear()
		acu.setup(volume=mixer._volume)
		prova("setup con device None: l'uscita resta", (mixer._device, mixer._nome_api) == (3, "MME"),
			  (mixer._device, mixer._nome_api))
		prova("setup con device None: niente chiusura", chiusure == [], chiusure)
		# I due valori cambiano sotto il lucchetto delle aperture: chi lo tiene
		# vede ancora la scelta vecchia, intera.
		mixer._device, mixer._nome_api = 5, "Windows WASAPI"
		fatto = threading.Event()
		with mixer._avvio:
			filo = threading.Thread(target=lambda: (acu.dimentica_uscita(), fatto.set()), daemon=True)
			filo.start()
			time.sleep(0.2)
			prova("lucchetto: aspetta chi apre lo stream",
				  not fatto.is_set() and (mixer._device, mixer._nome_api) == (5, "Windows WASAPI"),
				  (fatto.is_set(), mixer._device, mixer._nome_api))
		filo.join(5)
		prova("lucchetto: poi dimentica", fatto.is_set() and mixer._device is None and mixer._nome_api is None,
			  (fatto.is_set(), mixer._device, mixer._nome_api))
	finally:
		mixer.chiudi = vero_chiudi
		mixer._device, mixer._nome_api = prima


def prova_con_la_scheda():
	import numpy as np
	acu = GBUtils.Acusticator
	mixer = GBUtils._mixer_condiviso()
	zeri = np.zeros((4410, 2), dtype=np.float32)
	acu.riproduci(zeri, sync=True)
	scelta = (mixer._device, mixer._nome_api)
	prova("scheda vera: la prima apertura sceglie", scelta != (None, None), scelta)
	esito = acu.dimentica_uscita()
	prova("scheda vera: dimenticata e chiusa",
		  esito["device"] is None and esito["interfaccia"] is None and not acu.stato()["stream_aperto"], esito)
	riuscito = acu.riproduci(zeri, sync=True)
	prova("scheda vera: alla prossima apertura sceglie di nuovo",
		  riuscito and (mixer._device, mixer._nome_api) == scelta, (riuscito, mixer._device, mixer._nome_api, scelta))
	acu.close()


def main():
	prove_senza_scheda()
	if "--scheda-vera" in sys.argv:
		prova_con_la_scheda()
	print(f"Prove {totale}, passate {passate}.")
	return 0 if passate == totale else 1


if __name__ == "__main__":
	sys.exit(main())
