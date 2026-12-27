# J9 — Menu interactif : fiche de révision

## L'objectif

Jusqu'au J7, on pilotait le CRM en tapant des commandes dans le terminal. En J9, nous avons ajouté un menu interactif pour naviguer dans l'application avec des choix numérotés. C'est toujours une application en ligne de commande, pas un site web.

```powershell
poetry run epicevents menu
```

## Fonctionnement

1. L'application vérifie la session actuelle. Si elle est absente ou expirée, elle propose la connexion.
2. Elle récupère l'identité et le département du collaborateur authentifié.
3. Elle affiche les rubriques et actions qui correspondent à son rôle.
4. L'utilisateur sélectionne une action et renseigne les champs nécessaires.
5. Le menu s'affiche à nouveau. Le choix 0 revient en arrière ou quitte le menu principal.

Quitter le menu conserve la session ; choisir Logout la révoque.

## Les notions importantes

- **Click** gère les commandes, les arguments, les options et les questions posées à l'utilisateur.
- **Rich** rend les menus et tableaux plus lisibles dans le terminal.
- **La boucle de navigation** permet de répéter les actions sans relancer le programme.
- **Action**, une dataclass, décrit une entrée de menu : son libellé, sa commande, ses champs et ses rôles autorisés.
- **La séparation des responsabilités** : le menu présente les choix, la CLI exécute la commande et les services appliquent les règles métier. SQLAlchemy communique avec la base de données.

Exemple : un commercial choisit « Create client ». Le menu collecte les renseignements, appelle la commande Click existante et le service attribue le client au commercial connecté.

## Sécurité

Masquer un choix dans le menu ne suffit pas à sécuriser une application : un utilisateur pourrait appeler directement une commande Click. Les contrôles d'authentification, de rôle et de propriété restent donc appliqués dans la CLI et les services métier.

La gestion peut notamment réattribuer un client dont le commercial est parti, tandis qu'un support ne peut modifier que les événements qui lui sont affectés.

## Deux erreurs corrigées

- L'identifiant du support à affecter était considéré à tort comme un identifiant non modifiable. Nous distinguons maintenant les arguments de la commande (la ressource ciblée) de ses options (les valeurs à modifier).
- Refuser une confirmation de suppression déclenchait une exception Click capturée comme une erreur technique. Nous la laissons remonter au menu pour afficher « Action cancelled. » et ne pas avertir Sentry inutilement.

Ces corrections ont des tests de non-régression.

## Correctif : listes vides

Auparavant, une liste vide affichait un message mais le menu continuait à demander un identifiant. Les commandes de liste retournent désormais un booléen au menu : `False` si aucun résultat et `True` si un tableau a été affiché. `_execute()` arrête l'action dès qu'un aperçu ne contient aucun résultat. La réattribution filtre aussi les collaborateurs par département. Les commandes autonomes gardent leurs messages d'erreur et les contrôles métier restent en place. Aucun enregistrement n'est créé par ces lectures.

## Résultats du jalon initial

- 82 tests réussis.
- 97 % de couverture totale et 97 % pour le module menu.
- Ruff et Black conformes.
- Navigation vérifiée sur le poste Windows avec PostgreSQL.
- Les trois rôles et le parcours complet sont vérifiés par des tests d'intégration sur SQLite temporaire.

La couverture indique la proportion d'instructions exécutées par les tests ; elle ne prouve pas l'absence de tous les bugs.

Après le correctif des listes vides : 87 tests réussis et 98 % de couverture totale sur Linux/Python 3.12. Même résultat sur Windows/Python 3.10.11 ; contrôle manuel du menu confirmé par Florent.

## Questions de soutenance

- Pourquoi réutiliser les commandes Click plutôt que réécrire les règles métier dans le menu ?
- Quelle est la différence entre une permission et un choix visible dans l'interface ?
- Quelle est la différence entre quitter le menu et se déconnecter ?
- Pourquoi ajouter un test de non-régression lorsqu'on corrige un bug ?

À retenir : le menu facilite l'utilisation du CRM sans remplacer ni dupliquer sa logique métier.
