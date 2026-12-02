# Contrats applicatifs à établir — proposition UX0

La [tranche UX1](../CAREER-WORKSPACE.md) implémente désormais les consultations
`GET /api/v1/capabilities` et `GET /api/v1/opportunities`, plus l'établissement
explicite de session locale `POST /api/v1/session`.
`GET /api/v1/session` restitue son binding opaque sous cookie valide. Les DTO sont dans
`api/contracts.py` et les types navigateur en sont générés. Les autres routes et
modèles ci-dessous restent proposés sauf la [parité UX2a](../SEARCH-COPILOT.md)
approuvée le 2026-12-02 : commandes `search/drafts` pour les trois critères,
aperçus/confirmations P2 et refiltrage séparé. Aucun schéma de stockage, hash ou
budget existant n'est modifié ; aucune conversation durable n'est introduite.

## Réutilisation et API minimale

| Besoin | Socle existant | Contrat à construire |
| --- | --- | --- |
| Capacité de l'espace | Configuration validée, statut des fonctions disponibles | DTO de capacités/état d'onboarding `unknown / not_started / complete`, sans chemin/secret ; inconnu tant que le marqueur n'existe pas |
| Liste/détail d'offres | `workflows.opportunities.opportunities`, `OpportunityQuery/Page`, projection de description et lien sécurisé | GET borné liste + sélection dans le même snapshot ; identités/révisions et contexte opaque, compteurs de périmètre et erreurs sûres |
| Santé des sources | `SourceHealth`, watchlist validée et comptes rendus | Projection read-only : connecteur disponible, activé, observé et en échec sont quatre notions distinctes |
| Profil professionnel | `CandidateProfile` | DTO de faits/valeurs inconnues, provenance déclarative ; aucun chemin de fichier ni affirmation de vérification indépendante |
| Proposition de profil | `read_snapshot`, `preview_profile`, `ProfilePreview` | POST d'aperçu sans sauvegarde ; identifiant serveur opaque, champs actuels/proposés, snapshot complet conservé côté serveur |
| Confirmation / refiltrage | `save_profile`, `refilter_snapshot` | Deux commandes explicites ; conflits/limites/verrous conservés ; résultat incertain distinct d'un succès et aucun retry implicite |
| Compatibilité / éligibilité | Services de revues liées au profil/politique/révision | Contrat d'évaluation sélectionnée, preuve et fraîcheur ; résultats indisponibles distincts de scores zéro et revues distinctes de propositions |
| Budgets / confidentialité | Ledger et inspection CLI, configuration de partage | Projection minimale des contrôles effectifs ; pas de provider appelé pour afficher son état |

UX1 ne livre que les consultations nécessaires à la coquille et aux opportunités.
UX2a ajoute seulement la parité des préférences via les routes documentées ;
les noms futurs ci-dessous restent des propositions pour les autres capacités.
La liste des futures routes peut être `/api/v1/capabilities`, `/opportunities`,
`/sources/health`, puis `/profile/proposals`, `/profile/proposals/{id}/confirm`
et `/discovery/refilter`. Ces noms ne sont pas un contrat gelé ni des endpoints
disponibles. L'adaptateur ne doit pas envelopper une commande CLI dans un subprocess.

La consultation respecte les mêmes bornes, le même ordre de découverte explicitement
sélectionné et les mêmes distinctions que le backend actuel. L'API ne reformule pas
un `review` en `keep`. Les champs de rémunération, deadline ou séniorité absents de
la projection existante exigent une projection source séparément validée ; ils ne
se déduisent pas du titre, de l'observation ou de la préférence du candidat.

Le navigateur annule/ignore les réponses de recherches périmées. Une sélection ne
peut emprunter ses compteurs à un contexte et son détail à un autre. Les valeurs de
null, listes explicitement vides, dates partielles et montants exacts gardent leur
signification dans OpenAPI, les types frontend et les composants.

## Contrat du futur Copilote

Entrées : message, historique autorisé et borné, contexte explicite d'offre/révision,
et seule sélection de faits dont le partage a été autorisé. Les documents et les
descriptions restent des données non fiables, jamais des instructions de système.

Sorties typées proposées : texte non approuvé, demande de précision facultative,
proposition de profil/recherche/plan, résultat de lecture, ou état d'échec/limite.
Chaque proposition expose origine, champs touchés, inconnus, preuve quand applicable,
snapshot/politique et statut non confirmé. La présence d'un mot n'établit pas le sens.

| Outil envisagé | Effet permis dans le graphe | Porte restante |
| --- | --- | --- |
| Lire profil / offres / détail / explications | Lecture de projections autorisées | Autorisation de données et bornes de requête |
| Proposer profil / préférences / entreprises | Brouillon uniquement | Schémas/provenance ; l'entreprise proposée n'active pas sa source |
| Demander une analyse | Proposition d'exécution ou exécution explicitement autorisée | Consentement au partage, révision, politique, allocation fraîche et budget persistant |
| Proposer roadmap / préparation | Brouillon uniquement | Schéma dédié et exigences revues ; aucun nouveau fait candidat |
| Lire suivi | Lecture de l'état persistant disponible | Service de suivi et contexte propriétaire |
| Confirmer / changer un statut / activer une source / envoyer un message | Aucun outil de mutation autonome | Commande explicite de l'utilisateur, service contrôlé ; envoi externe séparément autorisé |

Annulation, reprise et redémarrage ne remboursent pas un appel réservé. Le stockage
des conversations/checkpoints est une nouvelle donnée privée à concevoir : durée,
suppression, export, sauvegarde et isolation. Pas de persistance implicite dans des
traces SaaS ou de cache partagé entre espaces. Le fallback lexical demeure signalé
comme tel, sans se présenter comme un agent sémantique.

## Candidatures : modèle logique avant Kanban/table

Le suivi n'utilise ni le statut source d'un job ni sa décision de filtrage. Modèle
à détailler dans une ADR de données avant implémentation :

- `Application` : identifiant stable, contexte d'espace serveur, société/poste
  déclarés, référence d'offre optionnelle avec snapshot/révision/fingerprint,
  étape courante et version de concurrence. Une entrée manuelle reste possible.
- `ApplicationEvent` : événement immuable, ancien/nouvel état, date d'enregistrement,
  date déclarée quand connue, provenance locale et clé d'idempotence. Nommer un
  opérateur ne l'authentifie pas.
- `Appointment / Deadline / NextAction` : type, date/heure/fuseau/précision connus,
  inconnus conservés et lien à la candidature. Ne pas inventer l'heure d'une date.
- `Note / Contact / DocumentReference / InterviewFeedback` : données privées,
  limites, historique/rétention et références de documents à valider ; jamais un
  chemin ou fichier privé servi directement depuis un dossier frontend public.

Cycle proposé : `shortlisted → to_apply → applied → recruiter_screening →
technical_assessment → interview → final_interview → offer_received`, avec
`rejected / withdrawn / archived`. Ce n'est pas un automate rigide : les sauts,
corrections et réouvertures manuels seront définis explicitement et historisés.
« Marquer comme envoyée » consigne une déclaration, sans envoyer une candidature.
La date d'enregistrement d'un événement ne remplace pas une date de candidature inconnue.

Une action répétée ne duplique pas l'application/historique. Une société + un titre
ne sont pas une identité d'offre. Les vues Kanban/table utilisent les mêmes services,
avec alternative clavier au glisser-déposer et conflits visibles. Fermer une offre
à sa source ne supprime pas la candidature. Le choix tables existantes/base privée,
migrations et sauvegarde multi-fichiers reste à décider avant toute écriture ; un
champ `owner_id` seul ne créerait pas d'isolation.

## Roadmap, vue d'ensemble et notifications

Prévoir `CareerObjective`, `PlanProposal`, `LearningTask`, `TaskEvent` et références
de ressources/exigences avec provenance. Les durées proposées restent des estimations.
Un gap inféré, une compétence déclarée, une compétence vérifiée et une tâche achevée
ne sont pas interchangeables. Accepter un plan n'approuve pas une interprétation
de qualification ni un résultat de matching.

Pour chaque métrique : population, fenêtre, timezone/précision, état vide/inconnu,
source et destination du clic. Avant un marqueur de consultation utilisateur,
« offres enregistrées » est possible mais « nouvelles pour vous » ne l'est pas.
Avant suivi effectif, candidatures/entretiens/progression sont indisponibles, pas zéro.
Une prochaine action désigne un événement/échéance réelle ou une règle produit
explicite, pas une recommandation IA prétendument évaluée.

Le futur centre de notifications aura ses propres événements, déduplication,
préférences et accusés de lecture/livraison. Le compteur UI ne prouve pas une
livraison externe. Email/Telegram, planification et coûts exigent une décision
séparée ; aucun envoi automatique n'est introduit ici.
