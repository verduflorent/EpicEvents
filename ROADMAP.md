# Epic Events CRM — Roadmap de développement

## Objectif
Créer une application CRM sécurisée en ligne de commande (Python 3, sans Django), gérant collaborateurs, clients, contrats et événements, conformément au cahier des charges Epic Events.

## Méthode de travail
Pour chaque jalon : (1) préciser le périmètre et les critères d'acceptation, (2) développer et tester sur une branche dédiée, (3) contrôler `git status` et les tests, committer puis fusionner dans `main`, (4) rédiger une fiche de révision dans `docs/revisions/`, (5) actualiser cette roadmap. Les fiches de révision font partie du jalon et doivent être incluses dans le commit ou dans un commit de documentation avant fusion.

## Stack retenue pour J1
Python 3, Poetry, PostgreSQL, SQLAlchemy, Alembic, Click, Rich, Argon2, pytest, pytest-cov, Sentry, Black/Ruff, Git/GitHub. Socle J1 validé : Python 3.10, Poetry, PostgreSQL 17, SQLAlchemy, Click, pytest, Black et Ruff. Alembic, Rich, Argon2 et Sentry seront ajoutés aux jalons correspondants.

## Jalons

### J1 — Initialisation et environnement
Branche : `chore/setup-project`
- [x] Créer dépôt GitHub, README initial, `.gitignore`, structure de projet.
- [x] Configurer Python, Poetry et dépendances.
- [x] Installer/configurer PostgreSQL et un utilisateur non privilégié.
- [x] Configurer `.env.example`, variables d'environnement, secrets exclus de Git.
- [x] Vérifier la connexion SQLAlchemy à la BDD et ajouter un test de connexion.
- [x] Documenter installation et commandes de démarrage.
- [x] Fiche `docs/revisions/01-environnement.md`.
Validation : installation reproductible, connexion fonctionnelle, aucun secret suivi par Git.

### J2 — Modélisation et migrations
Branche : `feat/database-models`
- [x] Modéliser `Role/Department`, `Employee`, `Client`, `Contract`, `Event`.
- [x] Définir clés, cardinalités, contraintes et relations ORM.
- [x] Couvrir champs clients (nom, email, téléphone, entreprise, dates, commercial), contrats (montants, statut, date, client, commercial), événements (contrat, nom, dates, lieu, participants, notes, support).
- [x] Initialiser Alembic, créer et appliquer une migration.
- [x] Produire le diagramme ERD et tester les relations.
- [x] Fiche `docs/revisions/02-modelisation.md`.
Validation : schéma créé par migration, relations et contraintes testées, ERD à jour.

### J3 — Collaborateurs et rôles
Branche : `feat/user-management`
- [x] Définir les trois départements : gestion, commercial, support.
- [x] Créer le modèle de comptes avec identifiant, nom, email, rôle relationnel et mot de passe haché/salé.
- [x] Implémenter création, modification, changement de rôle et suppression contrôlée des collaborateurs (gestion uniquement).
- [x] Prévoir l'initialisation sécurisée d'un premier compte gestion.
- [x] Tester validation, unicité, hachage et restrictions.
- [x] Fiche `docs/revisions/03-collaborateurs.md`.
Validation : 16 tests validés, premier compte gestion créé dans PostgreSQL et vérifié. Les opérations métier sont protégées par le rôle de l'acteur ; l'authentification de cet acteur et les sessions seront implémentées en J4.

### J4 — Authentification et autorisation
Branche : `feat/authentication`
- [x] Implémenter login/logout et session persistante en CLI.
- [x] Gérer stockage sûr du jeton, expiration, invalidation et secrets.
- [x] Centraliser les contrôles de permissions (RBAC) et de propriété des ressources.
- [x] Préparer le contrôle de lecture authentifiée pour les trois rôles ; intégration aux ressources en J5.
- [x] Tester accès anonyme, rôle incorrect, ressource d'autrui et jeton expiré.
- [x] Fiche `docs/revisions/04-authentification.md`.
Validation : 25 tests réussis, sessions PostgreSQL et coffre Windows vérifiés, commandes collaborateurs protégées. Lecture métier et propriété des ressources à intégrer en J5/J6.

### J5 — Lecture et filtres
Branche : `feat/read-operations`
- [x] Lire/lister clients, contrats et événements.
- [x] Ajouter filtres : événements sans support, événements assignés à l'utilisateur, contrats non signés, contrats impayés.
- [x] Implémenter une couche de services/repositories séparée de la CLI.
- [x] Tester les lectures autorisées, filtres et absence d'injection SQL.
- [x] Fiche `docs/revisions/05-lecture.md`.
Validation : 29 tests réussis, Ruff et Black conformes. Lectures et filtres vérifiés sur SQLite temporaire ; validation métier PostgreSQL à poursuivre en J6. Test d'injection via la connexion.

### J6 — CRUD métier et règles d'accès
Branche : `feat/crud-operations`
- [x] Commercial : créer un client automatiquement attribué, modifier uniquement ses clients.
- [x] Gestion : créer et modifier tous les contrats ; commercial : modifier les contrats de ses clients.
- [x] Commercial : créer un événement seulement pour un de ses clients dont le contrat est signé.
- [x] Gestion : affecter un support et modifier les événements.
- [x] Support : modifier uniquement ses événements assignés.
- [x] Valider les données, relations, montants et dates ; empêcher les accès hors périmètre.
- [x] Vérifier les opérations de suppression explicitement demandées (collaborateurs) ; ne pas inventer d'autres suppressions obligatoires.
- [x] Tester chaque permission et les cas limites.
- [x] Fiche `docs/revisions/06-crud.md`.
Validation : 52 tests réussis, Ruff et Black conformes, 17 vérifications du parcours métier PostgreSQL réussies avec rollback.

### J7 — Interface CLI
Branche : `feat/cli-interface`
- [x] Exposer login/logout, comptes, clients, contrats et événements via Click.
- [x] Afficher listes, détails, erreurs et confirmations avec Rich.
- [x] Ajouter aide CLI et validations d'entrées ; ne jamais exposer de secrets.
- [x] Tester les parcours utilisateur de bout en bout.
- [x] Fiche `docs/revisions/07-cli.md`.
Validation : 53 tests réussis sans avertissement de dépréciation, Ruff et Black conformes. Parcours CLI complet testé sur SQLite avec coffre simulé.

### J8 — Sécurité, tests et Sentry
Branche : `feat/security-logging`
- [x] Vérifier les permissions, la validation, les requêtes paramétrées, le stockage des secrets et les erreurs par les tests de sécurité et de non-régression.
- [x] Valider sur PostgreSQL le départ d'un commercial, la conservation de son portefeuille clients sans attribution et sa réattribution par la gestion (migration 0003). Les tests de régression sur SQLite couvrent également la conservation et le transfert des contrats et événements.
- [x] Compléter tests unitaires, intégration et parcours CLI ; mesurer couverture (73 tests réussis, 97 % de couverture des instructions).
- [x] Intégrer Sentry pour exceptions inattendues et journalisation utile (SDK 3.1, deux événements de test reçus le 17/12/2026).
- [x] Journaliser créations/modifications de collaborateurs et signature des contrats ; vérifier le cas de signature répétée (test de parcours réussi).
- [x] Tester le filtrage des données sensibles dans les événements Sentry et vérifier que seul `.env.example` est suivi dans l'arbre Git courant. Examen manuel des détails des événements et contrôle de l'historique avant livraison (J10).
- [x] Fiche `docs/revisions/08-securite-tests.md`.
Validation J8 (17/12/2026) : 73 tests réussis, 97 % de couverture (761 instructions, 25 non couvertes), Ruff et Black conformes, migration PostgreSQL 0003 appliquée. Démonstration réelle : suppression du commercial, client conservé avec le même ID, réattribution réussie et filtre sans commercial vide. Aucun contrat n'était présent dans les données de démonstration ; leur conservation et celle des événements sont couvertes par les tests automatisés. Sentry : réception réelle d'un événement d'audit et d'une exception de test, aucun utilisateur identifié dans la liste des événements. Le test de signature répétée est validé. Le contrôle manuel des détails Sentry, de l'historique Git et des dépendances reste prévu en J10 ; aucune vérification exhaustive de sécurité n'est revendiquée.

### J9 — Menu interactif
Branche : `feat/interactive-menu`
- [x] Ajouter un point d'entrée de navigation interactif (connexion, menus par rôle, retour et déconnexion).
- [x] Réutiliser les services métier et leurs contrôles de permissions, sans supprimer les commandes Click existantes.
- [x] Permettre la consultation et les actions métier autorisées, dont la réattribution des clients sans commercial.
- [x] Tester les parcours des trois rôles et les entrées invalides.
- [x] Fiche `docs/revisions/09-menu-interactif.md`.
Validation J9 (17/12/2026) : 82 tests réussis, couverture totale de 97 % (881 instructions, 26 non couvertes), couverture du menu de 97 %, Ruff et Black conformes. Navigation réelle en gestion vérifiée sur PostgreSQL (clients, contrats, retour et sortie). Les tests sur SQLite couvrent les trois rôles, le parcours métier complet, le départ et la réattribution, les refus d'accès, les saisies invalides et l'annulation sans signalement Sentry. Guide d'utilisation : `docs/menu.md`.

### J10 — Livraison technique
Branche : `docs/final-delivery`
- [x] Finaliser README : prérequis, installation, migrations, création du premier compte, utilisation et tests.
- [x] Fournir le verrouillage Poetry, `.env.example` et les migrations Alembic (0001 à 0003).
- [x] Livrer ERD actualisé (dont les sessions d'authentification) et lien GitHub.
- [x] Documenter la matrice de permissions dans le README.
- [x] Valider le dépôt propre et l'installation depuis un clone neuf ; vérifier les noms des fichiers `.env` suivis et historiques (seul `.env.example` apparaît).
- [ ] Contrôle complémentaire des secrets éventuellement présents dans le contenu historique (le contrôle des noms de fichiers ne constitue pas un audit exhaustif).
- [x] Intégrer les correctifs de dépendances proposés par Dependabot (pytest 9.0.3 et Black 26.10.1), puis retester.
- [ ] Confirmer la clôture des alertes Dependabot sur `main` après fusion et examiner les détails des événements Sentry reçus (réception réelle déjà confirmée en J8).
- [x] Index des fiches de révision.
Validation technique J10 : installation neuve Windows depuis GitHub et verrouillage Poetry valides, 82 tests réussis, 97 % de couverture, Black et Ruff conformes. Sur PostgreSQL de travail : connexion OK, migration 0003 en tête et `alembic check` sans nouvelles opérations. Les migrations n'ont pas été rejouées sur une seconde base vide lors de ce contrôle de livraison. Vérification des noms `.env` dans les fichiers suivis et l'historique : uniquement `.env.example`. Contrôles complémentaires de sécurité listés ci-dessus à confirmer.

### Correctif avant soutenance — listes vides
Branche : `fix/empty-menu-lists`
- [x] Interrompre les actions interactives lorsque la liste préalable ne contient aucun enregistrement, sans demander d'identifiant ni créer de données.
- [x] Filtrer les collaborateurs disponibles lors des affectations et couvrir les cas sans candidat.
- [x] Ajouter les tests de non-régression et compléter le guide et la fiche J9.
Validation du correctif : 87 tests réussis, couverture des instructions de 98 % (898 instructions, 22 non couvertes), Ruff et Black conformes sur Linux/Python 3.12 avec les versions verrouillées applicables. Sur Windows/Python 3.10.11 : 87 tests réussis, même couverture de 98 %, Black et Ruff conformes ; vérification manuelle du menu confirmée par Florent.

### Préparation de la soutenance (séparée, à faire ultérieurement)
- [ ] Préparer le scénario de démonstration avec des données fictives.
- [ ] Fiche `docs/revisions/10-soutenance.md` et support de présentation si nécessaire.

## Matrice de permissions de référence
- Tous les collaborateurs authentifiés : lecture de tous les clients, contrats et événements.
- Gestion : CRUD collaborateurs (dont suppression), création/modification de tous les contrats, modification des événements et attribution du support, réattribution du portefeuille clients et contrats à un commercial.
- Commercial : création de clients avec attribution automatique, modification de ses clients, modification des contrats de ses clients, création d'événements pour ses clients ayant signé.
- Support : modification des seuls événements attribués.
- Filtres : gestion (sans support), commercial (contrats non signés / non payés), support (ses événements).

## Suivi
| Jalon | Branche | Statut | Commit/PR | Fiche |
|---|---|---|---|---|
| J1 | `chore/setup-project` | Validé et fusionné | `7ac89cf` + correctifs | `docs/revisions/01-environnement.md` |
| J2 | `feat/database-models` | Validé et fusionné | `5fc104b` + correctifs | `docs/revisions/02-modelisation.md` |
| J3 | `feat/user-management` | Validé et fusionné | `64a4f61` (main) | `docs/revisions/03-collaborateurs.md` |
| J4 | `feat/authentication` | Validé et fusionné | `e274bca` (main) | `docs/revisions/04-authentification.md` |
| J5 | `feat/read-operations` | Validé et fusionné | `8c2ca97` (main) | `docs/revisions/05-lecture.md` |
| J6 | `feat/crud-operations` | Validé et fusionné | `2742867` (main) | `docs/revisions/06-crud.md` |
| J7 | `feat/cli-interface` | Validé et fusionné | `31079f2` (main) | `docs/revisions/07-cli.md` |
| J8 | `feat/security-logging` | Validé — contrôles finaux de sécurité en J10 | `ed74d0e` | `docs/revisions/08-securite-tests.md` et `docs/revisions/08-portefeuille-clients.md` |
| J9 | `feat/interactive-menu` | Validé | `6e20a9c` + documentation | `docs/revisions/09-menu-interactif.md` |
| J10 | `docs/final-delivery` | Livraison technique validée — contrôles complémentaires de sécurité à confirmer | `a1b3924` + documentation | Index des fiches |

## Vigilance sécurité
- Trois alertes Dependabot ont été signalées sur `main` (2 élevées, 1 modérée). Les mises à jour de Pytest et Black ont été intégrées et testées sur la branche J10 ; vérifier le statut des alertes après la fusion.

## Références
- `Backend sécurisé — Cahier des charges [2.0].pdf`
- `Texte collé(7).txt` — scénario et étapes OpenClassrooms

**Note :** les tests et la sécurité sont transversaux dès J1. La roadmap peut évoluer avec justification et historique Git ; ne pas confondre fonctionnalités explicitement exigées et choix techniques proposés.
