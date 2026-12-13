"""Bot 5 : clients potentiels pour les box Pokémon.

Cherche sur Vinted les annonces « je recherche… » : des personnes qui veulent ACHETER des cartes, une box
ou un cadeau Pokémon. Chaque piste part sur Telegram avec un message tout prêt à copier dans Vinted.
Le bot n'écrit jamais lui-même à personne : c'est toi qui contactes (Vinted bannit les comptes qui envoient
des messages automatiques). Réglages : clients_config.json.
"""
import json
import os
import re
import time
from collections import Counter

import vinted_bot as vb

ETAT_FILE = "clients_seen.json"
CONFIG_FILE = "clients_config.json"
JOUR = 86400
SITES = {"fr": "https://www.vinted.fr", "be": "https://www.vinted.be"}
DEBUG = os.environ.get("CLIENTS_DEBUG") == "1"

DEFAUTS = {
    "ma_boutique": "",
    "mon_login": "",
    "niveau_min": 2,
    "anciennete_max_jours": 45,
    "pays": ["FR", "BE", "LU", "MC", "CH"],
    "max_alertes_par_passage": 8,
    "recontacter_apres_jours": 30,
    "recherches": [{"texte": "recherche carte pokemon", "site": "fr"}],
    "messages": {
        "cadeau": "Bonjour 😊 J'ai vu que vous cherchiez des cartes Pokémon à offrir. Je vends des box Pokémon. Ça vous intéresse ?",
        "box": "Bonjour 😊 Vous cherchez une box Pokémon ? J'en vends justement. Ça vous intéresse ?",
        "cartes": "Bonjour 😊 J'ai vu votre recherche de cartes Pokémon. Je vends des box avec plein de cartes. Ça vous intéresse ?",
    },
}

# --- 1. Le titre dit-il « je cherche à acheter » ? -------------------------------------------------------------
VERBE = r"(?:re)?cherche|(?:re)?cherchons"
INTENTION_RES = [
    re.compile(rf"^(?:je\s+|j\s+|moi\s+|bonjour\s+(?:je\s+)?)?(?:{VERBE})(?![a-z])"),       # « Recherche cartes Pokémon »
    re.compile(rf"(?<![a-z])(?:je|nous|on)\s+(?:{VERBE})(?![a-z])"),                        # « Pokémon : je recherche… »
    re.compile(r"(?<![a-z])(?:a|en)\s+la\s+recherche\s+d"),                                 # « à la recherche de… »
    re.compile(r"(?<![a-z])en\s+recherche\s+d"),
    re.compile(rf"(?<![a-z])(?:{VERBE})\s+(?:de|des|d|du|une?|cartes?|box|boites?|boosters?|lots?|pokemons?|cadeaux?|"
               rf"coffrets?|ma|mon|mes|urgent)(?![a-z])"),                                   # « Cartes Pokémon recherche lot »
]
# « carte très recherchée », « vous recherchez ? », « idéal pour ceux qui cherchent » : c'est un VENDEUR qui parle
VENDEUR_RES = [
    re.compile(rf"(?<![a-z])(?:tres|si|tant|hyper|super|ultra|tellement|plus|souvent|beaucoup|activement par)\s+(?:{VERBE})(?![a-z])"),
    re.compile(rf"(?<![a-z])(?:vous|tu|qui|ceux|celles|celui|celle)\s+(?:{VERBE}|cherchez|recherchez|cherches|recherches|cherchent|recherchent)(?![a-z])"),
    re.compile(rf"(?<![a-z])(?:{VERBE})\s+(?:par\s+les|des|chez\s+les)\s+(?:collectionneurs|fans|joueurs|dresseurs)(?![a-z])"),
    re.compile(r"(?<![a-z])(?:cherchez|recherchez|cherches|recherches)\s+(?:vous|tu)(?![a-z])"),
]
# cartes Dresseur dont le NOM contient « recherche » (« Recherche d'Énergie Pro », « Recherches Professorales »,
# « La recherche du Prof. Chen », « La recherche d'Amelle ») : vues comme des acheteurs au 1er essai (13/12)
CARTES_RECHERCHE_RE = re.compile(
    r"(?<![a-z])(?:la\s+)?recherches?\s+(?:d\s*energie(?:\s+pro)?|professorales?|du\s+(?:prof|professeur|dr|docteur)(?:\s+[a-z]+)?|"
    r"d\s*amelle|de\s+(?:terrain|fossiles?))(?![a-z])")
# pas une carte : livres « Cherche et trouve Pokémon » / « À la recherche des Pokémon légendaires de Galar » (13/12),
# figurines, peluches, jeux vidéo… ce ne sont pas des clients pour une box de cartes
PAS_DES_CARTES_MOTS = ["cherche et trouve", "livre", "livres", "legendaires de galar", "stickers", "autocollants", "album",
                       "panini", "bd", "manga", "mangas", "puzzle", "figurine", "figurines", "peluche", "peluches",
                       "doudou", "jeu video", "jeux video", "switch", "3ds", "game boy", "gameboy", "nintendo",
                       "costume", "deguisement", "pyjama", "t shirt", "sweat", "casquette", "lego", "playmobil"]
# « Recherche box Harry Potter, échange contre du Pokémon » (13/12) : la personne PROPOSE du Pokémon, elle ne l'achète pas
CONTRE_POKEMON_RE = re.compile(r"(?<![a-z])contre\s+(?:du|des|de|d|mes|ma|mon|ses)?\s*(?:cartes?\s+)?pokemons?(?![a-z])")
# acheteurs professionnels (« J'achète vos collections, paiement cash ») : ce ne sont pas des clients pour une box
PRO_MOTS = ["rachat", "rachete", "rachetons", "j achete", "achete vos", "achete toutes", "achete tout", "achat de collection",
            "achat collection", "achat collections", "achete collection", "achete collections", "je reprends", "reprise",
            "paiement immediat", "paiement cash", "cash", "estimation gratuite", "estimation", "je prends tout",
            "vos collections", "vos cartes", "votre collection", "achat comptant", "meilleur prix", "je debarrasse",
            "debarrasse", "rachete vos"]
# description d'une annonce de VENTE (box d'un concurrent avec « recherche » dans le titre pour être vue)
VENTE_DESC_MOTS = ["je vends", "je vend", "a vendre", "vends", "chaque box", "cette box contient", "la box contient",
                   "contenu de la box", "box contient", "contenu garanti", "contient", "prix ferme", "envoi soigne",
                   "envoi rapide et soigne", "dans chaque", "vous recevrez", "tu recevras"]
ACHAT_DESC_MOTS = ["je recherche", "je cherche", "nous recherchons", "nous cherchons", "je suis a la recherche",
                   "a la recherche", "faites moi", "faites nous", "proposez", "proposition", "propositions",
                   "si vous avez", "si quelqu un a", "si tu as", "je souhaiterais", "je souhaite acheter",
                   "je voudrais", "j aimerais", "envoyez moi"]
POKEMON_MOTS = ["pokemon", "pokemons", "pkmn", "pokemone", "pikachu", "dracaufeu", "evoli", "salameche"]

# --- 2. Que cherche la personne ? -----------------------------------------------------------------------------
CADEAU_MOTS = ["cadeau", "cadeaux", "offrir", "a offrir", "noel", "anniversaire", "anniv", "mon fils", "ma fille",
               "mes enfants", "mon enfant", "enfant", "enfants", "petit fils", "petite fille", "petits enfants",
               "mon neveu", "ma niece", "mes neveux", "mon petit", "ma petite", "mon garcon", "fiston", "filleul",
               "filleule", "petit frere", "petite soeur", "mon frere", "ma soeur", "pour un enfant", "pour enfant",
               "garcon", "fille", "saint nicolas", "pere noel", "calendrier de l avent", "fete", "surprise"]
AGE_RE = re.compile(r"(?<![a-z0-9])(?:[3-9]|1[0-5])\s*ans(?![a-z])")
BOX_MOTS = ["box", "boxs", "boxes", "boite", "boites", "mystere", "mystery", "surprise", "pochette surprise", "coffret",
            "coffrets", "colis", "paquet surprise", "lot surprise"]
CARTES_MOTS = ["carte", "cartes", "lot", "lots", "booster", "boosters", "vrac", "collection", "commencer", "debuter",
               "debutant", "holo", "holos", "rare", "rares", "beaucoup de cartes", "plein de cartes", "classeur"]
# la personne veut une carte ou une série PRÉCISE (lu dans la description) : pas une cliente pour une box mystère
PRECISE_DESC_MOTS = ["ar", "sar", "sir", "ir", "chr", "csr", "sfa", "alt art", "alternative", "psa", "pca", "cgc", "ccc",
                     "bgs", "gradee", "gradees", "cardmarket", "reprint", "reprints", "masterball", "master ball",
                     "set complet", "1ere edition", "premiere edition", "edition 1", "set de base", "wizards"]
# mots d'un titre de recherche « générale » (« Cherche carte pokémon 2€ max ») ; tout autre mot (« règne delta »,
# « 30 jap », « SFA fable nébuleuse », « Dracaufeu ») veut dire que la personne cherche quelque chose de précis (13/12)
GENERIQUES = set("""recherche recherches cherche cherches recherchons cherchons je j moi nous on bonjour hello salut cc
de des du d la le les l un une carte cartes pokemon pokemons pkmn lot lots booster boosters svp s il vous plait urgent
max maximum mini minimum euros euro eur e prix petit petite petits petites pas cher chere chers neuf neuve neufs neuves
bon bonne etat ou et en pour a au aux avec sans sur dans ce cet cette ces mon ma mes ton ta tes son sa ses tout toute
toutes tous type quelques plusieurs beaucoup plein vrac collection collectionneur collectionneuse fr francaise francaises
francais holo holos reverse reverses rare rares brillante brillantes speciale speciales ex gx vmax vstar mega c est ca
qui que quoi y ok achat acheter achete acheterai cherchant via possible possibles divers diverses toute any""".split())
ECHANGE_MOTS = ["echange", "echanges", "echanger", "troc", "trade"]

NIVEAUX = {3: "🔥 <b>CLIENT TRÈS INTÉRESSANT</b>", 2: "⭐ <b>CLIENT POTENTIEL</b>", 1: "🔎 <b>Piste</b>"}
RAISONS = {"cadeau": "cherche un <b>cadeau</b> Pokémon", "box": "cherche une <b>box</b> Pokémon",
           "cartes": "cherche des <b>cartes</b> Pokémon", "precise": "cherche une carte précise",
           "echange": "veut surtout échanger"}


def a_l_intention_d_acheter(tn):
    """Vrai si le titre (normalisé) est celui d'une personne qui CHERCHE à acheter, faux si c'est un vendeur."""
    tn = CARTES_RECHERCHE_RE.sub(" ", tn)
    if vb.find_words(tn, ["cherche et trouve"]) or any(rx.search(tn) for rx in VENDEUR_RES):
        return False
    return any(rx.search(tn) for rx in INTENTION_RES)


def classer(titre, texte_n):
    """(niveau, type) : 3 = cadeau / box, 2 = cartes en général, 1 = carte précise / échange."""
    titre_n = vb.norm(titre)
    if vb.find_words(texte_n, CADEAU_MOTS) or AGE_RE.search(texte_n):
        return 3, "cadeau"  # un cadeau, même pour une carte précise : une box peut faire l'affaire
    if vb.find_words(titre_n, ECHANGE_MOTS) and not vb.find_words(titre_n, ["achat", "acheter", "achete"]):
        return 1, "echange"
    titre_sans_carte = CARTES_RECHERCHE_RE.sub(" ", titre_n)
    precis = [w for w in titre_sans_carte.split() if w not in GENERIQUES and w not in BOX_MOTS
              and not w.isdigit() and len(w) > 1]
    description = texte_n[len(titre_n):]
    # « Recherche ce coffret Kit de Ligue Play » : produit précis, pas une box mystère (13/12)
    if precis or vb.find_numbers(titre) or vb.find_words(description, PRECISE_DESC_MOTS):
        return 1, "precise"
    if vb.find_words(texte_n, BOX_MOTS):
        return 3, "box"
    return 2, "cartes"


IDS_PAR_JOUR = 13.0e6  # ~13 millions de nouvelles annonces Vinted par jour (relevés des box, 29/11 → 12/12)
_PHOTO_MONTREE = []


def horodatage(raw):
    """Date de mise en ligne de l'annonce (heure de la 1re photo), ou None."""
    ph = raw.get("photo") if isinstance(raw.get("photo"), dict) else {}
    if DEBUG and not _PHOTO_MONTREE:
        _PHOTO_MONTREE.append(1)
        print("  Champ photo d'une annonce :", json.dumps(ph, ensure_ascii=False)[:600])
    ts = (ph.get("high_resolution") or {}).get("timestamp")
    try:
        ts = float(ts)
        return ts if 1.4e9 < ts < time.time() + JOUR else None
    except (TypeError, ValueError):
        return None


def vitesse_ids(etat, id_max):
    """Nombre de nouvelles annonces Vinted par jour, recalculé avec les plus grands numéros vus au fil des jours."""
    reperes = [r for r in etat.get("reperes", []) if time.time() - r[0] < 60 * JOUR]
    if not reperes or time.time() - reperes[-1][0] > 6 * 3600:
        reperes.append([time.time(), id_max])
    etat["reperes"] = reperes[-300:]
    t0, i0 = reperes[0]
    jours = (time.time() - t0) / JOUR
    if jours >= 1 and id_max > i0:
        return min(50e6, max(3e6, (id_max - i0) / jours))
    return IDS_PAR_JOUR


def drapeau(iso):
    iso = (iso or "").upper()
    if len(iso) != 2 or not iso.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in iso)


def depuis(ts):
    if not ts:
        return None
    s = max(0, time.time() - ts)
    if s < 3600:
        return f"il y a {max(1, int(s // 60))} min"
    if s < 2 * JOUR:
        return f"il y a {int(s // 3600)} h"
    if s < 60 * JOUR:
        return f"il y a {int(s // JOUR)} jours"
    return f"il y a {int(s // (30 * JOUR))} mois"


def texte_a_envoyer(cfg, type_):
    modele = (cfg.get("messages") or {}).get("cartes" if type_ in ("precise", "echange") else type_) \
        or DEFAUTS["messages"]["cartes"]
    boutique = (cfg.get("ma_boutique") or "").strip()
    return modele.strip() + (f" Mes box sont ici : {boutique}" if boutique else "")


def construire_message(piste, cfg):
    e = vb.html.escape
    lignes = [f"{NIVEAUX[piste['niveau']]} · {RAISONS[piste['type']]}",
              f"📝 « {e(piste['titre'])} »"]
    if piste.get("description"):
        d = piste["description"].strip().replace("\n", " ")
        lignes.append(f"💬 « {e(d[:220])}{'…' if len(d) > 220 else ''} »")
    qui = [f"👤 {e(piste.get('login') or 'membre')}"]
    if piste.get("pays"):
        qui.append(f"{drapeau(piste['pays'])} {e(piste['pays'])}".strip())
    if piste.get("ville"):
        qui.append(e(piste["ville"]))
    if piste.get("evaluations") is not None:
        qui.append(f"{piste['evaluations']} évaluation(s)")
    lignes.append(" · ".join(qui))
    if depuis(piste.get("ts")):
        lignes.append(f"🕒 annonce publiée {'environ ' if piste.get('ts_estime') else ''}{depuis(piste['ts'])}")
    if piste.get("prix") and piste["prix"] >= 2:
        lignes.append(f"💶 prix affiché (souvent son budget) : {vb.euros(piste['prix'])}")
    lignes.append("✉️ Message prêt, appuie dessus pour le copier :")
    lignes.append(f"<code>{e(texte_a_envoyer(cfg, piste['type']))}</code>")
    lignes.append(f'<a href="{e(piste["url"])}">👉 Ouvrir l\'annonce</a> puis « Envoyer un message »')
    return "\n".join(lignes)


def analyser(it, base, cfg, vinted, stats):
    """Renvoie une piste (dict) ou None, en comptant la raison du rejet dans stats."""
    titre = it.get("title") or ""
    tn = vb.norm(titre)
    if not a_l_intention_d_acheter(tn):
        stats["pas une recherche d'achat"] += 1
        return None
    if vb.find_words(tn, PRO_MOTS):
        stats["acheteur professionnel (rachat de collections)"] += 1
        return None
    if (vb.find_words(tn, vb.AUTRES_TCG_MOTS) or vb.AUTRES_TCG_RE.search(tn)) and not vb.find_words(tn, POKEMON_MOTS):
        stats["autre jeu que Pokémon"] += 1
        return None
    if CONTRE_POKEMON_RE.search(tn):
        stats["propose du Pokémon en échange"] += 1
        return None
    if vb.find_words(tn, PAS_DES_CARTES_MOTS):
        stats["livre / figurine / jeu vidéo, pas des cartes"] += 1
        return None
    ts = it.get("_ts")
    if ts and time.time() - ts > float(cfg["anciennete_max_jours"]) * JOUR:
        stats["annonce trop ancienne"] += 1
        return None
    # la description est toujours lue : « Recherche Dracaufeu » peut cacher « pour l'anniversaire de mon fils »
    desc = (vinted.details(base, it["id"]) or {}).get("description") or ""
    dn = vb.norm(desc)
    texte = tn + " " + dn
    if not vb.find_words(texte, POKEMON_MOTS):
        stats["pas de Pokémon dans l'annonce"] += 1
        return None
    if vb.find_words(dn, PRO_MOTS):
        stats["acheteur professionnel (rachat de collections)"] += 1
        return None
    if vb.find_words(dn, VENTE_DESC_MOTS) and not vb.find_words(dn, ACHAT_DESC_MOTS):
        stats["en fait une annonce de vente"] += 1
        return None
    niveau, type_ = classer(titre, texte)
    if niveau < int(cfg["niveau_min"]):
        stats[f"intérêt trop faible ({RAISONS[type_].replace('<b>', '').replace('</b>', '')})"] += 1
        return None
    uid = str((it.get("user") or {}).get("id") or "")
    login = (it.get("user") or {}).get("login")
    if cfg.get("mon_login") and (login or "").lower() == cfg["mon_login"].strip().lower():
        stats["c'est toi"] += 1
        return None
    profil = (vinted.user(base, uid) if uid else None) or {}
    pays = profil.get("country_iso_code") or profil.get("country_code")
    if pays and cfg.get("pays") and pays.upper() not in [p.upper() for p in cfg["pays"]]:
        stats[f"pays non voulu ({pays})"] += 1
        return None
    prix = vb.amount(it.get("price"))
    return {
        "item_id": str(it["id"]), "user_id": uid, "login": profil.get("login") or login, "pays": pays,
        "ville": profil.get("city"), "evaluations": profil.get("feedback_count"),
        "titre": titre, "description": desc, "url": it.get("url") or f"{base}/items/{it['id']}",
        "prix": prix, "ts": ts, "ts_estime": bool(it.get("_ts_estime")), "niveau": niveau, "type": type_, "trouve": time.time(),
    }


def chercher(vinted, base, texte, pages):
    """Comme Vinted.search, mais garde la date de mise en ligne de chaque annonce."""
    items = []
    params = {"search_text": texte, "order": "newest_first", "per_page": 96}
    for page in range(1, pages + 1):
        data = vinted._api_get(base, "/svc-catalogue/items", {**params, "page": page}) or {}
        batch = data.get("items") or (data.get("data") or {}).get("items") or []
        for raw in batch:
            if isinstance(raw, dict) and raw.get("id"):
                it = vb.normalize_item(raw, base)
                it["_ts"] = horodatage(raw)
                items.append(it)
        if len(batch) < 96:
            break
        time.sleep(2)
    return items


def charger_config():
    cfg = json.loads(json.dumps(DEFAUTS))
    perso = vb.load_json(CONFIG_FILE, {}) or {}
    for k, v in perso.items():
        if k == "messages" and isinstance(v, dict):
            cfg["messages"].update({kk: vv for kk, vv in v.items() if isinstance(vv, str) and vv.strip()})
        elif not k.startswith("_"):
            cfg[k] = v
    return cfg


def main():
    cfg = charger_config()
    token5 = os.environ.get("TELEGRAM_TOKEN_5")
    # sans bot Telegram dédié, les pistes arrivent sur le bot 1 (sans bouton, pour ne pas lui voler ses appuis)
    token = token5 or os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    etat = vb.load_json(ETAT_FILE, {}) or {}
    vus = etat.setdefault("vus", {})            # item_id -> heure d'analyse (jamais deux fois la même annonce)
    contacts = etat.setdefault("contacts", {})  # user_id -> heure de la dernière alerte (pas deux fois la même personne)
    attente = etat.setdefault("attente", [])    # pistes trouvées pas encore envoyées (envoi étalé)
    deja_lance = bool(etat.get("premier_passage_fait"))
    vinted = vb.Vinted()
    stats = Counter()
    if token5:
        try:
            vb.lire_boutons(token5, etat.setdefault("telegram", {}))
        except Exception as ex:
            print("  boutons Telegram non lus :", ex)

    en_attente = {p["item_id"] for p in attente}
    resultats = []
    for r in cfg["recherches"]:
        base = SITES.get(r.get("site", "fr"), SITES["fr"])
        try:
            resultats.append((r, base, chercher(vinted, base, r["texte"], 1 if deja_lance else 3)))
        except Exception as ex:
            print(f"  « {r['texte']} » ({r.get('site', 'fr')}) : erreur recherche {ex}")
        time.sleep(2)
    # âge d'une annonce sans date : les numéros Vinted croissent d'environ 13 millions par jour,
    # et le plus grand numéro vu dans les annonces les plus récentes correspond à « maintenant »
    ids = [int(it["id"]) for _r, _b, items in resultats for it in items if str(it["id"]).isdigit()]
    if ids:
        id_max = max(ids)
        vitesse = vitesse_ids(etat, id_max)
        for _r, _b, items in resultats:
            for it in items:
                if not it.get("_ts") and str(it["id"]).isdigit():
                    it["_ts"] = time.time() - max(0, id_max - int(it["id"])) / vitesse * JOUR
                    it["_ts_estime"] = True

    for r, base, items in resultats:
        nouveaux = 0
        for it in items:
            iid = str(it["id"])
            if iid in vus or iid in en_attente:
                continue
            nouveaux += 1
            vus[iid] = time.time()
            try:
                piste = analyser(it, base, cfg, vinted, stats)
            except Exception as ex:
                print(f"  erreur d'analyse {iid} : {ex}")
                continue
            if DEBUG and (piste or a_l_intention_d_acheter(vb.norm(it.get("title") or ""))):
                print(f"  {'✅' if piste else '❌'} {it.get('title')!r} {it.get('url')}")
            if piste:
                attente.append(piste)
                en_attente.add(iid)
                stats["pistes trouvées"] += 1
        print(f"  « {r['texte']} » ({r.get('site', 'fr')}) : {len(items)} annonces, {nouveaux} nouvelles")

    # envoi : les meilleures pistes et les plus récentes d'abord, sans inonder Telegram
    attente.sort(key=lambda p: (p["niveau"], p.get("ts") or p["trouve"]), reverse=True)
    envoyees, reste = 0, []
    delai = float(cfg["recontacter_apres_jours"]) * JOUR
    for p in attente:
        if p["user_id"] and time.time() - contacts.get(p["user_id"], 0) < delai:
            stats["personne déjà envoyée récemment"] += 1
            continue
        if envoyees >= int(cfg["max_alertes_par_passage"]):
            reste.append(p)
            continue
        texte = construire_message(p, cfg)
        if not token5 and token:
            texte = "👥 <b>[Bot 5 · clients box]</b>\n" + texte
        print(f"  👥 [bot 5] niveau {p['niveau']} {p['type']} : {p['titre']} -> {p['url']}")
        if token and chat_id:
            try:
                vb.send_telegram(token, chat_id, texte, None, p["item_id"] if token5 else None)
            except Exception as ex:
                print(f"  erreur Telegram (bot 5) : {ex}")
                reste.append(p)
                continue
        else:
            stats["bot 5 : pas de token Telegram (test)"] += 1
            if DEBUG:
                print(texte)
        if p["user_id"]:
            contacts[p["user_id"]] = time.time()
        envoyees += 1
        stats["alertes envoyées"] += 1
        time.sleep(1)
    etat["attente"] = reste[:200]
    if reste:
        stats["pistes en attente (envoyées aux passages suivants)"] = len(reste)

    maintenant = time.time()
    etat["vus"] = dict(sorted(((k, t) for k, t in vus.items() if maintenant - t < 120 * JOUR),
                              key=lambda kv: kv[1])[-30000:])
    etat["contacts"] = {k: t for k, t in contacts.items() if maintenant - t < 180 * JOUR}
    etat["premier_passage_fait"] = True
    vb.ecrire_json(ETAT_FILE, etat)
    print("Bilan :", dict(stats) or "rien de nouveau")


if __name__ == "__main__":
    duree = float(os.environ.get("BOUCLE_MINUTES", "50"))
    pause = float(os.environ.get("PAUSE_SECONDES", "60"))
    fin = time.time() + duree * 60
    tour = 0
    while True:
        tour += 1
        print(f"===== Passage {tour} ({time.strftime('%H:%M:%S')}) =====", flush=True)
        try:
            main()
        except Exception as ex:
            print("Erreur pendant le passage :", ex, flush=True)
        if time.time() + pause > fin:
            break
        time.sleep(pause)
