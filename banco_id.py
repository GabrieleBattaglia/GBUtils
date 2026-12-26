"""Banco di prova degli id dei preset, di Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, modalita' auto).
Nato il 26 dicembre 2026, con Acusticator 8.11.0 e Acu_Maker 1.15.0.
Niente di questo suona, e la collezione vera si legge soltanto: si scrive su
copie in una cartella temporanea.
Le domande sono tre. Ogni preset ha un id solo suo, che non cambia e non si
riusa, qualunque cosa faccia chi scrive? I metodi di Acusticator accettano un
id o un elenco dove accettavano un nome, e con i nomi fanno cio' che facevano?
E Acu_Maker mostra gli id e li cerca?
Si lancia con
  python banco_id.py
e dura pochi secondi. Stampa in fondo quante prove sono passate.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile

import Acu_Maker as am
import numpy as np

import GBUtils

VERA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Acu_Collection.json")
totale = passate = 0

def prova(titolo, condizione, visto=""):
	global totale, passate
	totale += 1
	if condizione:
		passate += 1
		print(f"{titolo}: ok")
	else:
		print(f"{titolo}: FALLITA {visto}")

def leggi(percorso):
	with open(percorso, encoding="utf-8") as f:
		return json.load(f)

def impronta(percorso):
	with open(percorso, "rb") as f:
		return hashlib.sha256(f.read()).hexdigest()

def zitto(funzione, *argomenti, **chiavi):
	uscita = io.StringIO()
	with contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(uscita):
		risultato = funzione(*argomenti, **chiavi)
	return risultato, uscita.getvalue()

def numeri(dati):
	return {n: v.get("id") for n, v in dati.items()}

def nuovo(nota="c4"):
	return {"descrizione": "prova", "score": [[nota, 0.123, 0, 0.0]], "kind": 1, "adsr": [1, 0, 100, 1]}

print("Banco degli id dei preset. Nessun suono, la collezione vera non si tocca.")
PRIMA = impronta(VERA)
collezione = leggi(VERA)

# 1. La collezione vera.
suoi = list(numeri(collezione).values())
prova("ogni preset ha un id intero, da 1 in su", all(type(i) is int and i > 0 for i in suoi))
prova("e nessun id e' doppio", len(set(suoi)) == len(suoi))
prova("l'id e' il primo campo", all(next(iter(v)) == "id" for v in collezione.values()))

with tempfile.TemporaryDirectory() as cartella:
	copia = os.path.join(cartella, "Acu_Collection.json")
	shutil.copyfile(VERA, copia)
	# Un Acusticator che ha la copia come collezione condivisa.
	A = GBUtils._Acusticator()
	A._percorso_hub = lambda: copia
	suonati = []
	A.riproduci = lambda buffer, fs=None, sync=False: suonati.append((buffer, fs, sync)) or True
	n1, n2, n3 = list(collezione)[10:13]
	i1, i2, i3 = (collezione[n]["id"] for n in (n1, n2, n3))
	alto = GBUtils._foto_id(collezione)[1]

	# 2. Gli id quando si scrive.
	zitto(A.aggiorna, lambda dati: None)
	prova("riscritta com'era, la collezione e' identica al byte", impronta(copia) == PRIMA)
	zitto(A.save, "banco_a", ["c4", 0.1, 0, 0.5], descrizione="prova")
	prova("un preset nuovo riceve il successivo", A.id("banco_a") == alto + 1, A.id("banco_a"))
	zitto(A.aggiorna, lambda dati: dati.update(banco_b=nuovo()))
	prova("anche aggiunto con aggiorna", A.id("banco_b") == alto + 2)
	zitto(A.aggiorna, lambda dati: dati.update({n1: nuovo("d4")}))
	prova("un preset riscritto da capo senza id ritrova il suo", A.id(n1) == i1)
	def copia_dentro(dati):
		dati["aaa"] = dati[n2]
		voci = {"aaa": dati.pop("aaa"), **dati}
		dati.clear()
		dati.update(voci)
	zitto(A.aggiorna, copia_dentro)
	prova("di una copia, anche messa prima, e' la copia a cambiare id", A.id(n2) == i2 and A.id("aaa") == alto + 3)
	zitto(A.aggiorna, lambda dati: dati.pop("aaa") and None)
	prova("l'id piu' alto eliminato si ricorda in un campo solo", [n for n, v in leggi(copia).items() if "ultimo_id" in v] == ["banco_b"])
	zitto(A.aggiorna, lambda dati: dati.pop("banco_b") and None)
	zitto(A.aggiorna, lambda dati: dati.pop("banco_a") and None)
	zitto(A.save, "banco_c", ["c4", 0.1, 0, 0.5], descrizione="prova")
	prova("e non si riusa, nemmeno eliminandone tre", A.id("banco_c") == alto + 4, A.id("banco_c"))
	prova("poi il campo sparisce", not any("ultimo_id" in v for v in leggi(copia).values()))
	prova("gli altri id sono quelli di prima", all(leggi(copia)[n]["id"] == i for n, i in numeri(collezione).items()))
	doppi = {"x": {"id": 5, **nuovo()}, "y": {"id": 5, **nuovo("e4")}, "z": nuovo("f4"), "w": {"id": "7", **nuovo("g4")}}
	quanti = GBUtils._metti_id(doppi)
	prova("dopo un'unione di git il doppio resta al primo, e gli altri ne ricevono uno", numeri(doppi) == {"x": 5, "y": 6, "z": 7, "w": 8} and quanti == 3, numeri(doppi))
	prova("e rifarlo non cambia niente", GBUtils._metti_id(doppi) == 0)
	progetto = os.path.join(cartella, "sounds.json")
	zitto(A.save, "locale", ["c4", 0.1, 0, 0.5], descrizione="prova", percorso=progetto)
	prova("la collezione di un progetto non riceve id", "id" not in leggi(progetto)["locale"])

	# 3. I metodi con un id e con un elenco.
	shutil.copyfile(VERA, copia)
	A.reload()
	prova("id e nome si corrispondono", A.id(n1) == i1 and A.nome(i1) == n1 and A.nome(A.id([n1, n2])) == [n1, n2])
	prova("cio' che non c'e' da' None", A.id("non_c_e") is None and A.nome(10 ** 6) is None and A.nome(0) is None)
	prova("preset con l'id e' come con il nome", A.preset(i1, volume=0.8, pan=0.3) == A.preset(n1, volume=0.8, pan=0.3))
	prova("con un elenco e' la lista delle terne", A.preset([i1, n2]) == [A.preset(n1), A.preset(n2)])
	esito_nome, esito_id = A.play(n1), A.play(i1)
	prova("play con l'id suona gli stessi campioni", esito_nome and esito_id and np.array_equal(suonati[0][0], suonati[1][0]))
	suonati.clear()
	esito, testo = zitto(A.play, [i1, 10 ** 6, n2, i3], sync=True)
	attesi = [GBUtils._sintetizza(*A.preset(n)) for n in (n1, n2, n3)]
	prova("play con un elenco li suona in sequenza, una volta sola, e salta chi non c'e'",
		  esito is True and len(suonati) == 1 and suonati[0][2] is True and np.array_equal(suonati[0][0], np.concatenate(attesi)) and "1000000" in testo, testo)
	suonati.clear()
	prova("play di un id che non c'e', o di un elenco vuoto, e' falso e tace", zitto(A.play, 10 ** 6)[0] is False and A.play([]) is False and suonati == [])
	prova("un testo di cifre resta un nome", zitto(A.play, str(i1))[0] is False)
	prova("descrizione con id ed elenco", A.descrizione(i1) == collezione[n1]["descrizione"] and A.descrizione([i1, i2]) == [collezione[n]["descrizione"] for n in (n1, n2)])
	prova("usato_da con id ed elenco", A.usato_da(i1) == A.usato_da(n1) and A.usato_da([i1, i2]) == [A.usato_da(n1), A.usato_da(n2)])
	prova("list con un id e con un elenco", A.list(i1) == [n1] and A.list([i1, n2, 10 ** 6]) == sorted([n1, n2]))
	prova("list con un testo e senza filtro come prima", A.list("jingle") == sorted(n for n in A.list() if n in A.list("jingle")) and len(A.list()) == len(collezione) and A.list([]) == [])
	prova("firma con un id e con un elenco misto", zitto(A.firma, i1, "banco")[0] == 1 and zitto(A.firma, [i1, i2, n3], "banco")[0] == 2)
	prova("togli e cambia firma con gli id", zitto(A.togli_firma, [i1], "banco")[0] == 1 and zitto(A.cambia_firma, "banco", "banco2", [i2])[0] == 1
		  and "banco2" in A.usato_da(n2) and "banco" in A.usato_da(n3))
	esito, testo = zitto(A.firma, 10 ** 6, "banco")
	prova("firmare un id che non c'e' avvisa e non scrive", esito == 0 and "sconosciuto" in testo)
	prova("save con un id sostituisce quel preset", A.save(i1, ["e4", 0.1, 0, 0.5], descrizione="rifatto") and A.descrizione(n1) == "rifatto" and A.id(n1) == i1)
	prima = impronta(copia)
	prova("save con un id che non c'e' rifiuta", zitto(A.save, 10 ** 6, ["e4", 0.1, 0, 0.5], descrizione="x")[0] is False and impronta(copia) == prima)
	# Con una collezione di progetto davanti, che ha un preset omonimo.
	zitto(A.save, n2, ["c4", 0.1, 0, 0.5], descrizione="omonimo", percorso=progetto)
	zitto(A.collezione, progetto)
	prova("con la collezione di un progetto il nome da' il suo, l'id il condiviso", A.descrizione(n2) == "omonimo" and A.descrizione(i2) == collezione[n2]["descrizione"])
	prova("e una firma per id va alla condivisa", zitto(A.firma, [i2], "banco3")[0] == 1 and "banco3" in leggi(copia)[n2]["usato_da"])

	# 4. Acu_Maker.
	shutil.copyfile(VERA, copia)
	am.Acusticator = A
	coll = am.Collezione(copia)
	zitto(coll.apri)
	prova("aprire una collezione in ordine non la riscrive", impronta(copia) == PRIMA)
	prova("la ricerca con il cancelletto trova quel preset solo", list(am.cerca(coll.dati, f"#{i1}")) == [n1])
	prova("il numero da solo lo trova assieme agli altri", n1 in am.cerca(coll.dati, str(i1)))
	prova("e si combina con le altre parole", am.cerca(coll.dati, f"#{i1} parola_che_non_c_e") == {})
	prova("la descrizione mostrata comincia con l'id", am.descrizione_mostrata(coll.dati[n1]).startswith(f"ID {i1}. "))
	am.input = lambda prompt="": "s"
	GBUtils.input = lambda prompt="": "banco_rinominato"
	zitto(am.rinomina, coll, n1)
	prova("la rinomina conserva l'id", leggi(copia).get("banco_rinominato", {}).get("id") == i1)
	stato = am.EditorState(coll.dati[n2])
	stato.preset["score"][0][1] = 0.777
	stato.modified = True
	am.menu = lambda *argomenti, **chiavi: "2"
	GBUtils.input = lambda prompt="", righe=["banco_salva_come", ""]: righe.pop(0) if righe else ""
	_, testo = zitto(am.salva_preset, coll, n2, stato, False)
	prova("Salva come da' un id nuovo e lo dice", leggi(copia)["banco_salva_come"]["id"] == alto + 1 and leggi(copia)[n2]["id"] == i2 and f"ID {alto + 1}" in testo, testo)
	prompt, tasti = [], ["/", "/", "\x1b"]
	am.key = lambda testo="", **chiavi: prompt.append(testo) or tasti.pop(0)
	am.input = lambda testo="", righe=[f"#{i3}", "#1000000"]: righe.pop(0)
	A.stop = lambda: 0
	_, testo = zitto(am.player, coll)
	prova("nel player / con il cancelletto porta all'id, e il prompt lo dice", prompt[1].endswith(f" {n3}, ID {i3}\r") and "Nessun preset con quell'ID." in testo, prompt)
	guasta = leggi(VERA)
	del guasta[n1]["id"]
	guasta[n3]["id"] = i2
	with open(copia, "w", encoding="utf-8") as f:
		json.dump(guasta, f)
	_, testo = zitto(coll.apri)
	dati = leggi(copia)
	prova("aprendo, Acu_Maker ripara gli id mancanti e doppi, e lo dice", "ricevuto un id: 2." in testo and len(set(numeri(dati).values())) == len(dati) and dati[n2]["id"] == i2, testo)

prova("la collezione vera non e' stata toccata", impronta(VERA) == PRIMA)
print(f"Prove {totale}, passate {passate}.")
sys.exit(0 if passate == totale else 1)
