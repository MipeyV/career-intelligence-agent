# Réorientation produit — revue UX0

Date : 2026-12-01. Mise à jour : 2026-12-02. Statut : **revue réalisée,
architecture React/TypeScript + FastAPI, séquence UX0–UX6 et UX1 approuvés (G0)**.
Le [lot exact de dépendances G1](UX1-DEPENDENCIES.md) a ensuite été approuvé à cette
date. La première [tranche de lecture UX1](CAREER-WORKSPACE.md) est implémentée ;
l'acceptation du produit complet reste à établir. La demande utilisateur remplace les retouches
successives de Streamlit par une revue produit préalable. Aucun framework, service,
schéma de stockage ou comportement métier n'est introduit par ce dossier.

La [PR #39](https://github.com/MipeyV/career-intelligence-agent/pull/39) est fusionnée.
Son apport reste une conversation lexicale bornée et un tri exploratoire ; ce n'est
pas le Copilote sémantique décrit dans la nouvelle vision. Le code Python et ses
garanties constituent le socle à réutiliser, pas un écran à reproduire composant
par composant. Voir [l'ADR accepté](adr/0001-career-workspace-frontend.md) et
[les contrats à établir](contracts/CAREER-WORKSPACE.md).

## 1. Écart produit et inventaire vérifié

L'existant expose surtout « lire / modifier / recalculer ». La cible relie un
objectif professionnel à des opportunités, des décisions manuelles, des actions
et une préparation suivie. Un changement de couleurs ou de widgets ne crée pas
ces relations ni les données nécessaires aux nouveaux espaces.

| Capacité | Réalité du dépôt après PR #39 | Travail produit restant |
| --- | --- | --- |
| Collecte officielle | Adaptateur Greenhouse, normalisation, identités, révisions et réconciliation conservatrice ; CLI et fixtures | Sélection pertinente de sources, commandes UI contrôlées et couverture mesurée ; Ashby/Lever non implémentés |
| Couverture réelle | Lot pilote Anthropic de 630 annonces, ancien smoke Datadog ; 39 sociétés de la watchlist restent désactivées et aucun suivi récurrent n'est établi | Ne pas présenter ces sociétés comme couvertes ; essais de sources séparément autorisés |
| Découverte | Requête bornée, pagination/compteurs cohérents, liens HTTPS explicites, texte source sécurisé, états distincts et tri lexical | Interface liste/détail de produit et contrats HTTP ; aucun moteur sémantique validé |
| Profil | Schémas typés, précision des dates, inconnus, aperçu immuable, confirmation, verrou/CAS et remplacement atomique du fichier privé | Vue professionnelle synthétique ; objectifs/secteurs/entreprises à modéliser si nécessaire, sans les inventer |
| Conversation | Lexique local, trois préférences corrigibles, questions fixes facultatives ; six tours maximum, historique de session | Compréhension générale, historique durable et outils métier du Copilote absents |
| Onboarding | Aucun état durable de fin d'onboarding | Parcours progressif ; « terminé » doit être une action utilisateur, jamais une déduction de complétude du profil |
| Extraction et modèles | Rejeux, adaptateur local optionnel, citations, contrôles et budgets ; résultats réels limités/non concluants | Qualité sémantique à mesurer ; aucune permission de transmettre un profil privé n'est ajoutée |
| Matching / éligibilité | Services CLI de revues liées aux sources/profil/politique, neuf dimensions et logique d'incertitude ; propositions séparées | Présentation produit et revues réelles ; aucun score automatique arbitraire ou probabilité d'embauche |
| Rémunération | Revues déterministes avec provenance, bases compatibles et inconnus conservés | Projection adaptée à l'interface ; pas de somme, FX, fiscalité ou rémunération inventés |
| Candidatures | Aucun suivi persistant, favori, note, Kanban ou saisie manuelle | Cycle, modèle, historique, dates et services avant les vues |
| Roadmap / entretiens | Objectifs textuels et compétences déclarées dans le profil | Plans, tâches, progression, ressources et préparation d'entretien non implémentés |
| Vue d'ensemble | Compteurs de découverte disponibles ; aucun pipeline personnel ni accusé de lecture des nouveautés | Projections réelles, définition des fenêtres et prochaines actions traçables |
| Alertes | Pas de centre de notifications ni de livraison email/Telegram | Préférences, événements, lecture/déduplication ; fournisseurs externes à examiner séparément |
| Opérations | CLI, sauvegarde/restauration SQLite, cache/budgets, tests hors ligne et CI Windows/Linux | Sauvegarde complète de l'espace avec profil/futurs documents ; authentification et isolation partagée absentes |
| Frontend / API | Streamlit optionnel ; aucune API FastAPI ni application React/Next | Nouveaux adaptateurs, après approbation ; logique métier maintenue en Python |

Les suites vertes démontrent des propriétés techniques, pas l'acceptation produit
ni la qualité d'un agent. Les 1 462 / 1 548 / 1 481 tests de PR #39 sont des résultats
historiques base/Ollama/dashboard. Les références humaines et essais personnels
du plan précédent restent à valider.

## 2. Lecture de la maquette

La [référence HTML](design/career-workspace-sample.html) a été conservée sans
modification ; [la revue visuelle](design/README.md) distingue ses intentions de
ses simulations. À reprendre : sidebar stable, espaces nommés selon les activités,
densité modérée, conversation centrée, liste/détail et actions contextualisées.

À redéfinir : thème sombre, focus/clavier, comportement mobile, états d'attente et
d'erreur, absence de données, persistance, identité des offres et cohérence des
actions. Les chiffres, sociétés, compétences et réponses prédéfinies du prototype
ne doivent jamais alimenter des écrans présentés comme réels.

## 3. Architecture d'information cible

| Espace | Question principale | Données et actions légitimes |
| --- | --- | --- |
| Vue d'ensemble | Que faire ensuite ? | Actions et échéances enregistrées ; liens vers leur détail ; métriques disponibles seulement |
| Career Copilot | Où aller et comment avancer ? | Objectifs, conversation, propositions éditables ; confirmation avant effet |
| Opportunités | Quelles pistes explorer ? | Recherche, liste/détail, source et fraîcheur, incertitudes ; contexte transmis au Copilote |
| Candidatures | Où en sont mes démarches ? | Kanban/table, historique, saisie manuelle, notes et rendez-vous ; aucune candidature envoyée automatiquement |
| Roadmap | Que préparer ou apprendre ? | Objectifs, tâches, ressources et historique ; tâche finie distincte de compétence maîtrisée |
| Profil | Que sait-on de mon parcours ? | Synthèse, rubriques progressives, provenance/inconnus ; édition avancée disponible |
| Paramètres et sources | Quelle couverture et quels contrôles ? | Sources, collectes, confidentialité, budgets et diagnostic ; secrets/chemins exclus du navigateur |

Navigation par liens/boutons sémantiques, avec page active explicite ; pas de radios
comme navigation principale. Sur mobile : menu repliable et accès constant au
Copilote, sans imposer sept gros boutons avant le contenu. L'accès global au Copilote
conserve le contexte explicite de la page, pas une permission implicite de modifier.

Premier accès cible : conversation progressive, possibilité d'explorer sans tout
renseigner. Après une fin d'onboarding explicitement enregistrée : Vue d'ensemble.
Un espace existant sans marqueur est **inconnu**, pas automatiquement « terminé ».
Ce marqueur durable appartient à UX2 ; la coquille UX1 n'en simule pas la persistance.

Le design system doit définir typographie système, grille d'espacement, surfaces,
accent unique, contours monochromes, focus, boutons, champs, badges d'incertitude,
listes, panneaux, états vides et messages d'erreur. Le thème est un choix de
présentation, sans impact sur le profil. Les diagnostics sont accessibles dans
Paramètres ou un panneau secondaire, jamais requis pour comprendre une action.

## 4. Parcours prioritaires

| Parcours | Enchaînement cible et preuve de réussite |
| --- | --- |
| Premier objectif | Expression libre → questions utiles facultatives → proposition structurée → correction → aperçu → confirmation ; inconnus conservés, reprise après redémarrage quand la persistance existe |
| Retour quotidien | Vue d'ensemble → prochaine action fondée sur un événement/date réelle → bon détail ; pas de graphique ni de compteur inventé |
| Recherche | Objectifs confirmés → commande séparée de refiltrage → exploration incluant les incertitudes → détail et source officielle ; contexte courant cohérent |
| Examiner une offre | Description → découverte / compatibilité / éligibilité séparées → discussion contextuelle ou proposition d'analyse autorisée ; aucune similarité présentée comme score sémantique |
| Suivi manuel | Ajouter depuis une offre ou saisir une opportunité externe → statut explicite → historique → entretien/échéance/note → reprise et sauvegarde ; rien n'est envoyé à un recruteur |
| Préparation | Objectif + exigences revues → proposition de plan → acceptation/correction → tâches → progression ; achèvement d'une tâche sans certification automatique |
| Couverture insuffisante | État vide explicatif → sources réellement suivies et fraîcheur → sélection/collecte séparément autorisée ; échec de collecte distinct d'une fermeture d'offre |

Les actions encore absentes sont signalées comme indisponibles. Un bouton « Analyser »
ne doit pas produire un faux résultat ou rediriger vers un plan générique comme si
une préparation spécifique à l'offre avait été générée.

## 5. Séquence proposée, sans réécriture globale

Les identifiants **UX0–UX6** évitent la confusion avec les anciennes phases
techniques et les jalons P0–P7. L'approbation de cette séquence reste requise.

| Phase | Incréments séparément testables | Porte de sortie |
| --- | --- | --- |
| UX0 — Réorientation | Cette revue, ADR, contrats, critères et référence | Choix architectural explicite ; pas d'installation par fusion de la documentation seule |
| UX1 — Coquille et première tranche réelle | Revue des dépendances → design system/navigation → adaptateur HTTP minimal + liste/détail d'offres réelles | Critères du premier jalon ci-dessous ; pas de moteur ni de faux suivi ajoutés |
| UX2 — Copilote et profil | Parité des propositions/confirmations existantes → onboarding/historique durable et profil lisible → contrat sémantique ; import CV borné dans un sous-jalon distinct | Conflits/reprise/confidentialité vérifiés ; sémantique seulement après consentement et mesure ; fallback utilisable |
| UX3 — Candidatures | ADR de stockage et cycle → services/historique/saisie manuelle → table et Kanban accessibles → détail et sauvegarde | Statuts et dates survivent au redémarrage, idempotence et restauration ; aucune action sortante automatique |
| UX4 — Roadmap | Schémas objectifs/tâches/preuves → suivi manuel → propositions de plans et préparation | Historique réel ; exigences et lacunes proposées restent distinctes des compétences déclarées ou vérifiées |
| UX5 — Vue d'ensemble et alertes | Projections réelles du suivi → actions/échéances → centre et préférences → livraison externe ultérieure | Chaque métrique a une définition et un lien ; consentement et contrat de livraison avant fournisseur |
| UX6 — Validation produit | Essais d'usage, accessibilité, performances, erreurs, sauvegarde, qualité sémantique | Critères de release prouvés, défauts connus documentés ; aucun multi-utilisateur implicite |

La sélection de sources pertinentes commence tôt, en parallèle de la conception,
mais chaque essai réel reste opt-in. Une jolie interface sur le seul pilote
Anthropic ne résout pas la couverture. Les anciennes exigences R1–R11 de
[PRODUCT-PLAN.md](PRODUCT-PLAN.md#personal-release-acceptance-checklist-planned-none-marked-complete)
restent dues : notamment PDF pour R2 tant que ce critère n'est pas explicitement
changé, suivi pour R6 et restauration complète pour R9. Elles ne sont pas déclarées
réussies par la coquille ou la nouvelle terminologie.

Janvier 2027 reste une cible d'usage personnel. La vision complète de gestion de
carrière ne constitue pas un engagement de livraison intégrale à cette date.
Priorité au parcours confirmé → offres pertinentes → suivi manuel → reprise.
L'agent avancé, les ressources pédagogiques et les canaux externes s'ajoutent par
incréments après cette base. Juin 2027 n'est toujours ni une qualification acquise
ni une disponibilité d'emploi déduite.

## 6. Premier jalon d'implémentation proposé — UX1

Une tranche visible et raccordée, pas sept fonctionnalités factices. Elle reste
côte à côte avec Streamlit et ne remplace pas encore le parcours personnel complet.

| ID | Critère observable |
| --- | --- |
| S1 | Sept routes cohérentes, sidebar et page active ; aucune radio comme navigation ; accès au Copilote depuis chaque espace |
| S2 | Composants communs et thèmes clair/sombre ; largeurs 390/820/1 440 px ; pas de débordement global ni de ressource distante automatique |
| S3 | Navigation clavier, focus visible, retour de focus des panneaux, labels/états annoncés et contrôles natifs accessibles ; audit automatisé sans erreur sérieuse/critique et vérification manuelle, sans prétendre certifier toute l'application |
| S4 | Opportunités alimentées par l'API et le service Python existant : recherche, filtres, pagination, sélection et détail avec les mêmes identités/révisions/bindings ; incertitudes visibles par défaut |
| S5 | Liste/compteurs/détail cohérents ; une réponse ancienne arrivant après une nouvelle recherche ne remplace pas celle-ci ; sélection périmée expliquée |
| S6 | Texte non fiable affiché sans exécution ; formatage source limité à la projection validée ; liens HTTPS validés et ouverture uniquement explicite |
| S7 | Chargement, erreur, zéro résultat et absence de source ont des états utiles. Pas de score, deadline, candidature, notification ou progression simulés |
| S8 | Vue d'ensemble limitée aux données réellement disponibles, libellées selon leur périmètre ; fonctions absentes indiquées indisponibles, jamais comme zéro activité réelle |
| S9 | Paramètres/sources lisibles en lecture seule : capacité du connecteur, activation, comptes rendus et fraîcheur séparés ; pas de secrets, chemins privés ou records bruts |
| S10 | Les pages Copilote complet, Candidatures et Roadmap non encore raccordées ont un état indisponible explicite ; aucun champ qui prétend enregistrer ni bouton sans service. Streamlit reste utilisable pendant cette tranche |
| S11 | État d'onboarding absent/inconnu explicite. Aucun marqueur durable inventé ; le routage premier accès/retour définitif est livré et testé en UX2 |
| S12 | Lectures/visites/rechargements sans collecte, inférence, migration, récupération ou écriture. Tests de non-mutation et de redaction sur fixtures synthétiques |
| S13 | Frontend sans accès fichiers/SQLite ; contexte choisi par l'opérateur côté serveur ; contrôles localhost/origine/session définis et testés avant exposition navigateur |
| S14 | Verrous de dépendances, build frontend, contrats/API, parcours navigateur et matrice Python base/Ollama/dashboard Windows/Linux verts ; CLI et roue existantes conservées |

## 7. Approbations et risques

Le 2026-12-02, après UX1, l'utilisateur a approuvé la [tranche UX2a](SEARCH-COPILOT.md) :
conversation lexicale temporaire, critères corrigibles, aperçu/confirmation P2 et
refiltrage séparé. Elle ne modifie que les trois groupes de préférences existants,
sans nouvel historique ou onboarding durable. Les autres tranches UX2 et G2–G6
restent à réaliser ou à examiner séparément.

L'ADR recommande une SPA React/TypeScript avec API FastAPI, en conservant Streamlit.
Ce choix, le périmètre UX1 et la séquence sont **approuvés le 2026-12-02**.
Le [lot G1](UX1-DEPENDENCIES.md) présente les versions, licences, transitives,
outils Node et verrous approuvés à cette date ; les ajouts significatifs ultérieurs
conservent leurs propres revues.
Les décisions sémantiques, de stockage du suivi, d'import PDF, de notifications et
d'hébergement ont leurs propres portes, détaillées dans l'ADR.

Les risques majeurs sont la dispersion du périmètre, le maintien temporaire de deux
interfaces, le décalage entre DTO frontend et règles Python, les données périmées,
la confidentialité des conversations, le manque de sources pertinentes et une
présentation qui surévalue la qualité du modèle. La mitigation est une migration
par parcours avec preuves, pas une réécriture ni une multiplication d'agents.

## 8. Vérification du dossier UX0

Sur Windows/Python 3.12.14, Ruff lint/format et 1 462 tests de base passent
(sept modules optionnels ignorés). Quinze documents UTF-8 et 150 liens locaux ont
été vérifiés, avec la présence de UX0–UX6, S1–S14 et R1–R11. Les octets de la référence
HTML correspondent à l'original fourni. Aucun nouveau test de comportement n'est
nécessaire pour cette revue documentaire ; aucun résultat UX1 n'est déclaré acquis.
Le contrôle CI existant couvre les variantes Windows/Linux ; son succès ne vaut
pas approbation de l'ADR. Ni code runtime, dépendance, schéma, source activée,
profil privé, collecte, inférence ou déploiement n'est modifié par ce dossier.
