"""Bot 4 : mode (Nike running / tech, Under Armour, Stone Island) + chaussures en 46, pas chère sur Vinted.

Même principe que le bot 3 : le prix habituel de chaque famille d'articles est appris sur Vinted
(35e centile des annonces vues) et une alerte part quand une annonce est à SEUIL × ce prix ou moins.
"""
import os
import re
import time
from urllib.parse import quote_plus

import vinted_bot as vb
from consoles_bot import ref_prix, ajouter_ref, etranger

SEEN_FILE = "mode_seen.json"
REF_FILE = "mode_ref.json"
SEUIL = float(os.environ.get("MODE_SEUIL", "0.60"))
JOUR = 86400
RATIO_MIN = 0.30          # sous 30 % du prix habituel : presque toujours une contrefaçon
VENDEUR_MIN_AVIS = 3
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
PRODUITS = [
    ("Nike Phenom Elite", "nike phenom elite", NIKE, ["phenom"], CHAUSSURES, 20),
    ("Nike Division", "nike division", NIKE, ["division"], CHAUSSURES, 15),
    ("Nike Trail (vêtements)", "nike trail veste pantalon", NIKE, ["trail"], CHAUSSURES + ["pegasus", "wildhorse", "terra"], 15),
    ("Nike Dri-FIT ADV", "nike dri fit adv", NIKE, ["adv"], CHAUSSURES, 12),
    ("Nike Aeroswift", "nike aeroswift", NIKE, ["aeroswift"], CHAUSSURES, 12),
    ("Nike Storm-FIT", "nike storm fit", NIKE, ["storm fit", "stormfit"], CHAUSSURES, 12),  # pas « Therma-FIT Storm Football » (nom d'équipe, envoyée le 02/12)
    ("Nike Tech Fleece", "nike tech fleece", NIKE, ["tech"], CHAUSSURES, 25),
    ("Nike ACG", "nike acg", NIKE, ["acg"], CHAUSSURES, 20),
    ("Nike gilet / sans manches running", "nike gilet sans manche running", NIKE, ["gilet", "sans manche", "sans manches", "vest"], CHAUSSURES, 12),
    # chaussures : uniquement en pointure 46 (voir POINTURE)
    ("Nike TN (Air Max Plus) 46", "nike tn air max plus 46", NIKE, ["tn", "air max plus", "airmax plus"], [], 45),
    ("Nike Shox 46", "nike shox 46", NIKE, ["shox"], [], 40),
    ("Nike Vomero 46", "nike vomero 46", NIKE, ["vomero"], [], 40),
    ("Nike Air Max 95 46", "nike air max 95 46", NIKE, ["95"], [], 40),
    ("Under Armour veste", "under armour veste", UA, ["veste", "jacket", "coupe vent", "doudoune", "parka"], CHAUSSURES, 10),
    ("Under Armour gilet", "under armour gilet", UA, ["gilet", "sans manche", "sans manches", "vest"], CHAUSSURES, 10),
    ("Under Armour bas (pantalon / jogging)", "under armour pantalon jogging", UA, ["pantalon", "jogging", "jogger", "bas", "survetement", "pants", "legging"], CHAUSSURES, 10),
    # Stone Island : toutes les pièces sauf t-shirts / polos (30/11 16 h 18)
    ("Stone Island veste / blouson", "stone island veste", SI, ["veste", "blouson", "jacket", "coupe vent", "parka", "windbreaker", "anorak", "softshell", "soft shell", "shell"], SI_PAS_PIECE, 80),
    ("Stone Island doudoune", "stone island doudoune", SI, ["doudoune", "down", "puffer"], SI_PAS_PIECE, 110),
    ("Stone Island overshirt / surchemise", "stone island overshirt", SI, ["overshirt", "surchemise", "chemise"], SI_PAS_PIECE, 60),
    ("Stone Island gilet / sans manches", "stone island gilet", SI, ["gilet", "sans manche", "sans manches", "vest"], SI_PAS_PIECE, 60),
    ("Stone Island sweat / hoodie", "stone island sweat", SI, ["sweat", "hoodie", "sweatshirt", "crewneck", "zip"], SI_PAS_PIECE, 45),
    ("Stone Island pull", "stone island pull", SI, ["pull", "pullover", "maille", "tricot", "knit"], SI_PAS_PIECE, 45),
    ("Stone Island pantalon / jogging / cargo", "stone island pantalon", SI, ["pantalon", "jogging", "jogger", "cargo", "bas", "survetement"], SI_PAS_PIECE, 45),
    ("Stone Island short", "stone island short", SI, ["short", "shorts", "bermuda"], SI_PAS_PIECE, 30),
    ("Stone Island ensemble", "stone island ensemble", SI, ["ensemble"], SI_PAS_PIECE, 80),
    ("Stone Island bonnet / casquette", "stone island bonnet casquette", SI, ["bonnet", "casquette", "cap", "beanie", "bob"], SI_PAS_PIECE, 25),
    ("Stone Island sacoche / sac", "stone island sacoche", SI, ["sacoche", "sac", "banane", "bag"], SI_PAS_PIECE, 35),
]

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


def message(nom, item, prix, ref, ratio):
    e = vb.html.escape
    marque, taille = taille_et_marque(item)
    url = item.get("url") or f"https://www.vinted.fr/items/{item.get('id')}"
    return (
        f"👟 <b>{e(nom)}</b> à <b>{vb.euros(prix)}</b>\n"
        f"📉 {round(ratio * 100)} % du prix habituel sur Vinted ({vb.euros(ref)})\n"
        + (f"📏 Taille : {e(taille)}\n" if taille else "")
        + f"📝 {e(item.get('title') or '')}\n"
        f"⚠️ Vérifie l'étiquette, le logo et les coutures sur les photos (contrefaçons fréquentes)\n"
        f"<a href=\"{e(url)}\">👉 Voir l'annonce</a>"
    )


def main():
    token = os.environ.get("TELEGRAM_TOKEN_4")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    seen = vb.load_json(SEEN_FILE, {})
    refs = vb.load_json(REF_FILE, {})
    alertes = seen.setdefault("_alertes", {})
    vinted = vb.Vinted()
    stats = __import__("collections").Counter()
    for nom, recherche, marques, requis, exclus, plancher in PRODUITS:
        url = f"https://www.vinted.fr/catalog?search_text={quote_plus(recherche)}&order=newest_first"
        base, params = vb.url_to_api(url)
        known = set(seen.get(nom, []))
        premiere_fois = not known
        try:
            items = vinted.search(base, params, known, max_pages=4 if premiere_fois else 1)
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
            if premiere_fois or ref is None:
                stats["référence en construction"] += 1
                continue
            ratio = prix / ref
            if ratio > SEUIL:
                stats["prix normal"] += 1
                continue
            if prix < plancher:
                stats["trop bas pour être sérieux"] += 1
                continue
            if ratio < RATIO_MIN:
                stats["prix bien trop bas : probablement un faux"] += 1
                continue
            desc = vb.norm((vinted.details("https://www.vinted.fr", item["id"]) or {}).get("description") or "")
            if vb.find_words(desc, FAUX_DESCRIPTION) or vb.find_words(tn, FAUX_DESCRIPTION):
                stats["description : contrefaçon"] += 1
                continue
            vendeur_infos = vinted.user("https://www.vinted.fr", (item.get("user") or {}).get("id")) or {}
            if int(vendeur_infos.get("feedback_count") or 0) < VENDEUR_MIN_AVIS:
                stats["vendeur sans assez d'évaluations"] += 1
                continue
            vendeur = str((item.get("user") or {}).get("id") or "")
            cle = f"{vendeur}|{tn}"
            if cle in alertes and time.time() - alertes[cle] < 7 * JOUR:
                stats["déjà envoyée"] += 1
                continue
            alertes[cle] = time.time()
            stats["alertes envoyées"] += 1
            print(f"  🔥 [bot 4] {item.get('title')} -> {round(ratio * 100)} % ({nom}, réf {ref:.0f} €)")
            if token and chat_id:
                try:
                    vb.send_telegram(token, chat_id, message(nom, item, prix, ref, ratio), (item.get("photo") or {}).get("url"))
                except Exception as ex:
                    print(f"  erreur Telegram (bot 4) : {ex}")
            else:
                stats["bot 4 : pas de TELEGRAM_TOKEN_4"] += 1
            vb.ecrire_json(SEEN_FILE, seen)
            time.sleep(1)
        seen[nom] = ([str(i.get("id")) for i in items] + seen.get(nom, []))[:1500]
        time.sleep(2)
    for k in [k for k, t in alertes.items() if time.time() - t > 7 * JOUR]:
        del alertes[k]
    vb.ecrire_json(SEEN_FILE, seen)
    vb.ecrire_json(REF_FILE, refs)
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
