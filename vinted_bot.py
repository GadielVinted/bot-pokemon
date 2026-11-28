#!/usr/bin/env python3
"""
Bot Vinted -> Telegram : bonnes affaires sur les cartes Pokémon.
"""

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
    "lire_descriptions": False,
    "max_descriptions_par_passage": 15,
    "coef_etat": {"NM": 1.0, "EX": 0.85, "GD": 0.70, "LP": 0.60, "PL": 0.45, "PO": 0.25},
    "coef_langue": {"fr": 1.0, "en": 1.0},
    "etat_vinted": {
        "Neuf avec étiquette": "NM",
        "Neuf sans étiquette": "NM",
        "Très bon état": "EX",
        "Bon état": "GD",
        "Satisfaisant": "PL",
    },
    "recherches": [],
    "cotes_manuelles": [],
}

ETAT_NOMS = {"NM": "Near Mint", "EX": "Excellent", "GD": "Good",
             "LP": "Light Played", "PL": "Played", "PO": "Poor"}
ETAT_ORDRE = ["NM", "EX", "GD", "LP", "PL", "PO"]

FAUX_FORTS = [
    "proxy", "proxies", "custom", "fan art", "fanart", "fan made", "fanmade", "fake",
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
    "psa", "pca", "cgc", "bgs", "beckett", "collect aura", "gradee", "gradees", "graded",
    "slab", "sgc", "ace grading", "grade",
]

LANG_MOTS = {
    "fr": ["fr", "francais", "francaise", "vf", "version francaise", "en francais"],
    "en": ["eng", "anglais", "anglaise", "english", "version anglaise", "en anglais", "us", "uk"],
    "ja": ["jap", "jp", "jpn", "japonais", "japonaise", "japanese", "japan", "japon"],
    "autre": [
        "chinois", "chinoise", "coreen", "coreenne", "chinese", "korean", "kr", "cn",
        "allemand", "allemande", "italien", "italienne", "espagnol", "espagnole",
        "deutsch", "portugais", "portugaise",
    ],
}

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
    if len(found) == 1:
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
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def euros(x):
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",")


class Catalogue:
    def __init__(self, get_json, cache):
        self.get_json = get_json
        self.cache = cache
        self.cache.setdefault("cartes", {})

    def sets_by_official(self):
        entry = self.cache.get("sets")
        if entry and time.time() - entry["t"] < 7 * JOUR:
            return entry["d"]
        index = {}
        for lang in ("fr", "en"):
            for s in self.get_json(f"{TCGDEX}/{lang}/sets") or []:
                official = (s.get("cardCount") or {}).get("official")
                if official and s.get("id"):
                    ids = index.setdefault(str(official), [])
                    if s["id"] not in ids:
                        ids.append(s["id"])
        self.cache["sets"] = {"t": time.time(), "d": index}
        return index

    def card(self, lang, set_id, n):
        key = f"{lang}/{set_id}/{n}"
        entry = self.cache["cartes"].get(key)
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
                        candidates.append((c, lang))
                        break
            if candidates:
                return n, total, candidates
        return None

    def prune(self):
        now = time.time()
        self.cache["cartes"] = {
            k: v for k, v in self.cache["cartes"].items() if now - v["t"] < 7 * JOUR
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
    base = f"https://{parsed.netloc or 'www.vinted.fr'}"
    query = parse_qs(parsed.query)
    array_params = {
        "catalog[]": "catalog_ids", "brand_ids[]": "brand_ids", "size_ids[]": "size_ids",
        "status_ids[]": "status_ids", "color_ids[]": "color_ids", "material_ids[]": "material_ids",
    }
    params = {"order": "newest_first", "per_page": 96, "page": 1}
    for key, values in query.items():
        if key in array_params:
            params[array_params[key]] = ",".join(values)
        elif key in {"search_text", "price_from", "price_to", "currency"}:
            params[key] = values[0]
    return base, params


class Vinted:
    def __init__(self):
        self.sessions = {}

    def _get(self, base, path, params=None):
        for attempt in range(2):
            if base not in self.sessions or attempt == 1:
                s = requests.Session()
                s.headers.update(HEADERS)
                s.get(base, timeout=20)
                self.sessions[base] = s
            r = self.sess
