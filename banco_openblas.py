"""Banco di prova del filo solo di OpenBLAS, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Fable 5.2).
Nato il 10 dicembre 2026 con la V332 e la issue 75.
GBUtils, quando si importa, mette OPENBLAS_NUM_THREADS a 1 se nessuno l'ha
gia' impostata: numpy e scipy, caricati dopo, non impegnano piu' un buffer
per ogni filo del processore. Le domande sono quattro. La variabile c'e'
dopo l'import? La scelta di chi l'aveva gia' impostata resta? Importare
GBUtils continua a non caricare numpy, senza di che la riga arriverebbe
tardi? E la memoria impegnata scende davvero?
Ogni prova gira in un processo figlio, perche' la variabile conta soltanto
al primo caricamento di numpy nel processo. Non apre la scheda audio e non
suona niente.
Si lancia con
  python banco_openblas.py
e dura qualche secondo. Stampa le misure e in fondo quante prove sono passate.
"""
import json
import os
import subprocess
import sys

VARIABILE = "OPENBLAS_NUM_THREADS"
totale = passate = 0


def prova(titolo, condizione, visto=""):
	global totale, passate
	totale += 1
	if condizione:
		passate += 1
	else:
		print(f"SBAGLIATA: {titolo} -> {visto}")


def impegnata():
	"""I megabyte di memoria privata impegnata del processo, da GetProcessMemoryInfo."""
	import ctypes
	import ctypes.wintypes as wt

	class Contatori(ctypes.Structure):
		_fields_ = (("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
					("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
					("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
					("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
					("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
					("PrivateUsage", ctypes.c_size_t))
	contatori = Contatori()
	contatori.cb = ctypes.sizeof(contatori)
	kernel = ctypes.WinDLL("kernel32")
	kernel.GetCurrentProcess.restype = wt.HANDLE
	psapi = ctypes.WinDLL("psapi")
	psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]
	psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(contatori), contatori.cb)
	return contatori.PrivateUsage / 1048576


def figlio(ordine):
	"""Il lavoro del processo figlio: importa nell'ordine chiesto e stampa,
	in una riga di JSON, la variabile e la memoria dopo ogni passo."""
	esito = {"prima": os.environ.get(VARIABILE)}
	if ordine == "gbutils_prima":
		import GBUtils  # si importa per il suo effetto sull'ambiente
		esito["dopo_gbutils"] = os.environ.get(VARIABILE)
		esito["numpy_caricato_da_gbutils"] = "numpy" in sys.modules or "scipy" in sys.modules
	import numpy  # noqa: F401 - si importa per misurarne il peso
	esito["mb_numpy"] = impegnata()
	from scipy import signal  # noqa: F401 - come sopra
	esito["mb_scipy"] = impegnata()
	if ordine == "numpy_prima":
		import GBUtils  # noqa: F401 - come sopra
		esito["dopo_gbutils"] = os.environ.get(VARIABILE)
	print(json.dumps(esito))
	return 0


def lancia(ordine, valore=None):
	"""Lancia questo stesso file come figlio, con la variabile tolta
	dall'ambiente o messa al valore chiesto, e ne restituisce il JSON."""
	ambiente = {nome: v for nome, v in os.environ.items() if nome.upper() != VARIABILE}
	if valore is not None:
		ambiente[VARIABILE] = valore
	finito = subprocess.run([sys.executable, os.path.abspath(__file__), "--figlio", ordine],
							env=ambiente, capture_output=True, text=True, timeout=180, check=False)
	try:
		return json.loads(finito.stdout.strip().splitlines()[-1])
	except (IndexError, ValueError):
		return {"errore": (finito.stdout + finito.stderr)[-400:]}


def main():
	if "--figlio" in sys.argv:
		return figlio(sys.argv[sys.argv.index("--figlio") + 1])
	fili = os.cpu_count() or 1
	con = lancia("gbutils_prima")
	senza = lancia("numpy_prima")
	scelta = lancia("gbutils_prima", "4")
	prova("i tre figli hanno risposto", not any("errore" in e for e in (con, senza, scelta)), (con, senza, scelta))
	prova("senza la variabile, GBUtils la mette a 1", con.get("prima") is None and con.get("dopo_gbutils") == "1", con)
	prova("importare GBUtils non carica numpy ne' scipy", con.get("numpy_caricato_da_gbutils") is False, con)
	prova("la scelta di chi l'ha gia' impostata resta", scelta.get("dopo_gbutils") == "4", scelta)
	print(f"fili del processore {fili}")
	print(f"GBUtils per prima: numpy {con.get('mb_numpy', 0):.0f} MB,")
	print(f"  con scipy.signal {con.get('mb_scipy', 0):.0f} MB impegnati")
	print(f"numpy per primo: numpy {senza.get('mb_numpy', 0):.0f} MB,")
	print(f"  con scipy.signal {senza.get('mb_scipy', 0):.0f} MB impegnati")
	if fili >= 8:
		# Ogni filo costa una ventina di megabyte per ciascuna delle due copie
		# di OpenBLAS: da otto fili in su la differenza non si confonde con
		# il resto, e si pretende almeno il dimezzamento.
		prova("con GBUtils per prima la memoria impegnata si dimezza almeno",
			  0 < con.get("mb_scipy", 0) < senza.get("mb_scipy", 0) / 2, (con, senza))
	else:
		print("Meno di otto fili: il confronto della memoria non si giudica.")
		prova("con GBUtils per prima la memoria non cresce",
			  0 < con.get("mb_scipy", 0) <= senza.get("mb_scipy", 0) * 1.1, (con, senza))
	print(f"Prove {totale}, passate {passate}.")
	return 0 if passate == totale else 1


if __name__ == "__main__":
	sys.exit(main())
