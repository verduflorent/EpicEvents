# J4 — Authentification et autorisation

Argon2 vérifie les mots de passe. Un jeton aléatoire de 32 octets identifie la session pendant huit heures. PostgreSQL conserve son empreinte SHA-256 et Keyring conserve le jeton localement. La déconnexion invalide la session et efface le jeton local.

L'authentification vérifie l'identité ; l'autorisation vérifie les droits. Les commandes employee-list, employee-create, employee-update et employee-delete exigent une session valide et le rôle gestion. Les contrôles de lecture et de propriété seront intégrés aux ressources métier en J5/J6.

Validation : 25 tests, Ruff et Black conformes, migration 0002 appliquée, connexion et déconnexion Windows vérifiées. Les trois rôles ont été testés dans PostgreSQL avec rollback. CliRunner simule les commandes sans saisie manuelle.

Questions : pourquoi hacher les jetons ? Pourquoi distinguer Argon2 et SHA-256 ? Quelle différence entre authentification et autorisation ? Pourquoi invalider une session côté serveur ?
