# Règles fixées par le propriétaire (à respecter à chaque modification)

## Cartes à l'unité (non gradées)
- Alerte seulement si prix ≤ 60 % de la cote (40 % sous la valeur, demandé le 29/11 à 12 h 03 ; avant 65 %), cote minimale 10 € (changé le 29/11 à 8 h, avant 30 €).
- Langues acceptées : FR, japonais, chinois, coréen. Jamais EN, DE, IT, ES, PT.
- Mode strict : langue, réédition (cote de la réédition), version (normale/holo/reverse), faux, vendeur.

## Cartes sans numéro (ajouté le 29/11 à 8 h) — DÉSACTIVÉ le 29/11 à 12 h 03 (pas de valeur connue, donc pas de « 60 % »)
- Envoyées « à vérifier » sans cote : UNE carte précise nommée dans le titre (pas « Cartes Pokémon »), jamais de lots / paquets /
  sets / gradées seules / annonces en italien-anglais-espagnol-allemand ; pas de peluches, figurines, accessoires,
  3 à 300 €, langue FR/JA/ZH/KO ou non indiquée, vendeur ≥ 10 évaluations.

## Cartes gradées
- Uniquement des LOTS de plus de 5 cartes gradées (6 minimum) par annonce, OU un vendeur qui a beaucoup de gradées dans la fourchette.
- 7 à 13 € par carte, note ≥ 9, français ou japonais.
- Jamais : une carte gradée seule, sleeves / boîtiers / accessoires, lots de cartes non gradées.

## Général
- Jamais deux fois la même annonce.
- Pas de mode lots/holo, pas de jeu.

## Bot 2 (ajouté le 29/11 à 9 h)
- Reçoit les cartes cotées ≥ 100 € à ≤ 60 % de leur cote (40 % sous la valeur, demandé le 29/11 à 12 h 03 ; avant 90 %).
- Mêmes règles de langue et de vérification que les cartes à l'unité. Token : secret TELEGRAM_TOKEN_2.
- Bot 2 parcourt aussi les annonces DÉJÀ en ligne (recherches « Bot 2 : … 50 € et + », 4 à 10 pages) ; ces recherches n'envoient rien au bot 1.
- Langue : une carte au nom français (ex. « Dracaufeu ») vendue par un vendeur en France/Belgique compte comme FR même sans « FR » écrit.
- Bot 2 reçoit aussi les SLABS PSA 10 UNIQUEMENT (pas de PSA 9, demandé à 9 h 36) vendues SEULES, ≤ 120 € frais compris, FR ou JP (demandé le 29/11 à 9 h 18 : « toutes celles qu'il trouve »).
  Pas les PCA/CGC/BGS, pas les lots (les lots de gradées restent au bot 1).
- Doublons : une même annonce (même vendeur + même titre, même si republiée) n'est jamais renvoyée pendant 7 jours.
- Les 2 bots tournent EN MÊME TEMPS : vinted.yml (bot 1, BOT_FILTRE=bot1) et vinted2.yml (bot 2, BOT_FILTRE=bot2).

## Bot 3 : consoles et jeux (ajouté le 29/11 à 11 h 23)
- Consoles (Switch OLED/Lite/classique, PS5, PS4 Pro/Slim, Xbox Series X/S, Steam Deck, Game Boy Color, GBA SP,
  DS Lite, 3DS XL, New 3DS XL, PSP, PS Vita, GameCube) + jeux Pokémon rétro (Cristal, Émeraude, HeartGold, SoulSilver).
- Alerte si prix ≤ 60 % de la médiane des annonces Vinted du même produit (au moins 15 prix connus).
- Jamais : en panne / pour pièces, boîte vide, accessoire seul, copie/repro, console flashée, recherche/échange,
  ni annonce qui vend une IMAGE / photo / poster / objet au lieu du vrai produit (titre ET description vérifiés).
- Workflow vinted3.yml, token TELEGRAM_TOKEN_3.
- Bot 2 reçoit aussi les slabs CCC (société française de gradation), TOUTES LES NOTES, vendues seules, ≤ 120 € frais compris, FR ou JP (demandé le 29/11 à 20 h 29).

## Bot 4 : mode running / tech (ajouté le 30/11 à 15 h 33)
- Nike : Phenom Elite, Division, Trail (vêtements), Dri-FIT ADV, Aeroswift, Storm-FIT, Repel, Windrunner, Tech Fleece, ACG,
  gilets / sans manches running, TN (Air Max Plus). Under Armour : vestes, gilets, bas (pantalons / joggings).
- 30/11 16 h 06 : retirés car pas à la mode : Windrunner, Repel, UA t-shirts / shorts / sweats.
- Alerte si prix ≤ 60 % du prix habituel Vinted de la famille d'articles (demandé le 30/11 à 15 h 38).
- Jamais : contrefaçon (« style / inspiré / réplique », « 1:1 », « batch »… dans titre OU description, ou prix < 30 % du prix habituel),
  vendeur < 3 évaluations, tailles enfant, recherche / échange, boîte vide, annonces étrangères (Hose, jas, women's…),
  articles femme.
- Workflow vinted4.yml, token TELEGRAM_TOKEN_4.
- 30/11 16 h 18 : bot 4 = Nike + Under Armour + STONE ISLAND (toutes pièces sauf t-shirts / polos).
  Jamais de t-shirts / polos, jamais de pièces anciennes (vintage, rétro, 90s, archive… ou état « satisfaisant »).
  Chaussures (TN, Shox, Vomero, Air Max 95) UNIQUEMENT en pointure 46.

## Bot 4 — NOUVELLE RÈGLE (06/12 à 9 h 26), remplace tout ce qui précède pour le bot 4
- UNIQUEMENT les vêtements RUNNING Nike : Phenom / Phenom Elite, Division, Trail (vêtements), Dri-FIT ADV, Aeroswift,
  Storm-FIT running, Repel running, gilets / sans manches running, autres pièces « running ». Plus d'Under Armour, de Stone Island,
  de Tech Fleece, d'ACG ni de chaussures.
- AUCUN critère de prix : TOUTES les annonces conformes et authentiques sont envoyées.
- Authenticité obligatoire : marque Vinted = Nike, aucun mot de contrefaçon (titre + description), prix pas anormalement bas
  (plancher par modèle et ≥ 30 % du prix habituel), vendeur ≥ 3 évaluations et note ≥ 4,5/5.
- Toujours : pas de t-shirts / polos, pas de pièces anciennes, pas de tailles enfant, pas d'articles femme, pas d'annonces étrangères.
- 06/12 à 9 h 27, PRÉCISION : bot 4 = UNIQUEMENT les BAS running Nike (pantalons / joggings ; pas de vestes, hauts, shorts,
  collants ni leggings) et UNIQUEMENT en TAILLE M. Toujours sans critère de prix, toujours avec les contrôles d'authenticité.
- 06/12 à 9 h 40 : le bot 4 envoie AUSSI les annonces déjà en ligne (pas seulement les nouvelles).
- 06/12 à 10 h 08 : bot 4 = VÉRIFICATION SUR PHOTOS obligatoire avant envoi. Les annonces qui passent les contrôles texte
  partent dans la branche « verif-bot4 » (photos + annonce.json). Claude (tâche planifiée) regarde les photos : étiquette
  intérieure et CODE STYLE (doit correspondre au modèle), écriture / logos, cordons de serrage, bandes / zips du bas
  (trop épais = faux). verdict.json authentique true → envoyé ; sinon jamais envoyé. Étiquette non visible = pas envoyé.
- 06/12 à 11 h 42 : si le secret GEMINI_API_KEY existe, le bot 4 vérifie les photos TOUT DE SUITE avec Gemini (mêmes points, règle stricte :
  étiquette visible + code style cohérent + confiance ≥ 0,7) et envoie aussitôt. Sinon, Claude vérifie toutes les heures à :40.

## Bots 1 et 2 — améliorations du 07/12 (21 h 19)
- Clé Gemini active : chaque carte est vérifiée sur TOUTES les photos de l'annonce (recto + verso) avant envoi :
  bonne carte, numéro, langue, logo de réédition, état, holo / reverse, faux probable. Les slabs (bot 2) aussi :
  boîtier visible, société (PSA / CCC), note (PSA 10 seulement), langue lue sur l'étiquette, faux probable, n° de certificat.
- Bouton « 👎 Mauvaise alerte » sous chaque alerte : enregistré dans feedback.json. La surveillance horaire corrige la règle
  concernée puis note l'item_id dans feedback_traite.json (ne jamais modifier feedback.json à la main).

## Bot 4 — RÈGLE ACTUELLE (09/12 à 20 h 56, URGENT) : remplace les précédentes pour le bot 4
- UNIQUEMENT les Nike PHENOM ELITE (pantalon / jogging), TAILLE M, AUTHENTIQUES (vérification photos Gemini), prix ≤ 90 € frais compris.
- Toutes les annonces conformes, y compris celles déjà en ligne. Le bot doit en envoyer le plus possible.

## Bot 5 : clients potentiels pour les box Pokémon (ajouté le 13/12)
- But : trouver des ACHETEURS pour les box Pokémon. Le bot repère sur Vinted (FR + BE) les annonces « je recherche… »
  de personnes qui veulent acheter des cartes, une box ou un cadeau Pokémon, et les envoie sur Telegram
  avec un message tout prêt à copier (modifiable dans clients_config.json).
- Le bot n'écrit JAMAIS lui-même aux membres Vinted : c'est le propriétaire qui contacte, à la main.
- Niveaux : 🔥 3 = cadeau (enfant, Noël, anniversaire…) ou box ; ⭐ 2 = cartes en général (lot, boosters…) ;
  🔎 1 = carte précise ou échange (pas envoyé par défaut, niveau_min = 2).
- Jamais : annonces de VENTE (« carte très recherchée », « vous recherchez ? », box d'un concurrent),
  acheteurs professionnels (rachat de collections, paiement cash…), autres jeux (One Piece…),
  annonces de plus de 45 jours, membres hors FR / BE / LU / MC / CH, deux fois la même annonce,
  la même personne plus d'une fois en 30 jours.
- Au plus 8 alertes par passage (le reste part aux passages suivants).
- Workflow vinted5.yml, token TELEGRAM_TOKEN_5 (sans ce secret, les pistes arrivent sur le bot 1 avec l'étiquette « [Bot 5 · clients box] »).
