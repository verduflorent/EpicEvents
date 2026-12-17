# J8 — Cas métier : départ d'un commercial

## Le problème
Un commercial peut quitter l'entreprise alors qu'il a des clients.
Avec l'ancienne clé étrangère obligatoire, sa suppression était bloquée.
Supprimer ses clients en cascade aurait détruit des données métier importantes.

## La solution
Le client reste dans la même table. Son champ `sales_contact_id` devient facultatif et passe à NULL lors du départ du commercial.
Le contrat conserve son lien vers le client, ses montants et son statut signé ; seule sa référence commerciale devient NULL.
Les événements restent liés à leurs contrats et conservent leur support.

La migration Alembic 0003 adapte la base existante sans effacer de données.
La règle SQL `ON DELETE SET NULL` protège aussi les suppressions directes en base.
Si un collaborateur change de département, ses anciennes affectations deviennent également libres.
Les sessions du compte supprimé sont révoquées.

## Les commandes
- `employee-delete ID` : supprimer le collaborateur, pas son portefeuille.
- `client-list --unassigned` : voir les clients sans commercial (gestion).
- `client-assign ID_CLIENT --sales-id ID_COMMERCIAL` : affecter le client et tous ses contrats (gestion).
- `client-show ID_CLIENT` : vérifier la nouvelle affectation.

## À retenir
Une clé étrangère représente un lien entre deux lignes, pas une obligation de supprimer les deux.
NULL signifie ici « pas encore attribué ». Les données métiers existent toujours.
La gestion décide de la nouvelle affectation et la transaction garantit que les contrats suivent le client.
Un commercial ne peut pas s'attribuer un client de sa propre initiative.
Les tests vérifient également les refus d'accès et le maintien des données.

## Questions de révision
1. Pourquoi ne pas utiliser ON DELETE CASCADE sur les clients ?
2. Quelle est la différence entre un client non attribué et un client supprimé ?
3. Pourquoi réattribuer aussi les contrats liés au client ?
