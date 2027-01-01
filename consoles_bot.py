"""Bot 3 : consoles et jeux rétro sous-évalués sur Vinted.

Le prix de référence de chaque produit est calculé à partir des annonces Vinted elles-mêmes
(médiane des prix vus, mise à jour en continu). Une alerte part quand une annonce est à
SEUIL × la médiane ou moins, sans mot qui indique une panne, une boîte vide ou un accessoire seul.
"""
import json
import os
import re
import statistics
import time
from urllib.parse import quote_plus

import vinted_bot as vb

SEEN_FILE = "consoles_seen.json"
REF_FILE = "consoles_ref.json"
SEUIL = float(os.environ.get("CONSOLES_SEUIL", "0.60"))
MIN_ECHANTILLON = 15
JOUR = 86400
# prix maximum crédible d'occasion (€, frais compris) : au-dessus, l'annonce ne compte pas dans la référence
# (des centaines d'annonces « PS5 Digital » à 700-1000 € gonflaient la médiane à 736 €, au-dessus de la PS5 lecteur)
PLAFONDS = {
    "Nintendo Switch OLED": 350, "Nintendo Switch Lite": 220, "Nintendo Switch (classique)": 300,
    "PS5 (lecteur)": 550, "PS5 Digital": 450, "PS4 Pro": 350, "PS4 Slim": 280,
    "Xbox Series X": 500, "Xbox Series S": 300, "Steam Deck": 700, "Game Boy Color": 200,
    "Game Boy Advance SP": 250, "Nintendo DS Lite": 150, "New 3DS XL": 350, "3DS XL": 300, "PSP": 200,
    "PS Vita": 300, "GameCube": 300, "Pokémon Cristal (GBC)": 250, "Pokémon Émeraude (GBA)": 250,
    "Pokémon Or HeartGold (DS)": 300, "Pokémon Argent SoulSilver (DS)": 300,
}

# nom, recherche Vinted, mots obligatoires (tous), mots interdits en plus, prix plancher (€)
PRODUITS = [
    ("Nintendo Switch OLED", "switch oled", ["oled"], ["lite"], 120),
    ("Nintendo Switch Lite", "switch lite", ["lite", "switch"], ["oled", "ds"], 60),
    ("Nintendo Switch (classique)", "console nintendo switch", ["switch"], ["oled", "lite", "2"], 90),
    ("PS5 (lecteur)", "ps5 console", ["ps5"], ["digital", "digitale", "numerique", "slim digital", "pro"], 200),
    ("PS5 Digital", "ps5 digital", ["ps5", "digital"], ["pro"], 170),
    ("PS4 Pro", "ps4 pro", ["ps4", "pro"], [], 90),
    ("PS4 Slim", "ps4 slim", ["ps4", "slim"], ["pro"], 70),
    ("Xbox Series X", "xbox series x", ["series", "x"], ["series s", "s"], 200),
    ("Xbox Series S", "xbox series s", ["series", "s"], ["series x", "x"], 120),
    ("Steam Deck", "steam deck", ["steam", "deck"], ["dock seul"], 200),
    ("Game Boy Color", "game boy color", ["color"], [], 35),
    ("Game Boy Advance SP", "game boy advance sp", ["sp"], [], 45),
    ("Nintendo DS Lite", "nintendo ds lite", ["lite"], ["3ds"], 25),
    ("New 3DS XL", "new 3ds xl", ["new", "3ds", "xl"], [], 90),
    ("3DS XL", "3ds xl", ["3ds", "xl"], ["new"], 70),
    ("PSP", "psp console", ["psp"], ["vita"], 30),
    ("PS Vita", "ps vita", ["vita"], ["tv"], 60),  # PS TV / Vita TV = autre produit (envoyée le 06/12)
    ("GameCube", "console gamecube", ["gamecube"], [], 50),
    ("Pokémon Cristal (GBC)", "pokemon cristal game boy", ["cristal"], [], 40),
    ("Pokémon Émeraude (GBA)", "pokemon emeraude", ["emeraude"], [], 40),
    ("Pokémon Or HeartGold (DS)", "pokemon heartgold", ["heartgold"], [], 40),
    ("Pokémon Argent SoulSilver (DS)", "pokemon soulsilver", ["soulsilver"], [], 40),
]

INTERDITS = [
    "boite vide", "boite seule", "boite uniquement", "carton seul", "emballage", "en panne", "hs", "ne fonctionne pas",
    "ne marche pas", "ne s allume pas", "ne s allume plus", "pour pieces", "pieces detachees", "defectueux",
    "defectueuse", "casse", "cassee", "ecran casse", "a reparer", "bloque", "bloquee", "banni", "bannie",
    "coque", "housse", "etui", "sacoche", "funda", "fundas", "protection", "skin", "sticker", "stickers", "film", "verre trempe",
    "manette seule", "manettes seules", "joycon", "joy con", "dock seul", "chargeur seul", "chargeur", "cable",
    "alimentation", "support", "station", "batterie seule", "sans console", "jeu seul", "notice", "guide",
    "recherche", "cherche", "echange", "location", "louer", "repro", "reproduction", "copie", "replica",
    "flash", "flashe", "flashee", "puce", "pucee", "hackee", "hack", "custom", "faux", "fausse",
    "precommande", "pre commande", "jeux seuls", "lot de jeux", "manette", "coque arriere", "shell", "cartouche",
    "en 1", "multi jeux", "multijeux", "caja", "cajas", "caja vacia", "solo caja", "box only", "empty box",
    # panne en néerlandais / anglais (« bovenscherm zwak » = écran du haut faible, 01/12)
    "zwak", "kapot", "defect", "werkt niet", "broken", "faulty", "for parts", "ecran faible",
    # panne / pièces en italien / espagnol / français (« DS Lite Gold (Scocca Nuova) Per Riparazione o Ricambi », 01/12)
    "riparazione", "riparare", "ricambi", "ricambio", "per pezzi", "non funziona", "guasto", "guasta", "rotto", "rotta",
    "scocca", "carcaca", "carcasa", "carcassa", "reparar", "reparacion", "piezas", "no funciona", "averiado", "averiada", "roto", "rota",
    "reparation", "pour reparation", "a restaurer",
    # défaut d'écran en italien (« New Nintendo 3DS XL con macchia su schermo superiore », 17/12)
    "macchia", "macchie", "difetto", "difetti", "difettoso", "difettosa",
    # lot de cartouches (« Lote de 7 cartuchos originales Game Boy Advance (GBA, SP, Micro y DS Lite) », 17/12)
    "lote", "lotes", "cartucho", "cartuchos", "cartuccia", "cartucce", "cartridge", "cartridges", "cartouches",
    # accessoire / livre seul (« Cover Nintendo 3ds XL legno originale » et « L'artbook d'Akiba's Beat sur PlayStation Vita », 09/12)
    "cover", "artbook", "art book", "artbooks",
    # pièce détachée seule (« Game Boy Advance SP motherboard - USB-C modded, fully working », 16/12)
    "motherboard", "mainboard", "carte mere", "pcb", "modded", "moddee", "mod usb", "usb c mod",
    # carte mère en néerlandais / italien / espagnol / allemand (« Nintendo 3ds xl moederbord », envoyée le 19/12)
    "moederbord", "moederbordje", "printplaat", "scheda madre", "placa base", "placa madre", "hauptplatine", "platine",
    # panne sans « ne » (« 3ds xl (ecran tactile marche pas) », 06/12)
    "marche pas", "marche plus", "fonctionne pas", "fonctionne plus", "tactile hs", "repond pas", "repond plus",
    # manuel / notice vendu seul (« Manual de instrucciones original de Pokémon Cristal »)
    "manual", "manuel", "instrucciones", "instructions", "mode d emploi",
    # pièce détachée vendue seule (« Ecran IPS v4 pour Game Boy Advance SP »)
    "kit ips", "ecran de remplacement", "dalle", "piece de rechange", "pieces de rechange",
    "rechange", "remplacement", "kit", "nappe", "boutons",
    "pour game boy", "pour gameboy", "pour gba", "pour nintendo", "pour ds", "pour 3ds", "pour new 3ds", "pour switch",
    "pour ps5", "pour ps4", "pour playstation", "pour psp", "pour ps vita", "pour vita", "pour xbox", "pour steam deck",
    "pour gamecube",
    # stockage vendu seul (« Expansion card Seagate 2 To disque dur externe Xbox series X »)
    "expansion card", "carte d extension", "carte extension", "disque dur externe", "ssd externe", "seagate",
    "carte memoire seule", "memory card",
    # SSD vendu seul (« SSD Corsair MP600 Mini 1TB NVMe M.2 2230 (Steam Deck / ROG Ally / Surface) »)
    "nvme", "2230", "m 2", "corsair", "rog ally", "legion go", "ssd seul", "ssd interne",
    # paiement hors Vinted = arnaque (« will sell quick no vinted payments »)
    "hors vinted", "no vinted", "paypal", "whatsapp", "virement",
    # tirage au sort / concours : pas une vente
    "verlosen", "verlosung", "gewinnspiel", "tombola", "concours", "giveaway", "a gagner", "loterie", "sorteo",
    "estrazione", "jeu concours",
    # annonces en allemand / anglais / italien / espagnol / portugais
    "zu", "verkaufe", "verkaufen", "und", "mit", "neu", "gebraucht", "defekt", "kaputt", "tausch", "suche",
    "for sale", "selling", "sell", "serious", "only", "quick", "payments", "payment", "brand new", "with", "used", "vendo", "venta", "nuevo", "usado", "nuovo", "usato",
    "vendesi", "funzionante", "novo", "vende se",
    # consoles rétro « clones » / émulateurs (« Anbernic RG35XX SP » vu comme GBA SP, 01/12)
    "anbernic", "miyoo", "powkiddy", "retroid", "rg35xx", "rg35xxsp", "rg34xx", "rg40xx", "rg406", "rg505", "rg556",
    "r36s", "r35s", "trimui", "ayaneo", "ayn", "odin", "emulateur",
    # linker / carte de copie (« Nintendo DS lite + scheda R4 », 01/12) = copie de jeux
    "r4", "r4i", "r4 3ds", "linker", "carte r4", "scheda", "sky3ds", "everdrive", "ez flash",
    # adaptateur / écouteurs vendus seuls (« adaptador auriculares game boy advance sp ags-004 », 04/12)
    "adaptateur", "adaptador", "adattatore", "adapter", "adaptor", "auriculares", "auricular", "ecouteurs", "ecouteur",
    "headphone", "headphones", "earphones", "ags 004",
    # cartouche de triche vendue seule (« Action replay 3ds xl,3ds,dsi,ds lite et ds », 04/12)
    "action replay", "actionreplay", "game shark", "gameshark", "codebreaker", "code breaker", "powersaves", "power saves",
    # chargeur vendu seul, en langue étrangère (« Caricabatterie Originale Nintendo 3DS XL/3DS/DSi/DSi XL », 12/12)
    "caricabatterie", "caricabatteria", "caricatore", "alimentatore", "cavo", "charger", "charging", "ladegerat", "ladegeraet",
    "netzteil", "oplader", "lader", "carregador",
]
# annonces qui vendent une image / photo / objet décoratif au lieu de la vraie console ou du vrai jeu
PAS_LE_PRODUIT = [
    "image", "images", "photo", "photos de", "photographie", "imprime", "imprimee", "impression", "poster", "affiche",
    "tableau", "cadre", "dessin", "illustration", "papier", "pdf", "fichier", "telechargement", "telecharger",
    "maquette", "miniature",
    # « Urna Game Boy Color » (urne / vitrine d'exposition, pas la console) envoyé le 13/12
    "urna", "urne", "vitrine", "display case", "porte cle", "porte cles", "jouet", "factice", "replique", "lego", "deco", "decoration",
    "carte cadeau", "code", "compte", "abonnement", "ce n est pas", "pas la console", "pas le jeu", "uniquement la photo",
    "seulement la photo", "ceci est une", "arnaque", "brique", "plastique", "faux", "demo", "display", "presentoir",
]
# une console vendue avec sa manette ou ses jeux reste une console : ces mots n'excluent pas quand « console » est écrit
MOTS_TOLERES_SI_CONSOLE = {"cover", "nvme", "2230", "m 2", "ssd interne", "manette", "chargeur", "cable", "alimentation", "support", "station", "notice", "etui",
                           "housse", "protection", "film", "verre trempe", "coque", "joycon", "joy con", "adaptateur", "adapter",
                           # console moddée (écran IPS installé) = vraie console
                           "ecran ips", "kit ips", "mod ips", "ecran lcd", "kit", "backlight", "retroeclairage",
                           "pour game boy", "pour gameboy", "pour gba", "pour nintendo", "pour ds", "pour 3ds",
                           "pour new 3ds", "pour switch", "pour ps5", "pour ps4", "pour playstation", "pour psp",
                           "pour ps vita", "pour vita", "pour xbox", "pour steam deck", "pour gamecube"}


# dans la description, « photo » seul est normal (« voir photos ») : on ne garde que les formules sans ambiguïté
PAS_LE_PRODUIT_DESCRIPTION = [
    "ceci est une image", "c est une image", "image de la", "image du", "vend l image", "vends l image", "vend une image",
    "vends une image", "photo de la console", "uniquement la photo", "seulement la photo", "juste la photo",
    "vend la photo", "vends la photo", "pas la console", "pas le jeu", "photographie", "poster", "affiche", "imprime",
    "imprimee", "pdf", "fichier", "telechargement", "factice", "replique", "maquette", "arnaque", "objet de decoration",
]
INTERDITS_DESCRIPTION = [
    "en panne", "hs", "ne fonctionne pas", "ne marche pas", "ne s allume pas", "ne s allume plus", "pour pieces",
    "defectueux", "defectueuse", "ecran casse", "a reparer", "bannie", "banni", "boite vide", "boite seule",
    "sans console", "flashee", "flashe", "pucee", "repro", "reproduction", "copie",
    "zwak", "kapot", "defect", "werkt niet", "broken", "faulty", "for parts", "ecran faible",
    "riparazione", "ricambi", "per pezzi", "non funziona", "guasto", "reparar", "piezas", "no funciona", "averiado",
    "pour reparation", "a restaurer",
    "marche pas", "marche plus", "fonctionne pas", "fonctionne plus", "tactile hs", "repond pas", "repond plus",
    "anbernic", "miyoo", "powkiddy", "retroid", "rg35xx", "r36s", "trimui", "emulateur",
    "r4", "r4i", "linker", "carte r4", "sky3ds", "everdrive",
]


def ref_prix(refs, nom):
    plafond = PLAFONDS.get(nom, float("inf"))
    prix = sorted(p for p, _t in (refs.get(nom) or {}).values() if p <= plafond)
    if len(prix) < MIN_ECHANTILLON:
        return None
    # prix « habituel bas » (35e centile) : les packs avec jeux et les prix exagérés ne gonflent pas la référence
    return prix[int(0.35 * (len(prix) - 1))]


def ajouter_ref(refs, nom, item_id, prix):
    if prix > PLAFONDS.get(nom, float("inf")):
        return
    d = refs.setdefault(nom, {})
    d[str(item_id)] = [prix, time.time()]
    if len(d) > 400:  # garde les 400 plus récents
        for k, _ in sorted(d.items(), key=lambda kv: kv[1][1])[: len(d) - 400]:
            del d[k]


# un JEU vendu seul n'est pas la console (« the sly trilogy ps vita », « jeu minecraft new 3ds »)
MOTS_JEU = ["jeu", "jeux", "game", "games", "trilogy", "trilogie", "collection", "edition jeu", "blu ray", "dvd",
            # titres de jeux connus vendus seuls (« The Legend of Zelda Oracle of Seasons Game Boy Color »)
            "oracle of", "oracle of seasons", "oracle of ages", "links awakening", "link s awakening", "minish cap",
            # jeu vendu seul en édition spéciale (« Corpse Party Blood Drive (Edition spéciale) - PS Vita » envoyé le 30/11)
            "edition speciale", "steelbook",
            # jeu vendu seul sans le mot « jeu » (« Persona 4 golden ps vita » envoyé le 30/11)
            "persona", "golden", "uncharted", "killzone", "tearaway", "little big planet", "littlebigplanet",
            "gravity rush", "wipeout", "danganronpa", "ratchet", "god of war", "gran turismo", "fifa", "call of duty",
            "minecraft", "final fantasy", "kingdom hearts", "metal gear", "resident evil", "assassin s creed",
            "need for speed", "gta", "grand theft auto", "dragon ball", "naruto", "crash bandicoot", "spyro", "rayman",
            "tekken", "street fighter", "disgaea", "tales of", "fire emblem", "metroid", "layton", "ace attorney",
            "yo kai", "nintendogs", "mario kart", "new super mario", "super smash", "lego",
            # « Playstation Ps Vita Demon Gaze 2 » (jeu seul) envoyé le 03/12
            "demon gaze", "sword art online", "atelier", "soul sacrifice", "freedom wars", "toukiden", "god eater",
            "zero escape", "steins gate", "project diva", "hatsune miku", "borderlands", "mortal kombat", "dragon s crown",
            "muramasa", "odin sphere", "valkyria", "senran kagura", "hyperdimension", "neptunia", "oddworld",
            # « Lumo ps vita » (jeu seul, édition physique Limited Run) envoyé le 08/12
            "lumo", "limited run", "rogue legacy", "shovel knight", "child of light", "undertale", "hotline miami",
            "spelunky", "axiom verge", "salt and sanctuary", "thimbleweed park", "darkest dungeon",
            # allemand / néerlandais / italien / espagnol (« 17 Nintendo 3DS XL Spiele(6 davon ohne Hülle) » = lot de jeux, 09/12)
            "spiel", "spiele", "spielen", "spellen", "giochi", "gioco", "juegos", "juego", "jogos", "jogo",
            # « Corpse party blood drive PlayStation vita sigillato » (jeu seul, en italien) envoyé le 11/12
            "corpse party", "blood drive", "sigillato", "sigillata", "sigillati",
            # « Bard's gold sur ps vita » (jeu seul) envoyé le 11/12
            "bard s gold", "bards gold", "bard gold",
            # « Zelda DX Nintendo Gameboy Color » (jeu seul) envoyé le 13/12
            "zelda", "link s awakening dx", "links awakening dx",
            # « Shiren the Wanderer: The Tower of Fortune and the Dice of Fate PlayStation Vita » (jeu seul) envoyé le 15/12
            "shiren", "wanderer", "mystery dungeon", "donjon mystere",
            # « Ninja Gaiden Sigma Plus - PS Vita » (jeu seul) envoyé le 16/12
            "ninja gaiden", "dead or alive", "dynasty warriors", "one piece", "attack on titan", "monster hunter",
            # « The Legend of Heroes Trails of Cold Steel II – PS Vita – Édition limitée » (jeu seul) envoyé le 18/12
            "legend of heroes", "trails of", "cold steel", "trails in the sky", "ys", "persona 4",
            # « rainbow skies playstation vita / ps vita » (jeu seul) envoyé le 01/01
            "rainbow skies", "rainbow moon"]
# plateformes / vocabulaire console : un titre « Nom du jeu: sous-titre » qui ne commence par aucun de ces mots est un jeu
MOTS_PLATEFORME = ["ps vita", "psvita", "vita", "psp", "playstation", "ps4", "ps5", "xbox", "switch", "nintendo", "3ds",
                   "2ds", "ds", "ds lite", "game boy", "gameboy", "gba", "gbc", "gamecube", "game cube", "steam deck",
                   "console", "consoles", "sony", "pokemon"]
SAUF_JEU = ["game boy", "gameboy", "gamecube", "game cube"]


def est_un_jeu(tn):
    t = tn
    for m in SAUF_JEU:
        t = t.replace(m, " ")
    return bool(vb.find_words(t, MOTS_JEU)) and not vb.find_words(tn, ["console", "consoles"])


MOTS_DESCRIPTIFS = ["neuf", "neuve", "tres bon etat", "bon etat", "comme neuf", "occasion", "complet", "complete", "bundle",
                    "pack", "lot", "edition", "limitee", "noir", "noire", "blanc", "blanche", "bleu", "rouge", "rose",
                    "gris", "argent", "violet", "vert", "jaune", "orange", "oled", "lite", "slim", "pro", "xl", "sp",
                    "digital", "digitale", "lecteur", "go", "to"]


def titre_jeu_tiret(titre):
    """« Ninja Gaiden Sigma Plus - PS Vita » (16/12) : nom de jeu puis « - plateforme » seule."""
    morceaux = [m for m in (titre or "").replace("–", "-").split(" - ")]
    # « Trails of Cold Steel II – PS Vita – Édition limitée neuve sous blister » (jeu seul, 18/12) : 3 morceaux
    if len(morceaux) < 2:
        return False
    avant, apres = vb.norm(morceaux[0]), vb.norm(morceaux[1])
    if len(avant.split()) < 2 or vb.find_words(avant, MOTS_PLATEFORME + MOTS_DESCRIPTIFS):
        return False
    reste = " " + apres + " "
    for m in sorted(MOTS_PLATEFORME, key=len, reverse=True):
        reste = reste.replace(" " + m + " ", " ")
    return bool(apres.strip()) and not reste.strip()


# mots qui peuvent précéder « PS Vita » / « PSP » dans une vraie annonce de console
MOTS_AVANT_CONSOLE = ["vends", "vend", "vente", "ma", "mon", "une", "un", "la", "le", "les", "de", "du", "superbe", "magnifique",
                      "belle", "tres", "tbe", "be", "etat", "parfait", "parfaite", "ancienne", "rare", "collector", "originale",
                      "original", "authentique", "avec", "et", "en", "sous", "blister", "boite", "boitier", "pack", "officielle",
                      "modele", "model", "fat", "wifi", "3g"]


def prefixe_jeu_portable(titre, nom):
    """« rainbow skies playstation vita » (01/01) : au moins 2 mots inconnus AVANT la plateforme = nom d'un jeu (PS Vita / PSP)."""
    if nom not in ("PS Vita", "PSP"):
        return False
    tn = vb.norm(titre or "")
    if vb.find_words(tn, ["console", "consoles"]):
        return False
    mots = tn.split()
    debut = next((i for i, m in enumerate(mots) if m in ("ps", "psvita", "vita", "psp", "playstation", "sony")), None)
    if not debut:
        return False
    inconnus = [m for m in mots[:debut] if m not in MOTS_AVANT_CONSOLE + MOTS_DESCRIPTIFS and not m.isdigit()]
    return len(inconnus) >= 2


def titre_de_jeu(titre):
    """« Shiren the Wanderer: The Tower of Fortune… PlayStation Vita » : nom de jeu suivi d'un sous-titre."""
    titre = titre or ""
    if titre_jeu_tiret(titre):
        return True
    if ":" not in titre:
        return False
    avant = vb.norm(titre.split(":", 1)[0])
    if not avant.strip() or vb.find_words(avant, MOTS_PLATEFORME):
        return False
    return not vb.find_words(vb.norm(titre), ["console", "consoles"])


# jeu en version étrangère (« Pokemon Cristal Versión ») : accents espagnols vérifiés sur le titre brut
ETRANGER_ACCENTS = ["versión", "edición", "colección",
                    # espagnol (« Pantalón Under Amour » bot 4 et « PS Vita … cargador y 4 juegos » bot 3, envoyées le 02/12)
                    "pantalón", "pantalónes",
                    # allemand : ß / ü supprimés par norm() (« Nintendo 3DS XL in Weiß 🤍 », envoyée le 20/12)
                    "ß", "ü", "weiß", "grün"]
ETRANGER_MOTS = ["versione", "edizione", "cristallo", "smeraldo", "argento", "esmeralda", "plata", "smaragd",
                 "kristall", "kristall edition", "silberne", "goldene", "edicion", "coleccion",
                 # couleurs en italien / espagnol / allemand (« Console Nintendo DS Lite Rosso » envoyée le 30/11)
                 "rosso", "nero", "bianco", "grigio", "azzurro", "rojo", "negro", "blanco", "schwarz", "weiss",
                 # néerlandais (« Nintendo DS Lite zwart rood (bovenscherm zwak) » envoyée le 01/12)
                 "zwart", "rood", "wit", "grijs", "blauw", "roze", "bovenscherm", "onderscherm", "werkt", "zwak",
                 # portugais (« Carcaça Branca Nintendo DS Lite Nova » = coque seule, envoyée le 01/12)
                 "branca", "branco", "preta", "preto", "nova", "novo", "usada", "usado",
                 "cargador", "juegos", "juego", "mando", "mandos", "funciona",
                 # espagnol (« Funda original Pokémon Groudon Game Boy Advance SP » = housse seule, envoyée le 05/12)
                 "funda", "fundas", "carcasa", "estuche",
                 # italien (« Cover Nintendo 3ds XL legno originale », 09/12)
                 "legno",
                 # italien (« Corpse party blood drive PlayStation vita sigillato », 11/12)
                 "sigillato", "sigillata", "sigillati", "nuova",
                 # allemand (« 17 Nintendo 3DS XL Spiele(6 davon ohne Hülle) », 09/12)
                 "spiele", "spiel", "davon", "ohne", "huelle", "hulle", "mit", "und", "gebraucht", "neuwertig", "ladekabel",
                 # allemand (« Nintendo 3 ds Gameboy advance sp lesen », 11/12)
                 "lesen", "bitte", "beschreibung", "funktioniert", "verkaufe",
                 # anglais (« … motherboard - USB-C modded, fully working », 16/12)
                 "fully working", "working", "modded",
                 # italien (« Caricabatterie Originale Nintendo 3DS XL… », 12/12)
                 "caricabatterie", "caricabatteria", "caricatore", "alimentatore",
                 # espagnol (« Caja Gameboy Advance SP » = boîte seule, envoyée le 17/12)
                 "caja", "cajas", "vacia", "vacio", "solo",
                 # italien (« Sony PS Vita nera – Console portatile PlayStation », envoyée le 17/12)
                 "nera", "bianca", "grigia", "portatile", "funzionante", "usata", "usato",
                 # espagnol (« Lote de 7 cartuchos originales Game Boy Advance », envoyée le 17/12)
                 "lote", "lotes", "cartucho", "cartuchos", "originales", "cartuccia", "cartucce",
                 # italien (« New Nintendo 3DS XL con macchia su schermo superiore » = tache sur l'écran, envoyée le 17/12)
                 "con", "macchia", "macchie", "schermo", "superiore", "inferiore", "graffi", "graffio", "difetto", "difetti",
                 # néerlandais (« Nintendo 3ds xl moederbord » = carte mère seule, envoyée le 19/12)
                 "moederbord", "moederbordje", "printplaat",
                 # néerlandais (« (New) Nintendo 3DS (XL) Consoles (Aparte Verkoop), Games en meer: Persoonlijke Collectie »
                 # = collection / plusieurs consoles et jeux, envoyée le 30/12)
                 "verkoop", "aparte", "persoonlijke", "collectie", "verzameling", "en meer", "te koop", "spellen",
                 # allemand (« Nintendo Game Boy Advance SP Silber Tribal Edition », envoyée le 23/12)
                 "silber", "silbern", "grau", "blau", "rot", "gruen", "grun", "konsole"]


def etranger(titre):
    t = (titre or "").lower()
    return any(a in t for a in ETRANGER_ACCENTS) or bool(vb.find_words(vb.norm(titre), ETRANGER_MOTS))


def interdit(tn, produit_type_console):
    mots = list(INTERDITS)
    if produit_type_console and vb.find_words(tn, ["console"]):
        mots = [m for m in mots if m not in MOTS_TOLERES_SI_CONSOLE]
    # carte mémoire vendue seule (« Lot de 2 Cartes sd PS VITA officielle 32gb et 16gb », envoyée le 01/12) :
    # le titre COMMENCE par la carte ; « PS Vita + carte mémoire 16 Go » reste une console
    if CARTE_MEMOIRE_SEULE_RE.search(tn):
        return ["carte mémoire seule"]
    return vb.find_words(tn, mots)


CARTE_MEMOIRE_SEULE_RE = re.compile(
    r"^(?:lot\s*(?:de\s*)?\d*\s*)?(?:\d+\s*)?(?:cartes?\s*(?:micro\s*)?(?:sd|memoire|memory)|micro\s*sd|microsd|sd\s*card|memory\s*(?:card|stick))(?![a-z])")


def message(nom, item, prix, ref, ratio):
    e = vb.html.escape
    url = item.get("url") or f"https://www.vinted.fr/items/{item.get('id')}"
    return (
        f"🎮 <b>{e(nom)}</b> à <b>{vb.euros(prix)}</b>\n"
        f"📉 {round(ratio * 100)} % du prix habituel sur Vinted ({vb.euros(ref)}, médiane des annonces)\n"
        f"📝 {e(item.get('title') or '')}\n"
        f"⚠️ Vérifie sur les photos : modèle exact, état, que tout fonctionne"
        + (" et que ce n'est pas une copie (étiquette, vis, logo)" if "Pokémon" in nom else "")
        + f"\n<a href=\"{e(url)}\">👉 Voir l'annonce</a>"
    )


def main():
    token = os.environ.get("TELEGRAM_TOKEN_3")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    seen = vb.load_json(SEEN_FILE, {})
    refs = vb.load_json(REF_FILE, {})
    alertes = seen.setdefault("_alertes", {})
    vinted = vb.Vinted()
    stats = vb.Counter() if hasattr(vb, "Counter") else __import__("collections").Counter()
    for nom, recherche, requis, exclus, plancher in PRODUITS:
        url = f"https://www.vinted.fr/catalog?search_text={quote_plus(recherche)}&order=newest_first&price_from={plancher // 2}"
        base, params = vb.url_to_api(url)
        known = set(seen.get(nom, []))
        premiere_fois = not known
        try:
            items = vinted.search(base, params, known, max_pages=4 if premiere_fois else 1)
        except Exception as ex:
            print(f"  {nom} : erreur recherche {ex}")
            continue
        type_console = "Pokémon" not in nom
        nouveaux = [i for i in items if str(i.get("id")) not in known]
        for item in nouveaux:
            tn = vb.norm(item.get("title") or "")
            if not all(vb.find_words(tn, [m]) for m in requis) or vb.find_words(tn, exclus):
                stats["autre modèle"] += 1
                continue
            prix = vb.amount(item.get("total_item_price")) or vb.amount(item.get("price"))
            if not prix:
                continue
            if type_console and (est_un_jeu(tn) or titre_de_jeu(item.get("title")) or prefixe_jeu_portable(item.get("title"), nom)):
                stats["jeu, pas la console"] += 1
                continue
            if etranger(item.get("title")):
                stats["annonce en langue étrangère"] += 1
                continue
            if interdit(tn, type_console):
                stats["panne / accessoire / boîte vide / copie"] += 1
                continue
            ref = ref_prix(refs, nom)
            ajouter_ref(refs, nom, item.get("id"), prix)
            if premiere_fois or ref is None:
                stats["référence en construction"] += 1
                continue
            ratio = prix / ref
            if prix < plancher or ratio > SEUIL:
                stats["prix normal" if ratio > SEUIL else "trop bas pour être sérieux"] += 1
                continue
            if vb.find_words(tn, PAS_LE_PRODUIT):
                stats["image / photo / objet, pas le produit"] += 1
                continue
            desc = vb.norm((vinted.details("https://www.vinted.fr", item["id"]) or {}).get("description") or "")
            # jeu vendu seul sans le mot « jeu » dans le titre (« Mutant blobs attack PlayStation vita ») :
            # la description parle du jeu / de la cartouche et jamais de la console
            desc_sans_marque = desc
            for m in SAUF_JEU:
                desc_sans_marque = desc_sans_marque.replace(m, " ")
            if type_console and not vb.find_words(tn + " " + desc, ["console", "consoles", "manette", "manettes", "joycon", "joy con", "chargeur", "alimentation"]) \
                    and vb.find_words(desc_sans_marque, ["jeu", "cartouche", "le jeu", "ce jeu"]):
                stats["jeu, pas la console"] += 1
                continue
            if vb.find_words(desc, PAS_LE_PRODUIT_DESCRIPTION + INTERDITS_DESCRIPTION):
                stats["description : image / panne / pas le produit"] += 1
                continue
            vendeur = str((item.get("user") or {}).get("id") or "")
            cle = f"{vendeur}|{tn}"
            # même vendeur + même produit + même prix = même annonce republiée avec un titre retouché
            # (« Nintendo ds lite bien lire l'annonc » puis « … l'annonce », 01/12)
            cle2 = f"{vendeur}|{nom}|{prix:.2f}"
            if any(k in alertes and time.time() - alertes[k] < 7 * JOUR for k in (cle, cle2)):
                stats["déjà envoyée"] += 1
                continue
            alertes[cle] = alertes[cle2] = time.time()
            stats["alertes envoyées"] += 1
            print(f"  🔥 [bot 3] {item.get('title')} -> {round(ratio * 100)} % ({nom}, réf {ref:.0f} €)")
            if token and chat_id:
                try:
                    vb.send_telegram(token, chat_id, message(nom, item, prix, ref, ratio), (item.get("photo") or {}).get("url"))
                except Exception as ex:
                    print(f"  erreur Telegram (bot 3) : {ex}")
            else:
                stats["bot 3 : pas de TELEGRAM_TOKEN_3"] += 1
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
