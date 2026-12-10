# J7 — Interface CLI et ergonomie

Click gère les commandes, arguments et options ; Rich présente les tableaux, détails et confirmations. presentation.py centralise le rendu avec Text pour éviter l'interprétation du balisage utilisateur. TerminalError hérite de ClickException et redéfinit show() pour afficher les erreurs sur stderr.

Les commandes client-show, contract-show et event-show exigent une session valide. Les invites de mot de passe identifient le compte, les confirmations identifient le collaborateur, et -h donne accès à l'aide. Les dates sans fuseau sont UTC.

Le test de bout en bout utilise CliRunner, SQLite temporaire et monkeypatch pour simuler le coffre. Validation : 53 tests réussis sans avertissement de dépréciation, Ruff et Black conformes. Le parcours PostgreSQL et le coffre réel ont été vérifiés séparément lors des jalons précédents.

Questions : différence entre Click et Rich ? Pourquoi séparer présentation et métier ? Qu'est-ce que l'héritage, stderr, une dépréciation et un test de bout en bout ?
