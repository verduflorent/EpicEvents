# J8 — Sécurité, tests et Sentry

## Objectif
Le CRM sait déjà gérer ses données. Ce jalon sert à vérifier qu'il le fait correctement et que les erreurs inattendues peuvent être détectées sans divulguer d'informations sensibles.

## 1. Pourquoi tester ?
Un test exécute une situation connue et compare le résultat obtenu au résultat attendu.
- Un test unitaire vérifie une fonction ou une règle.
- Un test d'intégration vérifie la collaboration entre des composants, comme la CLI et les services.
- Un parcours utilisateur enchaîne plusieurs actions réelles du CRM.

Exemple : un commercial ne doit pas pouvoir modifier le client d'un autre commercial. Le test doit donc vérifier le refus, et pas uniquement les actions autorisées.

Pytest exécute les tests. La couverture mesure les instructions exécutées pendant ces tests, pas le pourcentage de bugs détectés.
La suite finale a obtenu 73 tests réussis et 97 % de couverture des instructions (761 instructions, 25 non couvertes), avec Black et Ruff conformes.

## 2. À quoi sert Sentry ?
Sentry est un service de surveillance : il reçoit des événements lorsqu'une erreur inattendue ou une opération importante survient.
Le SDK Python transmet ces événements au projet Sentry, identifié par son DSN.
La variable SENTRY_DSN est configurée localement dans .env ; l'application reste utilisable sans cette variable.

Dans monitoring.py, configure initialise le SDK ; report_error signale une exception et audit signale une opération importante.
Le test réel du 17 décembre 2026 a confirmé l'arrivée des deux événements dans le tableau de bord Sentry :
- Unexpected application exception : une erreur de test.
- Epic Events operational event : une opération de test.

## 3. Que transmet-on ?
On utilise une liste de champs autorisés avec sanitize_event et le filtre before_send. Le contexte personnel, les identifiants sensibles, les valeurs locales et les traces contenant des données métier ne sont pas transmis dans les événements.
Les erreurs sont volontairement génériques ; le tag operation permet de savoir quelle catégorie d'action est concernée. Cela réduit les détails disponibles pour déboguer en échange d'une meilleure confidentialité.
L'envoi est vidé avant la fin des commandes CLI, car elles sont de courte durée.
Les tests ne transmettent pas les événements au projet Sentry réel, même si le DSN est renseigné dans .env.

Les opérations auditées sont la création et la modification des collaborateurs, ainsi que la signature d'un contrat. Un contrat déjà signé ne doit pas générer une nouvelle signature simplement parce que la commande est répétée. Le test de parcours confirme ce comportement.

## 4. Le départ d'un commercial
Voir la fiche 08-portefeuille-clients.md. La migration 0003 et la réattribution des clients ont été validées sur PostgreSQL. Les tests de régression couvrent les contrats, les événements et les permissions.

## 5. À retenir
- Une exception attendue (mot de passe incorrect ou opération interdite) doit donner un message clair, pas une fuite de données.
- Une exception technique inattendue peut être signalée à Sentry.
- Les contrôles d'accès appartiennent aux services métier et pas seulement aux menus.
- Le fichier .env reste local et n'est pas suivi par Git.
- Une bonne couverture n'est pas une preuve d'absence de vulnérabilités ; les alertes de dépendances, les détails des événements réellement reçus et l'historique Git restent à examiner avant livraison.

## Questions de révision
1. Quelle est la différence entre un test unitaire et un test d'intégration ?
2. Que signifie une couverture de 97 % ?
3. Qu'est-ce qu'un DSN ?
4. Pourquoi ne pas envoyer à Sentry des mots de passe, des jetons ou des données clients ?
5. Pourquoi tester les refus de permissions et la répétition d'une signature ?
