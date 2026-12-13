# bot-pokemon
Bot qui m'alerte des bonnes affaires Pokémon sur Vinted

## Bot 5 : clients potentiels pour les box
`clients_bot.py` repère sur Vinted les personnes qui **cherchent à acheter** des cartes, une box ou un cadeau
Pokémon (« Recherche cartes Pokémon pour mon fils »…) et te les envoie sur Telegram avec un message prêt à copier.
Le bot n'écrit jamais à personne lui-même : tu ouvres l'annonce et tu envoies le message.

- Réglages (messages, lien de ta boutique, niveau minimum, pays) : `clients_config.json`.
- Telegram : crée un bot avec @BotFather et mets son token dans le secret `TELEGRAM_TOKEN_5`.
  Sans ce secret, les pistes arrivent sur le bot 1.
- Lancement : workflow « Bot 5 (clients potentiels pour les box) » (toutes les 15 min) ;
  essai sans envoi : workflow « Test bot 5 ».
