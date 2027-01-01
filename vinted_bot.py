#!/usr/bin/env python3
"""Bot Vinted -> Telegram : bonnes affaires sur les cartes Pokémon."""

import base64
import html
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter
from urllib.parse import parse_qs, quote_plus, urlparse

import requests

CONFIG_FILE = "config.json"
SEEN_FILE = "seen.json"
CACHE_FILE = "cache_prix.json"
TCGDEX = "https://api.tcgdex.net/v2"
POKEAPI = "https://pokeapi.co/api/v2/pokemon-species"
MAX_SEEN = 3000
JOUR = 86400

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/17.0 Safari/605.1.15"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "fr-FR,fr;q=0.9",
}

DEFAULTS = {
    "seuil_bonne_affaire": 0.60,
    "cote_minimum": 5,
    "prix_avec_frais_protection": True,
    "type_cote": "prudent",
    "langue_par_defaut": "fr",
    "ignorer_gradees": True,
    "envoyer_probables_faux": False,
    "lire_descriptions": True,
    "max_descriptions_par_passage": 20,
    "coef_etat": {"NM": 1.0, "EX": 0.85, "GD": 0.70, "LP": 0.60, "PL": 0.45, "PO": 0.25},
    "coef_langue": {"fr": 1.0, "en": 1.0, "de": 0.8, "it": 0.8, "es": 0.8, "pt": 0.8,
                    "ja": 1.0, "ko": 1.0, "zh": 1.0},
    "etat_vinted": {
        "Neuf avec étiquette": "NM",
        "Neuf sans étiquette": "NM",
        "Très bon état": "EX",
        "Bon état": "GD",
        "Satisfaisant": "PL",
    },
    "recherches": [],
    "cotes_manuelles": [],
    "gradees": {"actif": False, "prix_min_unite": 2, "prix_max_unite": 10, "note_min": 9,
                "langues": ["fr", "ja"], "evaluations_min_vendeur": 3, "max_descriptions": 30},
    "lots_box": {"actif": False, "prix_max_par_carte": 0.15, "nb_min": 30, "prix_max_par_speciale": 1.0,
                 "speciales_min": 5, "evaluations_min_vendeur": 3, "max_descriptions": 40},
    "mode_strict": False,
    "evaluations_min_vendeur": 0,
    "verification_ia": True,
    "modele_ia": "gemini-flash-latest",
}

ETAT_NOMS = {"NM": "Near Mint", "EX": "Excellent", "GD": "Good",
             "LP": "Light Played", "PL": "Played", "PO": "Poor"}
ETAT_ORDRE = ["NM", "EX", "GD", "LP", "PL", "PO"]

FAUX_FORTS = [
    "proxy", "proxies", "custom", "fan art", "fanart", "fan made", "fanmade", "fake", "diy", "fait main", "handmade",
    "replique", "replica", "contrefacon", "orica", "reproduction", "repro",
    "non officiel", "non officielle", "pas officiel", "pas officielle",
    "gold card", "golden card", "carte doree", "cartes dorees", "carte or", "metal card",
    "carte metal", "carte en metal", "goldcard", "gold foil card",
]
FAUX_FAIBLES = ["copie", "faux", "fausse", "imprimee", "chinoise contrefaite", "sans garantie"]

LOT_MOTS = [
    "lot", "lots", "classeur", "booster", "boosters", "display", "etb", "coffret", "blister",
    "pack", "bundle", "tin", "pokebox", "deck", "portfolio", "collection complete",
]
LOT_RE = re.compile(r"(?<![a-z0-9])(x\s?\d{1,3}|\d{1,3}\s?x)(?![a-z0-9])")

GRADEE_MOTS = [
    "psa", "ccc", "pca", "cgc", "bgs", "beckett", "collect aura", "collectaura", "gradee", "gradees", "graded",
    # « Dracaufeu Reverse 39/165 … FR CollectAura A » (gradée seule) envoyée aux bots 1 et 2 le 06/12
    "slab", "sgc", "ace grading", "grade",
    # néerlandais (« GENGAR chr 074/071 – graad 10 » envoyée au bot 1 le 05/12)
    "graad", "gegradeerd",
]

LANG_MOTS = {
    "fr": ["fr", "francais", "francaise", "francaises", "vf", "version francaise", "en francais"],
    "en": ["eng", "ang", "angl", "anglais", "anglaise", "anglaises", "english", "version anglaise", "en anglais", "us", "uk"],
    "ja": ["jap", "jp", "jpn", "japonais", "japonaise", "japanese", "japan", "japon", "japonnaise", "japonaises", "japs", "jpn",
           "japonesa", "japones", "giapponese"],
    "ko": ["coreen", "coreenne", "korean", "kr", "kor"],
    "zh": ["chinois", "chinoise", "chinese", "cn", "chine"],
    "de": ["allemand", "allemande", "deutsch", "german"],
    "it": ["italien", "italienne", "italiano", "italian", "ita", "italiana", "italie", "italia"],
    "es": ["espagnol", "espagnole", "espanol", "spanish"],
    "pt": ["portugais", "portugaise", "portugues", "portuguese"],
}
LANG_NOMS = {"fr": "Français", "en": "Anglais", "ja": "Japonais", "ko": "Coréen", "zh": "Chinois",
             "de": "Allemand", "it": "Italien", "es": "Espagnol", "pt": "Portugais"}
LANGUES_ASIE = {"ja": ["ja"], "ko": ["ko"], "zh": ["zh-tw", "zh-cn"]}

NEGATIONS = [
    "jamais jouee", "jamais joue", "pas jouee", "pas joue", "aucun pli", "sans pli", "pas de pli",
    "aucune rayure", "sans rayure", "pas de rayure", "aucun defaut", "sans defaut", "pas de defaut",
    "pas abimee", "pas abime", "non abimee", "non abime", "aucune usure", "sans usure",
]
ETAT_MOTS = {
    "PO": ["abimee", "abime", "dechiree", "dechire", "pliee", "plie", "pli", "damaged", "poor",
           "mauvais etat", "tachee"],
    "PL": ["played", "jouee", "usee", "usure", "rayee", "rayures", "rayure", "etat moyen"],
    "LP": ["light played", "lp", "legerement jouee", "legere usure", "petite usure",
           "petits defauts", "quelques defauts", "leger defaut", "petit defaut"],
    "GD": ["good"],
    "EX": ["excellent", "excellente"],
    "NM": ["nm", "near mint", "mint", "parfait etat", "etat parfait", "etat neuf", "neuve",
           "sortie de booster", "sortie du booster", "direct booster", "directement sleevee"],
}

NOM_IGNORES = {
    "ex", "gx", "v", "vmax", "vstar", "break", "lv", "x", "star", "prime", "legend", "tag",
    "team", "de", "du", "la", "le", "les", "d", "l", "s", "of", "the",
}

REEDITION_MOTS = [
    "celebrations", "celebration", "collection classique", "classic collection", "mcdonald",
    "mcdonalds", "mc do", "mcdo", "reprint", "reedition", "anniversaire", "anniversary",
    "anniversario", "aniversario", "jubilee",
    # cartes de deck World Championships (dos doré, non officielles en tournoi : « Mew VMAX 114/264 FR - World Championships 2023 » le 05/12)
    "world championship", "world championships", "world championships deck", "championnat du monde", "wcs",
]
REEDITION_RE = re.compile(r"(?<![a-z0-9])(25|30)\s?(ans|th|eme|e)(?![a-z0-9])")
MAX_APPELS_COTES = 900
SETS_REEDITION = ["cel25cc", "30th-c"]
PAYS_FRANCOPHONES = {"fr", "be", "lu", "ch", "mc", "france", "belgique", "luxembourg", "suisse", "monaco"}
ORIGINAL_MOTS = ["edition originale", "pas une reedition", "pas reedition", "non reedition",
                 "pas celebrations", "sans logo", "version originale", "carte originale"]

# Cartes rééditées avec le même nom et le même numéro (Célébrations 25 ans 2021 et
# Collection Classique 30 ans 2026). Numéro None = toutes les versions de ce nom.
REEDITIONS = [
    (["tortank", "blastoise"], "2/102"), (["dracaufeu", "charizard"], "4/102"),
    (["florizarre", "venusaur"], "15/102"), (["pikachu"], "58/102"),
    (["faux professeur chen", "imposter professor oak"], "73/102"),
    (["leviator obscur", "dark gyarados"], "8/82"), (["team rocket"], "15/82"),
    (["electhor", "zapdos"], "15/132"), (["melo", "cleffa"], "24/111"),
    (["magicarpe brillant", "shining magikarp"], "66/64"), (["groudon"], "9/95"),
    (["admin", "rocket"], "86/109"), (["mew ex"], "88/92"), (["gardevoir ex"], "93/101"),
    (["noctali", "umbreon"], "17/17"), (["kaorine", "claydol"], "15/106"),
    (["luxray"], "109/111"), (["carchacrok", "garchomp"], "145/147"),
    (["donphan"], "107/123"), (["reshiram"], "113/114"), (["zekrom"], "114/114"),
    (["mewtwo ex"], "54/99"), (["xerneas ex"], "97/146"), (["rayquaza ex"], "76/108"),
    (["tokopiyon", "tapu lele"], "60/145"),
    (["ondine", "misty"], "18/132"), (["rondoudou", "jigglypuff"], "69/132"),
    (["farfuret", "sneasel"], "25/111"), (["celebi"], "106/105"), (["lugia"], "149/147"),
    (["tyranocif obscur", "dark tyranitar"], None), (["cizayox ex", "scizor ex"], "108/115"),
    (["metalosse", "metagross"], "11/113"), (["palkia niv x", "palkia lv x"], None),
    (["crehelf", "uxie"], "43/146"), (["nostenfer g", "crobat g"], "47/127"),
    (["ectoplasma", "gengar"], "94/102"), (["darkrai"], "99/102"), (["darkrai"], "100/102"),
    (["n"], "92/101"), (["rayquaza ex"], "85/124"), (["genesect ex"], "11/101"),
    (["amphinobi", "greninja"], "41/122"), (["solgaleo gx"], "89/149"),
    (["mouscoto", "buzzwole"], "57/111"), (["zekrom gx"], "33/181"),
    (["zacian v"], "138/202"), (["raikou"], "50/185"), (["mew vmax"], "114/264"),
    (["arceus vstar"], "123/172"), (["magicarpe", "magikarp"], "203/193"),
]
ORIGINE_MOTS = ["edition originale", "pas une reedition", "pas reedition", "non reedition",
                "pas celebrations", "sans logo", "version originale", "carte originale",
                "wotc", "wizards", "1999", "2000", "edition 1", "1ere edition", "premiere edition"]
# Codes d'extension japonais (sv2a, sv4a, s8b, s12a, m1l, m2a...) et raretés japonaises
JP_RE = re.compile(r"(?<![a-z0-9])(sv\d{1,2}[a-z]|s\d{1,2}[a-z]|m\d[a-z])(?![a-z0-9])")
JP_FAIBLE_RE = re.compile(r"(?<![a-z0-9])(ar|sar|chr|csr)(?![a-z0-9])")

NUM_RE = re.compile(r"(?<![\w/])0*(\d{1,3})\s*/\s*0*(\d{2,3})(?![\w/])")


def norm(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def find_words(text_norm, words):
    return [w for w in words if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", text_norm)]


def find_numbers(text):
    found = []
    for m in NUM_RE.finditer(text or ""):
        n, total = int(m.group(1)), int(m.group(2))
        if n >= 1 and (n, total) not in found:
            found.append((n, total))
    return found


def name_matches(card_name, text_norm):
    words = [w for w in norm(card_name).split() if w not in NOM_IGNORES and len(w) > 1]
    if not words:
        return False
    return all(find_words(text_norm, [w]) for w in words[:3])


def detect_language(text_norm):
    found = [lang for lang, mots in LANG_MOTS.items() if find_words(text_norm, mots)]
    if JP_RE.search(text_norm) and "ja" not in found:
        found.append("ja")
    if not found and JP_FAIBLE_RE.search(text_norm):
        found.append("ja")
    asie = [lang for lang in found if lang in LANGUES_ASIE]
    if len(asie) == 1:
        return asie[0], False
    if len(found) == 1:
        return found[0], False
    if found and "fr" not in found and not asie:
        return found[0], False
    return None, len(found) > 1


def detect_condition(text_norm):
    t = text_norm
    nm_hint = bool(find_words(t, NEGATIONS))

    def remove(text, phrases):
        for p in phrases:
            text = re.sub(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", " ", text)
        return text

    t = remove(t, NEGATIONS)
    lp = find_words(t, ETAT_MOTS["LP"])
    t = remove(t, lp)
    for etat in ["PO", "PL"]:
        if find_words(t, ETAT_MOTS[etat]):
            return etat
    if lp:
        return "LP"
    for etat in ["GD", "EX"]:
        if find_words(t, ETAT_MOTS[etat]):
            return etat
    if nm_hint or find_words(t, ETAT_MOTS["NM"]):
        return "NM"
    return None


def final_condition(vinted_status, text_cond, cfg):
    mapping = {norm(k): v for k, v in cfg["etat_vinted"].items()}
    v = mapping.get(norm(vinted_status or ""))
    if text_cond is None:
        return (v, "Vinted") if v else ("EX", "par défaut")
    if v is None:
        return text_cond, "annonce"
    if ETAT_ORDRE.index(text_cond) > ETAT_ORDRE.index(v):
        return text_cond, "annonce"
    if text_cond == "NM" and v == "EX":
        return "NM", "annonce"
    return v, "Vinted"


def amount(value):
    if isinstance(value, dict):
        value = value.get("amount")
    if isinstance(value, str):
        m = re.search(r"\d+(?:[.,]\d+)?", value.replace("\u00a0", "").replace(" ", ""))
        value = m.group().replace(",", ".") if m else None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def euros(x):
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",")


NOMS_DRESSEURS_EN = {"lady", "professor", "iono", "lillie", "marnie", "misty", "brock", "sabrina", "penny", "arven"}


class Catalogue:
    def __init__(self, get_json, cache):
        self.get_json = get_json
        self.cache = cache
        self.cache.setdefault("cartes", {})

    def sets_by_official(self, langs=("fr", "en")):
        key = "sets" if tuple(langs) == ("fr", "en") else "sets_" + "_".join(langs)
        entry = self.cache.get(key)
        if entry and time.time() - entry["t"] < 7 * JOUR:
            return entry["d"]
        index = {}
        for lang in langs:
            for s in self.get_json(f"{TCGDEX}/{lang}/sets") or []:
                official = (s.get("cardCount") or {}).get("official")
                if official and s.get("id"):
                    ids = index.setdefault(str(official), [])
                    if s["id"] not in ids:
                        ids.append(s["id"])
        self.cache[key] = {"t": time.time(), "d": index}
        return index

    def en_set_names(self):
        entry = self.cache.get("noms_sets_en")
        if entry and time.time() - entry["t"] < 7 * JOUR:
            return entry["d"]
        fr = {norm(x.get("name", "")) for x in (self.get_json(f"{TCGDEX}/fr/sets") or [])}
        noms = sorted({norm(x.get("name", "")) for x in (self.get_json(f"{TCGDEX}/en/sets") or [])}
                      - fr - {""})
        noms = [n for n in noms if len(n) >= 6 and not n.isdigit()]
        self.cache["noms_sets_en"] = {"t": time.time(), "d": noms}
        return noms

    def noms_connus(self):
        """Mots des noms de cartes / Pokémon déjà vus (cache) : sert à savoir si un titre parle d'une carte précise."""
        if getattr(self, "_noms", None) is None:
            stop = {"pokemon", "carte", "cartes", "energie", "dresseur", "mega", "promo", "holo", "full", "art",
                    "rare", "dark", "light", "team", "tag", "star", "prime", "break", "baby", "radieux", "brillant",
                    "shining", "obscur", "lumineux", "special", "speciale", "objet", "outil", "stade", "pour", "avec",
                    "dans", "sans", "plus", "super", "grand", "petit", "mini", "boost", "ball", "fossile",
                    "les", "des", "pas", "art", "box", "fan", "sar", "sir", "chr", "csr", "the", "and", "lot", "set", "neo", "mon", "ton", "son"}
            noms = []
            for v in self.cache.get("cartes", {}).values():
                d = v.get("d") if isinstance(v, dict) else None
                if d and d.get("name"):
                    noms.append(d["name"])
            for v in self.cache.get("especes2", {}).values():
                noms.extend(v or [])
            toks = set()
            for n in noms:
                for t in norm(n).split():
                    if len(t) >= 3 and t not in stop and not t.isdigit():
                        toks.add(t)
            self._noms = toks
        return self._noms

    def noms_especes_fr_etrangers(self):
        """(mots des noms FR, mots propres aux noms DE/ES/IT/EN) d'après le cache des espèces."""
        if getattr(self, "_noms_lang", None) is None:
            fr, etr = set(), set()
            for v in self.cache.get("especes2", {}).values():
                if not v:
                    continue
                fr.update(t for t in norm(v[0]).split() if len(t) >= 4)
                for n in v[1:]:
                    etr.update(t for t in norm(n).split() if len(t) >= 4)
            # noms ANGLAIS de dresseurs (« Pokémon - Lady SV86/SV94 PSA 10 » envoyée au bot 2 le 30/11 ; FR = « Dame »)
            etr |= NOMS_DRESSEURS_EN
            self._noms_lang = (fr, etr - fr - {"mega", "pokemon", "carte", "holo", "promo"})
        return self._noms_lang

    def species_names(self, dex_id):
        especes = self.cache.setdefault("especes2", {})
        # TCGdex donne parfois un n° décimal (384.1 = variante « Delta ») : PokéAPI répond 403
        try:
            dex_id = int(float(dex_id))
        except (TypeError, ValueError):
            return []
        if str(dex_id) in especes:
            return especes[str(dex_id)]
        data = self.get_json(f"{POKEAPI}/{dex_id}") or {}
        names = [n.get("name") for n in data.get("names", [])
                 if (n.get("language") or {}).get("name") in ("fr", "en", "de", "it", "es") and n.get("name")]
        especes[str(dex_id)] = names
        return names

    def card(self, lang, set_id, n):
        key = f"{lang}/{set_id}/{n}"
        entry = self.cache["cartes"].get(key)
        if entry and entry["d"] and "vd" not in entry["d"]:
            entry = None
        if entry:
            ttl = JOUR if entry["d"] else 7 * JOUR
            if time.time() - entry["t"] < ttl:
                return entry["d"]
        data = None
        for local_id in dict.fromkeys([str(n), str(n).zfill(3), str(n).zfill(2)]):
            raw = self.get_json(f"{TCGDEX}/{lang}/sets/{set_id}/{local_id}")
            if raw and raw.get("name"):
                data = {
                    "name": raw["name"],
                    "set_id": set_id,
                    "set_name": (raw.get("set") or {}).get("name", set_id),
                    "local_id": raw.get("localId", local_id),
                    "official": ((raw.get("set") or {}).get("cardCount") or {}).get("official"),
                    "variants": raw.get("variants") or {},
                    "cm": (raw.get("pricing") or {}).get("cardmarket") or {},
                    "image": raw.get("image"),
                    "dex": raw.get("dexId") or [],
                    "vd": [{"type": str(v.get("type") or "").lower(),
                            "subtype": str(v.get("subtype") or "").lower(),
                            "stamp": bool(v.get("stamp")),
                            "cm": ((v.get("pricing") or {}).get("cardmarket") or {})}
                           for v in (raw.get("variants_detailed") or [])],
                    "tcg": (raw.get("pricing") or {}).get("tcgplayer") or {},
                }
                break
        self.cache["cartes"][key] = {"t": time.time(), "d": data}
        return data

    def identify(self, numbers, text_norm):
        index = self.sets_by_official()
        for n, total in numbers:
            candidates = []
            for set_id in index.get(str(total), []):
                for lang in ("fr", "en"):
                    c = self.card(lang, set_id, n)
                    if c and name_matches(c["name"], text_norm):
                        if lang == "fr":
                            # « Mr mime 179/165 » : le nom FR « M. Mime » matche (« mime ») mais le titre porte
                            # le nom ANGLAIS (« Mr ») → carte anglaise (REGLES.md : jamais EN)
                            ce = self.card("en", set_id, n)
                            if ce and name_matches(ce["name"], text_norm):
                                mots_fr = {w for w in norm(c["name"]).split()}
                                mots_en = [w for w in norm(ce["name"]).split()
                                           if w not in NOM_IGNORES and len(w) > 1][:3]
                                if any(w not in mots_fr for w in mots_en):
                                    candidates.append((ce, "en"))
                                    break
                        candidates.append((c, lang))
                        break
            if candidates:
                return n, total, candidates
        return None

    def identify_asie(self, numbers, text_norm, langs):
        index = self.sets_by_official(tuple(langs))
        for n, total in numbers:
            candidates = []
            for set_id in index.get(str(total), []):
                for lang in langs:
                    c = self.card(lang, set_id, n)
                    if not c or not c.get("dex"):
                        continue
                    names = []
                    for d in c["dex"]:
                        names += self.species_names(d)
                    if any(name_matches(nm, text_norm) for nm in names):
                        m = re.search(r"(ex|EX|GX|VMAX|VSTAR|V)$", c["name"])
                        nom = names[0] + (" " + m.group(1) if m else "")
                        candidates.append((dict(c, name_fr=nom), lang))
                        break
            if candidates:
                return n, total, candidates
        return None

    def reprints(self):
        entry = self.cache.get("reeditions2")
        if entry and time.time() - entry["t"] < 7 * JOUR:
            return entry["d"]
        liste = []
        for set_id in SETS_REEDITION:
            for lang in ("fr", "en"):
                data = self.get_json(f"{TCGDEX}/{lang}/sets/{set_id}") or {}
                for c in data.get("cards", []) or []:
                    if c.get("id") and c.get("name"):
                        liste.append({"name": c["name"], "id": c["id"], "lang": lang,
                                      "set": data.get("name", set_id)})
        self.cache["reeditions2"] = {"t": time.time(), "d": liste}
        return liste

    def card_by_id(self, lang, card_id):
        key = f"id/{lang}/{card_id}"
        entry = self.cache["cartes"].get(key)
        if entry and time.time() - entry["t"] < JOUR:
            return entry["d"]
        raw = self.get_json(f"{TCGDEX}/{lang}/cards/{card_id}") or {}
        data = {"cm": (raw.get("pricing") or {}).get("cardmarket") or {}} if raw else None
        self.cache["cartes"][key] = {"t": time.time(), "d": data}
        return data

    def prune(self):
        now = time.time()
        # une cote trouvée n'est réutilisée que 24 h (voir card / card_by_id) : la garder plus longtemps ne sert à rien
        # et faisait dépasser 100 Mo à cache_prix.json (push refusé par GitHub, anti-doublon perdu)
        self.cache["cartes"] = {
            k: v for k, v in self.cache["cartes"].items()
            if now - v["t"] < (JOUR if v.get("d") else 7 * JOUR)
        }


def cardmarket_cote(cm, reverse, mode):
    def pick(suffix):
        trend, avg30 = cm.get("trend" + suffix), cm.get("avg30" + suffix)
        vals = [v for v in (trend, avg30) if isinstance(v, (int, float)) and v > 0]
        if not vals:
            return None
        if mode == "prudent":
            return min(vals)
        return trend if isinstance(trend, (int, float)) and trend > 0 else vals[0]

    if reverse:
        return pick("-holo") or pick("")
    return pick("") or pick("-holo")


def detect_variante(text_norm):
    if find_words(text_norm, ["reverse", "reverse holo", "revers", "rev holo"]):
        return "reverse"
    if find_words(text_norm, ["non holo", "pas holo", "non holographique", "sans holo"]):
        return "normal"
    if find_words(text_norm, ["holo", "holographique", "holographic"]):
        return "holo"
    return None


TCG_CLES = {"normal": ["normal", "unlimited", "unlimitedNormal"],
            "holo": ["holofoil", "unlimitedHolofoil", "holo"],
            "reverse": ["reverse-holofoil", "reverseHolofoil", "reverse"]}


def cote_carte(card, variante, mode):
    """Cote de la bonne version (normale / holo / reverse, sans tampon), recoupée avec TCGplayer.
    Renvoie (cote, version, incertaine, douteuse)."""
    vds = [v for v in card.get("vd") or []
           if not v["stamp"] and v["subtype"] in ("", "none", "illimite", "illimité", "unlimited")]
    prix = {}
    for v in vds:
        t = "reverse" if "reverse" in v["type"] else ("holo" if "holo" in v["type"] else "normal")
        c = cardmarket_cote(v["cm"], t == "reverse", mode)
        if c:
            prix[t] = min(prix.get(t, c), c)
    if not prix:
        variants = card.get("variants") or {}
        types = [t for t in ("normal", "holo", "reverse") if variants.get(t)] or ["normal"]
        for t in types:
            c = cardmarket_cote(card.get("cm") or {}, t == "reverse", mode)
            if c:
                prix[t] = c
    if not prix:
        return None, None, False, False
    tcg = card.get("tcg") or {}
    douteuses = set()
    for t in list(prix):
        for k in TCG_CLES[t]:
            mp = (tcg.get(k) or {}).get("marketPrice") if isinstance(tcg.get(k), dict) else None
            if isinstance(mp, (int, float)) and mp > 0:
                eur = mp * 0.92
                if prix[t] > 2.5 * eur:
                    prix[t] = eur * 1.2
                    douteuses.add(t)
                break
    incertaine = False
    if variante in prix:
        version = variante
    elif variante == "holo" and "reverse" in prix and "holo" not in prix:
        version = "reverse"
    else:
        version = min(prix, key=prix.get)
        incertaine = len(prix) > 1 and max(prix.values()) > 1.3 * min(prix.values())
    return prix[version], version, incertaine, version in douteuses


def manual_match(entries, numbers, text_norm, lang):
    for e in entries:
        cote = e.get("cote") or 0
        if cote <= 0 or not e.get("nom") or not e.get("numero"):
            continue
        num = find_numbers(e["numero"])
        if not num or num[0] not in numbers:
            continue
        if not name_matches(e["nom"], text_norm):
            continue
        if e.get("langue") and e["langue"] != lang:
            continue
        return e
    return None


def url_to_api(url):
    parsed = urlparse(url.strip())
    host = parsed.netloc or "www.vinted.fr"
    if not host.startswith("www."):
        host = "www." + host
    base = f"https://{host}"
    query = parse_qs(parsed.query)
    array_params = {
        "catalog[]": "attribute_ids[catalog]", "brand_ids[]": "attribute_ids[brand]",
        "size_ids[]": "attribute_ids[size]", "status_ids[]": "attribute_ids[status]",
        "color_ids[]": "attribute_ids[color]", "material_ids[]": "attribute_ids[material]",
    }
    params = {"order": "newest_first", "per_page": 96, "page": 1}
    for key, values in query.items():
        values = [v for v in values if v.strip()]
        if not values:
            continue
        if key in array_params:
            params[array_params[key]] = values
        elif key in {"search_text", "price_from", "price_to", "currency"}:
            params[key] = values[0]
    return base, params


def api_host(base):
    return base.replace("://www.", "://api.", 1)


def normalize_item(raw, base):
    it = dict(raw)
    url = it.get("url") or it.get("path") or ""
    if url.startswith("/"):
        url = base + url
    if not url and it.get("id"):
        url = f"{base}/items/{it['id']}"
    it["url"] = url

    if not it.get("status"):
        second = (it.get("item_box") or {}).get("second_line") or ""
        parts = [p.strip() for p in re.split(r"[·•|]", second) if p.strip()]
        if parts:
            it["status"] = parts[-1]

    photo = it.get("photo")
    photo_url = photo.get("url") if isinstance(photo, dict) else (photo if isinstance(photo, str) else None)
    if not photo_url:
        photos = it.get("photos") or []
        if photos and isinstance(photos[0], dict):
            photo_url = photos[0].get("url")
    if not photo_url and isinstance(it.get("image"), dict):
        photo_url = it["image"].get("url")
    it["photo"] = {"url": photo_url} if photo_url else None
    return it


class Vinted:
    def __init__(self):
        self.sessions = {}
        self.debug_done = False

    def _session(self, base, fresh=False):
        if fresh or base not in self.sessions:
            s = requests.Session()
            s.headers.update(HEADERS)
            r = s.get(base + "/", timeout=20)
            token = s.cookies.get("access_token_web")
            anon = r.headers.get("X-Anon-Id") or s.cookies.get("anon_id")
            if not token:
                print(f"  ⚠️ pas de jeton Vinted reçu (code {r.status_code}) : Vinted bloque peut-être GitHub")
            self.sessions[base] = (s, token, anon)
        return self.sessions[base]

    def _api_get(self, base, path, params=None):
        for attempt in range(3):
            s, token, anon = self._session(base, fresh=attempt > 0)
            headers = {
                "Origin": base, "Referer": base + "/", "Locale": "fr-FR",
                "Accept": "application/json, text/plain, */*",
            }
            if token:
                headers["Authorization"] = f"Bearer {token}"
            if anon:
                headers["X-Anon-Id"] = anon
            r = s.get(api_host(base) + path, params=params, headers=headers, timeout=20)
            if r.status_code in (401, 403) and attempt < 2:
                time.sleep(2)
                continue
            r.raise_for_status()
            return r.json()
        return {}

    def _get(self, base, path, params=None):
        s, _, _ = self._session(base)
        r = s.get(f"{base}{path}", params=params, timeout=20)
        r.raise_for_status()
        return r.json()

    def search(self, base, params, known, max_pages=2):
        items = []
        for page in range(1, max_pages + 1):
            data = self._api_get(base, "/svc-catalogue/items", {**params, "page": page}) or {}
            batch = data.get("items") or (data.get("data") or {}).get("items") or []
            if batch and not self.debug_done:
                self.debug_done = True
                print("  Champs d'une annonce :", ", ".join(sorted(batch[0].keys())))
            batch = [normalize_item(i, base) for i in batch if isinstance(i, dict)]
            items += batch
            if not batch or any(str(i.get("id")) in known for i in batch):
                break
            time.sleep(2)
        return items

    def details(self, base, item_id):
        try:
            s, _, _ = self._session(base)
            r = s.get(f"{base}/items/{item_id}", timeout=20,
                      headers={"Accept": "text/html,application/xhtml+xml"})
            if r.status_code != 200:
                return None
            page = r.text
            end = page.find("</head>")
            head = page[:end] if end > 0 else page[:200000]
            m = (re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"', head)
                 or re.search(r'<meta[^>]+content="([^"]*)"[^>]+property="og:description"', head))
            if m:
                return {"description": html.unescape(m.group(1))}
        except Exception:
            pass
        return None

    def user(self, base, user_id):
        try:
            return self._get(base, f"/api/v2/users/{user_id}").get("user")
        except Exception:
            return None


def estimate(item, text, numbers, cfg, cat, reedition=False):
    tn = norm(text)
    lang_kw, ambigu = detect_language(tn)
    if not lang_kw:
        try:
            if find_words(tn, cat.en_set_names()):
                lang_kw = "en"
        except Exception:
            pass
    cond, cond_src = final_condition(item.get("status"), detect_condition(tn), cfg)
    coef_etat = cfg["coef_etat"].get(cond, 1.0)

    if cfg["prix_avec_frais_protection"] and amount(item.get("total_item_price")):
        prix, prix_label = amount(item.get("total_item_price")), "protection acheteur incluse"
    else:
        prix, prix_label = amount(item.get("price")), "hors frais"
    if not prix:
        return None

    res = {
        "cond": cond, "cond_src": cond_src, "vinted_status": item.get("status"),
        "prix": prix, "prix_label": prix_label, "lang_ambigu": ambigu, "plusieurs": False,
    }

    lang_guess = lang_kw or cfg["langue_par_defaut"]
    manual = manual_match(cfg["cotes_manuelles"], numbers, tn, lang_guess)
    if manual:
        etat_ref = manual.get("etat", "NM")
        cote_nm = manual["cote"] / cfg["coef_etat"].get(etat_ref, 1.0)
        res.update({
            "name": manual["nom"], "set_name": manual.get("extension", ""),
            "numero": manual["numero"], "lang": lang_guess,
            "lang_src": "annonce" if lang_kw else "par défaut",
            "cote_nm": cote_nm, "cote": cote_nm * coef_etat, "source": "ta cote PokéCardex",
            "image": None,
        })
        res["ratio"] = prix / res["cote"]
        return res

    if reedition:
        return None

    asie = lang_kw in LANGUES_ASIE
    if asie:
        ident = cat.identify_asie(numbers, tn, LANGUES_ASIE[lang_kw])
    else:
        ident = cat.identify(numbers, tn)
    if not ident:
        return None
    n, total, candidates = ident
    variante = detect_variante(tn)
    reverse = variante == "reverse"
    options = []
    for card, name_lang in candidates:
        c, version, incertaine, douteuse = cote_carte(card, variante, cfg["type_cote"])
        if c:
            options.append((c, card, name_lang, version, incertaine, douteuse))
    if not options:
        return None
    cote_nm, card, name_lang, version, incertaine, douteuse = min(options, key=lambda o: o[0])

    reed = None
    if not asie:
        for r in []:
            if name_matches(r["name"], tn):
                reed = r
                break
    reed_appliquee = False
    if reed and not find_words(tn, ORIGINAL_MOTS):
        rc = cat.card_by_id(reed["lang"], reed["id"])
        c2 = cardmarket_cote(rc["cm"], False, cfg["type_cote"]) if rc else None
        if not c2:
            return None
        cote_nm, reed_appliquee = c2, True

    if lang_kw:
        lang, lang_src = lang_kw, "annonce"
    elif name_lang == "en":
        lang, lang_src = "en", "nom anglais de la carte"
    else:
        lang, lang_src = cfg["langue_par_defaut"], "par défaut"
    coef_lang = cfg["coef_langue"].get(lang)
    if coef_lang is None:
        return None

    cote = cote_nm * coef_etat * coef_lang
    if reed_appliquee:
        source = "Cardmarket réédition Célébrations"
    elif asie:
        source = f"Cardmarket version {LANG_NOMS[lang].lower()}e"
    elif lang in ("fr", "en"):
        source = "Cardmarket"
    else:
        source = f"Cardmarket toutes langues × {coef_lang:g}"
    res.update({
        "name": card.get("name_fr") or card["name"], "set_name": card["set_name"],
        "numero": f"{card['local_id']}/{card.get('official') or total}",
        "nom_fr": name_lang == "fr",
        "lang": lang, "lang_src": lang_src, "cote_nm": cote_nm * coef_lang, "cote": cote,
        "source": source + (" · cote recoupée TCGplayer" if douteuse else ""),
        "version": version, "version_incertaine": incertaine, "cote_douteuse": douteuse,
        "plusieurs": len(options) > 1 and not reed_appliquee, "image": card.get("image"),
        "reedition_possible": bool(reed), "reedition_appliquee": reed_appliquee,
    })
    res["ratio"] = prix / cote
    return res


IA_PROMPT = """Tu es expert en cartes Pokémon. Regarde les photos de cette annonce Vinted.
Annonce : « {titre} ». Carte attendue : {nom} {numero}.
Réponds UNIQUEMENT en JSON avec ces clés :
"carte_visible": true/false (une seule carte Pokémon est clairement visible),
"meme_carte": true/false (c'est bien {nom} et le numéro {numero} si lisible),
"numero_lu": le numéro imprimé en bas de la carte (ex "11/113") ou "",
"langue": "fr", "ja", "en", "it", "de", "es", "pt", "ko", "zh" ou "?" (langue du texte imprimé SUR la carte),
"logo_reedition": "aucun", "25" ou "30" (petit logo Pikachu « 25 » ou « 30 » sur l'illustration = réédition),
"etat": "NM", "EX", "GD", "LP", "PL" ou "PO" (plis, coins blancs, rayures, bords abîmés visibles),
"version": "normale" (rien ne brille), "holo" (seule l'illustration brille), "reverse" (le cadre/fond hors illustration brille) ou "?",
"tampon": true/false (tampon ou logo spécial imprimé : promo, prerelease, staff, Pokémon Together...),
"faux_probable": true/false (couleurs délavées, police incorrecte, symbole d'énergie ou d'extension faux, carte dorée/métal,
  texte flou, bords trop blancs ou trop brillants, dos aux couleurs bizarres ou mal centré : regarde aussi le DOS s'il est en photo),
"photo_sans_rapport": true/false (une des photos ne montre pas la carte ni son dos : paysage, plage, personne, animal, autre objet...),
"confiance": nombre entre 0 et 1,
"remarque": une phrase courte en français."""

# « Mauvaise alerte » du 12/12 (Noctali GX 80/149 avec une photo de plage) : annonce suspecte
SANS_RAPPORT_MOTS = ["sans rapport", "aucun rapport", "pas de rapport", "rien a voir", "hors sujet", "photo de plage"]


def urls_photos_annonce(vinted, base, item_id, maxi=4):
    """Toutes les photos de l'annonce (la recherche Vinted n'en donne qu'une)."""
    try:
        import verif_photos
        return verif_photos.photos_annonce(vinted, base, item_id)[:maxi]
    except Exception:
        return []


def telecharger_photos(item, maxi=3, vinted=None, base=None):
    urls = urls_photos_annonce(vinted, base, item.get("id"), maxi) if vinted and base else []
    for ph in (item.get("photos") or []):
        if isinstance(ph, dict):
            u = ph.get("full_size_url") or ph.get("url")
            if u:
                urls.append(u)
    if not urls:
        for ph in (item.get("photos") or []):
            if isinstance(ph, dict) and (ph.get("full_size_url") or ph.get("url")):
                urls.append(ph.get("full_size_url") or ph.get("url"))
    if not urls and (item.get("photo") or {}).get("url"):
        urls.append(item["photo"]["url"])
    images = []
    for u in urls[:maxi]:
        try:
            r = requests.get(u, timeout=20, headers={"User-Agent": HEADERS["User-Agent"]})
            if r.ok and len(r.content) < 6_000_000:
                mime = r.headers.get("Content-Type", "image/jpeg").split(";")[0]
                images.append((mime if mime.startswith("image/") else "image/jpeg",
                               base64.b64encode(r.content).decode()))
        except Exception:
            continue
    return images


IA_QUOTA_KO = {}


def verifier_ia(item, est, cfg, vinted=None, base=None, prompt=None, sans_lite=False):
    cle = os.environ.get("GEMINI_API_KEY")
    if not cle or not cfg.get("verification_ia", True):
        return None
    modeles = [cfg.get("modele_ia") or "gemini-flash-latest", "gemini-flash-lite-latest"]
    if sans_lite:
        # slabs : gemini-flash-lite laisse passer des faux (16/12, puis 30/12 « PSA 10 Dewgong #084 » envoyée à 8 h 29
        # par flash-lite et jugée « faux évident » par gemini-flash à 9 h 03) -> modèle principal seulement,
        # l'annonce est réessayée plus tard quand son quota revient
        modeles = modeles[:1]
    if all(time.time() < IA_QUOTA_KO.get(m, 0) for m in modeles):
        return {"erreur": "IA indisponible (quota Gemini épuisé)"}
    images = telecharger_photos(item, 4, vinted, base)
    if not images:
        return {"erreur": "pas de photo"}
    # 01/01 : « Mega Tenefix et Tyranocif 226/236 » envoyée alors que la page de l'annonce répondait 429 :
    # l'IA n'avait vu que la vignette de la recherche (recto seul). REGLES.md (07/12) : toutes les photos
    # (recto + verso) -> l'annonce est réessayée au passage suivant.
    if len(images) < 2 and vinted and base:
        try:
            import verif_photos
            if verif_photos.DERNIER_CODE.get("code") == 429:
                return {"erreur": "photos de l'annonce indisponibles (Vinted 429)"}
        except Exception:
            pass
    prompt = prompt or IA_PROMPT.format(titre=item.get("title", ""), nom=est["name"], numero=est["numero"])
    # Gemini croit être en 2024 : il jugeait « anachroniques » (donc fausses) des PSA/cartes datées 2025-2026 (11/12)
    prompt += ("\nIMPORTANT : nous sommes le " + time.strftime("%d/%m/%Y") + ". Une année 2025 ou "
               + time.strftime("%Y") + " sur la carte ou l'étiquette est NORMALE et n'est PAS un signe de faux.")
    parts = [{"text": prompt}] + [{"inline_data": {"mime_type": m, "data": d}} for m, d in images]
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    for modele in dict.fromkeys(modeles):
        # quota Gemini épuisé : on ne réessaie pas ce modèle pendant 15 min (sinon le bot 2 passe
        # tout son run en 429 et dépasse le délai du workflow ; les annonces sont réessayées plus tard)
        if time.time() < IA_QUOTA_KO.get(modele, 0):
            continue
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent"
        for essai in range(2):
            try:
                r = requests.post(url, json=body, headers={"x-goog-api-key": cle}, timeout=60)
                if r.status_code == 429 and "exceeded your current quota" in r.text:
                    if modele not in IA_QUOTA_KO or time.time() >= IA_QUOTA_KO[modele]:
                        print(f"  IA {modele} : quota Gemini épuisé, modèle mis en pause 15 min")
                    IA_QUOTA_KO[modele] = time.time() + 900
                    break
                if r.status_code in (429, 503):
                    if essai == 1:
                        print(f"  IA {modele} : code {r.status_code} (surcharge / quota) {r.text[:120]}")
                    time.sleep(8)
                    continue
                if not r.ok:
                    print(f"  IA {modele} : erreur {r.status_code} {r.text[:150]}")
                    break
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                txt = txt.strip().strip("`")
                if txt.startswith("json"):
                    txt = txt[4:]
                return json.loads(txt)
            except Exception as ex:
                print(f"  IA {modele} : {ex}")
                break
    return {"erreur": "IA indisponible"}


def numero_reedition_ok(r, numbers):
    """Le numéro de l'annonce doit être celui de la réédition (numéro d'origine connu
    ou numéro propre dans la collection) : sinon c'est une autre carte (ex. Pikachu
    051/162 de Forces Temporelles évalué à tort avec la cote du Pikachu réédité)."""
    m = re.search(r"(\d+)$", r.get("id") or "")
    if m and any(n == int(m.group(1)) for n, _t in numbers):
        return True
    nom_r = norm(r.get("name") or "")
    connus = [num for noms, num in REEDITIONS if find_words(nom_r, noms)]
    if not connus:
        return True
    return any(num is None or find_numbers(num)[0] in numbers for num in connus)


def estimate_reedition(item, text, numbers, cfg, cat):
    tn = norm(text)
    lang_kw, _ = detect_language(tn)
    lang = lang_kw or cfg["langue_par_defaut"]
    if lang in LANGUES_ASIE or cfg["coef_langue"].get(lang) is None:
        return None
    cond, cond_src = final_condition(item.get("status"), detect_condition(tn), cfg)
    if cfg["prix_avec_frais_protection"] and amount(item.get("total_item_price")):
        prix, prix_label = amount(item.get("total_item_price")), "protection acheteur incluse"
    else:
        prix, prix_label = amount(item.get("price")), "hors frais"
    if not prix:
        return None
    best = None
    for r in cat.reprints():
        if name_matches(r["name"], tn) and numero_reedition_ok(r, numbers):
            rc = cat.card_by_id(r["lang"], r["id"])
            c = cardmarket_cote(rc["cm"], False, cfg["type_cote"]) if rc else None
            if c and (best is None or c < best[0]):
                best = (c, r)
    if not best:
        return None
    cote_nm = best[0] * cfg["coef_langue"][lang]
    cote = cote_nm * cfg["coef_etat"].get(cond, 1.0)
    n, total = numbers[0]
    return {
        "cond": cond, "cond_src": cond_src, "vinted_status": item.get("status"),
        "prix": prix, "prix_label": prix_label, "lang_ambigu": False, "plusieurs": False,
        "name": best[1]["name"], "set_name": best[1]["set"], "numero": f"{n}/{total}",
        "lang": lang, "lang_src": "annonce" if lang_kw else "par défaut",
        "cote_nm": cote_nm, "cote": cote, "source": "Cardmarket de la réédition",
        "image": None, "reedition_possible": True, "reedition_appliquee": True,
        "ratio": prix / cote,
    }


def authenticity(text_norm, est, item, seller):
    fort, faible = [], []
    mots = find_words(text_norm, FAUX_FORTS)
    if mots:
        fort.append("mots suspects dans l'annonce : " + ", ".join(mots))
    mots = find_words(text_norm, FAUX_FAIBLES)
    if mots:
        faible.append("mots à surveiller : " + ", ".join(mots))
    pct = round(est["ratio"] * 100)
    # « Mauvaise alerte » du 12/12 : Pikachu 14/30 à 13 % et Rafflesia GX 211/236 à 18 % de la cote
    # (vendeurs expérimentés) = carte mal identifiée ou faux : sous 20 % de la cote, on n'envoie plus.
    if est["ratio"] < 0.20:
        fort.append(f"prix à {pct} % de la cote : trop bas pour être vrai (faux, arnaque ou carte mal identifiée)")
    elif est["ratio"] < 0.25:
        faible.append(f"prix très bas ({pct} % de la cote)")
    if seller:
        fc = seller.get("feedback_count")
        rep = seller.get("feedback_reputation")
        if (not fc) and est["ratio"] < 0.6 and est["cote"] >= 30:
            fort.append("vendeur sans aucune évaluation + prix très en dessous de la cote : risque de faux ou d'arnaque")
        elif isinstance(fc, int) and fc < 5 and est["ratio"] < 0.5 and est["cote"] >= 100:
            fort.append(f"vendeur avec seulement {fc} évaluation(s) + carte chère bradée : risque de faux")
        elif fc == 0:
            faible.append("vendeur sans aucune évaluation")
        elif isinstance(fc, int) and fc >= 3 and isinstance(rep, (int, float)) and rep < 0.8:
            faible.append(f"vendeur mal noté ({rep * 5:.1f}/5)")
    if not (item.get("photo") or {}).get("url"):
        faible.append("pas de photo")
    if est.get("lang_ambigu"):
        faible.append("plusieurs langues citées dans l'annonce")
    if est.get("reedition_possible"):
        if est.get("reedition_appliquee"):
            faible.append("RÉÉDITION (logo Pikachu 25 ou 30 ans) : cote de la réédition utilisée. "
                          "Si c'est l'originale sans logo, la cote est plus haute")
        else:
            faible.append("annoncée originale, mais existe en réédition Célébrations : vérifie qu'il n'y a pas "
                          "le logo Pikachu 25 ans sur la photo")
    if est.get("version_incertaine"):
        faible.append(f"version (normale / holo / reverse) non précisée : cote de la version la moins chère ({est.get('version')})")
    if est.get("cote_douteuse"):
        faible.append("cote Cardmarket incohérente, remplacée par une estimation TCGplayer plus prudente")
    if est.get("plusieurs"):
        faible.append("ce numéro existe dans plusieurs extensions : vérifie laquelle (cote la plus basse retenue)")
    niveau = 2 if fort else 1 if faible else 0
    return niveau, fort + faible


GRADE_RE = re.compile(
    r"(?<![a-z0-9])(psa|ccc|pca|cgc|bgs|beckett|sgc|ace|collect aura|collectaura|ca|tag|gem mint|note|grade|gradee)"
    r"\s*(?:de\s*)?(10|9[.,]5|9|8[.,]5|8|7[.,]5|7|6|5|4|3|2|1)(?![0-9])")
NB_RE = [
    re.compile(r"(?<![a-z0-9])lot\s*(?:de\s*)?(\d{1,3})(?![0-9])"),
    re.compile(r"(?<![a-z0-9])x\s?(\d{1,3})(?![0-9])"),
    re.compile(r"(?<![a-z0-9])(\d{1,3})\s?x(?![a-z0-9])"),
    re.compile(r"(?<![a-z0-9])(\d{1,3})\s*(?:cartes|carte|slabs|slab|graded|gradees|gradee)(?![a-z0-9])"),
]


ACCESSOIRES_MOTS = ["sleeve", "sleeves", "toploader", "toploaders", "top loader", "protege", "protege carte",
                    "protection", "protections", "etui", "etuis", "boitier vide", "boitiers vides", "case", "cases",
                    "magnetic", "one touch", "classeur", "album", "binder", "pochette", "pochettes", "support",
                    "presentoir", "vitrine", "display case", "slab vide", "slabs vides", "graded card holder",
                    "card saver", "penny sleeve", "deck box", "tapis", "playmat"]
NB_GRADEES_RE = [
    re.compile(r"(?<![a-z0-9])(\d{1,3})\s*(?:cartes?\s*)?(?:gradees?|graded|slabs?|psa|pca|cgc|bgs|collect aura|ca)(?![a-z0-9])"),
    re.compile(r"(?<![a-z0-9])lot\s*(?:de\s*)?(\d{1,3})\s*(?:cartes?\s*)?(?:gradees?|graded|slabs?|psa|pca|cgc|bgs|collect aura)(?![a-z0-9])"),
    re.compile(r"(?<![a-z0-9])(?:gradees?|graded|slabs?|psa|pca|cgc|bgs)\s*x\s?(\d{1,3})(?![0-9])"),
    re.compile(r"(?<![a-z0-9])x\s?(\d{1,3})\s*(?:cartes?\s*)?(?:gradees?|graded|slabs?|psa|pca|cgc|bgs)(?![a-z0-9])"),
]


def analyse_gradees(item, base, cfg, vinted, budget, stats):
    g = cfg.get("gradees") or {}
    title = item.get("title") or ""
    if find_words(norm(title), ACCESSOIRES_MOTS):
        stats["gradées : accessoire (sleeves, boîtiers…)"] += 1
        return None
    # REGLES.md : cartes Pokémon FR/JP uniquement (ex. « Carte one piece King op01-096 EN psa 10 » envoyée le 29/11)
    lang_t, _ = detect_language(norm(title))
    if titre_hors_pokemon_ou_anglais(title) or (lang_t and lang_t not in (g.get("langues") or ["fr", "ja"])):
        stats["gradées : autre jeu ou langue non voulue (titre)"] += 1
        return None
    description = ""
    if budget.setdefault("desc_gradees", int(g.get("max_descriptions", 30))) > 0:
        budget["desc_gradees"] -= 1
        description = (vinted.details(base, item["id"]) or {}).get("description") or ""
    t = norm(title + " " + description).replace("9 5", "9.5")
    notes = [float(m.group(2).replace(",", ".")) for m in GRADE_RE.finditer(t)]
    notes = [n for n in notes if n <= 10]
    if not notes:
        stats["gradées : note introuvable"] += 1
        return None
    if min(notes) < float(g.get("note_min", 9)):
        stats["gradées : note trop basse"] += 1
        return None
    if find_words(t, ["non gradee", "non gradees", "pas gradee", "pas gradees", "ungraded", "raw", "a grader",
                      "pour grader", "a faire grader"]):
        stats["gradées : cartes non gradées"] += 1
        return None
    # « lots possibles », « je fais des lots » : ce n'est pas un lot (Pyroli TG01 / Deoxys GG12 PCA 9,5 seules envoyées au bot 1 le 01/12)
    t = re.sub(r"(?:possibilite de |je fais |peux faire |faire |fais )?(?:un |des |en )?lots? (?:possibles?|possible|bienvenus?|acceptes?)"
               r"|possibilite de (?:faire )?(?:un |des )?lots?|(?:je )?(?:fais|faire|peux faire) (?:un |des )?lots?", " ", t)
    tt = norm(title)
    # numéros de carte du titre (« 110/080 » -> 110) : « Mega Charizard X 110 PSA 10 110/080 » = carte n° 110, pas 110 slabs
    # (carte seule envoyée au bot 1 le 11/12)
    nums_carte = {int(n) for n in re.findall(r"(?<![a-z0-9])[a-z]{0,3}(\d{1,3})\s*/\s*[a-z]{0,3}\d{1,3}(?![0-9])", title.lower())}
    x_qte = [m for m in re.finditer(r"(?<!niv )(?<!niv\. )(?<!niveau )(?<![a-z0-9])x\s?(\d{1,3})(?![\d/]|\s+/)", title.lower())
             if int(m.group(1)) not in nums_carte]
    if (re.search(r"(?<![a-z0-9])[a-z]{0,3}\d{1,3}\s*/\s*[a-z]{0,3}\d{1,3}(?![0-9])", title.lower())
            and not find_words(tt, ["lot", "lots", "gradees", "slabs", "cartes"])
            # « Rayquaza C Niv X 146/147 - PCA 9 » : « Niv X 146/147 » n'est pas « x146 cartes » (carte seule envoyée au bot 1 le 09/12)
            and not x_qte):
        stats["gradées : carte seule (titre)"] += 1
        return None
    # « Ectoplasma ex Pokémon 30 ans – CCC 9,5 Neuf+ » (slab seule envoyée au bot 1 le 18/12) : une seule note dans le
    # titre et aucun mot de lot / quantité -> carte gradée seule, même si la description cite plusieurs notes
    # (sous-notes CCC centrage / coins / bords / surface) ou « lot »
    # « Mewtwo mega dream ace 9 graded card » (slab ACE seule envoyée au bot 1 le 18/12) : toutes les sociétés de GRADE_RE
    tt_q = re.sub(r"(?<![a-z0-9])(psa|ccc|pca|cgc|bgs|beckett|sgc|ace|collect aura|collectaura|ca|tag|gem mint|note|grade|gradee)"
                  r"\s*(?:de\s*)?\d{1,2}(?:[.,]5)?(?![0-9])", " ", re.sub(r"(\d) 5(?![0-9])", r"\1.5", tt))
    tt_q = re.sub(r"(?<![a-z0-9])\d{1,3}\s*ans(?![a-z])", " ", tt_q)
    if (len(GRADE_RE.findall(re.sub(r"(\d) 5(?![0-9])", r"\1.5", tt))) <= 1
            and not find_words(tt, ["lot", "lots", "gradees", "slabs", "cartes", "collection", "vrac", "ensemble", "graded cards"])
            and not x_qte and not re.search(r"(?<![a-z0-9/])\d{1,3}(?![0-9/])", tt_q)):
        stats["gradées : carte seule (titre)"] += 1
        return None
    nb = 0
    for i, rx in enumerate(NB_GRADEES_RE):
        for m in rx.finditer(t):
            v = int(m.group(1))
            if not 2 <= v <= 300:
                continue
            # « Mega dracaufeu x 023 psa 10 » : 023 (zéro devant) est le numéro de la carte, pas 23 slabs (envoyée au bot 1 le 01/12)
            if len(m.group(1)) >= 2 and m.group(1).startswith("0"):
                continue
            # « … PSA 10 Carte gradée » : 10 est la note de la carte, pas un nombre de cartes (envoyée au bot 1 le 30/11)
            if re.search(r"(?<![a-z])(psa|pca|cgc|bgs|ccc|sgc|grade|gradee|note|mint|collect aura)\s*(?:de\s*)?$", t[:m.start()]):
                continue
            mot_fin = m.group(0).strip().split()[-1]
            explicite = "carte" in m.group(0) or mot_fin in ("gradees", "gradee", "graded", "slabs", "slab")
            if i == 0 and v in (9, 10) and not explicite:
                continue
            # « Ectoplasma Vmax 271 PSA 10 » : 271 est le numéro de la carte, pas un nombre de cartes
            if i == 0 and not explicite and not find_words(t, ["lot", "lots"]):
                continue
            # le nombre est le numéro de la carte (« X 110 … 110/080 ») : pas un nombre de cartes
            if v in nums_carte and not explicite:
                continue
            nb = max(nb, v)
    notes_desc = [m for m in GRADE_RE.finditer(norm(description))]
    nb_notes = len(notes_desc) if len(notes_desc) >= 2 else len(notes)
    if not nb:
        nb = nb_notes if nb_notes >= 2 and find_words(t, ["lot", "lots"]) else 1
    if nb > 1 and find_words(t, ["dont", "+", "plus", "avec"]) and nb_notes < nb and not find_words(t, ["gradees", "graded", "slabs"]):
        stats["gradées : lot mélangé (pas toutes gradées)"] += 1
        return None
    if cfg["prix_avec_frais_protection"] and amount(item.get("total_item_price")):
        prix = amount(item.get("total_item_price"))
    else:
        prix = amount(item.get("price"))
    if not prix:
        return None
    if nb < int(g.get("nb_min_lot", 1)):
        stats["gradées : pas un lot assez grand"] += 1
        return None
    unite = prix / nb
    if not (float(g.get("prix_min_unite", 2)) <= unite <= float(g.get("prix_max_unite", 10))):
        stats["gradées : prix par carte hors fourchette"] += 1
        return None
    lang, _ = detect_language(t)
    user_id = (item.get("user") or {}).get("id")
    seller = vinted.user(base, user_id) if user_id else None
    lang_src = "annonce"
    if not lang and seller:
        pays = norm(str(seller.get("country_iso_code") or seller.get("country_code")
                        or seller.get("country_title") or seller.get("country") or ""))
        if pays in PAYS_FRANCOPHONES:
            lang, lang_src = "fr", "supposée (vendeur en pays francophone)"
    if lang not in (g.get("langues") or ["fr", "ja"]):
        stats["gradées : langue non voulue ou inconnue"] += 1
        return None
    raisons = []
    if seller:
        fc = seller.get("feedback_count") or 0
        if fc < int(g.get("evaluations_min_vendeur", 3)):
            stats["gradées : vendeur avec trop peu d'évaluations"] += 1
            return None
    mots = find_words(t, FAUX_FORTS + ["fake slab", "faux slab", "slab custom", "custom slab", "fan made"])
    if mots:
        stats["gradées : mots suspects"] += 1
        return None
    if lang_src != "annonce":
        raisons.append("langue non écrite dans l'annonce, à vérifier sur les photos")
    if nb > 1 and len(notes) < nb:
        raisons.append(f"{len(notes)} note(s) trouvée(s) pour {nb} cartes : vérifie la note de chaque carte")
    est = {"name": "LOT GRADÉES" if nb > 1 else "CARTE GRADÉE", "numero": str(item.get("id")),
           "lang": lang, "prix": unite, "ratio": 0}
    return {"type": "gradees", "item": item, "est": est, "seller": seller, "nb": nb,
            "notes": notes, "prix_total": prix, "lang_src": lang_src, "raisons": raisons,
            "niveau": 1 if raisons else 0}


CARTE_MOTS = ["carte", "cartes", "card", "cards", "holo", "reverse", "ex", "gx", "vmax", "vstar", "full art",
              "illustration", "rare", "secrete", "alternative", "alt art", "promo", "tag team", "shiny", "brillante",
              "japonaise", "japonais", "sar", "sir", "ar", "chr", "ultra rare", "gold", "radiant", "vmax", "v max"]
SANS_NUM_LOT_MOTS = ["paquet", "lotto", "lote", "set", "full set", "collection", "complet", "complete", "duo", "trio",
                     "raccoglitore", "kollektion", "sammlung", "sealed", "scelle", "scellee", "cahier", "rangement",
                     "mazzo", "carton", "vrac", "bulk"]
SANS_NUM_GRADE_RE = re.compile(r"(?<![a-z])(psa|pca|cgc|bgs|graad|grade|gradee|graded|slab)\s*(10|9|8|7)(?![0-9])")
SANS_NUM_LOT_RE = re.compile(r"(?<![a-z0-9/])([2-9]|\d{2,4})\s*(?:cartes?|cards?|karten|cartas)(?![a-z])")
ETRANGER_MOTS = ["card", "cards", "trading", "english", "anglais", "anglaise", "con", "doppio", "edizione", "limitata",
                 "nuovo", "nuova", "esimo", "anniversario", "promozionali", "compagni", "giappone", "giapponese",
                 "italiana", "italiano", "inglese", "lotta", "potenza", "japonesa", "japones", "coreano", "espanol",
                 "inglés", "ingles", "carta", "cartas", "karte", "karten", "jahre", "englisch", "deutsch", "japanisch",
                 "und", "mit", "the", "and", "with", "senza", "solo", "accessori", "accessorio", "della", "delle",
                 "nuove", "ottime", "ottimo", "condizioni", "originale", "spedizione", "frontiers", "for", "only",
                 "di", "collezione", "fuoriserie", "caos", "notte", "scarlatto", "violetto", "energia", "kaart", "kaarten",
                 "jaar", "collectie", "nieuw", "baraja", "combate", "aniversario", "celebracion", "sammelkarte"]
PAS_CARTE_MOTS = ["cadre pokemon", "cadre photo", "dans un cadre", "sous cadre", "en cadre", "encadre", "encadree",
                  "tableau", "figurine", "figurines", "peluche", "peluches", "jeu video", "jeux video", "switch", "nintendo ds",
                  "3ds", "gameboy", "game boy", "wii", "t shirt", "tshirt", "sweat", "pull", "pyjama", "mug", "tasse",
                  "poster", "affiche", "livre", "livres", "manga", "puzzle", "lego", "deguisement", "casquette", "sac",
                  "chaussette", "chaussettes", "coque", "porte cle", "badge", "plaid", "jouet", "jouets", "veilleuse",
                  "lampe", "tapis", "doudou", "costume", "bonnet", "echarpe", "gourde", "trousse", "cartable",
                  "stickers", "autocollant", "pokeball", "pokeballs", "montre", "bracelet", "collier", "bijou",
                  "guide", "magazine", "topps", "dvd", "cd", "console", "manette", "jeu", "jeux", "pin", "pins",
                  "lapel", "porte carte", "porte cartes", "magnetique", "sans carte", "boite", "coin", "coinset",
                  "one piece", "yu gi oh", "yugioh", "dragon ball", "lorcana", "digimon"]


def analyse_sans_numero(item, base, cfg, cat, vinted, description, stats):
    """Carte sans numéro : pas de cote possible, envoyée « à vérifier » si elle respecte les autres règles."""
    sn = cfg.get("sans_numero") or {}
    title = item.get("title") or ""
    tn = norm(title)
    t = norm(title + " " + description)
    if find_words(tn, PAS_CARTE_MOTS) or find_words(tn, ACCESSOIRES_MOTS):
        stats["sans numéro : pas une carte"] += 1
        return None
    if not find_words(tn, CARTE_MOTS):
        stats["sans numéro : pas une carte"] += 1
        return None
    if find_words(t, FAUX_FORTS):
        stats["sans numéro : mots suspects"] += 1
        return None
    if (find_words(tn, LOT_MOTS + SANS_NUM_LOT_MOTS) or LOT_RE.search(tn) or SANS_NUM_LOT_RE.search(tn)
            or re.search(r"\S\s*\+\s*\S", title) or re.match(r"\s*(cartes|cards)\b", tn)):
        stats["sans numéro : lot / plusieurs cartes"] += 1
        return None
    if SANS_NUM_GRADE_RE.search(tn) or (GRADE_RE.search(tn) and find_words(tn, ["psa", "pca", "cgc", "bgs", "collect aura", "gradee", "graded", "slab"])):
        stats["sans numéro : carte gradée seule"] += 1
        return None
    lang_titre, _ = detect_language(tn)
    if lang_titre == "ja" and not (find_words(tn, LANG_MOTS["ja"]) or JP_RE.search(tn)):
        lang_titre = None  # « AR » / « SAR » seuls ne prouvent pas qu'une carte est japonaise
    asie = lang_titre in ("ja", "ko", "zh") or find_words(tn, ["jap", "japon", "japan", "japanese", "japonesa", "giapponese",
                                                                 "japanisch", "giappone", "coreen", "coreenne", "korean", "coreano", "chinois",
                                                                 "chinoise", "chinese"]) or re.search(r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]", title)
    if not asie and (find_words(tn, ETRANGER_MOTS) or re.search(r"\d+(esimo|esima|jahre|jaar|th anniversary)", tn) or any(f in title for f in ("🇮🇹", "🇪🇸", "🇪🇦", "🇩🇪", "🇬🇧", "🇺🇸", "🇵🇹", "🇳🇱", "🇦🇹"))):
        stats["sans numéro : annonce en langue étrangère"] += 1
        return None
    if not asie and cat:
        fr_noms, etr_noms = cat.noms_especes_fr_etrangers()
        mots = set(tn.split())
        if (mots & etr_noms) and not (mots & fr_noms):
            stats["sans numéro : nom du Pokémon en langue étrangère"] += 1
            return None
        if (re.search(r"\s(et|e|and|und|y)\s", " " + tn + " ") and len(mots & (fr_noms | etr_noms)) >= 2
                and not find_words(tn, ["gx", "tag team", "escouade", "duo de choc"])):
            stats["sans numéro : lot / plusieurs cartes"] += 1
            return None
    try:
        sets_en = cat.en_set_names() if cat else []
    except Exception:
        sets_en = []
    if not asie and sets_en and find_words(tn, sets_en):
        stats["sans numéro : extension anglaise dans le titre"] += 1
        return None
    noms = cat.noms_connus() if cat else set()
    if noms and not (set(tn.split()) & noms):
        stats["sans numéro : aucune carte précise dans le titre"] += 1
        return None
    if cfg["prix_avec_frais_protection"] and amount(item.get("total_item_price")):
        prix = amount(item.get("total_item_price"))
    else:
        prix = amount(item.get("price"))
    if not prix or not (float(sn.get("prix_min", 3)) <= prix <= float(sn.get("prix_max", 300))):
        stats["sans numéro : prix hors fourchette"] += 1
        return None
    lang, _ = detect_language(t)
    if lang and cfg["coef_langue"].get(lang) is None:
        stats["sans numéro : langue refusée"] += 1
        return None
    user_id = (item.get("user") or {}).get("id")
    seller = vinted.user(base, user_id) if user_id else None
    if seller and (seller.get("feedback_count") or 0) < int(sn.get("evaluations_min_vendeur", 10)):
        stats["sans numéro : vendeur avec trop peu d'évaluations"] += 1
        return None
    raisons = ["pas de numéro de carte : vérifie le set et la cote toi-même"]
    if not lang:
        raisons.append("langue non indiquée : vérifie sur les photos")
    est = {"name": "SANS NUMÉRO", "numero": str(item.get("id")), "lang": lang or "?", "prix": prix, "ratio": 0}
    return {"type": "sans_numero", "item": item, "est": est, "seller": seller, "raisons": raisons, "niveau": 1}


def build_message_sans_numero(res, base):
    e = html.escape
    item, s = res["item"], res.get("seller") or {}
    url = item.get("url") or f"{base}/items/{item.get('id')}"
    vend = f"\n👤 {e(str(s.get('login', 'vendeur')))} · {s.get('feedback_count', '?')} évaluation(s)" if s else ""
    lang = res["est"]["lang"]
    return (
        f"🔎 <b>CARTE À VÉRIFIER</b> (sans numéro, pas de cote)\n"
        f"💶 <b>{euros(res['est']['prix'])}</b>\n"
        f"🔤 Langue : {LANG_NOMS.get(lang, 'non indiquée') if lang != '?' else 'non indiquée'}"
        f"{vend}\n"
        + "\n".join(f"⚠️ {e(r)}" for r in res["raisons"]) + "\n"
        f"📝 {e(item.get('title') or '')}\n"
        f'<a href="{e(url)}">👉 Voir l\'annonce</a>'
    )


SCELLE_MOTS = ["booster", "boosters", "display", "etb", "coffret", "blister", "tin", "pokebox", "deck",
               "scelle", "sealed", "neuf sous blister", "elite trainer", "bundle"]
NB_LOT_RE = [
    re.compile(r"(?<![a-z0-9])lot\s*(?:de\s*)?\+?\s*(\d{2,4})(?![0-9])"),
    re.compile(r"(?<![a-z0-9])x\s?(\d{2,4})(?![0-9])"),
    re.compile(r"(?<![a-z0-9])\+?\s?(\d{2,4})\s*(?:cartes|carte|cards|cartas)(?![a-z0-9])"),
    re.compile(r"(?<![a-z0-9])(?:plus de|environ|env|\+ de|pres de)\s*(\d{2,4})(?![0-9])"),
]
SPEC_RE = re.compile(r"(?<![a-z0-9])(\d{1,3})\s*(?:holo|holos|reverse|reverses|ex|gx|v|vmax|vstar|full art|fa|"
                     r"illustration rare|ir|rare|rares|brillante|brillantes|secretes|secrete)(?![a-z0-9])")


def analyse_lots(item, base, cfg, vinted, budget, stats):
    g = cfg.get("lots_box") or {}
    title = item.get("title") or ""
    description = ""
    if budget.setdefault("desc_lots", int(g.get("max_descriptions", 40))) > 0:
        budget["desc_lots"] -= 1
        description = (vinted.details(base, item["id"]) or {}).get("description") or ""
    t = norm(title + " " + description)
    if find_words(norm(title), SCELLE_MOTS):
        stats["lots box : produit scellé"] += 1
        return None
    nb = 0
    for rx in NB_LOT_RE:
        for m in rx.finditer(t):
            val = int(m.group(1))
            if 10 <= val <= 5000:
                nb = max(nb, val)
    spec = sum(int(m.group(1)) for m in SPEC_RE.finditer(t) if 0 < int(m.group(1)) <= 500)
    if nb < int(g.get("nb_min", 30)) and spec < int(g.get("speciales_min", 5)):
        stats["lots box : nombre de cartes inconnu ou trop petit"] += 1
        return None
    lang, _ = detect_language(t)
    if lang and cfg["coef_langue"].get(lang) is None:
        stats["lots box : langue non voulue"] += 1
        return None
    if cfg["prix_avec_frais_protection"] and amount(item.get("total_item_price")):
        prix = amount(item.get("total_item_price"))
    else:
        prix = amount(item.get("price"))
    if not prix:
        return None
    par_carte = prix / nb if nb else None
    par_spec = prix / spec if spec else None
    ok_carte = par_carte is not None and par_carte <= float(g.get("prix_max_par_carte", 0.15))
    ok_spec = (par_spec is not None and spec >= int(g.get("speciales_min", 5))
               and par_spec <= float(g.get("prix_max_par_speciale", 1.0)))
    if not (ok_carte or ok_spec):
        stats["lots box : trop cher par carte"] += 1
        return None
    user_id = (item.get("user") or {}).get("id")
    seller = vinted.user(base, user_id) if user_id else None
    if seller and (seller.get("feedback_count") or 0) < int(g.get("evaluations_min_vendeur", 3)):
        stats["lots box : vendeur avec trop peu d'évaluations"] += 1
        return None
    raisons = []
    if not lang:
        raisons.append("langue des cartes non précisée")
    if find_words(t, ["proxy", "fake", "faux", "custom", "chinoise", "chinois"]):
        raisons.append("mots suspects (faux / chinoises) dans l'annonce")
    est = {"name": "LOT POUR BOX", "numero": str(item.get("id")), "lang": lang or "?", "prix": prix, "ratio": 0}
    return {"type": "lots", "item": item, "est": est, "seller": seller, "nb": nb, "spec": spec,
            "par_carte": par_carte, "par_spec": par_spec, "prix_total": prix, "raisons": raisons,
            "niveau": 1 if raisons else 0}


def build_message_lots(res, base):
    e = html.escape
    item, s = res["item"], res.get("seller") or {}
    url = item.get("url") or f"{base}/items/{item.get('id')}"
    lignes = [f"📦 <b>LOT POUR TES BOX</b>", f"💶 <b>{euros(res['prix_total'])}</b> au total"]
    if res["nb"]:
        lignes.append(f"🃏 {res['nb']} cartes · <b>{res['par_carte']:.2f} € par carte</b>".replace(".", ","))
    if res["spec"]:
        lignes.append(f"✨ {res['spec']} cartes spéciales (holo, reverse, ex, V…) · {euros(res['par_spec'])} par spéciale")
    if s:
        lignes.append(f"👤 {e(str(s.get('login', 'vendeur')))} · {s.get('feedback_count', '?')} évaluation(s)")
    if res["raisons"]:
        lignes.append("⚠️ À vérifier :\n" + "\n".join(f"• {e(r)}" for r in res["raisons"]))
    lignes.append(f"📝 {e(item.get('title') or '')}")
    lignes.append(f'<a href="{e(url)}">👉 Voir l\'annonce</a>')
    return "\n".join(lignes)


def build_message_gradees(res, base):
    e = html.escape
    item, s = res["item"], res.get("seller") or {}
    url = item.get("url") or f"{base}/items/{item.get('id')}"
    notes = ", ".join(f"{n:g}" for n in sorted(res["notes"], reverse=True)[:12])
    vend = f"\n👤 {e(str(s.get('login', 'vendeur')))} · {s.get('feedback_count', '?')} évaluation(s)" if s else ""
    avert = ("\n⚠️ À vérifier :\n" + "\n".join(f"• {e(r)}" for r in res["raisons"])) if res["raisons"] else ""
    titre = f"🏅 <b>{'LOT DE ' + str(res['nb']) + ' CARTES GRADÉES' if res['nb'] > 1 else 'CARTE GRADÉE'}</b>"
    if res.get("type") == "slab":
        note_txt = f" {max(res['notes']):g}" if res.get("notes") else ""
        titre = f"💎 <b>SLAB {res.get('societe', 'PSA')}{note_txt}</b> à {euros(res['prix_total'])}"
    return (
        f"{titre}\n"
        f"💶 <b>{euros(res['est']['prix'])} par carte</b> · {euros(res['prix_total'])} au total\n"
        + (f"⭐ Notes : {e(notes)} (minimum {min(res['notes']):g})\n" if res.get("notes") else "⭐ Note : non écrite dans l'annonce, regarde l'étiquette sur les photos\n")
        + f"🔤 Langue : {LANG_NOMS.get(res['est']['lang'], res['est']['lang'])} ({e(res['lang_src'])})"
        f"{vend}{avert}\n"
        f"📝 {e(item.get('title') or '')}\n"
        f'<a href="{e(url)}">👉 Voir l\'annonce</a>'
    )


def canaux(est, cfg):
    """Bots Telegram qui doivent recevoir cette carte : 1 = règle principale, 2 = grosses cartes (bot 2)."""
    out = []
    if est["cote"] >= cfg["cote_minimum"] and est["ratio"] <= cfg["seuil_bonne_affaire"]:
        out.append(1)
    b2 = cfg.get("bot2") or {}
    if b2.get("actif") and est["cote"] >= float(b2.get("cote_min", 100)) and est["ratio"] <= float(b2.get("seuil", 0.90)):
        out.append(2)
    return out


def alerte_propre(v):
    """[heure du dernier envoi, prix] ; répare les entrées fusionnées en une seule liste par erreur
    ([t1, t2, prix1, t3, prix2…]) : dernier envoi = plus grande heure, prix = dernier prix."""
    if not isinstance(v, list) or not v:
        return None
    heures = [x for x in v if isinstance(x, (int, float)) and x > 1e9]
    prix = [x for x in v if isinstance(x, (int, float)) and x < 1e8]
    if not heures:
        return None
    return [max(heures), prix[-1] if prix else 0]


AUTRES_TCG_MOTS = ["one piece", "onepiece", "yu gi oh", "yugioh", "dragon ball", "lorcana", "digimon", "magic the gathering",
                   "mtg", "naruto", "union arena", "flesh and blood", "star wars unlimited",
                   # personnages One Piece / Dragon Ball sans le nom du jeu (« P-075 Monkey D. Luffy … CCC 9.5 » envoyée le 02/12)
                   "luffy", "monkey d", "roronoa", "zoro", "sanji", "shanks",
                   # « Tony chopper PSA 10 promo jp » (One Piece) envoyée au bot 2 le 25/12
                   "chopper", "tony tony", "portgas", "boa hancock", "nico robin", "yamato", "kaido", "big mom", "law trafalgar", "trafalgar", "saikyo jump", "goku", "vegeta",
                   # « Krieg Alternate Art - OP15 JP 001 » et « Don!! Card Alternate Art Gold - OP15 JP » envoyées le 03/12
                   "krieg", "don card", "don cards", "don gold",
                   # « FB09-044 R* grade 10 CCC » (Dragon Ball Super Fusion World) envoyée le 05/12
                   "fusion world",
                   # « CR Madara Uchiwa - NR-CR-021 CCC 9.5 » (Naruto Kayou) envoyée au bot 2 le 06/12
                   "madara", "uchiwa", "uchiha", "itachi", "kakashi", "sasuke", "kayou",
                   # Yu-Gi-Oh! en CCC envoyées au bot 2 le 22/12 (« Dragon Noir Aux Yeux Rouges Quarter Century … LC01 FR CCC 8.5 »,
                   # « Pot De La Prosperite Ed 1 Boite Des Dieux MP22 FR CCC 9.5 », « Neo Dragon Photon … GAOV FR041 CCC »)
                   "yu gi oh!", "konami", "quarter century", "aux yeux rouges", "aux yeux bleus", "aux yeux galactiques",
                   "blue eyes", "red eyes", "exodia", "magicien sombre", "dark magician", "boite des dieux",
                   "pot de la prosperite", "pot of prosperity", "devineresse du heraut", "starlight rare", "ghost rare",
                   "ultimate rare", "collector rare", "dragon photon"]
AUTRES_TCG_RE = re.compile(r"(?<![a-z0-9])((op|eb|st|prb|fb|bt)\s?\d{2}\s?\d{3}|nr\s?[a-z]{1,3}\s?\d{3}|(op|prb)\s?\d{2}\s?(jp|en|fr|jap|japanese)"
                           # codes de set Yu-Gi-Oh! : « GAOV-FR041 », « LC01-FR001 », « MP22 FR » (boîte des dieux)
                           r"|[a-z]{2,4}\d{0,2}\s(fr|en|de|it|sp|pt)\d{3}|(lc|mp)\d{2}\s(fr|en|de|it))(?![a-z0-9])")
# « ... alt art EN psa 10 » : « EN » écrit en majuscules dans un titre qui n'est pas tout en majuscules = carte anglaise
EN_MAJ_RE = re.compile(r"(?<![A-Za-z])EN(?![A-Za-z])(?!\s*(?:FR|FRAN|fran))")
# « Potentiel PSA 10 », « parfait pour grader » : carte NON gradée, pas un slab
POTENTIEL_RE = re.compile(r"(?<![a-z])(potentiel|potentielle|potential|candidat|candidate|digne|ideal|parfait|parfaite|pret|prete|ready)"
                          r"\s*(?:pour\s*|for\s*|d\s*|a\s*)?(?:une?\s*|la\s*|le\s*)?(psa|pca|cgc|ccc|bgs|10|grade|grader|gradation|grading|slab)(?![a-z])")


# Accessoire vendu SANS la carte : titre qui commence par l'accessoire, ou « boîtier / étui … pour carte »
ACCESSOIRE_TITRE_RE = re.compile(
    r"^(boitiers?|etuis?|protections?|protege\s*cartes?|sleeves?|toploaders?|top\s*loaders?|supports?|presentoirs?|vitrines?"
    r"|display|cases?|coques?|magnetic|one\s*touch|card\s*saver|slab\s*vide)(?![a-z])"
    r"|(?<![a-z])(boitiers?|etuis?|protections?|supports?|presentoirs?|vitrines?|cadres?|display|cases?)"
    r"(\s+(de\s+protection|acryliques?|magnetiques?|personnalises?|3d))?\s+pour\s+(une\s+|la\s+|ta\s+|votre\s+|vos\s+)?cartes?(?![a-z])")


def titre_hors_pokemon_ou_anglais(title):
    """Vrai si le titre annonce un autre jeu (One Piece…) ou une carte anglaise (« EN » en majuscules)."""
    tn = norm(title)
    if find_words(tn, AUTRES_TCG_MOTS) or AUTRES_TCG_RE.search(tn):
        return True
    return bool(title != title.upper() and EN_MAJ_RE.search(title))


def analyse_slab(item, base, cfg, vinted, budget, stats, cat=None):
    """Bot 2 : une seule carte gradée PSA 9 ou 10, prix total ≤ prix_max (120 €)."""
    sc = cfg.get("slab_bot2") or {}
    title = item.get("title") or ""
    tn = norm(title)
    # deux numéros de carte différents = plusieurs slabs (« PSA 10 Kyogre 007/028 Groudon 006/028 » envoyée le 30/11)
    plusieurs = len({m.group(0).replace(" ", "") for m in NUM_RE.finditer(title)}) >= 2
    # deux notes dans le titre ou « coppia / paire / duo » = plusieurs slabs
    # (« Coppia Carte Pokémon Gradate PSA 10 & PSA 9 - Talonflame V SR & Tyranitar AR (JAP) » envoyée le 05/12)
    if len(list(GRADE_RE.finditer(tn.replace("9 5", "9.5")))) >= 2 or find_words(
            tn, ["coppia", "paire", "pair", "duo", "trio", "gradate", "gradata", "carte gradate",
                 # « Triplette salameche carapuce bulbizarre ccc » envoyée au bot 2 le 27/12 (3 slabs)
                 "triplette", "triplettes", "triplet", "trilogie", "tripack"]):
        plusieurs = True
    # « Lot » dans une autre langue (« Lotto carte Pokémon psa 10 Pokémon jap ita » envoyée au bot 2 le 25/12)
    if find_words(tn, ["lotto", "lotti", "lote", "lotes", "konvolut", "partij", "kavel", "sammlung", "bundle"]):
        plusieurs = True
    # 4 noms d'espèces ou plus dans le titre = plusieurs slabs
    # (« 30ans Pokémon carte grade ccc Noctali Pikachu Dracaufeu lugia » envoyée au bot 2 le 06/12)
    # « Pokemon cards + psa 10 slab » (envoyée au bot 2 le 17/12) : cartes au pluriel + slab = lot
    if re.search(r"(?<![a-z])(cartes|cards|karten|cartas|carte pokemons|slabs)(?![a-z])", tn) and (
            "+" in title or "&" in title or find_words(tn, ["avec", "with", "plus", "et", "and"])):
        plusieurs = True
    if cat:
        fr_noms, _ = cat.noms_especes_fr_etrangers()
        if len(set(tn.split()) & (fr_noms - {"pokemon", "carte", "mega", "holo", "promo", "grade", "gradee"})) >= 4:
            plusieurs = True
    if (find_words(tn, ACCESSOIRES_MOTS) or find_words(tn, LOT_MOTS) or LOT_RE.search(tn) or SANS_NUM_LOT_RE.search(tn)
            or plusieurs):
        stats["slab : lot ou accessoire"] += 1
        return None
    if cfg["prix_avec_frais_protection"] and amount(item.get("total_item_price")):
        prix = amount(item.get("total_item_price"))
    else:
        prix = amount(item.get("price"))
    if not prix or prix > float(sc.get("prix_max", 120)) or prix < float(sc.get("prix_min", 10)):
        stats["slab : prix hors fourchette"] += 1
        return None
    description = ""
    if budget.setdefault("desc_slab", int(sc.get("max_descriptions", 40))) > 0:
        budget["desc_slab"] -= 1
        description = (vinted.details(base, item["id"]) or {}).get("description") or ""
    t = norm(title + " " + description).replace("9 5", "9.5")
    # Bot 2 = cartes Pokémon uniquement : pas de One Piece / Yu-Gi-Oh / Lorcana… (ex. « Yasopp SP - CCC 9.5 - OP09-013 »)
    if find_words(tn, AUTRES_TCG_MOTS) or AUTRES_TCG_RE.search(tn):
        stats["slab : pas une carte Pokémon"] += 1
        return None
    if titre_hors_pokemon_ou_anglais(title):
        stats["slab : langue non voulue ou inconnue"] += 1
        return None
    # Possessif italien (« Reshiram di N (sv9 109) PSA 10 », envoyée au bot 2 le 15/12) = carte italienne
    # (en français : « Reshiram de N »). Une carte japonaise annoncée en italien reste acceptée si « jap » est écrit.
    if find_words(tn, ["di", "della", "delle", "dello", "dei"]) and not (
            find_words(tn, LANG_MOTS["ja"]) or JP_RE.search(tn) or re.search(r"[぀-ヿ一-鿿]", title)):
        stats["slab : langue non voulue ou inconnue"] += 1
        return None
    # « Mew ex 152/128 – FR – Potentiel PSA 10 » : carte brute, pas un slab (envoyée au bot 2 le 29/11)
    if POTENTIEL_RE.search(tn):
        stats["slab : pas une vraie PSA"] += 1
        return None
    # « Pokemon PSA 10 Haunter 022/021 (mbg) JAP - Pre Order » (7 slabs « Pre Order » d'un même vendeur envoyées au
    # bot 2 le 24/12, dont une jugée fausse / custom) : slab pas encore en main = photos non vérifiables, pas envoyée
    if find_words(t, ["pre order", "preorder", "pre commande", "precommande", "pre vente", "prevente", "vorbestellung",
                      "pre sale", "presale"]):
        stats["slab : précommande"] += 1
        return None
    if find_words(t, ["non gradee", "pas gradee", "ungraded", "raw", "a grader", "pour grader", "a faire grader",
                      "custom", "fake", "faux", "fan made", "proxy", "replica"]):
        stats["slab : pas une vraie PSA"] += 1
        return None
    # CCC (société française) : toutes les notes acceptées (demandé le 29/11 à 20 h 29)
    if find_words(tn, ["ccc"]) and not find_words(tn, ["psa", "bgs", "beckett", "cgc", "pca", "sgc", "collect aura", "collectaura"]):
        notes_ccc = [float(m.group(2).replace(",", ".")) for m in GRADE_RE.finditer(t) if m.group(1) == "ccc"]
        return finir_slab(item, base, cfg, vinted, stats, cat, sc, tn, t, prix, "CCC", notes_ccc)
    notes_titre = [float(m.group(2).replace(",", ".")) for m in GRADE_RE.finditer(tn.replace("9 5", "9.5")) if m.group(1) == "psa"]
    # La note du titre fait foi : une description qui parle d'une autre PSA 10 ne transforme pas une PSA 9 en PSA 10.
    notes_psa = notes_titre or [float(m.group(2).replace(",", ".")) for m in GRADE_RE.finditer(t) if m.group(1) == "psa"]
    autres = [m.group(1) for m in GRADE_RE.finditer(norm(title)) if m.group(1) in ("pca", "cgc", "bgs", "beckett", "sgc", "collect aura", "collectaura", "ca")]
    if find_words(tn, ["bgs", "beckett", "cgc", "pca", "sgc", "collect aura", "collectaura"]):
        autres.append("autre société dans le titre")
    if not notes_psa or autres:
        stats["slab : pas une PSA"] += 1
        return None
    # La langue écrite dans le TITRE fait foi (« Ita 2022 » = carte italienne, même si la description parle du Japon)
    lang_titre, _ = detect_language(tn)
    if lang_titre and lang_titre not in (sc.get("langues") or ["fr", "ja"]):
        stats["slab : langue non voulue ou inconnue"] += 1
        return None
    note = max(notes_psa)
    if note < float(sc.get("note_min", 9)):
        stats["slab : note PSA < 9"] += 1
        return None
    return finir_slab(item, base, cfg, vinted, stats, cat, sc, tn, t, prix, "PSA", [note])

SLAB_PROMPT = """Tu es expert en cartes Pokémon gradées. Regarde les photos de cette annonce Vinted : « {titre} ».
Société de gradation attendue : {societe}. {note_txt}
Réponds UNIQUEMENT en JSON :
"slab_visible": true/false (un boîtier de gradation avec son étiquette est visible),
"societe_lue": "PSA", "CCC", "PCA", "CGC", "BGS", "autre" ou "?",
"note_lue": la note imprimée sur l'étiquette (ex 10, 9.5) ou null,
"certificat": le numéro de certificat lisible sur l'étiquette ou "",
"carte": le nom de la carte écrit sur l'étiquette ou "",
"langue": "fr", "ja", "en", "autre" ou "?" (langue de la CARTE dans le boîtier ; l'étiquette PSA écrit JAPANESE / FRENCH pour ces langues),
"faux_probable": true/false (étiquette à la mauvaise police, hologramme absent, boîtier mal moulé, numéro incohérent ;
NB : les certificats PSA récents ont 9 chiffres, c'est normal et ce n'est PAS à lui seul un signe de faux),
"confiance": 0 à 1,
"remarque": une phrase courte en français."""


def verifier_slab_ia(item, societe, cfg, vinted, base):
    note_txt = "Seule la note 10 est acceptée." if societe == "PSA" else "Toutes les notes sont acceptées."
    return verifier_ia(item, {"name": "", "numero": ""}, cfg, vinted, base,
                       prompt=SLAB_PROMPT.format(titre=item.get("title", ""), societe=societe, note_txt=note_txt),
                       sans_lite=True)


# Vendeurs dont un slab a été jugé « faux probable » par l'IA pendant ce run : leurs autres slabs sont refusés.
# (16/12 : 5 « Vmax 0xx/203 PSA 10 » d'un même vendeur jugées fausses par gemini-flash, puis 7 autres du même lot
# envoyées au bot 2 quand le quota a basculé sur gemini-flash-lite, moins sévère)
VENDEURS_SLABS_FAUX = set()


def finir_slab(item, base, cfg, vinted, stats, cat, sc, tn, t, prix, societe, notes):
    """Langue + vendeur, communs aux slabs PSA et CCC."""
    vendeur_id = (item.get("user") or {}).get("id")
    if vendeur_id and vendeur_id in VENDEURS_SLABS_FAUX:
        stats["slab : vendeur de faux slabs"] += 1
        return None
    lang_titre, _ = detect_language(tn)
    if lang_titre and lang_titre not in (sc.get("langues") or ["fr", "ja"]):
        stats["slab : langue non voulue ou inconnue"] += 1
        return None
    lang, _ = detect_language(t)
    # Titre au nom ANGLAIS (« Ivysaur psa 10 », « N's Zorua ») : la carte est anglaise, même si la description
    # dit « FR » (REGLES.md : jamais EN). Une carte japonaise annoncée sous son nom anglais reste acceptée.
    if lang_titre is None and lang == "fr" and cat:
        mots = set(tn.split())
        fr_noms, etr_noms = cat.noms_especes_fr_etrangers()
        if (mots & etr_noms and not mots & fr_noms) or re.search(r"[a-zA-Z][’']s(?![a-zA-Z])", item.get("title") or ""):
            stats["slab : nom anglais dans le titre"] += 1
            return None
    user_id = (item.get("user") or {}).get("id")
    seller = vinted.user(base, user_id) if user_id else None
    lang_src = "annonce"
    if not lang and seller:
        pays = norm(str(seller.get("country_iso_code") or seller.get("country_code") or ""))
        if pays in PAYS_FRANCOPHONES:
            # REGLES.md : seule une carte au NOM FRANÇAIS vendue en France/Belgique compte comme FR
            # (« Piplup psa 10 » = nom anglais, « Carte gradée psa 10 » = aucun nom : langue inconnue)
            mots = set(tn.split())
            fr_noms, etr_noms = cat.noms_especes_fr_etrangers() if cat else (set(), set())
            connus = fr_noms | ((cat.noms_connus() - {"psa", "gem", "mint", "gradee", "graded"}) if cat else set())
            # « Pokémon N’s plan psa 10 » (envoyée au bot 2 le 03/12) : le possessif anglais trahit une carte EN
            anglais = re.search(r"[a-zA-Z][’']s(?![a-zA-Z])", item.get("title") or "")
            if (mots & connus) and not (mots & etr_noms) and not anglais:
                lang, lang_src = "fr", "supposée (nom français, vendeur en pays francophone)"
    ia_dispo = bool(os.environ.get("GEMINI_API_KEY")) and cfg.get("verification_ia", True)
    # langue inconnue : avec l'IA on regarde l'étiquette avant de refuser (« JAPANESE » sur une PSA)
    if lang not in (sc.get("langues") or ["fr", "ja"]) and (lang is not None or not ia_dispo):
        stats["slab : langue non voulue ou inconnue"] += 1
        return None
    raisons = []
    ia = verifier_slab_ia(item, societe, cfg, vinted, base) if ia_dispo else None
    if ia and ia.get("erreur"):
        # REGLES.md (07/12) : vérification sur photos obligatoire avant envoi. Photos bloquées (429) ou IA
        # indisponible -> on n'envoie pas sans vérification, l'annonce est réessayée au passage suivant
        raise RuntimeError("vérification IA impossible (" + ia["erreur"] + ")")
    cert = ""
    if ia and not ia.get("erreur"):
        stats["slab : vérifiée par l'IA"] += 1
        if ia.get("slab_visible") is False:
            stats["slab IA : pas de boîtier visible"] += 1
            return None
        if ia.get("faux_probable"):
            stats["slab IA : faux probable"] += 1
            if vendeur_id:
                VENDEURS_SLABS_FAUX.add(vendeur_id)
            print(f"  ❌ slab faux probable : {item.get('title')} -> {ia.get('remarque')}")
            return None
        lue = str(ia.get("societe_lue") or "?").upper()
        if lue not in ("?", societe):
            stats["slab IA : autre société sur l'étiquette"] += 1
            return None
        try:
            note_ia = float(ia.get("note_lue")) if ia.get("note_lue") not in (None, "") else None
        except (TypeError, ValueError):
            note_ia = None
        if societe == "PSA" and note_ia is not None and note_ia < float(sc.get("note_min", 10)):
            stats["slab IA : note lue trop basse"] += 1
            return None
        if note_ia is not None:
            notes = [note_ia]
        langue_ia = ia.get("langue")
        if langue_ia in ("en", "autre") or (langue_ia not in ("?", None, "") and langue_ia not in (sc.get("langues") or ["fr", "ja"])):
            stats["slab IA : langue non voulue"] += 1
            return None
        if langue_ia in ("fr", "ja"):
            lang, lang_src = langue_ia, "lue sur l'étiquette / la carte (IA)"
        cert = str(ia.get("certificat") or "").strip()
        raisons.append("photos vérifiées par l'IA : " + (ia.get("remarque") or "rien de suspect"))
    if lang not in (sc.get("langues") or ["fr", "ja"]):
        stats["slab : langue non voulue ou inconnue"] += 1
        return None
    if lang_src != "annonce" and "IA" not in lang_src:
        raisons.append("langue non écrite dans l'annonce, à vérifier sur les photos")
    raisons.append(("certificat " + cert + " : vérifie-le" if cert else "vérifie le numéro de certificat")
                   + " sur " + ("psacard.com/cert" if societe == "PSA" else "cccgrading.com") + " avant d'acheter")
    est = {"name": "SLAB " + societe, "numero": str(item.get("id")), "lang": lang, "prix": prix, "ratio": 0}
    return {"type": "slab", "societe": societe, "item": item, "est": est, "seller": seller, "nb": 1, "notes": notes,
            "prix_total": prix, "lang_src": lang_src, "raisons": raisons, "niveau": 1}


def analyse(item, base, cfg, cat, vinted, budget, stats):
    title = item.get("title") or ""
    tn = norm(title)
    if find_words(tn, GRADEE_MOTS):
        r = None
        if (cfg.get("gradees") or {}).get("actif"):
            r = analyse_gradees(item, base, cfg, vinted, budget, stats)
        if not r and (cfg.get("slab_bot2") or {}).get("actif"):
            r = analyse_slab(item, base, cfg, vinted, budget, stats, cat)
        if r or (cfg.get("gradees") or {}).get("actif") or (cfg.get("slab_bot2") or {}).get("actif"):
            return r
    if (cfg.get("lots_box") or {}).get("actif") and (find_words(tn, ["lot", "lots", "classeur", "vrac", "collection"])
                                                     or LOT_RE.search(tn)):
        return analyse_lots(item, base, cfg, vinted, budget, stats)
    if find_words(tn, LOT_MOTS) or LOT_RE.search(tn) or SANS_NUM_LOT_RE.search(tn):
        stats["lot / produit scellé"] += 1
        return None
    # REGLES.md : jamais d'accessoires (« Boitier de protection pour carte Pokémon Pikachu 173/165 » envoyée le 25/12)
    if ACCESSOIRE_TITRE_RE.search(tn):
        stats["accessoire (boîtier, étui…)"] += 1
        return None
    if find_words(tn, AUTRES_TCG_MOTS) or AUTRES_TCG_RE.search(tn):
        stats["autre jeu que Pokémon"] += 1
        return None
    if cfg["ignorer_gradees"] and find_words(tn, GRADEE_MOTS):
        stats["carte gradée"] += 1
        return None
    reedition = bool(find_words(tn, REEDITION_MOTS) or REEDITION_RE.search(tn))

    description, details_loaded = "", False
    numbers = find_numbers(title)
    if not numbers and cfg["lire_descriptions"] and budget["desc"] > 0:
        budget["desc"] -= 1
        det = vinted.details(base, item["id"])
        details_loaded = True
        description = (det or {}).get("description") or ""
        numbers = find_numbers(description)
    if not numbers:
        if (cfg.get("sans_numero") or {}).get("actif"):
            return analyse_sans_numero(item, base, cfg, cat, vinted, description, stats)
        stats["pas de numéro de carte"] += 1
        return None

    ia_dispo = bool(os.environ.get("GEMINI_API_KEY")) and cfg.get("verification_ia", True)

    def est_reed(desc, liste_ok=True):
        t = norm(title + " " + desc)
        rd = reedition or bool(find_words(t, REEDITION_MOTS) or REEDITION_RE.search(t))
        if not liste_ok:
            return rd
        liste = any((num is None or find_numbers(num)[0] in numbers) and find_words(t, noms)
                    for noms, num in REEDITIONS) and not find_words(t, ORIGINE_MOTS)
        return rd or liste

    def evaluer(desc, it=None, titre=None, liste_ok=None):
        it = it or item
        titre = title if titre is None else titre
        if liste_ok is None:
            liste_ok = not ia_dispo
        if est_reed(desc, liste_ok):
            # Le numéro peut désigner une carte d'une extension « anniversaire » à part entière
            # (ex. 30ᵉ Anniversaire 063/128) : on garde alors la cote de CETTE carte.
            e = estimate(it, titre + "\n" + desc, numbers, cfg, cat, False)
            if e and find_words(norm(e.get("set_name") or ""), REEDITION_MOTS + ["collection classique"]):
                return e
            return estimate_reedition(it, titre + "\n" + desc, numbers, cfg, cat)
        return estimate(it, titre + "\n" + desc, numbers, cfg, cat, False)

    est = evaluer(description)
    if est is None:
        stats["réédition sans cote" if est_reed(description) else "carte non identifiée"] += 1
        return None
    if not canaux(est, cfg):
        stats["prix normal"] += 1
        return None

    if not details_loaded:
        det = vinted.details(base, item["id"])
        description = (det or {}).get("description") or ""
        if description:
            est = evaluer(description)
            if est is None:
                stats["écartée après lecture de la description"] += 1
                return None
        if not canaux(est, cfg):
            stats["prix normal (après lecture de la description)"] += 1
            return None

    texte_n = norm(title + " " + description)
    if est["lang"] not in LANGUES_ASIE and not find_words(texte_n, LANG_MOTS["fr"]):
        etrangers = [l for l, c in cfg["coef_langue"].items()
                     if c is None and l in LANG_MOTS and find_words(texte_n, LANG_MOTS[l])]
        if etrangers:
            stats["langue étrangère dans la description"] += 1
            return None

    user_id = (item.get("user") or {}).get("id")
    seller = vinted.user(base, user_id) if user_id else None
    if seller and est["lang_src"] == "par défaut" and est["lang"] not in LANGUES_ASIE:
        pays = norm(str(seller.get("country_iso_code") or seller.get("country_code")
                        or seller.get("country_title") or seller.get("country") or ""))
        if pays and pays not in PAYS_FRANCOPHONES:
            stats[f"vendeur hors pays francophone ({pays}), langue non précisée"] += 1
            return None
    strict = cfg.get("mode_strict")
    if strict and est.get("plusieurs"):
        stats["strict : plusieurs extensions possibles"] += 1
        return None
    if seller:
        fc = seller.get("feedback_count") or 0
        if fc < int(cfg.get("evaluations_min_vendeur", 0) or 0):
            stats["strict : vendeur avec trop peu d'évaluations"] += 1
            return None
        if strict and est["lang"] not in LANGUES_ASIE:
            pays = norm(str(seller.get("country_iso_code") or seller.get("country_code")
                            or seller.get("country_title") or seller.get("country") or ""))
            if pays and pays not in PAYS_FRANCOPHONES:
                stats["strict : vendeur hors pays francophone"] += 1
                return None

    ia = verifier_ia(item, est, cfg, vinted, base)
    if ia and ia.get("erreur"):
        # REGLES.md (07/12) : jamais d'envoi sans vérification des photos ; réessayée au passage suivant
        raise RuntimeError("vérification IA impossible (" + ia["erreur"] + ")")
    if ia and not ia.get("erreur"):
        stats["vérifiées par l'IA"] += 1
        if not ia.get("carte_visible", True) or ia.get("meme_carte") is False:
            stats["IA : pas la bonne carte / pas visible"] += 1
            return None
        if ia.get("faux_probable"):
            stats["IA : faux probable"] += 1
            print(f"  ❌ IA faux probable : {title} -> {ia.get('remarque')}")
            return None
        if ia.get("photo_sans_rapport") is True or find_words(norm(str(ia.get("remarque") or "")), SANS_RAPPORT_MOTS):
            stats["IA : photo sans rapport avec la carte (annonce suspecte)"] += 1
            print(f"  ❌ IA photo sans rapport : {title} -> {ia.get('remarque')}")
            return None
        lu = find_numbers(str(ia.get("numero_lu") or ""))
        if lu and lu[0] not in numbers:
            stats["IA : numéro différent de l'annonce"] += 1
            return None
        mots = {"fr": " francais", "ja": " japonais", "ko": " coreen", "zh": " chinois",
                "en": " english", "it": " italiano", "de": " deutsch", "es": " espanol", "pt": " portugues"}
        etats = {"NM": " near mint", "EX": " excellent", "GD": " good", "LP": " light played",
                 "PL": " played", "PO": " poor"}
        langue_ia = ia.get("langue") if ia.get("langue") in mots else None
        if langue_ia and cfg["coef_langue"].get(langue_ia) is None:
            stats["IA : langue non voulue"] += 1
            return None
        logo = str(ia.get("logo_reedition") or "aucun")
        extra = (" carte " + mots[langue_ia] if langue_ia else "")
        extra += " 30 ans" if logo in ("25", "30") else (" version originale" if logo == "aucun" else "")
        extra += etats.get(ia.get("etat"), "")
        extra += {"normale": " non holo", "holo": " holo", "reverse": " reverse"}.get(str(ia.get("version")), "")
        texte_ia, titre_ia = norm(description + extra), norm(title)
        if langue_ia:
            for l, m in LANG_MOTS.items():
                if l != langue_ia:
                    for w in m:
                        motif = rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])"
                        texte_ia = re.sub(motif, " ", texte_ia)
                        titre_ia = re.sub(motif, " ", titre_ia)
            if langue_ia != "ja":
                titre_ia = JP_RE.sub(" ", JP_FAIBLE_RE.sub(" ", titre_ia))
        if ia.get("version") in ("normale", "holo", "reverse"):
            for w in ["reverse holo", "rev holo", "reverse", "revers", "non holo", "pas holo", "sans holo",
                      "non holographique", "holographique", "holographic", "holo"]:
                titre_ia = re.sub(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", " ", titre_ia)
        est2 = evaluer(texte_ia, dict(item, status=None), titre_ia, liste_ok=True)
        if est2 is None:
            stats["IA : carte non évaluable après vérification"] += 1
            return None
        est = est2
        est["lang_src"] = "vérifiée par l'IA" if langue_ia else est["lang_src"]
        est["cond_src"] = "IA (photos)"
        est["ia"] = ia
        if ia.get("tampon"):
            est["version_incertaine"] = True
        if not canaux(est, cfg):
            stats["IA : plus une affaire après vérification (état/langue/réédition)"] += 1
            return None
        if strict and float(ia.get("confiance") or 0) < 0.6:
            stats["IA : pas assez sûre d'elle"] += 1
            return None
    elif strict:
        if est.get("version_incertaine"):
            stats["strict : version holo/reverse incertaine (sans IA)"] += 1
            return None
        pays_v = norm(str((seller or {}).get("country_iso_code") or (seller or {}).get("country_code") or ""))
        nom_fr_ok = est.get("nom_fr") and est["lang"] == "fr" and pays_v in PAYS_FRANCOPHONES
        if est["lang_src"] not in ("annonce",) and est["lang"] not in LANGUES_ASIE and not nom_fr_ok:
            stats["strict : langue non écrite (sans IA)"] += 1
            return None
        if nom_fr_ok and est["lang_src"] != "annonce":
            est["lang_src"] = "nom français de la carte, vendeur en France/Belgique"

    # objet décoratif vendu au lieu de la carte (« Affiche … décoration A4 fabrication artisanale ») : titre seul
    if find_words(norm(title), ["affiche", "poster", "decoration", "deco", "fabrication artisanale", "artisanal",
                                "artisanale", "a4", "a5", "cadre", "tableau"]):
        stats["pas une carte (affiche / déco)"] += 1
        return None

    niveau, raisons = authenticity(norm(title + " " + description), est, item, seller)
    if niveau == 2 and not cfg["envoyer_probables_faux"]:
        stats["probable faux écarté"] += 1
        print(f"  ❌ écarté (probable faux) : {title} -> {'; '.join(raisons)}")
        return None
    return {"item": item, "est": est, "niveau": niveau, "raisons": raisons, "seller": seller}


def build_message(res, base):
    item, est = res["item"], res["est"]
    e = html.escape
    url = item.get("url") or f"{base}/items/{item.get('id')}"
    pct = round(est["ratio"] * 100)
    lang_txt = LANG_NOMS.get(est["lang"], est["lang"])
    vinted_etat = f" (Vinted : {e(est['vinted_status'])})" if est.get("vinted_status") else ""
    set_txt = f" · {e(est['set_name'])}" if est.get("set_name") else ""

    ia = est.get("ia")
    ia_txt = ""
    if ia:
        logo = ia.get("logo_reedition") or "aucun"
        ia_txt = (f"\n🤖 IA (photos) : état {e(str(ia.get('etat', '?')))}, langue {e(str(ia.get('langue', '?')))}, "
                  f"logo réédition : {e(str(logo))}, confiance {float(ia.get('confiance') or 0):.0%}"
                  + (f"\n💬 {e(str(ia.get('remarque')))}" if ia.get("remarque") else ""))
    if res["niveau"] == 0:
        verdict = "✅ Aucun signe de faux détecté"
    elif res["niveau"] == 1:
        verdict = "⚠️ À vérifier :\n" + "\n".join(f"• {e(r)}" for r in res["raisons"])
    else:
        verdict = "❌ PROBABLE FAUX :\n" + "\n".join(f"• {e(r)}" for r in res["raisons"])

    seller_txt = ""
    s = res.get("seller")
    if s:
        fc = s.get("feedback_count")
        rep = s.get("feedback_reputation")
        note = f" · {rep * 5:.1f}/5" if isinstance(rep, (int, float)) and fc else ""
        seller_txt = f"\n👤 {e(str(s.get('login', 'vendeur')))} · {fc if fc is not None else '?'} évaluation(s){note}"

    cm_url = "https://www.cardmarket.com/fr/Pokemon/Products/Search?searchString=" + quote_plus(est["name"])
    return (
        f"🔥 <b>BONNE AFFAIRE : {pct} % de la cote</b>\n"
        f"<b>{e(est['name'])}</b> {e(est['numero'])}{set_txt}\n"
        f"💶 Prix : <b>{euros(est['prix'])}</b> ({est['prix_label']})\n"
        f"📊 Cote : {euros(est['cote'])} pour cet état · {euros(est['cote_nm'])} en NM ({e(est['source'])})\n"
        f"✨ Version : {e(str(est.get('version') or '?'))}\n"
        f"🃏 État : {est['cond']} – {ETAT_NOMS.get(est['cond'], '')}{vinted_etat}\n"
        f"🔤 Langue : {lang_txt} ({est['lang_src']})"
        f"{seller_txt}{ia_txt}\n"
        f"{verdict}\n"
        f"📝 {e(item.get('title') or '')}\n"
        f'<a href="{e(url)}">👉 Voir l\'annonce</a> · <a href="{e(cm_url)}">📈 Cardmarket</a>'
    )


def _post_telegram(url, data):
    # une connexion coupée par Telegram (« Connection reset by peer ») faisait perdre l'alerte (bot 4, 03/12) : on réessaie
    for essai in range(3):
        try:
            return requests.post(url, data=data, timeout=20)
        except (requests.ConnectionError, requests.Timeout):
            if essai == 2:
                raise
            time.sleep(3 * (essai + 1))


def send_telegram(token, chat_id, text, photo, item_id=None):
    api = f"https://api.telegram.org/bot{token}"
    clavier = None
    if item_id:
        # bouton « Mauvaise alerte » : enregistré dans feedback.json et corrigé par la surveillance horaire
        clavier = json.dumps({"inline_keyboard": [[{"text": "👎 Mauvaise alerte", "callback_data": f"bad|{item_id}"}]]})
    extra = {"reply_markup": clavier} if clavier else {}
    if photo and len(text) <= 1024:
        r = _post_telegram(
            f"{api}/sendPhoto",
            dict({"chat_id": chat_id, "photo": photo, "caption": text, "parse_mode": "HTML"}, **extra),
        )
        if r.ok:
            return
    elif photo:
        _post_telegram(f"{api}/sendPhoto", {"chat_id": chat_id, "photo": photo})
    _post_telegram(
        f"{api}/sendMessage",
        dict({"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"}, **extra),
    ).raise_for_status()


FEEDBACK_FILE = "feedback.json"


def lire_boutons(token, etat):
    """Récupère les appuis sur « Mauvaise alerte » et les range dans feedback.json (une fois chacun)."""
    if not token:
        return 0
    api = f"https://api.telegram.org/bot{token}"
    cle_offset = "offset_" + token.split(":")[0]
    try:
        r = requests.get(f"{api}/getUpdates", params={"offset": etat.get(cle_offset, 0), "timeout": 0,
                                                       "allowed_updates": json.dumps(["callback_query"])}, timeout=20)
        maj = r.json().get("result", []) if r.ok else []
    except Exception:
        return 0
    fb = load_json(FEEDBACK_FILE, [])
    n = 0
    for u in maj:
        etat[cle_offset] = u["update_id"] + 1
        cq = u.get("callback_query") or {}
        data = cq.get("data") or ""
        if not data.startswith("bad|"):
            continue
        msg = cq.get("message") or {}
        texte = msg.get("caption") or msg.get("text") or ""
        fb.append({"item_id": data.split("|", 1)[1], "bot": token.split(":")[0], "date": time.strftime("%Y-%m-%d %H:%M"),
                   "alerte": texte[:900], "traite": False})
        n += 1
        try:
            requests.post(f"{api}/answerCallbackQuery", data={"callback_query_id": cq.get("id"),
                          "text": "Noté 👍 La règle sera corrigée à la prochaine vérification."}, timeout=10)
        except Exception:
            pass
    if n:
        with open(FEEDBACK_FILE, "w", encoding="utf-8") as f:
            json.dump(fb[-500:], f, ensure_ascii=False, indent=1)
    return n


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def load_config():
    user = load_json(CONFIG_FILE, None)
    if user is None:
        sys.exit("config.json est introuvable ou mal écrit (vérifie les virgules et guillemets).")
    cfg = json.loads(json.dumps(DEFAULTS))
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    if not cfg["recherches"]:
        sys.exit("Aucune recherche dans config.json.")
    return cfg


def rotation_searches(cfg, cat, cache):
    n = int(cfg.get("rotation_pokemon", 0) or 0)
    if n <= 0:
        return []
    total = cache.get("nb_pokemon")
    if not total:
        try:
            total = (cat.get_json(f"{POKEAPI}?limit=1") or {}).get("count") or 1025
        except Exception:
            total = 1025
        cache["nb_pokemon"] = total
    idx = int(cache.get("rotation_idx", 0)) % total
    out = []
    for k in range(n):
        dex = (idx + k) % total + 1
        try:
            names = cat.species_names(dex)
        except Exception:
            break
        if not names:
            continue
        q = quote_plus(names[0] + " pokemon")
        out.append({
            "nom": f"Rotation #{dex} {names[0]}", "pages": 1, "seen_key": "rotation",
            "url": f"https://www.vinted.fr/catalog?search_text={q}&order=newest_first&price_from=1",
        })
    cache["rotation_idx"] = (idx + n) % total
    if out:
        print(f"Rotation : {out[0]['nom']} -> {out[-1]['nom']}")
    return out


def ecrire_json(chemin, data):
    """Écriture sûre (fichier temporaire puis renommage) : un arrêt brutal ne laisse jamais un fichier cassé."""
    tmp = chemin + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    os.replace(tmp, chemin)


def main():
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    token2 = os.environ.get("TELEGRAM_TOKEN_2")
    if not token or not chat_id:
        sys.exit("Il manque TELEGRAM_TOKEN ou TELEGRAM_CHAT_ID (à mettre dans les secrets GitHub).")

    cfg = load_config()
    seen = load_json(SEEN_FILE, {})
    cache = load_json(CACHE_FILE, {})
    # boutons « Mauvaise alerte » : chaque bot lit les siens (bot 1 : TELEGRAM_TOKEN, bot 2 : TELEGRAM_TOKEN_2)
    try:
        lus = lire_boutons(token2 if os.environ.get("BOT_FILTRE") == "bot2" else token, cache.setdefault("telegram", {}))
        if lus:
            print(f"👎 {lus} « mauvaise alerte » enregistrée(s) dans {FEEDBACK_FILE}")
    except Exception as ex:
        print("Boutons Telegram :", ex)

    http = requests.Session()
    http.headers["User-Agent"] = "vinted-pokemon-deals-bot"

    tcg_calls = {"n": 0}

    def get_json(url):
        tcg_calls["n"] += 1
        if tcg_calls["n"] > MAX_APPELS_COTES:
            raise RuntimeError("limite d'appels aux cotes atteinte, reprise au prochain passage")
        for attempt in range(4):
            time.sleep(0.25)
            r = http.get(url, timeout=20)
            if r.status_code == 404:
                return None
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json()

    cat = Catalogue(get_json, cache)
    vinted = Vinted()
    stats = Counter()
    budget = {"desc": cfg["max_descriptions_par_passage"]}
    deja_alertes = set()
    deja_analysees = set()
    for ids in seen.values():
        deja_analysees.update(ids)

    filtre = os.environ.get("BOT_FILTRE", "")
    recherches = cfg["recherches"] + rotation_searches(cfg, cat, cache)
    if filtre == "bot1":
        recherches = [r for r in recherches if not r.get("bot2_seulement")]
    elif filtre == "bot2":
        recherches = [r for r in cfg["recherches"] if r.get("bot2_seulement")]
    for search in recherches:
        name, url = search.get("nom", "Recherche"), search["url"]
        cle = search.get("seen_key", url)
        base, params = url_to_api(url)
        cfg_s = dict(cfg)
        if "langue_par_defaut" in search:
            cfg_s["langue_par_defaut"] = search["langue_par_defaut"]
        bot2_seul = bool(search.get("bot2_seulement"))
        if bot2_seul:
            # recherche des annonces déjà en ligne pour le bot 2 : pas de cartes sans numéro / gradées vers le bot 1
            cfg_s["sans_numero"] = {"actif": False}
            cfg_s["gradees"] = dict(cfg.get("gradees") or {}, actif=False)
        known = set(seen.get(cle, []))
        try:
            items = vinted.search(base, params, known, max_pages=int(search.get("pages", 2)))
        except Exception as ex:
            print(f"[{name}] erreur Vinted : {ex}")
            continue
        new_items, ids_vus = [], set()
        for i in items:
            iid = str(i.get("id"))
            if iid not in known and iid not in ids_vus:
                ids_vus.add(iid)
                new_items.append(i)
        print(f"[{name}] {len(new_items)} nouvelle(s) annonce(s)")

        a_refaire = set()
        for item in reversed(new_items):
            item_id = str(item.get("id"))
            if item_id in deja_alertes or item_id in deja_analysees:
                continue
            try:
                res = analyse(item, base, cfg_s, cat, vinted, budget, stats)
            except Exception as ex:
                a_refaire.add(item_id)
                stats["à réessayer au prochain passage"] += 1
                if stats["à réessayer au prochain passage"] <= 3:
                    print(f"  erreur sur « {item.get('title')} » : {ex}")
                continue
            deja_analysees.add(item_id)
            if not res:
                continue
            deja_alertes.add(item_id)
            e = res["est"]
            cle_carte = f"{norm(e['name'])}|{e['numero']}|{e['lang']}"
            if res.get("type") in ("gradees", "lots", "sans_numero", "slab"):
                cle_carte = res["type"] + "|" + item_id
            alertes = cache.setdefault("alertes_cartes", {})
            liste = canaux(e, cfg) if not res.get("type") and "cote" in e else ([2] if res.get("type") == "slab" else [1])
            if bot2_seul:
                liste = [c for c in liste if c == 2]
                if res.get("type") != "slab" and (amount(item.get("price")) or 0) < 50:
                    # carte non gradée à moins de 50 € trouvée par une recherche PSA / CCC du bot 2 : le workflow du bot 1
                    # l'envoie déjà au bot 2 (seuil 50 €) ; l'envoyer aussi d'ici la ferait arriver en double
                    liste = []
                if not liste:
                    continue
            elif filtre == "bot1" and 2 in liste and (res.get("type") == "slab" or (amount(item.get("price")) or 0) >= 50):
                # les slabs et les annonces à 50 € et + sont déjà couvertes par le workflow du bot 2 (vinted2.yml) :
                # les deux workflows tournant en même temps, les envoyer aussi d'ici les ferait arriver en double au bot 2
                liste = [c for c in liste if c != 2]
                if not liste:
                    continue
            photo = (item.get("photo") or {}).get("url")
            msg = {"gradees": build_message_gradees, "slab": build_message_gradees, "lots": build_message_lots, "sans_numero": build_message_sans_numero}.get(res.get("type"), build_message)(res, base)
            vendeur_id = str((item.get("user") or {}).get("id") or "")
            cle_annonce = "annonce|" + vendeur_id + "|" + norm(item.get("title") or "")
            for canal in liste:
                cle = cle_carte if canal == 1 else "bot2|" + cle_carte
                cle_a = cle_annonce if canal == 1 else "bot2|" + cle_annonce
                avant = alerte_propre(alertes.get(cle))
                if avant and time.time() - avant[0] < JOUR and e["prix"] >= avant[1] * 0.95:
                    stats["même carte déjà envoyée (24 h)"] += 1
                    continue
                avant_a = alerte_propre(alertes.get(cle_a))
                # REGLES.md : même vendeur + même titre = jamais renvoyée pendant 7 jours, même si le prix baisse
                if vendeur_id and avant_a and time.time() - avant_a[0] < 7 * JOUR:
                    stats["même annonce republiée (7 jours)"] += 1
                    continue
                alertes[cle_a] = [time.time(), e["prix"]]
                tok = token if canal == 1 else token2
                if not tok:
                    stats["bot 2 : pas de TELEGRAM_TOKEN_2"] += 1
                    continue
                alertes[cle] = [time.time(), e["prix"]]
                stats[f"alertes envoyées (bot {canal})"] += 1
                print(f"  🔥 [bot {canal}] {item.get('title')} -> {round(e['ratio'] * 100)} % de la cote")
                try:
                    send_telegram(tok, chat_id, msg, photo, item.get("id"))
                except Exception as ex:
                    print(f"  erreur Telegram (bot {canal}) : {ex}")
                # mémorise l'envoi tout de suite : si le bot est arrêté en plein passage, il ne renverra pas cette annonce
                ecrire_json(CACHE_FILE, cache)
                time.sleep(1)

        vus = [str(i.get("id")) for i in new_items if str(i.get("id")) not in a_refaire]
        seen[cle] = (vus + seen.get(cle, []))[:MAX_SEEN * (8 if cle == "rotation" else 1)]
        time.sleep(1)

    active = {s["url"] for s in cfg["recherches"]} | {"rotation"}
    seen = {k: v for k, v in seen.items() if k in active}
    cat.prune()
    propres = {k: alerte_propre(v) for k, v in cache.get("alertes_cartes", {}).items()}
    cache["alertes_cartes"] = {k: v for k, v in propres.items()
                               if v and time.time() - v[0] < (7 * JOUR if "annonce|" in k else JOUR)}
    ecrire_json(SEEN_FILE, seen)
    ecrire_json(CACHE_FILE, cache)

    print("Bilan :", dict(stats) or "rien de nouveau")


if __name__ == "__main__":
    main()
