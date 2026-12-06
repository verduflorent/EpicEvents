# J5 — Lecture et filtres

Les trois départements authentifiés peuvent consulter clients, contrats et événements. Les filtres commerciaux sélectionnent les contrats non signés ou impayés ; la gestion sélectionne les événements sans support ; le support sélectionne ses événements.

Le module reads.py sépare les requêtes SQLAlchemy de la CLI. select() construit une requête, where() ajoute une condition et order_by() organise les résultats. Les valeurs sont liées comme paramètres plutôt que concaténées au SQL.

Les commandes client-list, contract-list et event-list vérifient la session avant toute lecture. Les filtres vérifient aussi le rôle.

Validation : 29 tests réussis, dont quatre nouveaux tests sur SQLite temporaire. Le test d'injection concerne la connexion. La validation des données métier sur PostgreSQL reste à poursuivre en J6.

Questions : pourquoi séparer lecture et écriture ? Comment fonctionne where() ? Pourquoi vérifier le rôle avant un filtre ? Pourquoi paramétrer les requêtes ?
