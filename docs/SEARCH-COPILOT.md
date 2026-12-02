# Career Copilot — UX2a

Le 2026-12-02, l'utilisateur a approuvé la première tranche du Copilote React :
décrire sa recherche, corriger les critères, prévisualiser, confirmer puis
actualiser explicitement les offres. Elle reprend les services P2 existants,
sans dépendance, migration, historique durable ou modèle supplémentaire.

## Utiliser le parcours

Lancer le build depuis le même checkout avec la configuration privée de l'espace :

```text
uv run --locked --offline --extra api python -m career_intelligence.api --config <espace.local>/settings.local.yml --assets web/dist --edit-profile
```

Ouvrir le lien complet affiché avec son fragment `#session=…`, puis **Copilote**.
Le mode par défaut reste la lecture seule si `--edit-profile` est absent.
L'option exige un fichier frère `profile.local.yml` ou `profile.local.yaml`
supporté par P2 ; les profils d'exemple ne sont pas modifiables. Le navigateur
ne sélectionne aucun chemin. Voir [l'initialisation P2](PROFILE-EDITOR.md) pour
créer séparément un espace privé, sans écrasement ni copie de base existante.

1. Décrire le poste, le lieu et éventuellement le niveau souhaités, ou ouvrir
   directement les critères. Les questions facultatives sont désactivées au départ.
2. Corriger les listes avec les suggestions du lexique configuré ou une saisie
   libre. Les suggestions ne vérifient ni disponibilité géographique ni éligibilité.
3. Prévisualiser les trois groupes actuels et proposés. Toute correction exige
   un nouvel aperçu. Cocher la confirmation puis enregistrer explicitement.
4. **Actualiser et voir les offres** exécute ensuite le refiltrage existant sur
   le profil sauvegardé, sans nouvelle collecte. L'enregistrement seul ne recalcule
   aucune décision : celles non liées au profil courant restent périmées.

Seuls `target_roles`, `locations` et `target_seniority` peuvent changer. Le profil
complet est revalidé côté serveur ; disponibilité, précision des dates, compétences,
qualifications, null/listes vides, compensation et autres faits sont conservés.
La conversation ne transforme aucun renseignement autobiographique en fait candidat.

## Interprétation et état temporaire

Le moteur est le [repérage lexical existant](SEARCH-ASSISTANT.md), avec les mêmes
alias configurés et les mêmes refus des négations, conditions et informations
autobiographiques non supportées. Une proposition n'est pas une interprétation
sémantique vérifiée. Aucune inférence, transmission de profil ou ressource distante
n'est déclenchée. L'ordre des offres, les évaluateurs et leurs hashes restent inchangés.

Le texte des échanges reste en mémoire du composant navigateur, en texte littéral.
Il est perdu en quittant la page ou en rechargeant ; aucun transcript n'est gardé
par le serveur, `localStorage` ou une base. Le serveur conserve seulement les
snapshots privés et critères nécessaires aux commandes : huit brouillons maximum
par lancement, six messages par brouillon et expiration après trente minutes
depuis sa création. Une nouvelle recherche remplace explicitement le brouillon
courant ; les expirés sont écartés à la prochaine création. Un redémarrage perd
ces handles. Les critères déjà sauvegardés survivent dans le fichier P2.
L'onboarding reste `unknown` ; historique, reprise durable et suivi restent G2.

## Frontière des commandes

Les protections [UX1](CAREER-WORKSPACE.md#frontière-http-et-stockage) restent
appliquées : loopback, hôte/origine fixes, Fetch Metadata, cookie HttpOnly/SameSite
Strict, binding de lancement en mémoire, réponses `no-store`, erreurs à codes fixes,
aucun CORS ni confiance proxy. Les nouvelles commandes exigent en plus **l'origine
exacte**, le mode d'édition et un corps JSON borné. Aucun GET ne crée de brouillon,
ne sauvegarde ou ne refiltre. La télémétrie FastAPI est explicitement désactivée,
en complément des variables du lanceur.

| Route | Effet |
| --- | --- |
| `POST /api/v1/search/drafts` | Snapshot courant et proposition facultative en mémoire ; remplacement explicite possible |
| `GET /api/v1/search/drafts/{id}` | Projection du brouillon courant non expiré ; aucune allocation ou écriture |
| `POST …/{id}/message` | Proposition lexicale, questions facultatives et nouvelle révision du brouillon |
| `POST …/{id}/preview` | Validation du profil complet reconstruit côté serveur ; nouvel aperçu immuable opaque |
| `POST …/{id}/confirm` | Confirmation booléenne affirmative, handle d'aperçu et révision ; sauvegarde P2 |
| `POST …/{id}/refilter` | Action séparée, seulement après sauvegarde confirmée, sur schéma courant |

Message limité à 2 000 caractères ; trois groupes de vingt critères distincts
au maximum, chaque valeur non vide, sans retour à la ligne, de 120 caractères
au maximum ; au moins un poste. Les champs supplémentaires sont refusés.
Les handles ont 32 caractères URL-safe. Le corps déclaré et réellement reçu est
limité à 65 536 octets, sans Transfer-Encoding, lu sous délai de trois secondes ;
la [limite native FastAPI](https://fastapi.tiangolo.com/advanced/request-body-limits/)
compte également les octets reçus si Content-Length est mensonger. Les limites
de query, chemin, réponse et refiltrage P2 restent conservées.

Le snapshot lie le profil et tout le contexte settings/watchlist/chemins côté
serveur. La sauvegarde reprend le verrou P2, le contrôle des octets courants et
le remplacement atomique fsync du seul profil. Des commandes concurrentes sont
sérialisées ; un second brouillon périmé est refusé. Un accusé déjà réussi peut
être relu sans refaire l'effet, seulement pendant la vie du brouillon et avec
son binding courant. Ceci n'est pas un journal durable d'idempotence.

Avant un effet, le brouillon devient incertain. Un échec ambigu ou une perte réseau
n'entraîne aucun retry automatique. L'interface bloque la répétition et renvoie
au profil courant ; la prochaine recherche part d'un nouveau snapshot. Les erreurs
ne révèlent ni chemins, profil complet, exceptions ou valeurs non reconnues.
Le résultat d'un refiltrage échoué doit être vérifié avant de recommencer.

Il s'agit toujours d'un espace local pour un opérateur de confiance. Les handles,
verrous et cookies ne fournissent ni identité humaine, ni isolation multi-utilisateur,
ni protection contre un processus local hostile.

## Vérification

Les tests HTTP utilisent uniquement des profils et bases temporaires synthétiques :
absence d'écriture avant confirmation, préservation des faits, confirmation stricte,
aperçus invalidés, conflits de contexte/profil, doubles confirmations concurrentes,
résultats incertains, expiration, bornes et corps mensonger. Les parcours navigateur
testent la correction, la confirmation puis le refiltrage séparé, la lecture après
rechargement, les erreurs sûres et le texte non fiable sur trois largeurs. Les
fixtures sont restaurées uniquement par des commandes explicites confirmées.
Le smoke de roue API exerce aussi le parcours hors du dépôt.

Vérifications locales Windows/Python 3.12.14 : Ruff, contrats générés, build/lint
frontend, 13 tests Vitest, 18 parcours Chromium (390/820/1 440 px), 1 515 tests
Python avec API (sept modules optionnels ignorés) et 1 472 en base séparée (neuf
modules ignorés). Les roues de base et API installées hors du dépôt passent,
y compris le nouveau parcours de commandes. L'évaluation synthétique de seize
cas et la sauvegarde/restauration passent, avec zéro appel de modèle et zéro
événement de replay ; la revue humaine indépendante de ces annotations reste
en attente. Les résultats CI Windows/Linux sont consignés dans la PR.

Aucun test de qualité sémantique, collecte réelle, envoi de candidature, import
CV ou essai sur les préférences privées de l'opérateur n'est impliqué.
