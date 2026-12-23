# StockPilot — Arbitrer le réassort

Avec 9,50 € de budget supplémentaire, la marge simulée gagne 3,60 € mais deux ventes de moins sont servies.

**Python 3.12 · PySide6 · 16 tests sous Linux** · [Démonstration vidéo](docs/demo.mp4)

![Arbitrer le réassort](variantes.png)

## Architecture et arbitrages

Un programme dynamique compare les combinaisons de colis entiers et écarte les options dominées. La simulation intègre les livraisons partielles et les ventes perdues avant réception.

[`app.py`](app.py) · [`delivery.py`](delivery.py) · [`local_writer.py`](local_writer.py) · [`purchasing.py`](purchasing.py) · [`stock.py`](stock.py) · [`tradeoff.py`](tradeoff.py)

La marge sur quatorze jours dépend des hypothèses de demande. Le moteur limite la taille des calculs. Aucune commande externe.

## Guide pratique

Plan d’achat local sur 14 jours pour un commerce indépendant. Le besoin d’arbitrage sous contraintes apparaît dans [ERPNext #71610](https://github.com/frappe/erpnext/issues/71610). La démo teste l’hypothèse qu’un commerçant gagne à voir les ruptures résiduelles et le coût de chaque proposition ensemble. Elle ne démontre aucun gain financier réel.

![Simulation](demo.png)

## Lancement

Python 3.12 et Qt pour Python (PySide6 Essentials sous licence libre LGPLv3). Internet requis pour installer les paquets. Sous Windows remplacer .venv/bin/python par .venv/Scripts/python.exe.

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --demo
```

Sans --demo, stockage SQLite non chiffré dans StockPilot.sqlite du dossier personnel. La démo utilise une base fictive en mémoire. Pour créer une référence, saisir le coût par colis et la marge par unité après coût d’achat. Les conditions sont fixes dans cette version.

## Parcours

1. Comparer les propositions à 100 % et à 130 % de demande pour 250 € disponibles. Les manquants sont cumulés sur 14 jours, la rupture indique le premier jour où une vente est perdue.
2. Enregistrer le plan. Les livraisons attendues sont locales, aucune commande ne part au fournisseur. Le plafond est un budget supplémentaire de simulation, réinitialisé au lancement. Ressaisir le montant encore disponible après chaque redémarrage.
3. Confirmer chaque réception complète. Une ligne en retard ou due aujourd’hui doit être vérifiée et ne compte plus dans les livraisons futures.
4. Saisir LT-210 ou utiliser un lecteur de codes en mode clavier, puis Entrée sur le clavier pour sélectionner. Les boutons Entrée et Sortie modifient le stock. Journal affiche les 20 derniers mouvements. Une sortie compte comme vente.

## Assistant et limites

Après sept journées complètes, le moteur ajuste un lissage exponentiel sur les 28 derniers jours complets au maximum. Il choisit le coefficient parmi quatre candidats selon l’erreur absolue cumulée. Avant cela il utilise la valeur initiale. Un jour sans sortie compte comme zéro, ce qui sous-estime la demande si le stock était épuisé. Le multiplicateur simule une variation uniforme.

Un second moteur, déterministe, compare les lots par programmation dynamique. Il maximise la marge des ventes préservées à budget donné. Les arrivages précèdent les ventes du jour. Pas de report des ventes manquées, de frais fixes, de péremption, de coût de stockage ou de réceptions partielles. Les grandes simulations sont bornées pour préserver la mémoire. Pas de modèle génératif ou de service externe.

## Validation

Exécuter `.venv/bin/python -m unittest`. Douze tests sous Linux avec Qt hors écran, dont comparaison à une recherche exhaustive sur 40 jeux synthétiques, scanner simulé au clavier, variation de demande, commande et réception. Aucun lecteur physique testé.

## Livraison fractionnée ou retardée

Dans la démo, enregistrer le plan puis sélectionner une livraison et « Partiel ou report ». Saisir les unités réellement arrivées ou zéro pour déplacer la date seule. Le solde doit avoir une date future. La projection compare les ventes non servies avant et après modification avec le scénario de demande actif, hors achats proposés. Le montant indiqué reste celui de la commande complète.

Les mouvements et le journal des réceptions sont enregistrés ensemble sous verrou SQLite. La table receipts est ajoutée au premier lancement. Les anciennes commandes clôturées restent clôturées sans reconstitution des réceptions historiques. Aucune commande externe ni modification de facture.

![Réception simulée](livraison.png)

## Arbitrer le budget

« Comparer les budgets » affiche uniquement les plans dont la marge estimée dépasse celle de tous les plans moins coûteux. L’analyse va jusqu’au budget majoré du plus grand de 100 € et 50 % du budget, dans la limite de saisie. Le curseur parcourt des paliers de marge, pas des montants régulièrement espacés. Le besoin de financement est calculé par rapport au plafond disponible, tandis que la variation de marge compare les plans optimisés.

Dans la démo, à 259,50 €, la simulation privilégie le café. La marge augmente de 3,60 € mais deux ventes de moins sont servies. Ces estimations dépendent des données du commerçant. Appliquer reporte uniquement le budget. L’enregistrement de la commande reste séparé.

Le brouillon fournisseur peut être reformulé par Ollama local sur 127.0.0.1:11434 avec qwen2.5:1.5b. Seule la consigne générique est utilisée. Aucun stock ni prix transmis. Relire le texte avant partage. Connecteur validé sur serveur simulé.

![Paliers de marge](variantes.png)
