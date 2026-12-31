"""Bot 4 : bas running Nike (pantalons / joggings) authentiques, taille M, à n'importe quel prix (06/12).

Même principe que le bot 3 : le prix habituel de chaque famille d'articles est appris sur Vinted
(35e centile des annonces vues) et une alerte part quand une annonce est à SEUIL × ce prix ou moins.
"""
import json
import os
import re
import time
from urllib.parse import quote_plus

import vinted_bot as vb
import verif_photos as vp
from consoles_bot import ref_prix, ajouter_ref, etranger

SEEN_FILE = "mode_seen.json"
REF_FILE = "mode_ref.json"
SEUIL = float(os.environ.get("MODE_SEUIL", "0.60"))
JOUR = 86400
RATIO_MIN = 0.30          # sous 30 % du prix habituel : presque toujours une contrefaçon
VENDEUR_MIN_AVIS = 3
NOTE_MIN = 0.90           # note Vinted ≥ 4,5 / 5
PHOTOS_MIN = 2
FAUX_DESCRIPTION = ["rep", "reps", "replica", "replique", "copie", "1 1", "qualite 1 1", "aaa", "top qualite",
                    "haute qualite", "meilleure qualite", "imitation", "contrefacon", "non authentique", "pas authentique",
                    "pas original", "non original", "inspire", "style nike", "comme l original", "sans boite fake",
                    "dupe", "dupes", "ua quality", "batch", "pk batch", "lj batch", "g batch", "badge brode", "sans badge",
                    "badge non original", "qualite premium", "premium quality", "made in china",
                    "sans logo", "sans logos", "logo retire", "logos retires"]
NIKE = ["nike"]
UA = ["under armour", "underarmour", "under armor", "ua"]
CHAUSSURES = ["chaussure", "chaussures", "basket", "baskets", "sneakers", "pointure"]
# chaussures hors des familles « 46 » (« Nike ACG boots » envoyée le 30/11, « Nike acg okwahn II » le 03/12, « Nike ACG Air Exploraid (40-41) » le 05/12) : jamais dans les familles vêtements
MOTS_CHAUSSURE = CHAUSSURES + ["sneaker", "boots", "boot", "bottes", "botte", "bottines", "bottine", "shoes", "shoe",
                               "trainers", "sandales", "sandale", "claquettes", "claquette", "mules", "mountain fly",
                               "gaiadome", "lowcate", "watercat", "air max", "tn", "shox", "vomero", "pegasus", "zegama",
                               "wildhorse", "ultrafly", "air zoom", "react", "crampons", "air mada", "rufus",
                               "okwahn", "exploraid", "ispa", "mowabb", "moc", "lowcate", "torre", "mada", "zoom gaiadome", "cyclone", "pocket knife",
                               "schuhe", "winterschuhe", "laufschuhe", "turnschuhe", "stiefel", "schoenen", "zapatillas", "scarpe"]
SI = ["stone island", "stoneisland", "stone isl"]
SI_PAS_PIECE = ["badge seul", "badge uniquement", "patch seul", "patch uniquement", "boussole seule", "boutons", "etiquette",
                "boite", "sticker", "porte cle", "pins"]
POINTURE = "46"
FAMILLES_CHAUSSURES = {"Nike TN (Air Max Plus) 46", "Nike Shox 46", "Nike Vomero 46", "Nike Air Max 95 46"}
# pas de t-shirts / polos, pas de pièces anciennes (30/11 16 h 18)
T_SHIRTS = ["t shirt", "tee shirt", "tshirt", "tee", "polo", "debardeur", "maillot", "camiseta", "camisetas", "maglietta",
            "maglia", "playera", "polera", "shirt", "shirts", "laufshirt", "funktionsshirt", "trikot"]
ANCIEN = ["vintage", "ancien", "ancienne", "anciens", "anciennes", "retro", "old", "oldschool", "old school", "90s", "90 s",
          "annees 90", "annee 90", "2000s", "y2k", "archive", "archives", "ancienne collection", "collector", "rare vintage"]
# année de collection ancienne dans le titre (« 2003 Stone Island micro ribbed overshirt » envoyée le 30/11)
ANNEE_ANCIENNE = re.compile(r"(?<![0-9])(?:19[5-9][0-9]|200[0-9]|201[0-5])(?![0-9])")

# annonces étrangères (allemand, néerlandais, anglais, italien, espagnol…) et articles femme : pas le style recherché
ETRANGER_MODE = ["hose", "jas", "jacke", "jacket men", "jacket", "windbreaker", "broek", "trui", "vest men", "pants", "trousers", "joggers",
                 "pantaloni", "giacca", "chaqueta", "pantalones", "calca", "herren", "damen", "heren", "dames", "uomo",
                 "donna", "hombre", "mujer", "talla", "camiseta", "sudadera", "mens", "men s", "size", "new", "used", "for", "with", "and", "the",
                 "mallas", "largas", "largo", "cortas", "corto", "chandal", "chaleco", "abrigo", "zapatillas", "cortavientos",
                 "felpa", "giubbotto", "maglia", "pantaloncini", "casaco", "jaqueta",
                 # italien (« Leggings da corsa … Taglia S », « Nike Shox nere con dettagli », 01/12)
                 "taglia", "da corsa", "nere", "nero", "nera", "con", "dettagli", "scarpe", "uomo", "giubbino", "tuta",
                 "leggings", "legging",
                 # italien couleurs (« Ventina Overshirt Stone Island arancione » envoyée le 02/12)
                 "arancione", "arancio", "bianco", "bianca", "grigio", "grigia", "rosso", "rossa", "giallo", "gialla",
                 "marrone", "azzurro", "nuovo", "nuova", "usato", "giubbotto", "sovracamicia", "camicia",
                 # italien / anglais (« Smanicato termico Nike Acg », « Nike ACG … Outdoor Hiking Unisex Cap » envoyées le 03/12)
                 "smanicato", "smanicati", "termico", "termica", "hiking",
                 # italien (« Cappello Dri Fit adv Nike » envoyée le 03/12)
                 "cappello", "cappellino", "berretto",
                 # italien pluriels (« Set 2 cappellini Nike Club Cap Dri-FIT ADV bianchi » envoyée le 04/12)
                 "cappellini", "cappelli", "berretti", "bianchi", "bianche", "neri", "grigi", "rossi", "blu scuro",
                 # allemand composé (« Original Nike ACG Strickjacke » envoyée le 01/12)
                 "strickjacke", "trainingsjacke", "laufjacke", "regenjacke", "sweatjacke", "kapuzenjacke", "funktionsjacke",
                 "winterjacke", "ubergangsjacke", "jogginghose", "trainingshose", "laufhose", "weste", "laufweste",
                 "gr", "wei", "dunkelblau", "hellblau", "schwarz", "grau", "weiss", "blau", "rot", "grun", "laufen",
                 # allemand chaussures (« Nike ACG Winterschuhe Größe 38 » envoyée le 01/12 ; « Größe » devient « groe »)
                 "groe", "grosse", "groesse", "schuhe", "winterschuhe", "laufschuhe", "turnschuhe", "stiefel",
                 # portugais (« Calções de corrida Nike Aeroswift » envoyée le 03/12)
                 "calcoes", "calcao", "corrida", "tamanho", "casaco", "camisola", "calcas",
                 # portugais couleurs (« Sweat Nike ACG rework patchwork cinzento e vermelho » envoyée le 04/12)
                 "cinzento", "cinzenta", "cinza", "vermelho", "vermelha", "preto", "preta", "branco", "branca",
                 "azul", "amarelo", "castanho", "homem", "usado", "usada", "novo", "nova",
                 # espagnol (« Gorro Nike ACG » envoyée le 04/12)
                 "gorro", "gorra", "gorros", "gorras",
                 # espagnol (« Nike acg pantalon de montaña » envoyée le 05/12)
                 "montana", "senderismo", "montanismo",
                 # allemand (« Nike ACG Cap Neu » envoyée le 05/12)
                 "neu", "neuwertig", "getragen", "mutze", "kappe", "kaum", "unisex herren",
                 # italien pluriels (« Nike Air Max Plus TN Arancioni/Gialle – Numero 46 » envoyée le 05/12)
                 "arancioni", "gialle", "gialli", "azzurre", "azzurri", "verdi", "viola"]
FEMME = ["femme", "femmes", "women", "womens", "women s", "woman", "wmns", "w", "lady", "ladies", "fille", "damen", "dames",
         # « Nike Aeroswift Running Crop Top weiß Mesh S » envoyée le 04/12 (« weiß » devient « wei »)
         "crop", "crop top", "brassiere", "bra"]

# nom, recherche Vinted, marques acceptées, mots obligatoires (au moins un), mots interdits en plus, prix plancher (€)
# 06/12 9 h 27 : uniquement les BAS running Nike (pantalons / joggings), taille M, n'importe quel prix, authentiques
BAS = ["pantalon", "pantalons", "jogging", "joggings", "jogger", "joggers", "bas", "bas de survetement", "track pant",
       "pant", "pants"]
PAS_BAS = ["veste", "jacket", "sweat", "hoodie", "haut", "gilet", "coupe vent", "doudoune", "polaire", "short", "shorts",
           "collant", "collants", "legging", "leggings", "tights", "brassiere", "manches", "zip", "half zip", "t shirt",
           "debardeur", "casquette", "bonnet", "chaussettes", "sac", "ensemble",
           # « Pull à capuche Nike Phénom Élite bleu ciel » envoyée au bot 4 le 24/12 : un haut, pas un bas
           "pull", "pullover", "capuche", "sweatshirt", "crewneck", "maillot", "tee shirt", "tshirt", "anorak"]
TAILLE = "M"
# 09/12 20 h 56 (URGENT) : UNIQUEMENT les Phenom Elite, taille M, authentiques, 90 € maximum
PRIX_MAX = 90.0
PRODUITS = [
    ("Nike Phenom Elite (bas)", "nike phenom elite", NIKE, ["phenom"], CHAUSSURES + PAS_BAS, 20),
    ("Nike Phenom Elite (pantalon)", "phenom elite pantalon", NIKE, ["phenom"], CHAUSSURES + PAS_BAS, 20),
    ("Nike Phenom Elite (jogging)", "jogging nike phenom elite", NIKE, ["phenom"], CHAUSSURES + PAS_BAS, 20),
    ("Nike Phenom Elite (M)", "phenom elite m", NIKE, ["phenom"], CHAUSSURES + PAS_BAS, 20),
]
FAMILLES_SANS_MOT_BAS = {"Nike Phenom Elite (bas)", "Nike Phenom Elite (pantalon)", "Nike Phenom Elite (jogging)", "Nike Phenom Elite (M)"}  # le Phenom Elite est un pantalon : « Nike Phenom Elite noir » suffit


def taille_m(item, tn):
    _m, taille = taille_et_marque(item)
    premiere = vb.norm(taille.split("/")[0]) if taille else ""
    # 31/12 : une autre taille écrite dans le titre (« taille L ») l'emporte sur le champ Vinted
    autre = re.search(r"(?:taille|size|\bt)\s*:?\s*(xxs|xs|s|l|xl|xxl|xxxl|2xl|3xl)(?![a-z0-9])", tn)
    if autre:
        return False
    if premiere:
        return premiere == TAILLE.lower()
    return bool(re.search(r"(?:taille|size|t)\s*m(?![a-z])", tn))

INTERDITS = [
    # contrefaçon / pas la vraie marque
    "style nike", "type nike", "facon nike", "inspire", "inspiree", "replica", "replique", "copie", "imitation",
    "contrefacon", "fake", "reps", "rep", "dupe", "similaire", "comme nike", "non original", "pas original",
    # enfants
    "enfant", "enfants", "junior", "kids", "kid", "bebe", "garcon", "fillette", "boys", "girls", "youth",
    "2 ans", "3 ans", "4 ans", "5 ans", "6 ans", "7 ans", "8 ans", "9 ans", "10 ans", "11 ans", "12 ans", "13 ans",
    "14 ans", "16 ans", "xs enfant",
    # pas l'article
    "recherche", "cherche", "echange", "boite vide", "boite seule", "lacets", "semelles", "image", "poster",
    "sticker", "patch", "etiquette seule",
    # accessoire seul (« Arm sleeve / manchon Nike ACG UV cooling » envoyée le 04/12)
    "manchon", "manchons", "arm sleeve", "arm sleeves", "armsleeve",
]


# taille enfant écrite collée ou en mois (« 10ans », « 140 cm », « 18 mois »)
AGE_ENFANT = re.compile(r"(?<![a-z0-9])(?:[2-9]|1[0-6]) ?ans(?![a-z0-9])|(?<![a-z0-9])\d{1,2} ?mois(?![a-z0-9])"
                        r"|(?<![a-z0-9])1[0-6]\d ?cm(?![a-z0-9])")


def taille_et_marque(item):
    box = item.get("item_box") or {}
    first = (box.get("first_line") or "").strip()
    second = (box.get("second_line") or "").strip()
    taille = second.split("·")[0].strip() if second else ""
    return first, taille


def message(nom, item, prix, ref, ratio, c):
    e = vb.html.escape
    marque, taille = taille_et_marque(item)
    url = item.get("url") or f"https://www.vinted.fr/items/{item.get('id')}"
    note = " · note " + str(round(float(c["note"]) * 5, 1)).replace(".", ",") + "/5" if c.get("note") is not None else ""
    prix_txt = f" ({round(ratio * 100)} % du prix habituel)" if ratio else ""
    return (
        f"🏃 <b>{e(nom)}</b> à <b>{vb.euros(prix)}</b>{prix_txt}\n"
        + (f"📏 Taille : {e(taille)}\n" if taille else "")
        + f"📝 {e(item.get('title') or '')}\n"
        f"✅ Contrôles passés : marque Nike déclarée, aucun mot de contrefaçon, prix cohérent avec un vrai, "
        f"vendeur {c['avis']} évaluations{note}"
        + (", preuve d'achat mentionnée" if c.get("preuve") else "") + "\n"
        f"🔍 Avant d'acheter : demande une photo de l'étiquette intérieure et tape le code style (ex. FB7529-010) sur nike.com\n"
        f"<a href=\"{e(url)}\">👉 Voir l'annonce</a>"
    )


def message_verifie(a, v):
    e = vb.html.escape
    c = a.get("controle") or {}
    note = " · note " + str(round(float(c["note"]) * 5, 1)).replace(".", ",") + "/5" if c.get("note") is not None else ""
    points = "".join(f"   • {e(str(p))}\n" for p in (v.get("points") or [])[:6])
    return (
        f"🏃 <b>{e(a.get('modele', ''))}</b> à <b>{vb.euros(a.get('prix') or 0)}</b>\n"
        + (f"📏 Taille : {e(a.get('taille') or '')}\n" if a.get("taille") else "")
        + f"📝 {e(a.get('titre') or '')}\n"
        + (f"🔎 <b>Vérifié sur les photos</b> : {e(v.get('raison') or 'aucun signe de contrefaçon')}\n{points}"
           if v.get("authentique") is True else
           f"⚠️ <b>Aucun signe de faux, mais étiquette non visible</b> : demande une photo de l'étiquette intérieure (code style) avant d'acheter.\n{points}")
        +
        f"👤 Vendeur {c.get('avis', '?')} évaluations{note}\n"
        f"<a href=\"{e(a.get('url') or '')}\">👉 Voir l'annonce</a>"
    )


def envoyer_verdicts(token, chat_id, stats):
    """Envoie les annonces que Claude a jugées authentiques sur photos (une seule fois chacune)."""
    a_pousser = False
    for iid, d, verdict, annonce in vp.verdicts_a_envoyer():
        # règle du 09/12 : seulement les Phenom Elite à 90 € max (les anciennes annonces de la file sont écartées)
        titre_n = vb.norm(annonce.get("titre") or "")
        if float(annonce.get("prix") or 0) > PRIX_MAX or not vb.find_words(titre_n, ["elite"]) or "phenom" not in titre_n:
            stats["file : hors règle Phenom Elite ≤ 90 €"] += 1
            vp.marquer_envoye(d)
            a_pousser = True
            continue
        # REGLES (06/12 et 09/12) : seulement les annonces JUGÉES authentiques sur photos ;
        # étiquette non visible / « probable » = jamais envoyé
        probable = False
        if (verdict.get("authentique") is True or probable) and token and chat_id:
            try:
                vb.send_telegram(token, chat_id, message_verifie(annonce, verdict), annonce.get("photo"))
                if probable:
                    stats["alertes envoyées (aucun signe de faux, étiquette à demander)"] += 1
                stats["alertes envoyées (authentiques sur photos)"] += 1
                print(f"  🔥 [bot 4] authentique : {annonce.get('titre')} ({vb.euros(annonce.get('prix') or 0)})")
            except Exception as ex:
                print(f"  erreur Telegram (bot 4) : {ex}")
                continue
            time.sleep(1)
        elif verdict.get("authentique") is not True:
            stats["refusées sur photos"] += 1
        vp.marquer_envoye(d)
        a_pousser = True
    if a_pousser:
        vp.pousser("Verdicts traités")


def main():
    token = os.environ.get("TELEGRAM_TOKEN_4")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    seen = vb.load_json(SEEN_FILE, {})
    refs = vb.load_json(REF_FILE, {})
    alertes = seen.setdefault("_alertes", {})
    vinted = vb.Vinted()
    stats = __import__("collections").Counter()
    vp.preparer()
    # annonces déjà en file sans verdict : Gemini les vérifie tout de suite (30 par passage au plus)
    if os.environ.get("GEMINI_API_KEY") and os.path.isdir(vp.DOSSIER):
        faits = 0
        for iid in sorted(os.listdir(vp.DOSSIER)):
            d = os.path.join(vp.DOSSIER, iid)
            if faits >= 30 or not os.path.isfile(os.path.join(d, "annonce.json")) or os.path.exists(os.path.join(d, "verdict.json")):
                continue
            if vp.verifier_gemini(d, json.load(open(os.path.join(d, "annonce.json")))) is not None:
                faits += 1
                stats["vérifiées tout de suite (Gemini)"] += 1
    envoyer_verdicts(token, chat_id, stats)
    a_revoir = set()
    for nom, recherche, marques, requis, exclus, plancher in PRODUITS:
        url = f"https://www.vinted.fr/catalog?search_text={quote_plus(recherche)}&order=newest_first"
        base, params = vb.url_to_api(url)
        known = set(seen.get(nom, []))
        premiere_fois = not known
        try:
            items = vinted.search(base, params, known, max_pages=10 if premiere_fois else 2)
        except Exception as ex:
            print(f"  {nom} : erreur recherche {ex}")
            continue
        for item in [i for i in items if str(i.get("id")) not in known]:
            marque, _taille = taille_et_marque(item)
            tn = vb.norm(item.get("title") or "")
            tm = vb.norm(marque + " " + (item.get("title") or ""))
            if not vb.find_words(tm, marques):
                stats["autre marque"] += 1
                continue
            if not vb.find_words(tn, requis) or (exclus and vb.find_words(tn, exclus)):
                stats["autre article"] += 1
                continue
            if nom not in FAMILLES_SANS_MOT_BAS and not vb.find_words(tn, BAS):
                stats["pas un bas (pantalon / jogging)"] += 1
                continue
            if not taille_m(item, tn):
                stats["pas en taille M"] += 1
                continue
            if etranger(item.get("title")) or vb.find_words(tn, ETRANGER_MODE):
                stats["annonce étrangère"] += 1
                continue
            if vb.find_words(tn, T_SHIRTS):
                stats["t-shirt / polo"] += 1
                continue
            if vb.find_words(tn, ANCIEN) or ANNEE_ANCIENNE.search(tn) or "satisfaisant" in vb.norm(str(item.get("status") or "")):
                stats["pièce ancienne / usée"] += 1
                continue
            if nom not in FAMILLES_CHAUSSURES and vb.find_words(tn, MOTS_CHAUSSURE):
                stats["chaussure hors familles 46"] += 1
                continue
            if nom in FAMILLES_CHAUSSURES:
                _m, taille = taille_et_marque(item)
                pointures = re.findall(r"\d{2}(?:[.,]5)?", taille + " " + tn)
                if POINTURE not in pointures:
                    stats["chaussure pas en 46"] += 1
                    continue
            if vb.find_words(tn, FEMME):
                stats["article femme"] += 1
                continue
            if vb.find_words(tn, INTERDITS) or AGE_ENFANT.search(tn + " " + vb.norm(taille_et_marque(item)[1] or "")):
                stats["contrefaçon / enfant / pas l'article"] += 1
                continue
            prix = vb.amount(item.get("total_item_price")) or vb.amount(item.get("price"))
            if not prix:
                continue
            ref = ref_prix(refs, nom)
            ajouter_ref(refs, nom, item.get("id"), prix)
            # 06/12 9 h 40 : on envoie aussi les annonces déjà en ligne (pas seulement les nouvelles)
            ratio = prix / ref if ref else None
            # --- contrôles d'authenticité (le prix lui-même n'est pas un critère, sauf s'il trahit un faux) ---
            if vb.norm(marque) != "nike":
                stats["authenticité : marque Vinted pas « Nike »"] += 1
                continue
            if prix > PRIX_MAX:
                stats["plus de 90 €"] += 1
                continue
            if not vb.find_words(tn, ["elite"]):
                stats["pas un Phenom ELITE"] += 1
                continue
            if prix < plancher or (ratio is not None and ratio < RATIO_MIN):
                stats["authenticité : prix trop bas pour un vrai"] += 1
                continue
            nb_photos = len(item.get("photos") or [])  # les résultats de recherche n'en donnent qu'une : pas un critère
            desc = vb.norm((vinted.details("https://www.vinted.fr", item["id"]) or {}).get("description") or "")
            if vb.find_words(desc, FAUX_DESCRIPTION) or vb.find_words(tn, FAUX_DESCRIPTION):
                stats["description : contrefaçon"] += 1
                continue
            vendeur_infos = vinted.user("https://www.vinted.fr", (item.get("user") or {}).get("id")) or {}
            nb_avis = int(vendeur_infos.get("feedback_count") or 0)
            note = vendeur_infos.get("feedback_reputation")
            if nb_avis < VENDEUR_MIN_AVIS:
                stats["authenticité : vendeur avec trop peu d'évaluations"] += 1
                continue
            if note is not None and float(note) < NOTE_MIN:
                stats["authenticité : vendeur mal noté"] += 1
                continue
            preuve = vb.find_words(desc, ["facture", "ticket", "preuve d achat", "achete chez nike", "achete sur nike",
                                          "nike store", "snkrs", "code style", "etiquette interieure"])
            controle = dict(avis=nb_avis, note=note, photos=nb_photos, preuve=bool(preuve))
            vendeur = str((item.get("user") or {}).get("id") or "")
            cle = f"{vendeur}|{tn}"
            if cle in alertes and time.time() - alertes[cle] < 7 * JOUR:
                stats["déjà envoyée"] += 1
                continue
            if not vp.place_libre():
                stats["file de vérification pleine (repassera plus tard)"] += 1
                a_revoir.add(str(item.get("id")))
                continue
            # 06/12 10 h 08 : plus d'envoi direct. Les photos partent en vérification (Claude les regarde),
            # et seules les annonces jugées authentiques sont envoyées (voir verdicts plus bas).
            _m, taille = taille_et_marque(item)
            n = vp.mettre_en_file(vinted, "https://www.vinted.fr", item, dict(
                id=item.get("id"), modele=nom, titre=item.get("title"), prix=prix, taille=taille,
                url=item.get("url") or f"https://www.vinted.fr/items/{item.get('id')}",
                photo=(item.get("photo") or {}).get("url"), description=desc[:1500], controle=controle,
                prix_habituel=round(ref) if ref else None))
            alertes[cle] = time.time()
            if n > 0:
                stats["mises en vérification photos"] += 1
                print(f"  📸 [bot 4] en vérification : {item.get('title')} ({n} photos)")
                # vérification immédiate par Gemini si la clé existe ; sinon Claude vérifie toutes les heures
                d = os.path.join(vp.DOSSIER, str(item.get("id")))
                v = vp.verifier_gemini(d, json.load(open(os.path.join(d, "annonce.json"))))
                if v is not None:
                    stats["vérifiées tout de suite (Gemini)"] += 1
                    envoyer_verdicts(token, chat_id, stats)
            elif n == 0:
                stats["pas de photo récupérable"] += 1
            vb.ecrire_json(SEEN_FILE, seen)
        seen[nom] = ([str(i.get("id")) for i in items if str(i.get("id")) not in a_revoir] + seen.get(nom, []))[:1500]
        time.sleep(2)
    for k in [k for k, t in alertes.items() if time.time() - t > 7 * JOUR]:
        del alertes[k]
    vb.ecrire_json(SEEN_FILE, seen)
    vb.ecrire_json(REF_FILE, refs)
    vp.nettoyer()
    vp.pousser()
    print("Références :", {n: (round(ref_prix(refs, n)) if ref_prix(refs, n) else f"{len(refs.get(n, {}))} prix") for n, *_ in PRODUITS})
    print("Bilan :", dict(stats) or "rien de nouveau")


if __name__ == "__main__":
    duree = float(os.environ.get("BOUCLE_MINUTES", "50"))
    pause = float(os.environ.get("PAUSE_SECONDES", "45"))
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
