# P - Project Launcher & Git Manager
# Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode)
# Vive in GBUtils: ne mostra la versione, con la data del suo ultimo commit, e all'avvio si aggiorna da solo.
import concurrent.futures
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime

from GBUtils import VERSION as VERSIONE_GBUTILS
from GBUtils import Acusticator as Ac
from GBUtils import cartella_applicazione, menu

# Forza l'uso di Notepad come editor per Git
os.environ['GIT_EDITOR'] = 'notepad'

AUTORI = "Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode)"
# La riga che precede ogni elenco delle app, nell'ordine dei campi di ciascuna voce
INTESTAZIONE_MENU = "Nome, spiegazione, numero DL."
BASE_DIRECTORY = "e:\\git\\mine"
LOG_DIRECTORY = "e:\\git\\log"
# Il DB delle app sta in docs, che è privato: GBUtils, dove vive p, è pubblico
DB_PATH = os.path.join(BASE_DIRECTORY, "docs", "projects.json")
# Le versioni lette dai progetti restano su ogni macchina, accanto a p e fuori da git:
# nel DB condiviso ogni macchina le riscriverebbe per conto suo, e i pull si fermerebbero
VERSIONI_FILE = "p_versioni.json"
# Repository che non sono un'app: niente voce nel menu e niente promemoria delle release
REPO_SENZA_APP = {"gbutils"}
# Secondi concessi al fetch dell'avvio, perché senza rete p non resti appeso
TEMPO_FETCH_AVVIO = 20
# Con questa opzione p sa di essere appena stato aggiornato e riavviato
OPZIONE_RIAVVIO = "--riavviato"
MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
        "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")
IGNORE_DIRS = {".git", "python", "bin", "data", "pytest", "Others",
               "__pycache__", "venv", ".venv", "node_modules"}
# Messaggi di git e causa in breve, dal più specifico: su questa macchina git parla inglese
ERROR_CAUSES = [
    (("no tracking information", "has no upstream branch"), "ramo non collegato al server"),
    (("unrelated histories",), "storie senza commit in comune"),
    (("(fetch first)", "(non-fast-forward)"), "il server ha commit nuovi, serve il pull"),
    (("would clobber existing tag", "(already exists)"), "un tag locale è diverso da quello sul server"),
    (("you have not concluded your merge", "unmerged files"), "unione precedente non conclusa"),
    (("would be overwritten by merge",), "modifiche locali in conflitto con le novità"),
    (("conflict", "automatic merge failed"), "conflitto da risolvere a mano"),
    (("authentication failed", "permission to", "could not read username", "error: 403"), "accesso negato dal server"),
    (("repository not found", "does not appear to be a git repository"), "repository non trovato sul server"),
    (("could not resolve host", "failed to connect", "timed out", "unable to access", "tempo scaduto"),
     "server non raggiungibile"),
    (("comando non disponibile",), "git non disponibile"),
]

def now():
    """Ora locale, usata per timestamp e durate."""
    return datetime.now()

def run_cmd(args, cwd=None):
    """Esegue un comando catturando l'output in UTF-8, senza sollevare eccezioni."""
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", check=False)
    except OSError as e:
        return subprocess.CompletedProcess(args, 127, "", f"Comando non disponibile: {args[0]} ({e})\n")

def run_cmd_a_tempo(args, cwd, timeout):
    """Come run_cmd, ma con un limite di tempo in secondi.
    L'output passa da file temporanei e non da pipe: git fetch lancia git-remote-https, che terrebbe
    aperte le pipe anche dopo la chiusura di git e farebbe aspettare ben oltre il limite."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            codice = subprocess.run(args, cwd=cwd, stdout=out, stderr=err, check=False, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            codice = None
        except OSError as e:
            return subprocess.CompletedProcess(args, 127, "", f"Comando non disponibile: {args[0]} ({e})\n")
        out.seek(0)
        err.seek(0)
        testo_out = out.read().decode("utf-8", errors="replace")
        testo_err = err.read().decode("utf-8", errors="replace")
    if codice is None:
        return subprocess.CompletedProcess(args, 124, testo_out, testo_err + f"Tempo scaduto dopo {timeout} secondi.\n")
    return subprocess.CompletedProcess(args, codice, testo_out, testo_err)

def git_head(repo_path):
    """Restituisce l'hash del commit corrente, stringa vuota se non disponibile."""
    res = run_cmd(["git", "rev-parse", "HEAD"], cwd=repo_path)
    return res.stdout.strip() if res.returncode == 0 else ""

def ref_hash(repo_path, ref):
    """Restituisce l'hash del commit a cui punta il riferimento, stringa vuota se non esiste."""
    res = run_cmd(["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd=repo_path)
    return res.stdout.strip() if res.returncode == 0 else ""

def is_ancestor(repo_path, older, newer):
    """Vero se il commit older fa parte della storia di newer."""
    return run_cmd(["git", "merge-base", "--is-ancestor", older, newer], cwd=repo_path).returncode == 0

def upstream_ref(repo_path, branch):
    """Restituisce il ramo del server collegato, per esteso e in breve, e se il collegamento esiste.
    Quando manca, indica il ramo omonimo su origin."""
    res = run_cmd(["git", "for-each-ref", "--format=%(upstream) %(upstream:short)", f"refs/heads/{branch}"], cwd=repo_path)
    parts = res.stdout.split()
    if len(parts) == 2:
        return parts[0], parts[1], True
    return f"refs/remotes/origin/{branch}", f"origin/{branch}", False

def history_twins(repo_path, upstream):
    """Conta i commit da pubblicare che hanno già un gemello sul server, con stessa data, autore e titolo.
    filter-repo li conserva, quindi un gemello rivela una storia vecchia unita a quella riscritta."""
    if not ref_hash(repo_path, upstream):
        return 0
    outgoing = run_cmd(["git", "log", "--format=%at %ae %s", f"{upstream}..HEAD"], cwd=repo_path).stdout.splitlines()
    if not outgoing:
        return 0
    published = set(run_cmd(["git", "log", "--format=%at %ae %s", upstream], cwd=repo_path).stdout.splitlines())
    return sum(1 for commit in outgoing if commit in published)

def error_cause(output):
    """Riassume in poche parole la causa di un errore di git; il testo intero resta nel log."""
    text = output.lower()
    for patterns, cause in ERROR_CAUSES:
        if any(p in text for p in patterns):
            return cause
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in lines:
        if line.lower().startswith(("fatal:", "error:")):
            return line
    return lines[-1] if lines else "errore sconosciuto"

def data_ultima_modifica(cartella, nome_file):
    """La data dell'ultimo commit che ha toccato il file, scritta in italiano; vuota se git non la conosce.
    La data del file sul disco non serve: git la riscrive a ogni pull."""
    res = run_cmd(["git", "log", "-1", "--format=%cs", "--", nome_file], cwd=cartella)
    try:
        anno, mese, giorno = (int(parte) for parte in res.stdout.strip().split("-"))
    except ValueError:
        return ""
    return f"{giorno} {MESI[mese - 1]} {anno}"

def aggiorna_se_stesso(repo_path):
    """Porta avanti il repository di p prima di ogni altra cosa, ma solo se basta avanzare.
    Restituisce l'esito e un dettaglio: aggiornato, col numero dei commit arrivati; allineato;
    oppure rimandato, con la causa, e allora ci pensa il pull generale, che sa unire e riallineare."""
    branch = run_cmd(["git", "branch", "--show-current"], cwd=repo_path).stdout.strip()
    if not branch:
        return "rimandato", "nessun ramo attivo"
    upstream, _upstream_short, _linked = upstream_ref(repo_path, branch)
    remote_before = ref_hash(repo_path, upstream)
    fetch = run_cmd_a_tempo(["git", "fetch", "--prune"], repo_path, TEMPO_FETCH_AVVIO)
    if fetch.returncode != 0:
        return "rimandato", error_cause(fetch.stdout + fetch.stderr)
    remote_after = ref_hash(repo_path, upstream)
    if not remote_after:
        return "rimandato", "ramo non presente sul server"
    if remote_before and not is_ancestor(repo_path, remote_before, remote_after):
        return "rimandato", "storia riscritta sul server"
    head = git_head(repo_path)
    if head == remote_after or is_ancestor(repo_path, remote_after, head):
        return "allineato", ""
    if not is_ancestor(repo_path, head, remote_after):
        return "rimandato", "commit locali da unire a quelli del server"
    arrivati = run_cmd(["git", "rev-list", "--count", f"{head}..{remote_after}"], cwd=repo_path).stdout.strip()
    merge = run_cmd(["git", "merge", "--ff-only", "--quiet", remote_after], cwd=repo_path)
    if merge.returncode != 0:
        return "rimandato", error_cause(merge.stdout + merge.stderr)
    return "aggiornato", arrivati

def risultato_avvio(repo_path, aggiornato):
    """Il pull fatto all'avvio, nella forma dei risultati del pull generale, che così lo conta nel report."""
    nome = os.path.basename(repo_path)
    return {"success": True, "updated": aggiornato, "name": nome,
            "log": f"# {now().strftime('%H:%M:%S')}: {nome}, pull all'avvio di P.\n",
            "note": "Aggiornato all'avvio, P riavviato" if aggiornato else "", "cause": "", "rewrite": None}

def riavvia(percorso_script):
    """Avvia il p appena aggiornato e ne aspetta la fine, restituendone il codice d'uscita.
    os.execv su Windows non sostituisce il processo: lo chiude e stacca la console,
    e il prompt si contenderebbe i tasti con il p nuovo."""
    figlio = subprocess.Popen([sys.executable, percorso_script, OPZIONE_RIAVVIO])
    while True:
        try:
            return figlio.wait()
        except KeyboardInterrupt:
            # Ctrl+C arriva a tutti e due i processi: lo gestisce il figlio, il padre continua ad aspettarlo
            continue

def folder_size(path):
    """Restituisce in byte il peso dei file contenuti nella cartella."""
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                continue
    return total

def push_moved_refs(porcelain_output):
    """Riconosce dal formato porcelain se il push ha spostato almeno un riferimento."""
    for line in porcelain_output.splitlines():
        if "\t" not in line:
            continue
        if line[0] in " *+-":
            return True
    return False

def remove_readonly(func, path, _):
    """Toglie l'attributo di sola lettura e riprova la rimozione, utile per le cartelle .git su Windows."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError as e:
        print(f"Impossibile rimuovere {path}: {e}")

def get_local_repos(base_directory):
    """Restituisce la lista dei repository Git di primo livello in base_directory."""
    repos = []
    if not os.path.exists(base_directory):
        return repos
    for item in os.listdir(base_directory):
        item_path = os.path.join(base_directory, item)
        if os.path.isdir(item_path) and os.path.exists(os.path.join(item_path, ".git")):
            repos.append(item)
    return repos

def carica_json(percorso):
    """Legge un file JSON, o restituisce un dizionario vuoto se il file non c'è."""
    if not os.path.exists(percorso):
        return {}
    with open(percorso, "r", encoding="utf-8") as f:
        return json.load(f)

def salva_json(percorso, dati):
    """Scrive il dizionario in ordine alfabetico: due macchine che aggiungono voci diverse
    scrivono in punti diversi del file, e git le unisce senza conflitti."""
    ordinati = {k: dati[k] for k in sorted(dati, key=str.lower)}
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(ordinati, f, indent=4, ensure_ascii=False)
        f.write("\n")

def percorso_versioni():
    """Il file delle versioni di questa macchina, accanto a p."""
    return os.path.join(cartella_applicazione(), VERSIONI_FILE)

def repo_della_voce(nome, voce):
    """Il repository in cui la voce vive e viene lanciata: di solito quello col suo nome,
    altrimenti quello del campo repo, come per Acu_Maker, che sta in GBUtils."""
    return voce.get("repo", nome)

def extract_version(repo_path, script_name):
    """Estrae la versione dando la precedenza alle costanti vere, VERSION, VERSIONE, APP_VERSION o __version__,
    cercate nello script principale e poi nei file di versione; intestazioni e assegnazioni generiche solo come ripiego."""
    pattern_const = re.compile(
        r'(?i)^(?:__version__|app_version|versione?)\s*(?::\s*str\s*)?=\s*[\'"]v?([0-9]+(?:\.[0-9]+)*)'
    )
    pattern_header = re.compile(
        r'(?im)^\s*(?:#|/{2}|;|\*|\"|\')?\s*(?:versione|version|v)[\s:=]+v?([0-9]+(?:\.[0-9]+)+)'
    )
    pattern_assign = re.compile(
        r'(?im)^[ \t]*(?:__|app_)?(?:[a-z_]*version[a-z_]*)(?:__)?\s*(?::\s*str\s*)?=\s*[\'"]v?([0-9]+(?:\.[0-9]+)*)'
    )

    clean_script = script_name.strip('"\'')
    if os.path.isabs(clean_script):
        script_path = clean_script
    else:
        script_path = os.path.join(repo_path, clean_script)

    def scan_file(fpath, max_lines):
        """Restituisce la costante di versione del file e, a parte, il ripiego trovato in intestazione o assegnazioni generiche."""
        if not os.path.isfile(fpath):
            return None, None
        header_hit, generic_hit = None, None
        try:
            # Con errors="ignore" la codifica non fa mai fallire la lettura: basta un tentativo
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                for i, line in enumerate(f):
                    if i > max_lines:
                        break
                    m = pattern_const.match(line)
                    if m:
                        return m.group(1), None
                    if header_hit is None and i < 30:
                        m_hdr = pattern_header.search(line)
                        if m_hdr:
                            header_hit = m_hdr.group(1)
                    if generic_hit is None:
                        m_gen = pattern_assign.search(line)
                        if m_gen:
                            generic_hit = m_gen.group(1)
        except OSError:
            return None, None
        return None, header_hit or generic_hit

    def version_files():
        """Elenca i file in cui cercare: lo script principale, i file noti, poi i file di versione fino a due livelli."""
        yield script_path, 500
        repo_name = os.path.basename(repo_path)
        for rel in ["version.py", "versione.py", os.path.join("src", "version.py"), os.path.join("src", "versione.py"),
                    "_version.py", "__version__.py", os.path.join(f"{repo_name}_modules", "version.py"),
                    os.path.join("src", "__init__.py"), "__init__.py", "pyproject.toml", "setup.cfg",
                    "readme.txt", "README.md"]:
            yield os.path.join(repo_path, rel), 100
        ignore_dirs = {".git", "venv", "__pycache__", "build", "dist", "backup", "tests", "doc", "docs"}
        for root, dirs, files in os.walk(repo_path):
            dirs[:] = [d for d in dirs if d not in ignore_dirs and not d.startswith('.')]
            if os.path.relpath(root, repo_path).count(os.sep) >= 2:
                dirs[:] = []
            for name in ("version.py", "versione.py"):
                if name in files:
                    yield os.path.join(root, name), 100

    fallback = None
    for fpath, max_lines in version_files():
        const, weak = scan_file(fpath, max_lines)
        if const:
            return const
        fallback = fallback or weak
    return fallback

def get_local_tags(repo_path):
    """Restituisce l'insieme dei tag locali del repository."""
    tags = set()
    res_loc = run_cmd(["git", "tag", "-l"], cwd=repo_path)
    if res_loc.returncode == 0:
        for t in res_loc.stdout.splitlines():
            t = t.strip()
            if t:
                tags.add(t)
    return tags

def get_remote_tags(repo_path):
    """Restituisce l'insieme dei tag presenti su origin, con una chiamata di rete."""
    tags = set()
    res_rem = run_cmd(["git", "ls-remote", "--tags", "origin"], cwd=repo_path)
    if res_rem.returncode == 0:
        for line in res_rem.stdout.splitlines():
            line = line.strip()
            if line:
                parts = line.split()
                if len(parts) >= 2:
                    ref = parts[1]
                    if ref.startswith("refs/tags/"):
                        tag_name = ref[len("refs/tags/"):].rstrip("^{}")
                        if tag_name:
                            tags.add(tag_name)
    return tags

def version_has_tag(repo_path, version):
    """Verifica se la versione ha già un tag, interrogando la rete solo se serve."""
    if tag_exists_for_version(version, get_local_tags(repo_path)):
        return True
    return tag_exists_for_version(version, get_remote_tags(repo_path))

def tag_exists_for_version(version, all_tags):
    """Verifica in modo robusto e flessibile se un tag corrisponde alla versione specificata."""
    if not version:
        return False
    v_clean = str(version).strip().lower().lstrip("v")
    v_hyphen = v_clean.replace(".", "-")

    for t in all_tags:
        t_clean = t.strip().lower().lstrip("v")
        # 1. Corrispondenza esatta (es. v2.4.0, V2.4.0, 2.4.0, v90, V90)
        if t_clean == v_clean:
            return True
        # 2. Corrispondenza con trattini (es. v2-4-0, 2-4-0)
        if t_clean == v_hyphen:
            return True
        # 3. Suffissi pre-release o build (es. v0.9.0-beta, v0.9.0_alpha, v0.9.0.1)
        suffissi = (v_clean + "-", v_clean + "_", v_clean + "b",
                    v_clean + "a", v_clean + "rc", v_clean + ".preview")
        if t_clean.startswith(suffissi):
            return True
    return False

def check_github_repos(base_directory):
    """Interroga GitHub per i repository dell'utente usando gh."""
    print("Sincronizzazione con GitHub in corso...", end="", flush=True)
    result = run_cmd(["gh", "repo", "list", "--json", "name,description", "--limit", "1000"])
    if result.returncode != 0:
        print(" Errore! (gh non disponibile o non autenticato)")
        return [], [], {}
    try:
        gh_repos = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(" Errore! (risposta di gh non leggibile)")
        return [], [], {}
    print(" Fatto.")
    gh_repo_names = {r["name"]: (r["description"] if r["description"] else "") for r in gh_repos}

    local_repos = get_local_repos(base_directory)

    local_repos_lower = [r.lower() for r in local_repos]
    gh_repo_names_lower = [r.lower() for r in gh_repo_names]

    missing_locally = [r for r in gh_repo_names if r.lower() not in local_repos_lower]
    missing_remotely = [r for r in local_repos if r.lower() not in gh_repo_names_lower]

    return missing_locally, missing_remotely, gh_repo_names

def allinea_db(projects, base_directory, gh_repo_info, changes):
    """Allinea il DB ai repository presenti e restituisce se l'ha modificato.
    Il DB è condiviso fra le macchine: la voce di un repository che manca soltanto qui resta per le altre,
    e si toglie solo se il repository non c'è nemmeno su GitHub, quando GitHub ha risposto."""
    found_repos = get_local_repos(base_directory)
    found_lower = {r.lower(): r for r in found_repos}
    gh_lower = {r.lower() for r in gh_repo_info}
    modificato = False
    for nome in list(projects):
        voce = projects[nome]
        repo = repo_della_voce(nome, voce)
        locale = found_lower.get(repo.lower())
        if not locale:
            if gh_repo_info and repo.lower() not in gh_lower:
                del projects[nome]
                Ac(["g4", .15, 0, .5, "e4", .15, 0, .5, "c4", .3, 0, .5], sync=True)
                changes.append(f"- Rimosso da DB: {nome}")
                modificato = True
            continue
        if "repo" in voce:
            if voce["repo"] != locale:
                voce["repo"] = locale
                changes.append(f"- Aggiornato case nel DB: {repo} -> {locale}")
                modificato = True
        elif nome != locale:
            projects[locale] = projects.pop(nome)
            changes.append(f"- Aggiornato case nel DB: {nome} -> {locale}")
            modificato = True

    nomi_db = {n.lower() for n in projects}
    for repo in found_repos:
        if repo.lower() in nomi_db or repo.lower() in REPO_SENZA_APP:
            continue
        Ac(["c5", .15, 0, .5, "e5", .15, 0, .5, "g5", .3, 0, .5], sync=True)
        print(f"Nuovo repo: {repo}")
        default_desc = gh_repo_info.get(repo, "")
        desc = input(f"Descrizione [{default_desc}]: ").strip() or default_desc
        script = input(f"Script [Invio per {repo}.py]: ").strip() or f"{repo}.py"
        projects[repo] = {"description": desc, "script": script}
        changes.append(f"- Aggiunto a DB: {repo}")
        modificato = True
    return modificato

def download_count(owner, repo):
    """I download degli allegati di tutte le release del repository, sommati; None se GitHub non risponde o il repository non c'è."""
    res = run_cmd(["gh", "api", f"repos/{owner}/{repo}/releases", "--paginate",
                   "--jq", "[.[].assets[].download_count] | add // 0"])
    if res.returncode != 0:
        return None
    try:
        # Con --paginate arriva un numero per pagina di release
        return sum(int(riga) for riga in res.stdout.split())
    except ValueError:
        return None

def start_download_counts(repos):
    """Avvia la lettura dei download in un thread, senza aspettarla: torna un Future col dizionario repo: download.

    Le richieste a GitHub partono in parallelo mentre p.py fa il resto, così il menu non aspetta.
    I repository di cui il conteggio non si legge restano fuori dal dizionario.
    """
    def lavoro():
        utente = run_cmd(["gh", "api", "user", "--jq", ".login"])
        owner = utente.stdout.strip() if utente.returncode == 0 else ""
        if not owner:
            return {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            conteggi = dict(zip(repos, pool.map(lambda r: download_count(owner, r), repos)))
        return {r: n for r, n in conteggi.items() if n is not None}
    esecutore = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    futuro = esecutore.submit(lavoro)
    esecutore.shutdown(wait=False)
    return futuro

def app_menu(projects, versioni, downloads, base_directory):
    """Le voci del menu: per ogni app versione e spiegazione, e in fondo, dopo una virgola, i download, o ? se non si sanno.
    Restano fuori le app il cui repository non è su questa macchina."""
    voci = {}
    for r in sorted(projects, key=str.lower):
        if not os.path.isdir(os.path.join(base_directory, repo_della_voce(r, projects[r]))):
            continue
        conteggio = downloads.get(r)
        voci[r] = (f"[v{versioni.get(r, '?.?.?')}] {projects[r]['description']}, "
                   f"{conteggio if conteggio is not None else '?'}")
    voci["."] = "Esci"
    return voci

def run_git_pull(job, start_time):
    """Scarica le novità e le unisce, ma si ferma se la storia sul server è stata riscritta."""
    repo_path = job["repo_path"]
    repo_name = os.path.basename(repo_path)
    log_content = [f"# {now().strftime('%H:%M:%S')}: {repo_name}, pulling.\n", "Pull:\n"]
    current_branch = run_cmd(["git", "branch", "--show-current"], cwd=repo_path).stdout.strip()
    head_before = git_head(repo_path)
    notes, cause, rewrite, success = [], "", None, False

    if not current_branch:
        cause = "nessun ramo attivo"
    else:
        upstream, upstream_short, linked = upstream_ref(repo_path, current_branch)
        # Dove stava il ramo sul server prima di scaricare: serve a riconoscere una storia riscritta
        remote_before = ref_hash(repo_path, upstream)
        fetch = run_cmd(["git", "fetch", "--prune"], cwd=repo_path)
        log_content.append(fetch.stdout + fetch.stderr)
        remote_after = ref_hash(repo_path, upstream)
        if fetch.returncode != 0:
            cause = error_cause(fetch.stdout + fetch.stderr)
        elif not remote_after:
            cause = "ramo non presente sul server"
        else:
            if not linked:
                link = run_cmd(["git", "branch", f"--set-upstream-to={upstream_short}", current_branch], cwd=repo_path)
                log_content.append(link.stdout + link.stderr)
                if link.returncode == 0:
                    notes.append(f"Ricollegato a {upstream_short}")
            if remote_before and not is_ancestor(repo_path, remote_before, remote_after):
                # Unire qui riporterebbe la storia vecchia: si decide dopo, fuori dai thread
                local = run_cmd(["git", "log", "--format=%h %s", f"{remote_before}..HEAD"], cwd=repo_path).stdout.splitlines()
                dirty = run_cmd(["git", "status", "--porcelain", "--untracked-files=no"], cwd=repo_path).stdout.splitlines()
                rewrite = {"repo_path": repo_path, "name": repo_name, "upstream": upstream_short,
                           "local": local, "dirty": len(dirty), "stash": bool(ref_hash(repo_path, "refs/stash"))}
                cause = "storia riscritta sul server"
                log_content.append(f"Storia riscritta sul server: {upstream_short} da {remote_before[:7]} a {remote_after[:7]}, "
                                   f"commit locali mai pubblicati: {len(local)}\n")
            else:
                merge = run_cmd(["git", "merge", "--no-edit", upstream_short], cwd=repo_path)
                log_content.append(merge.stdout + merge.stderr)
                success = merge.returncode == 0
                if not success:
                    cause = error_cause(merge.stdout + merge.stderr)
    duration = (now() - start_time).total_seconds()
    # Confronto degli hash: indipendente dalla lingua di git
    was_updated = success and bool(head_before) and git_head(repo_path) != head_before

    pending_branches = []
    branches_proc = run_cmd(["git", "for-each-ref", "--format=%(refname:short) %(upstream:trackshort)", "refs/heads/"], cwd=repo_path)
    for line in branches_proc.stdout.splitlines():
        parts = line.split()
        # trackshort vale < quando il server ha commit nuovi, <> quando ne hanno tutte e due le parti
        if len(parts) == 2 and "<" in parts[1] and parts[0] != current_branch:
            pending_branches.append(parts[0])
    if pending_branches:
        notes.append(f"Attenzione, modifiche remote in sospeso su: {', '.join(pending_branches)}")

    if success:
        log_content.append(f"# Tempo per {repo_name}: {duration:.1f}s\n")
    else:
        log_content.append(f"# ERRORE in {repo_name} dopo {duration:.1f}s\n")
    return {"success": success, "updated": was_updated, "name": repo_name,
            "log": "".join(log_content), "note": ". ".join(notes) if success else "",
            "cause": cause, "rewrite": rewrite}

def realign_rewritten(rewrites):
    """Porta sulla storia nuova i repository riscritti sul server, se non c'è lavoro locale da perdere."""
    for rw in sorted(rewrites, key=lambda r: r["name"].lower()):
        name, path = rw["name"], rw["repo_path"]
        n_local, n_dirty = len(rw["local"]), rw["dirty"]
        if n_local:
            Ac(["a2", .3, 0, .5], sync=True)
            plural = n_local > 1
            print(f"{name}: storia riscritta sul server, ma con {n_local} commit "
                  f"{'locali mai pubblicati' if plural else 'locale mai pubblicato'}:")
            for line in rw["local"][:10]:
                print(f"  {line}")
            if n_local > 10:
                print(f"  e altri {n_local - 10}.")
            print(f"Riallineamento saltato: {'quei commit vanno riportati' if plural else 'quel commit va riportato'} "
                  "a mano sulla storia nuova.")
            continue
        clash = []
        if not n_dirty and not rw["stash"]:
            # File non tracciati che la storia nuova scriverebbe sopra
            untracked = set(run_cmd(["git", "ls-files", "--others"], cwd=path).stdout.splitlines())
            incoming = set(run_cmd(["git", "ls-tree", "-r", "--name-only", rw["upstream"]], cwd=path).stdout.splitlines())
            clash = sorted(untracked & incoming)
        reason = ""
        if n_dirty:
            reason = f"{n_dirty} {'file tracciati hanno' if n_dirty > 1 else 'file tracciato ha'} modifiche non salvate"
        elif rw["stash"]:
            # La pulizia dei reflog cancellerebbe le modifiche accantonate
            reason = "ci sono modifiche accantonate con git stash"
        elif clash:
            others = f" e altri {len(clash) - 5}" if len(clash) > 5 else ""
            reason = f"la storia nuova scriverebbe sopra file non tracciati: {', '.join(clash[:5])}{others}"
        if reason:
            Ac(["a2", .3, 0, .5], sync=True)
            print(f"{name}: storia riscritta sul server, ma {reason}. Riallineamento saltato.")
            continue
        if input(f"{name}: storia riscritta sul server, nessun commit locale da perdere. Riallineo e pulisco? (s/n): ").lower() != "s":
            continue
        git_dir = os.path.join(path, ".git")
        size_before = folder_size(git_dir)
        # reset --mixed e poi checkout: i file che la storia nuova non traccia più restano sul disco
        steps = [["git", "reset", "--mixed", "--quiet", rw["upstream"]],
                 ["git", "checkout", "--", "."],
                 ["git", "fetch", "--force", "--tags"],
                 ["git", "reflog", "expire", "--expire=now", "--all"],
                 ["git", "gc", "--prune=now", "--quiet"]]
        for step in steps:
            res = run_cmd(step, cwd=path)
            if res.returncode != 0:
                Ac(["a2", .3, 0, .5], sync=True)
                print(f"{name}: {' '.join(step[:2])} non riuscito, {error_cause(res.stdout + res.stderr)}.")
                break
        else:
            size_after = folder_size(git_dir)
            Ac(["e5", .08, 0, .3, "b5", .12, 0, .3], sync=True)
            print(f"{name}: riallineato, cartella .git da {size_before / 1048576:.1f} a {size_after / 1048576:.1f} MB.")
            leftover = sorted(get_local_tags(path) - get_remote_tags(path))
            if leftover:
                print(f"  Tag solo locali, che trattengono la storia vecchia: {', '.join(leftover)}.")

def gone_branches(repo_path):
    """Restituisce i rami locali il cui ramo sul server è stato cancellato.
    fetch --prune toglie il riferimento remoto ma lascia il ramo locale, e un push lo ricreerebbe."""
    res = run_cmd(["git", "for-each-ref", "--format=%(refname:short) %(upstream:track)", "refs/heads"], cwd=repo_path)
    return {line.split()[0] for line in res.stdout.splitlines() if line.endswith("[gone]")}

def unique_commits(repo_path, branch):
    """Elenca i commit del ramo che non stanno in nessun altro ramo, locale o del server."""
    # --exclude vuole il nome breve, perché si applica a --branches
    res = run_cmd(["git", "log", "--format=%h %s", f"refs/heads/{branch}", "--not",
                   f"--exclude={branch}", "--branches", "--remotes"], cwd=repo_path)
    return res.stdout.splitlines()

def cartella_del_ramo(repo_path, branch):
    """Restituisce la cartella di lavoro aggiuntiva che tiene aperto il ramo, stringa vuota se non c'è.
    Finché git la ricorda rifiuta di cancellare il ramo, anche se la cartella è sparita dal disco."""
    res = run_cmd(["git", "worktree", "list", "--porcelain"], cwd=repo_path)
    # Il primo blocco è la cartella principale del repository, che non si toglie
    for block in res.stdout.strip().split("\n\n")[1:]:
        lines = block.splitlines()
        if f"branch refs/heads/{branch}" in lines:
            return lines[0].removeprefix("worktree ")
    return ""

def ha_collegamenti(cartella):
    """Vero se dentro la cartella ci sono giunzioni o collegamenti ad altre cartelle:
    cancellandola, si rischierebbe di svuotare quelle a cui puntano."""
    for root, dirs, _files in os.walk(cartella):
        for d in dirs:
            percorso = os.path.join(root, d)
            if os.path.isjunction(percorso) or os.path.islink(percorso):
                return True
    return False

def libera_ramo(repo_path, branch, registro):
    """Toglie la cartella di lavoro che tiene aperto il ramo, se non c'è lavoro da perdere.
    Restituisce vero quando il ramo si può cancellare."""
    cartella = cartella_del_ramo(repo_path, branch)
    if not cartella:
        return True
    if not os.path.exists(os.path.join(cartella, ".git")):
        # La cartella non c'è più, o è stata svuotata: resta soltanto il ricordo che ne ha git
        res = run_cmd(["git", "worktree", "prune"], cwd=repo_path)
        registro.append(f"{branch} era aperto in {cartella}, che non c'è più.\n{res.stdout}{res.stderr}")
        return True
    print(f"{branch} è aperto in un'altra cartella di lavoro: {cartella}")
    registro.append(f"{branch} è aperto in {cartella}\n")
    status = run_cmd(["git", "status", "--porcelain", "--ignored"], cwd=cartella)
    lines = status.stdout.splitlines()
    ignored = [line for line in lines if line.startswith("!!")]
    dirty = [line for line in lines if not line.startswith("!!")]
    reason = ""
    if status.returncode != 0:
        reason = f"non riesco a leggerla, {error_cause(status.stdout + status.stderr)}"
    elif dirty:
        reason = f"contiene {len(dirty)} {'file' if len(dirty) == 1 else 'fra file e cartelle'} con lavoro mai salvato in git"
    elif ha_collegamenti(cartella):
        reason = "contiene collegamenti ad altre cartelle, che si svuoterebbero"
    if reason:
        Ac(["a2", .3, 0, .5], sync=True)
        print(f"Non la tolgo: {reason}.")
        for line in dirty[:5]:
            print(f"  {line[3:]}")
        if len(dirty) > 5:
            print(f"  e altri {len(dirty) - 5}.")
        registro.append(f"Non tolta: {reason}.\n" + "".join(f"  {line}\n" for line in dirty))
        return False
    extra = f", con {len(ignored)} {'elemento ignorato' if len(ignored) == 1 else 'elementi ignorati'} da git" if ignored else ""
    if input(f"Tolgo dal disco quella cartella{extra}? (s/n): ").lower() != "s":
        registro.append("Non tolta, per scelta.\n")
        return False
    res = run_cmd(["git", "worktree", "remove", cartella], cwd=repo_path)
    registro.append(f"git worktree remove, esito {res.returncode}.\n{res.stdout}{res.stderr}")
    if res.returncode != 0:
        Ac(["a2", .3, 0, .5], sync=True)
        print(f"Cartella non tolta del tutto, {error_cause(res.stdout + res.stderr)}.")
    else:
        print("Cartella tolta.")
    # Se un file è occupato git lascia i resti sul disco, ma il ramo può essere già libero
    return not cartella_del_ramo(repo_path, branch)

def offer_gone_cleanup(repo_path, repo_name, current_branch, registro):
    """Propone di cancellare in locale i rami cancellati sul server; restituisce quelli rimasti.
    Il ramo corrente non si può cancellare: ci pensa la conferma prima del push.
    In registro, una lista, mette gli esiti per il log del push."""
    gone = gone_branches(repo_path)
    candidates = sorted(gone - {current_branch})
    if not candidates:
        return gone
    if len(candidates) > 1:
        print(f"{repo_name}: {len(candidates)} rami locali cancellati sul server: {', '.join(candidates)}.")
    else:
        print(f"{repo_name}: il ramo locale {candidates[0]} è cancellato sul server.")
    for b in candidates:
        unique = unique_commits(repo_path, b)
        if unique:
            Ac(["a2", .3, 0, .5], sync=True)
            n = len(unique)
            if n > 1:
                print(f"Attenzione, {b} ha {n} commit che non stanno in nessun altro ramo, e cancellandolo andrebbero persi:")
            else:
                print(f"Attenzione, {b} ha 1 commit che non sta in nessun altro ramo, e cancellandolo andrebbe perso:")
            for line in unique[:5]:
                print(f"  {line}")
            if n > 5:
                print(f"  e altri {n - 5}.")
        question = f"Cancello {'comunque ' if unique else ''}in locale il ramo {b}? (s/n): "
        if input(question).lower() != "s":
            registro.append(f"Ramo {b}, cancellato sul server: lasciato in locale, per scelta.\n")
            continue
        if not libera_ramo(repo_path, b, registro):
            print(f"Il ramo {b} resta.")
            registro.append(f"Ramo {b}, cancellato sul server: resta in locale.\n")
            continue
        last = ref_hash(repo_path, f"refs/heads/{b}")[:7]
        res = run_cmd(["git", "branch", "-D", b], cwd=repo_path)
        registro.append(f"git branch -D {b}, esito {res.returncode}.\n{res.stdout}{res.stderr}")
        if res.returncode == 0:
            gone.discard(b)
            print(f"Ramo {b} cancellato, era al commit {last}.")
        else:
            Ac(["a2", .3, 0, .5], sync=True)
            print(f"{b}: cancellazione non riuscita, {error_cause(res.stdout + res.stderr)}.")
    return gone

def prepare_push_jobs(repo_paths, projects_db):
    """Raccoglie commit e scelte di ramo in sequenza, prima dei push in parallelo."""
    jobs = []
    for repo_path in repo_paths:
        repo_name = os.path.basename(repo_path)
        current_branch = run_cmd(["git", "branch", "--show-current"], cwd=repo_path).stdout.strip()
        upstream, _upstream_short, linked = upstream_ref(repo_path, current_branch)
        twins = history_twins(repo_path, upstream) if current_branch else 0
        if twins:
            Ac(["a2", .3, 0, .5], sync=True)
            print(f"{repo_name}: {twins} commit da pubblicare {'hanno' if twins > 1 else 'ha'} un gemello già sul server, "
                  "con stessa data, autore e titolo.")
            print("È il segno di una storia vecchia unita per sbaglio: push saltato.")
            continue
        commit_log = ""
        has_changes = bool(run_cmd(["git", "status", "--porcelain"], cwd=repo_path).stdout.strip())
        if has_changes:
            run_cmd(["git", "add", "."], cwd=repo_path)
            msg = input(f"{repo_name} ({current_branch}): Messaggio commit (invio per Notepad): ").strip()
            if msg:
                commit = run_cmd(["git", "commit", "-m", msg], cwd=repo_path)
                commit_log = commit.stdout + commit.stderr
            else:
                commit = subprocess.run(["git", "commit"], cwd=repo_path, check=False)
            if commit.returncode != 0:
                Ac(["a2", .3, 0, .5], sync=True)
                print(f"{repo_name}: commit non riuscito, repository saltato.")
                continue

        # autoSetupRemote crea il collegamento al server quando il ramo non ce l'ha
        push_args = ["git", "-c", "push.autoSetupRemote=true", "push", "--porcelain", "--follow-tags"]
        pulizia = []
        gone = offer_gone_cleanup(repo_path, repo_name, current_branch, pulizia)
        commit_log += "".join(pulizia)
        branches = [b.strip() for b in run_cmd(["git", "branch", "--format=%(refname:short)"], cwd=repo_path).stdout.splitlines() if b.strip()]
        # Senza una scelta esplicita il push riguarda il ramo corrente
        implicit = True
        if len(branches) > 1:
            print(f"{repo_name} ha {len(branches)} rami locali:")
            for i, b in enumerate(branches, 1):
                print(f"{i}. {b}{', cancellato sul server' if b in gone else ''}")
            print(f"{len(branches) + 1}. {'Tutti, tranne i cancellati sul server' if gone else 'Tutti'}")
            scelta = input(f"Quale desideri aggiornare sul server? (1-{len(branches) + 1}, invio per corrente): ").strip()
            try:
                if scelta:
                    idx = int(scelta)
                    if idx == len(branches) + 1:
                        implicit = False
                        # Niente --all: ripubblicherebbe anche i rami cancellati sul server.
                        # -u collega ogni ramo, così una cancellazione futura si riconosce
                        alive = [b for b in branches if b not in gone]
                        if not alive:
                            print(f"{repo_name}: tutti i rami sono cancellati sul server, push saltato.")
                            continue
                        push_args.extend(["-u", "origin", *alive])
                    elif 1 <= idx <= len(branches):
                        implicit = False
                        push_args.extend(["-u", "origin", branches[idx - 1]])
            except ValueError:
                print("Scelta non valida, procedo con il ramo corrente.")
        if implicit and current_branch in gone:
            Ac(["a2", .3, 0, .5], sync=True)
            if input(f"{repo_name}: il ramo corrente {current_branch} è cancellato sul server. Lo ripubblico? (s/n): ").lower() != "s":
                print(f"{repo_name}: push saltato. Per cancellare il ramo in locale, passa prima a un altro ramo.")
                continue

        # La versione serve al promemoria delle release; i repository che non sono app non si rilasciano
        v = None
        if repo_name.lower() not in REPO_SENZA_APP:
            script_rel = projects_db.get(repo_name, {}).get("script", f"{repo_name}.py") if projects_db else f"{repo_name}.py"
            v = extract_version(repo_path, script_rel)

        jobs.append({"repo_path": repo_path, "has_changes": has_changes, "branch": current_branch, "linked": linked,
                     "push_args": push_args, "version": v, "commit_log": commit_log})
    return jobs

def run_git_push(job, start_time):
    """Esegue il push già preparato; non chiede nulla e può girare nei thread."""
    repo_path = job["repo_path"]
    repo_name = os.path.basename(repo_path)
    log_content = [f"# {now().strftime('%H:%M:%S')}: {repo_name}, pushing.\n", job["commit_log"]]

    git_push = run_cmd(job["push_args"], cwd=repo_path)
    duration = (now() - start_time).total_seconds()
    log_content.append(git_push.stdout + git_push.stderr)
    success = git_push.returncode == 0
    was_updated = success and (job["has_changes"] or push_moved_refs(git_push.stdout))

    note = ""
    if success and job["branch"] and not job["linked"]:
        _upstream, upstream_short, linked_now = upstream_ref(repo_path, job["branch"])
        if linked_now:
            note = f"Collegato a {upstream_short}"

    # Versione spinta che non ha ancora un tag: finisce nel promemoria, la release si fa col prontuario
    unpublished = None
    v = job["version"]
    if was_updated and v and not version_has_tag(repo_path, v):
        last = run_cmd(["git", "describe", "--tags", "--abbrev=0"], cwd=repo_path).stdout.strip()
        unpublished = {"name": repo_name, "version": v, "last_tag": f"ultimo tag {last}" if last else "nessun tag"}

    if success:
        log_content.append(f"# Tempo per {repo_name}: {duration:.1f}s\n")
    else:
        log_content.append(f"# ERRORE in {repo_name} dopo {duration:.1f}s\n")
    return {"success": success, "updated": was_updated, "name": repo_name,
            "log": "".join(log_content), "note": note,
            "cause": "" if success else error_cause(git_push.stdout + git_push.stderr),
            "unpublished": unpublished, "rewrite": None}

def process_repos(jobs, log_directory, operation_func, operation_name, versioni=None, preliminari=()):
    """Esegue in parallelo l'operazione su tutti i job e stampa il report finale.
    preliminari sono risultati già pronti, come il pull di GBUtils fatto all'avvio: entrano nel report e nei log."""
    results = []
    if not jobs and not preliminari:
        return results

    initial_time = now()
    success_logs, error_logs = [], []
    updated_names, error_names = [], []

    def registra(res):
        """Mette il risultato di un repository fra i log e nelle righe del report."""
        results.append(res)
        if res["success"]:
            success_logs.append(res["log"])
            if res["updated"] or res["note"]:
                v_str = f" (v{versioni[res['name']]})" if versioni and res["name"] in versioni else ""
                updated_names.append((f"{res['name']}{v_str}", res["note"]))
        else:
            error_names.append((res["name"], res.get("cause") or error_cause(res["log"])))
            error_logs.append((res["name"], res["log"]))

    for res in preliminari:
        registra(res)
    print(f"Avvio {operation_name} in parallelo su {len(jobs)} repository...")
    # Beep di inizio: breve e frequenza media
    Ac(["c5", .15, 0, .2])

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(operation_func, job, now()): job["repo_path"] for job in jobs}
        for future in concurrent.futures.as_completed(futures):
            repo_path = futures[future]
            try:
                res = future.result()
            except Exception as e:  # noqa: BLE001 - un thread non deve fermare gli altri
                Ac(["g3", 0.12, 0, 0.7], kind=2, adsr=[1.7, 0, 100, 1.7], sync=False)
                error_names.append((os.path.basename(repo_path), f"eccezione, {e}"))
                error_logs.append((os.path.basename(repo_path), f"Eccezione nel thread: {e}"))
                continue
            if res["success"]:
                Ac(["b6" if res["updated"] else "b3", 0.025, 0, 0.7], adsr=[8, 0, 100, 8], sync=False)
            else:
                Ac(["g3", 0.12, 0, 0.7], kind=2, adsr=[1.7, 0, 100, 1.7], sync=False)
            registra(res)

    # Beep di fine: breve ma frequenza più alta
    Ac(["c6", .15, 0, .2])
    total_time = f"{(now() - initial_time).total_seconds():.1f}"
    current_time_str = now().strftime("%Y%m%d_%H%M")
    os.makedirs(log_directory, exist_ok=True)
    if success_logs:
        with open(os.path.join(log_directory, f"git{operation_name}_log_{current_time_str}.txt"), "w", encoding="utf-8") as f:
            f.write(f"Log git {operation_name} generato il: {initial_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("\n".join(success_logs) + f"\n# Operazioni completate in {total_time} secondi\n")
    for name, log in error_logs:
        with open(os.path.join(log_directory, f"git{operation_name}_log_{current_time_str}_error_{name}.txt"), "w", encoding="utf-8") as f:
            f.write(log)

    print(f"Report {operation_name} in {total_time}s.")
    print(f"Controllati {len(jobs) + len(preliminari)} repository.")
    print(f"Aggiornati: {len(updated_names)}.")
    if updated_names:
        for name, warning in sorted(updated_names):
            print(f"- {name}")
            if warning:
                print(f"  {warning}")
    else:
        print("- Nessun nuovo aggiornamento.")
    if error_names:
        print(f"Errori rilevati: {len(error_names)}.")
        for name, cause in sorted(error_names):
            print(f"- {name}: {cause}")
        print("Consultare i file di log nella cartella 'log' per i dettagli sugli errori.")
    return results

def find_repos(base_directory):
    """Trova i repository Git sotto base_directory senza scendere dentro quelli trovati."""
    all_repos = []
    for root, dirs, _files in os.walk(base_directory):
        if os.path.exists(os.path.join(root, ".git")):
            all_repos.append(root)
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith('.')]
    return all_repos

def scan_folders_for_pull(base_directory, log_directory, preliminari=None):
    """Esegue il pull su tutti i repository trovati, tranne quelli già aggiornati all'avvio,
    poi propone il riallineamento di quelli riscritti sul server.
    preliminari ha per chiave il percorso normalizzato del repository e per valore il suo risultato."""
    preliminari = preliminari or {}
    jobs = [{"repo_path": p} for p in find_repos(base_directory)
            if os.path.normcase(os.path.abspath(p)) not in preliminari]
    results = process_repos(jobs, log_directory, run_git_pull, "pull", preliminari=list(preliminari.values()))
    realign_rewritten([r["rewrite"] for r in results if r.get("rewrite")])

def push_repos(repo_paths, log_directory, projects_db, versioni):
    """Prepara, esegue e conclude i push, tenendo ogni domanda fuori dai thread."""
    jobs = prepare_push_jobs(repo_paths, projects_db)
    results = process_repos(jobs, log_directory, run_git_push, "push", versioni)
    # Solo un promemoria: una release vera vuole lo zip e le note scritte a mano, come dice il prontuario
    pending = sorted((r["unpublished"] for r in results if r.get("unpublished")), key=lambda u: u["name"].lower())
    if pending:
        print(f"Versioni non ancora pubblicate: {len(pending)}.")
        for u in pending:
            print(f"- {u['name']} {u['version']}, {u['last_tag']}")

def Pulizia(directory_base):
    oggi = time.time()
    contatore = 0
    if not os.path.exists(directory_base):
        return
    for nome_file in os.listdir(directory_base):
        if nome_file.startswith('git') and nome_file.endswith('.txt'):
            percorso_file = os.path.join(directory_base, nome_file)
            if oggi - os.path.getmtime(percorso_file) > 90 * 24 * 60 * 60:
                try:
                    os.remove(percorso_file)
                except OSError as e:
                    print(f"Impossibile eliminare {nome_file}: {e}")
                    continue
                contatore += 1
                Ac(["f6", 0.18, 0, 0.7], adsr=[0, 100, 0, 0], sync=True)
                print(f"Cancellato: {nome_file}")
    print(f"Eliminati {contatore} logs vecchi.")

def sync_versions(projects, versioni, base_directory, changes, nomi=None, silenziosa=False):
    """Rilegge le versioni dai file dei progetti e annota nel riepilogo ogni passaggio, dalla registrata alla nuova.
    Le versioni vanno nella memoria di questa macchina, non nel DB condiviso. Restituisce quante ne ha registrate;
    silenziosa le registra senza una riga di riepilogo per ciascuna, come alla prima lettura su una macchina."""
    registrate = 0
    for nome in nomi or list(projects):
        voce = projects[nome]
        repo_path = os.path.join(base_directory, repo_della_voce(nome, voce))
        if not os.path.isdir(repo_path):
            continue
        v = extract_version(repo_path, voce.get("script", f"{nome}.py"))
        old = versioni.get(nome)
        if v and old != v:
            versioni[nome] = v
            registrate += 1
            if not silenziosa:
                changes.append(f"- Aggiornata versione {nome} da {old} a {v}" if old else f"- Registrata versione {nome}: {v}")
    return registrate

def main():
    base_directory = BASE_DIRECTORY
    log_directory = LOG_DIRECTORY
    cartella_p = cartella_applicazione()
    riavviato = OPZIONE_RIAVVIO in sys.argv[1:]
    data = data_ultima_modifica(cartella_p, os.path.basename(__file__))
    print("Welcome to P - Project Launcher & Git Manager")
    print(f"P {VERSIONE_GBUTILS} del {data}" if data else f"P {VERSIONE_GBUTILS}")
    print(f"Authors: {AUTORI}")

    # 0. p si aggiorna da solo: pull del suo repository prima di tutto, e riavvio se arriva qualcosa
    preliminari = {}
    chiave_p = os.path.normcase(os.path.abspath(cartella_p))
    if riavviato:
        preliminari[chiave_p] = risultato_avvio(cartella_p, True)
    else:
        Ac(["g5", .1, 0, .3, "e5", .1, 0, .3, "c5", .1, 0, .3, "p", .1, 0, .5, "c5", .1, 0, .3])
        if os.path.exists(os.path.join(cartella_p, ".git")):
            print("Controllo aggiornamenti di P...", end="", flush=True)
            esito, dettaglio = aggiorna_se_stesso(cartella_p)
            if esito == "aggiornato":
                print(f" Aggiornato con {dettaglio} {'commit nuovo' if dettaglio == '1' else 'commit nuovi'}, riavvio.")
                sys.exit(riavvia(os.path.abspath(__file__)))
            if esito == "allineato":
                print(" Fatto.")
                preliminari[chiave_p] = risultato_avvio(cartella_p, False)
            else:
                print(f" Rimandato al pull generale: {dettaglio}.")

    # 1. Sincronizzazione con GitHub
    gh_missing_local, gh_missing_remote, gh_repo_info = check_github_repos(base_directory)

    for repo in gh_missing_local:
        if input(f"Il repository '{repo}' è su GitHub ma non in locale. Vuoi clonarlo in Mine? (s/n): ").lower() == 's':
            res = run_cmd(["gh", "repo", "clone", repo, os.path.join(base_directory, repo)])
            if res.returncode != 0:
                Ac(["a2", .3, 0, .5], sync=True)
                print(f"Errore durante il clone di '{repo}': {res.stderr.strip()}")
        elif (input("Vuoi ELIMINARLO definitivamente da GitHub? (s/n): ").lower() == 's'
              and input(f"Sei davvero sicuro? L'eliminazione di '{repo}' da GitHub è irreversibile. (s/n): ").lower() == 's'):
            res = run_cmd(["gh", "repo", "delete", repo, "--yes"])
            if res.returncode == 0:
                # Ora manca anche da GitHub: l'allineamento del DB toglie la sua voce
                gh_repo_info.pop(repo, None)
                print(f"Repository '{repo}' eliminato da GitHub con successo.")
            else:
                print(f"Errore durante l'eliminazione di '{repo}': {res.stderr.strip()}")

    for repo in gh_missing_remote:
        print(f"Avviso: Il repository locale '{repo}' non è presente su GitHub.")
        scelta = input("Vuoi [p]ubblicarlo su GitHub, [e]liminarlo localmente o [i]gnorare? (p/e/i): ").lower()
        if scelta == 'e':
            if input(f"Sei sicuro di voler ELIMINARE DEFINITIVAMENTE la cartella locale {repo}? (s/n): ").lower() == 's':
                # Non è più né qui né su GitHub: l'allineamento del DB toglie la sua voce
                shutil.rmtree(os.path.join(base_directory, repo), onexc=remove_readonly)
                print(f"Cartella {repo} eliminata.")
        elif scelta == 'p':
            repo_abs_path = os.path.join(base_directory, repo)
            # Rimuove il remote origin esistente (se c'è), utile se la cartella è una copia di un altro repo
            run_cmd(["git", "remote", "remove", "origin"], cwd=repo_abs_path)
            # Creazione di un repository privato di default
            res = run_cmd(["gh", "repo", "create", repo, "--source=.", "--push", "--private"], cwd=repo_abs_path)
            if res.returncode == 0:
                gh_repo_info[repo] = ""
                print(f"Repository {repo} pubblicato su GitHub.")
            else:
                Ac(["a2", .3, 0, .5], sync=True)
                print(f"Errore nella pubblicazione di {repo}: {res.stderr.strip()}")

    # I download si leggono da GitHub mentre si risponde alla domanda del pull
    app_locali = [r for r in get_local_repos(base_directory) if r.lower() not in REPO_SENZA_APP]
    conteggi_download = start_download_counts(app_locali)

    if input("Eseguire 'gitpull' su tutti i repository? (s/n): ").lower() == "s":
        scan_folders_for_pull(base_directory, log_directory, preliminari)

    # 2. Il DB si legge dopo il pull, che può averlo portato aggiornato da un'altra macchina
    changes = []
    selected_repos = []
    projects = {}
    if os.path.exists(DB_PATH):
        projects = carica_json(DB_PATH)
        if allinea_db(projects, base_directory, gh_repo_info, changes):
            salva_json(DB_PATH, projects)
            # Il DB cambiato viaggia col push delle app usate
            selected_repos.append(os.path.dirname(DB_PATH))
    else:
        Ac(["a2", .3, 0, .5], sync=True)
        print(f"DB delle app non trovato: {DB_PATH}.")

    # Versioni lette dopo il pull, così menu e riepilogo mostrano quelle appena scaricate
    versioni_path = percorso_versioni()
    prima_lettura = not os.path.exists(versioni_path)
    versioni = carica_json(versioni_path)
    registrate = sync_versions(projects, versioni, base_directory, changes, silenziosa=prima_lettura)
    if prima_lettura and registrate:
        changes.append(f"- Prima lettura su questa macchina: registrate le versioni di {registrate} app")

    try:
        downloads = conteggi_download.result(timeout=60)
    except (concurrent.futures.TimeoutError, OSError):
        downloads = {}

    while True:
        App_menu = app_menu(projects, versioni, downloads, base_directory)
        scelta = menu(d=App_menu, keyslist=True, show=False, ordered=False, intestazione=INTESTAZIONE_MENU)
        if scelta is None:
            Ac(["a3", .12, 0, .4], sync=True)
            print("Nessuna scelta. Digita un punto per uscire.")
            continue
        if scelta == ".":
            push_type = input("gitpush? (s: usate, t: tutte, n: no): ").lower()
            if push_type == "s":
                push_repos(selected_repos, log_directory, projects, versioni)
            elif push_type == "t":
                push_repos(find_repos(base_directory), log_directory, projects, versioni)
            break
        elif scelta in projects:
            voce = projects[scelta]
            repo_abs_path = os.path.join(base_directory, repo_della_voce(scelta, voce))
            if repo_abs_path not in selected_repos:
                selected_repos.append(repo_abs_path)
            script = voce["script"].strip('"\'')

            if os.path.isabs(script):
                script_path = script
            else:
                script_path = os.path.join(repo_abs_path, script)

            if not os.path.exists(script_path):
                Ac(["a2", .3, 0, .5], sync=True)
                print(f"Script non trovato: {script_path}")
            elif script_path.lower().endswith((".py", ".pyw")):
                res = subprocess.run([sys.executable, script_path], cwd=repo_abs_path, check=False)
                if res.returncode != 0:
                    Ac(["g3", 0.12, 0, 0.7], kind=2, adsr=[1.7, 0, 100, 1.7], sync=True)
                    print(f"{scelta} chiuso con codice {res.returncode}.")
                # Il programma potrebbe essersi aggiornato da solo
                sync_versions(projects, versioni, base_directory, changes, [scelta])
            else:
                try:
                    os.startfile(script_path)
                except OSError as e:
                    Ac(["a2", .3, 0, .5], sync=True)
                    print(f"Impossibile aprire {script_path}: {e}")

    # Ultima rilettura: raccoglie le versioni cambiate mentre p restava aperto
    sync_versions(projects, versioni, base_directory, changes)
    if projects:
        salva_json(versioni_path, {k: v for k, v in versioni.items() if k in projects})

    Pulizia(log_directory)
    if changes:
        print("Report modifiche:")
        print("\n".join(changes))
    Ac(["c5",.1,0,.3,"p",.1,0,.5,"c5",.1,0,.3,"e5",.1,0,.3,"g5",.1,0,.3], sync=True)
    print("Bye-Bye")

if __name__ == "__main__":
    main()
