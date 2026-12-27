# Menu interactif Epic Events (J9)

Lancer depuis le dossier du projet :

```powershell
poetry run epicevents menu
```

Si une session valide est déjà présente dans le coffre système, le menu commence directement à l'écran du collaborateur. Sinon, il propose de se connecter. Une session expirée ou révoquée ramène à la connexion.

Choisir le numéro affiché, puis saisir les champs demandés. Le numéro 0 revient à l'écran précédent, ou quitte le menu principal. La sortie conserve la session ; choisir Logout pour la révoquer. Ctrl+C annule l'action en cours ou ferme le menu si utilisé au moment du choix.

Les identifiants sont affichés dans les listes avant les opérations qui les demandent. Une valeur laissée vide dans un formulaire de modification signifie « conserver la valeur existante ». Dans le champ Notes d'un événement, saisir un tiret seul permet de supprimer les notes. Les dates attendues sont en UTC, par exemple 2030-01-01T10:00:00.

Si une liste nécessaire à une action est vide, le menu affiche le message « No clients/contracts/events found. » correspondant et revient au choix d'action sans demander d'identifiant. Pour une réattribution, seuls les collaborateurs du département cible sont proposés ; si aucun n'est disponible, le menu s'arrête également. Les créations indépendantes restent accessibles (par exemple créer le premier client).

## Menus par département

| Ressource | Gestion | Commercial | Support |
|---|---|---|---|
| Clients | Lecture, sans commercial, réattribution | Lecture, création, modification de ses clients | Lecture |
| Contrats | Lecture, création, modification, signature | Lecture, filtres non signés/impayés, modification et signature de ses clients | Lecture |
| Événements | Lecture, modification, événements sans support, affectation/retrait | Lecture, création sur contrat signé de ses clients | Lecture, filtre de ses événements, modification de ses événements |
| Collaborateurs | Liste, création, modification, suppression | — | — |

La navigation ne remplace pas les permissions : les mêmes commandes Click et services métier sont réutilisés. La possession d'un client ou d'un événement est toujours vérifiée au moment de la modification. Les commandes autonomes continuent de fonctionner.
