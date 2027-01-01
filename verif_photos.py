"""File d'attente de vérification sur photos pour le bot 4 (06/12).

Le bot 4 ne peut pas regarder les photos lui-même. Pour chaque annonce qui passe les contrôles
texte, il télécharge ses photos dans la branche Git « verif-bot4 » (un dossier par annonce).
Une tâche planifiée où Claude regarde les photos écrit ensuite verdict.json dans le dossier :
  {"authentique": true/false, "raison": "...", "points": ["code style FB7499-010 = Phenom Elite", ...]}
À chaque passage, le bot envoie sur Telegram les annonces jugées authentiques, une seule fois.
"""
import json
import os
import re
import shutil
import subprocess
import time

import vinted_bot as vb

BRANCHE = "verif-bot4"
DOSSIER = "/tmp/verif-bot4"
MAX_PHOTOS = 5
MAX_EN_ATTENTE = 120     # annonces sans verdict au plus dans la file
MAX_PAR_PASSAGE = 30
REPO = os.environ.get("GITHUB_REPOSITORY", "GadielVinted/bot-pokemon")


def _git(*args, check=True):
    return subprocess.run(["git", "-C", DOSSIER, *args], check=check, capture_output=True, text=True)


def preparer():
    """Clone (ou met à jour) la branche de vérification dans /tmp/verif-bot4."""
    _ajoutees["n"] = 0
    token = os.environ.get("GITHUB_TOKEN")
    url = f"https://x-access-token:{token}@github.com/{REPO}.git" if token else f"https://github.com/{REPO}.git"
    if not os.path.isdir(os.path.join(DOSSIER, ".git")):
        shutil.rmtree(DOSSIER, ignore_errors=True)
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCHE, url, DOSSIER], capture_output=True, text=True)
        if r.returncode != 0:  # la branche n'existe pas encore
            os.makedirs(DOSSIER, exist_ok=True)
            subprocess.run(["git", "init", "-q", DOSSIER], check=True)
            _git("checkout", "-q", "-b", BRANCHE)
            _git("remote", "add", "origin", url)
            open(os.path.join(DOSSIER, "LISEZMOI.md"), "w").write(__doc__)
            _git("add", "-A")
            _git("-c", "user.name=vinted-bot", "-c", "user.email=vinted-bot@users.noreply.github.com",
                 "commit", "-q", "-m", "File de vérification du bot 4")
            _git("push", "-q", "-u", "origin", BRANCHE, check=False)
    else:
        _git("fetch", "-q", "--depth", "1", "origin", BRANCHE, check=False)
        _git("reset", "-q", "--hard", f"origin/{BRANCHE}", check=False)


DERNIER_CODE = {"code": None}


def photos_annonce(vinted, base, item_id):
    """URLs des photos (grand format) trouvées sur la page de l'annonce, avec 3 essais (Vinted refuse parfois)."""
    out = []
    DERNIER_CODE["code"] = None
    for essai in range(3):
        try:
            s, _, _ = vinted._session(base, fresh=essai == 2) if essai == 2 else vinted._session(base)
            r = s.get(f"{base}/items/{item_id}", timeout=20, headers={"Accept": "text/html,application/xhtml+xml"})
            DERNIER_CODE["code"] = r.status_code
            page = r.text.replace("\\u002F", "/").replace("\\/", "/")
        except Exception:
            time.sleep(2 + 3 * essai)
            continue
        urls = re.findall(r"https://images\d*\.vinted\.net/t/[A-Za-z0-9_\-]+/f800/[0-9A-Za-z]+\.(?:jpe?g|webp|png)\?s=[0-9a-f]+", page)
        if not urls:
            urls = re.findall(r"https://images\d*\.vinted\.net/t/[A-Za-z0-9_\-]+/[a-z0-9]+/[0-9A-Za-z]+\.(?:jpe?g|webp|png)\?s=[0-9a-f]+", page)
        vus, out = set(), []
        for u in urls:
            cle = u.split("/t/")[1].split("/")[0]  # une photo = un identifiant, quelle que soit la taille
            if cle not in vus:
                vus.add(cle)
                out.append(u)
        if len(out) >= 2:
            return out[:MAX_PHOTOS]
        print(f"  (photos : {len(out)} trouvée(s) sur l'annonce {item_id}, code {r.status_code}, essai {essai + 1})")
        time.sleep(2 + 3 * essai)
    return out[:MAX_PHOTOS]


_ajoutees = {"n": 0}


def en_attente():
    if not os.path.isdir(DOSSIER):
        return 0
    return sum(1 for i in os.listdir(DOSSIER) if os.path.isdir(os.path.join(DOSSIER, i)) and not i.startswith(".")
               and not os.path.exists(os.path.join(DOSSIER, i, "verdict.json")))


def place_libre():
    return _ajoutees["n"] < MAX_PAR_PASSAGE and en_attente() < MAX_EN_ATTENTE


def _sauver_photo(contenu, chemin):
    """Réduit la photo (1000 px, JPEG 82) pour garder la branche légère ; garde l'original si Pillow manque."""
    try:
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(contenu)).convert("RGB")
        im.thumbnail((1000, 1000))
        im.save(chemin, "JPEG", quality=82)
    except Exception:
        open(chemin, "wb").write(contenu)


def mettre_en_file(vinted, base, item, infos):
    """Télécharge les photos de l'annonce dans la file. Renvoie le nombre de photos (0 = rien mis en file)."""
    iid = str(item.get("id"))
    if not place_libre():
        return -2
    dossier = os.path.join(DOSSIER, iid)
    if os.path.exists(dossier):
        return -1
    urls = photos_annonce(vinted, base, iid)
    if not urls and (item.get("photo") or {}).get("url"):
        urls = [item["photo"]["url"]]
    if not urls:
        return 0
    os.makedirs(dossier, exist_ok=True)
    s, _, _ = vinted._session(base)
    n = 0
    for k, u in enumerate(urls, 1):
        try:
            r = s.get(u, timeout=20)
            if r.status_code == 200 and len(r.content) > 2000:
                _sauver_photo(r.content, os.path.join(dossier, f"photo{k}.jpg"))
                n += 1
        except Exception:
            pass
    infos = dict(infos, nb_photos=n, mis_en_file=time.strftime("%Y-%m-%d %H:%M"))
    json.dump(infos, open(os.path.join(dossier, "annonce.json"), "w"), ensure_ascii=False, indent=1)
    _ajoutees["n"] += 1
    return n


def pousser(message="File : nouvelles annonces à vérifier"):
    _git("add", "-A")
    if _git("diff", "--cached", "--quiet", check=False).returncode == 0:
        return
    _git("-c", "user.name=vinted-bot", "-c", "user.email=vinted-bot@users.noreply.github.com", "commit", "-q", "-m", message)
    for _ in range(4):
        if _git("push", "-q", "origin", f"HEAD:{BRANCHE}", check=False).returncode == 0:
            return
        _git("fetch", "-q", "--depth", "1", "origin", BRANCHE, check=False)
        _git("rebase", "-q", f"origin/{BRANCHE}", check=False)
        time.sleep(3)


def verdicts_a_envoyer():
    """Annonces jugées authentiques par Claude et pas encore envoyées."""
    out = []
    if not os.path.isdir(DOSSIER):
        return out
    for iid in os.listdir(DOSSIER):
        d = os.path.join(DOSSIER, iid)
        v, a, e = (os.path.join(d, f) for f in ("verdict.json", "annonce.json", "envoye"))
        if os.path.isfile(v) and os.path.isfile(a) and not os.path.exists(e):
            try:
                verdict, annonce = json.load(open(v)), json.load(open(a))
            except Exception:
                continue
            out.append((iid, d, verdict, annonce))
    return out


def marquer_envoye(d):
    open(os.path.join(d, "envoye"), "w").write(time.strftime("%Y-%m-%d %H:%M"))


def nettoyer(jours=3):
    """Supprime les annonces traitées depuis plus de `jours` jours (garde la branche légère)."""
    limite = time.time() - jours * 86400
    for iid in os.listdir(DOSSIER):
        d = os.path.join(DOSSIER, iid)
        if os.path.isdir(d) and not iid.startswith(".") and os.path.getmtime(d) < limite:
            shutil.rmtree(d, ignore_errors=True)


# ---------- vérification immédiate par Gemini (si GEMINI_API_KEY existe) ----------
PROMPT_NIKE = """Tu es expert en authentification de vêtements Nike. Voici les photos d'une annonce Vinted.
Annonce : « {titre} ». Modèle attendu : {modele} (bas de running Nike : pantalon / jogging). Taille annoncée : {taille}.
Contrôle, photo par photo :
1. L'étiquette intérieure (étiquette blanche de taille / composition) est-elle visible ? Lis le CODE STYLE
   (format 2 lettres + 4 chiffres + tiret + 3 chiffres, ex. FB7499-010). Correspond-il à un {modele} ?
2. Typographie des étiquettes et du logo : police Nike nette, pas de fautes, Swoosh bien proportionné, impressions propres.
3. Cordons de serrage et embouts : propres, pas trop épais, cohérents avec le modèle.
4. Bas des jambes : zips de cheville et bandes / ourlets. Bandes trop épaisses ou zips génériques = faux.
5. Coupe et coutures cohérentes ; photos de catalogue seules = refus.
RÈGLE STRICTE : au moindre doute, ou si le code style n'est lisible sur aucune photo, authentique = false.
En plus, "faux_signes" = true UNIQUEMENT si tu vois un VRAI signe de contrefaçon (typo fausse, swoosh déformé,
bandes trop épaisses, code d'un autre modèle, coutures grossières…). Une étiquette simplement absente des photos n'est PAS un signe de faux.
Réponds UNIQUEMENT en JSON : {{"authentique": true/false, "faux_signes": true/false, "etiquette_visible": true/false, "code_style_lu": "" ,
"code_coherent": true/false, "confiance": 0 à 1, "raison": "une phrase courte en français",
"points": ["3 à 5 constats précis en français"]}}"""


_quota = {"epuise_jusqua": 0}


def verifier_gemini(dossier, annonce):
    """Vérifie les photos d'un dossier de la file avec Gemini et écrit verdict.json. Renvoie le verdict ou None."""
    import base64
    import requests
    cle = os.environ.get("GEMINI_API_KEY")
    if not cle or time.time() < _quota["epuise_jusqua"]:
        return None
    photos = sorted(f for f in os.listdir(dossier) if f.startswith("photo") and f.endswith(".jpg"))
    if not photos:
        return None
    parts = [{"text": PROMPT_NIKE.format(titre=annonce.get("titre", ""), modele=annonce.get("modele", ""),
                                         taille=annonce.get("taille", ""))}]
    for f in photos:
        parts.append({"inline_data": {"mime_type": "image/jpeg",
                                      "data": base64.b64encode(open(os.path.join(dossier, f), "rb").read()).decode()}})
    body = {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    for modele in ("gemini-flash-latest", "gemini-flash-lite-latest"):
        for essai in range(2):
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent",
                                  json=body, headers={"x-goog-api-key": cle}, timeout=90)
                if r.status_code == 429 and "quota" in r.text.lower():
                    _quota["epuise_jusqua"] = time.time() + 3600  # quota du jour épuisé : on n'insiste pas pendant 1 h
                    print(f"  Gemini {modele} : quota épuisé, Claude prendra le relais")
                    break
                if r.status_code in (429, 503):
                    time.sleep(10)
                    continue
                if not r.ok:
                    print(f"  Gemini {modele} : erreur {r.status_code} {r.text[:150]}")
                    break
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip().strip("`")
                if txt.startswith("json"):
                    txt = txt[4:]
                v = json.loads(txt)
                ok = (v.get("authentique") is True and v.get("etiquette_visible") is True
                      and v.get("code_coherent") is True and float(v.get("confiance") or 0) >= 0.7)
                statut = "authentique" if ok else ("faux" if v.get("faux_signes") is not False else "probable")
                verdict = {"authentique": ok, "statut": statut, "raison": v.get("raison") or "", "points": v.get("points") or [],
                           "code_style_lu": v.get("code_style_lu") or "", "par": f"Gemini ({modele})"}
                if v.get("authentique") is True and not ok:
                    verdict["raison"] = "Doute : " + (verdict["raison"] or "étiquette ou code style non confirmé")
                json.dump(verdict, open(os.path.join(dossier, "verdict.json"), "w"), ensure_ascii=False, indent=1)
                return verdict
            except Exception as ex:
                print(f"  Gemini {modele} : {ex}")
                break
    return None
