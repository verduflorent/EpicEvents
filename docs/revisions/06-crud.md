# J6 — CRUD et règles métier

Les services clients.py, contracts.py et events.py centralisent les écritures et leurs permissions. La CLI résout l'acteur depuis sa session et utilise une transaction SQLAlchemy.

Le commercial crée et modifie ses clients, modifie leurs contrats et crée des événements sur leurs contrats signés. La gestion crée et modifie les contrats, modifie les événements et attribue le support. Le support modifie uniquement ses événements assignés, sans changer leur attribution.

Decimal protège la précision des montants ; les validations contrôlent les champs, les dates et les relations. Les dates sans fuseau sont interprétées en UTC. Les suppressions métier non demandées ne sont pas exposées.

Validation : 52 tests réussis et 17 vérifications PostgreSQL réussies avec rollback. Le parcours PostgreSQL appelle directement les services ; les commandes CLI sont testées séparément sur SQLite.

Questions : pourquoi contrôler le propriétaire en plus du rôle ? Pourquoi utiliser Decimal ? Quel est le rôle de flush, commit et rollback ? Pourquoi séparer CLI et services ?
