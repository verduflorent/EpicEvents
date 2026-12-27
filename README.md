# Epic Events — CRM sécurisé

Application de gestion des collaborateurs, clients, contrats et événements en ligne de commande. Le CRM utilise Python, PostgreSQL et SQLAlchemy, sans framework web. Il est utilisable avec un menu interactif ou des commandes autonomes.

## Prérequis

- Git et Python 3.10 ou supérieur (inférieur à 4).
- Poetry 2.x.
- PostgreSQL : un serveur accessible et un rôle dédié, non superutilisateur.
- Un coffre de mots de passe système compatible avec Keyring (Windows Credential Manager sur Windows).
- Facultatif : un projet Sentry pour la surveillance.

Le projet a été développé et testé sur Windows, avec Python 3.10 et PostgreSQL 17.

## Installation

### 1. Récupérer le projet

Dans PowerShell :

```powershell
git clone https://github.com/verduflorent/EpicEvents.git
cd EpicEvents
poetry install
Copy-Item .env.example .env
```

Le fichier `poetry.lock` est versionné : `poetry install` installe les versions verrouillées. Ne pas utiliser `poetry update` pour une installation standard. Pour une installation sans outils de développement, utiliser `poetry install --only main`.

### 2. Créer la base PostgreSQL

Sur une installation neuve, ouvrir psql avec un compte administrateur PostgreSQL. Exemple Windows avec PostgreSQL 17 (adapter le chemin à la version installée) :

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -h localhost -d postgres
```

Dans psql, et non dans PowerShell :

```sql
CREATE ROLE epicevents_user LOGIN;
\password epicevents_user
CREATE DATABASE epicevents OWNER epicevents_user;
\q
```

La commande de mot de passe demande une saisie interactive. Ne pas utiliser le compte administrateur PostgreSQL pour exécuter le CRM. Si le rôle et la base existent déjà, ne pas les recréer.

### 3. Configuration locale

Modifier le fichier `.env` (non suivi par Git) :

```dotenv
DATABASE_URL=postgresql+psycopg://epicevents_user:CHANGE_ME@localhost:5432/epicevents
SENTRY_DSN=
```

Remplacer `CHANGE_ME` par le mot de passe du rôle dédié, encodé pour une URL si nécessaire (par exemple, un caractère @ devient %40). Ne pas mettre les vrais secrets dans `.env.example`. Ne pas modifier le fichier verrouillé pour configurer la base.

Laisser `SENTRY_DSN` vide si aucune surveillance n'est souhaitée. Pour activer Sentry, renseigner le DSN de son propre projet Python.

### 4. Créer le schéma et le premier compte

Depuis PowerShell, dans le dossier du projet :

```powershell
poetry run epicevents db-check
poetry run alembic upgrade head
poetry run alembic current
poetry run epicevents bootstrap-manager
```

La migration attendue est `0003_unassigned_sales (head)`. La commande bootstrap-manager initialise les trois départements et le premier compte gestion uniquement si aucun collaborateur n'existe. Elle demande un nom, un email et un mot de passe d'au moins 12 caractères avec confirmation. Le mot de passe applicatif est différent du mot de passe PostgreSQL.

Ne pas relancer bootstrap-manager pour gérer les comptes d'une base déjà initialisée : utiliser le menu avec un compte gestion existant.

## Utilisation

```powershell
poetry run epicevents menu
```

Le menu propose une connexion si nécessaire, puis les actions disponibles pour le département du collaborateur. Le choix 0 revient en arrière ou quitte le menu principal. Utiliser Logout pour révoquer la session. Voir le [guide du menu](docs/menu.md).

Les commandes autonomes restent disponibles :

```powershell
poetry run epicevents --help
poetry run epicevents login
poetry run epicevents whoami
poetry run epicevents client-list
poetry run epicevents contract-list
poetry run epicevents event-list
poetry run epicevents logout
```

Pour afficher les options d'une commande : `poetry run epicevents client-create --help`.

### Permissions

| Action | Gestion | Commercial | Support |
|---|---|---|---|
| Consulter clients, contrats et événements | Oui | Oui | Oui |
| Gérer les collaborateurs | Oui | Non | Non |
| Créer et modifier un client | Non | Ses clients | Non |
| Réattribuer le portefeuille d'un client | Oui | Non | Non |
| Créer un contrat | Oui | Non | Non |
| Modifier et signer un contrat | Tous | Contrats de ses clients | Non |
| Créer un événement | Non | Contrats signés de ses clients | Non |
| Modifier un événement | Tous | Non | Ses événements assignés |
| Affecter ou retirer le support | Oui | Non | Non |

Filtres dédiés : gestion (clients sans commercial, événements sans support), commercial (contrats non signés et impayés), support (événements assignés à lui-même).

En cas de départ d'un commercial, ses clients et contrats restent en base sans attribution, et leurs événements sont conservés. Une personne de la gestion peut ensuite réattribuer le client et ses contrats.

## Architecture

- `src/epicevents/models.py` : modèles relationnels SQLAlchemy.
- `src/epicevents/auth.py`, `permissions.py`, `session_store.py` : authentification, autorisation et stockage du jeton.
- `src/epicevents/employees.py`, `clients.py`, `contracts.py`, `events.py`, `reads.py` : règles métier.
- `src/epicevents/cli.py`, `menu.py`, `presentation.py` : interface Click/Rich.
- `src/epicevents/monitoring.py` : surveillance et événements d'audit Sentry.
- `migrations/` : migrations Alembic.
- `tests/` : tests unitaires et d'intégration.

[Diagramme relationnel (ERD)](docs/erd.md) · [Roadmap](ROADMAP.md) · [Fiches de révision](docs/revisions/README.md)

## Sécurité et limites

- Les mots de passe applicatifs sont hachés avec Argon2id.
- Les jetons aléatoires expirent après 8 heures ; leurs empreintes SHA-256 sont conservées en base. Le jeton local est stocké dans le coffre système.
- Les permissions et la propriété des ressources sont contrôlées côté services/CLI, indépendamment de la visibilité des choix du menu.
- Les requêtes ORM et les contraintes SQL protègent la cohérence des données.
- Les exceptions techniques sont masquées dans la CLI. Les événements Sentry sont filtrés pour ne conserver que des champs de diagnostic autorisés, sans contenu métier ni secrets.
- Le CRM suppose un poste de travail et une base de données de confiance. Restreindre l'accès au poste, aux fichiers et à PostgreSQL : un accès direct à la base peut contourner les permissions de l'application. Ne jamais publier de données réelles ou de fichiers de configuration locaux.

## Tests et contrôles

```powershell
poetry check --lock
poetry run black --check .
poetry run ruff check .
poetry run pytest --cov=epicevents --cov-report=term-missing
poetry run epicevents db-check
poetry run alembic current
poetry run alembic check
```

Les tests d'intégration utilisent une base SQLite temporaire et un coffre simulé ; ils ne modifient pas les données PostgreSQL de travail. Sentry est désactivé pendant les tests. La connexion et les migrations PostgreSQL sont contrôlées séparément.

Dernier résultat validé après le correctif des listes vides : 87 tests réussis, couverture totale de 98 % (Windows, Python 3.10.11).

## Auteur

Florent Verdu — projet de formation au développement Python.
