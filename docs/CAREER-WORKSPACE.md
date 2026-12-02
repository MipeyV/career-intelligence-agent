# Career Workspace — UX1 et Copilote UX2a

Le 2026-12-02, l'utilisateur a approuvé l'architecture G0 puis le
[lot exact G1](UX1-DEPENDENCIES.md). Cette tranche ajoute une interface React en
lecture seule, raccordée aux services Python existants par un adaptateur FastAPI
optionnel. Le [Copilote UX2a](SEARCH-COPILOT.md), ensuite approuvé le même jour,
ajoute la modification explicite des trois groupes de critères par les services P2
existants, avec `--edit-profile`. Elle conserve la CLI et Streamlit. Le parcours personnel complet et
les critères de sortie R1–R11 ne sont pas déclarés terminés.

## Ce qui fonctionne

| Espace | Comportement livré |
| --- | --- |
| Vue d'ensemble | Compteurs réels du catalogue, sources observées et préférences déclarées ; démarches indisponibles distinctes de zéro activité |
| Opportunités | Recherche lexicale en mots libres/accent-insensibles dans titre/entreprise/lieu, entreprise exacte, vues distinctes, présence, pagination, sélection et détail source |
| Mon profil | Lecture des rôles, lieux, niveaux et disponibilité déclarés ; précision des dates conservée |
| Paramètres & sources | Mode effectif, connecteurs disponibles, activation et comptes rendus de collecte distincts |
| Career Copilot | Conversation lexicale temporaire, critères corrigibles, aperçu/confirmation et refiltrage séparé ; modification explicitement activée au lancement |
| Candidatures | État indisponible explicite, sans faux Kanban ou saisie qui prétend enregistrer |
| Roadmap | État indisponible explicite, sans progression ou tâches fictives |

Les thèmes clair/sombre/système, les icônes SVG détenues par le projet et la
navigation responsive sont communs. Le thème est la seule préférence conservée
dans `localStorage` ; profil, conversation, résultats et capacité de session n'y
sont pas enregistrés. L'état d'onboarding est `unknown`, sans déduction de fin de
parcours. UX2a utilise uniquement le contrat de sauvegarde P2 existant ; les nouvelles
données durables d'onboarding, conversations, candidatures et roadmap restent derrière G2.

La découverte ouvre par défaut l'union `keep + review`. Les vues correspondance,
incertaine, écartée, filtrage périmé et toutes restent distinctes. Les compteurs
de périmètre précèdent la sélection de décision, après recherche/entreprise/présence,
dans le même snapshot que liste/détail. Un périmètre vide propose les autres vues,
sans convertir une offre périmée ou inconnue en correspondance. Le refiltrage reste
une action explicite du profil sauvegardé dans le Copilote, Streamlit ou la CLI.
Le mot « correspondance » désigne les critères de découverte, pas l'éligibilité ni
une probabilité d'embauche.

Le détail conserve la structure source validée, les listes et le gras, sans
résumé, réparation ou nouvelle importance inférée. Les offsets Unicode Python
sont lus en points de code côté navigateur. HTML/Markdown source ne sont jamais
exécutés. Le lien HTTPS est validé et son ouverture reste un clic explicite ;
les paramètres identifiants sont conservés.

## Installer et lancer sur Windows

Les versions Python existantes sont conservées. Node est nécessaire au build et
aux tests du frontend, pas au service de l'application une fois construite.
Le runtime portable approuvé ne remplace pas l'installation globale.

Depuis la racine du dépôt, dans PowerShell :

```powershell
uv sync --locked --dev --extra api
uv run --locked --offline --extra api python scripts/install_web_toolchain.py
$env:PATH = (Join-Path $PWD '.tools.local/node-v24.23.0-win-x64') + ';' + $env:PATH
npm.cmd ci --prefix web --ignore-scripts
npm.cmd run build --prefix web
```

L'installateur refuse de remplacer un runtime portable déjà présent : dans ce cas,
passer directement à la configuration de `PATH`. Il vérifie l'archive officielle
contre le SHA-256 revu avant extraction. Sur Linux x64, le même script installe
Node sous `.tools.local/node-v24.23.0-linux-x64/bin` ; utiliser `npm`.

Choisir ensuite **la configuration de votre espace existant**, celle qui pointe
vers vos offres et votre profil. Le fichier `conf/settings.yml` est un exemple :
il ne sélectionne pas automatiquement les données d'un espace privé et sa base
peut ne pas exister. Copier cette configuration d'exemple dans la commande de
lancement était la cause du message générique « données non accessibles ».

Sur les installations où les espaces sont sous `data/workspaces`, leurs fichiers
de configuration peuvent être listés depuis PowerShell :

```powershell
Get-ChildItem data/workspaces -Filter settings.local.yml -Recurse | Select-Object -ExpandProperty FullName
$workspaceConfig = Read-Host 'Chemin du settings.local.yml de votre espace existant'
uv run --locked --offline --extra api python -m career_intelligence.api --config "$workspaceConfig" --assets web/dist
```

Ce choix reste explicite côté opérateur ; aucun chemin ne peut être choisi depuis
le navigateur. Le lanceur signale un catalogue absent sans créer de base ni
chercher un autre espace. Le navigateur affiche alors « Aucun catalogue dans cet
espace », et conserve l'accès au profil. Une base illisible, corrompue ou de schéma
non supporté reste une erreur de lecture ; elle n'est pas assimilée à une absence.
Ni copie de base, migration, récupération ou changement de profil n'est effectué.

Ouvrir **le lien complet affiché au lancement**, incluant `#session=…`. Le
navigateur retire immédiatement le fragment, établit explicitement sa session
locale, puis peut recharger les routes. Un nouveau lancement invalide l'ancienne
capacité. Ne pas traiter un simple `/` ouvert sans session comme une lecture
autorisée de données privées. `--port 8870` permet de choisir un autre port local.
Arrêter le serveur avec Ctrl+C.

Ajouter `--edit-profile` active le [parcours de recherche UX2a](SEARCH-COPILOT.md)
pour un profil privé P2 supporté. Sans ce drapeau, le serveur reste en lecture seule.
La conversation n'enregistre rien sans aperçu et confirmation ; le refiltrage
reste une deuxième action, sans collecte ni inférence.

## Frontière HTTP et stockage

L'application est servie sur une même origine `http://127.0.0.1:<port>` : assets
construits et API. Aucun proxy ou CORS universel n'est nécessaire. Les contrôles
host, origine, client loopback et Fetch Metadata sont appliqués à chaque requête.
Le serveur ne fait pas confiance aux en-têtes de proxy. Les données API exigent
un cookie de capacité HttpOnly/SameSite Strict ; sa création exige le jeton frais
de lancement et l'origine exacte. Aucun jeton n'est injecté dans le bundle/HTML,
une URL de requête, un journal d'accès ou le stockage navigateur persistant.

Ce mécanisme protège le pilote d'un navigateur venant d'un autre site, dans le
cadre d'un opérateur et d'une machine de confiance. Les cookies loopback ne sont
pas isolés par port : ce n'est pas une défense contre un autre service local
hostile, un processus de même utilisateur ou un navigateur compromis. Il ne
constitue ni authentification de personnes ni isolation multi-utilisateur.
L'hébergement partagé reste derrière G6.

| Route | Contrat effectif |
| --- | --- |
| `POST /api/v1/session` | Établit uniquement la session navigateur, corps vide, jeton/origine requis ; aucune écriture métier |
| `GET /api/v1/session` | Restitue le binding opaque non secret au rechargement, uniquement avec le cookie valide ; jamais le jeton ni un fait candidat |
| `GET /api/v1/capabilities` | Mode effectif et `search_editing`, onboarding inconnu, préférences minimales et sources configurées ; pas de profil complet, secret, token de board ou chemin |
| `GET /api/v1/opportunities` | Query bornée, ordre discovery/mode words explicitement sélectionnés dans l'adaptateur ; compteurs/liste/sélection/santé provenant du service existant |

Les routes optionnelles `search/drafts` et leurs commandes sont détaillées dans
[UX2a](SEARCH-COPILOT.md#frontière-des-commandes). Leur création exige une action
POST explicite, l'origine exacte et un corps JSON borné ; les visites et GET ne
créent jamais de brouillon et n'écrivent aucun état métier.

Les paramètres HTTP n'incluent ni chemin, espace, endpoint modèle ni URL à
récupérer. `decision=all` est traduit en absence de sélection de décision du
service, sans ajouter un état métier. Les autres paramètres viennent du modèle
`BrowserQuery`. Requête limitée à 2 048 octets de query, huit clés uniques,
120 caractères par recherche/entreprise, 50 éléments/page et 10 000 pages ;
réponse limitée à 2 Mio. Les limites SQL/source existantes restent appliquées.
Les erreurs exposent seulement des codes fixes. Documentation interactive et
schéma OpenAPI ne sont pas servis au navigateur.
`catalog_missing` est réservé à une absence constatée après un échec du service
de lecture. Une erreur de permission n'établit pas cette absence. Aucun chemin,
record, texte d'exception ou contenu serveur non reconnu n'est ajouté au message.

Les DTO ont une liste explicite de champs. Les enregistrements bruts, HTML brut,
configuration, chemins et exceptions ne sortent pas de l'adaptateur. La
configuration est rechargée côté serveur pour chaque lecture, puis le service
contrôle les bindings profil/filtres/révisions courants. Le frontend ignore toute
réponse tardive d'une recherche précédente et n'emprunte pas les compteurs d'une
ancienne requête pour un nouveau détail.

Chaque page conserve son binding de lancement uniquement en mémoire et l'envoie
avec ses lectures. Si un autre onglet établit une nouvelle session sur cette
origine, l'ancien binding est refusé, même si le cookie a changé. Les capacités
sont relues au changement de route et l'ancienne présentation est retirée pendant
cette lecture. Un rechargement récupère le contexte courant sans réutiliser les
anciennes données. Ce binding n'est pas une identité utilisateur authentifiée.

Le serveur ne migre/récupère aucune base, n'appelle aucun fournisseur et n'effectue
aucune collecte. L'exporteur OpenTelemetry n'est pas ajouté ; le lanceur force
`OTEL_SDK_DISABLED=true` et les exporteurs à `none`. Les logs d'accès et les
WebSockets sont désactivés. Les réponses sont `no-store`, sans référent, avec CSP
same-origin, interdiction d'iframe et protection MIME. Les styles inline sont
autorisés pour les primitives accessibles ; les scripts inline restent interdits.

## Contrats, build et roue

`api/contracts.py` définit les réponses. `scripts/export_web_contract.py` produit
`web/src/contracts.ts` depuis OpenAPI, sans lire de configuration/base ; `--check`
échoue si les types sont périmés. La logique métier n'est pas dupliquée en TypeScript.

L'extra `api` s'installe indépendamment de `dashboard` et `ollama`. La roue Python
contient l'adaptateur, **pas** le build frontend : construire `web/dist` depuis le
même checkout et sélectionner ce répertoire avec `--assets`. Une roue seule sans
assets ne prétend pas livrer une interface complète. Le serveur ne monte jamais
le dépôt/espace privé comme répertoire statique ; seuls les assets JS/CSS aux noms
attendus, l'index des sept routes et les notices sont servis. Le build inclut les
licences des dépendances installées dans `third-party-notices.txt`, avec références
source pour les paquets sans notice racine ; les outils de test/navigateurs restent
des distributions séparées. La préparation d'une distribution publique complète
et sa revue de notices tierces restent une tâche de release.

## Vérification

Sur Windows/Python 3.12.14 et le runtime approuvé :

- TypeScript/build, ESLint et dix tests Vitest réussis, avec réponse tardive ignorée
  et purge de l'ancienne présentation lors d'une perte de session.
- Neuf parcours Playwright sur Chromium headless : 1 440, 820 et 390 px, routes,
  recherche/filtres/pagination/détail, session après reload, clavier/panneaux,
  thèmes et absence de débordement horizontal. Axe ne signale aucune violation
  sérieuse/critique dans les vues testées ; cela ne certifie pas toute l'application.
- Captures clair/sombre inspectées visuellement sur données synthétiques ; aucune
  qualification de pertinence humaine ou validation sémantique n'en est déduite.
- Suite Python complète initiale avec API : **1 486 réussis, sept modules optionnels
  ignorés**, puis 40 contrôles ciblés incluant six nouveaux tests du lanceur.
  Les tests HTTP vérifient bornes, origine/hôte/client/session, redaction,
  non-mutation, base absente et filtrage devenu périmé.
  Un contrôle supplémentaire vérifie le refus d'un ancien binding après changement
  de cookie de lancement ; les 29 tests API/lanceur ciblés passent.
- Installation de base séparée : **1 470 réussis, huit modules optionnels ignorés**,
  puis roue installée et validée hors du dépôt sans dépendance API/UI/Ollama.
- Ruff lint/format, export de types, build de roue et validation isolée avec
  extra API réussis. Évaluation synthétique et sauvegarde/restauration existantes
  conservées ; les annotations ne sont pas indépendamment revues par un humain.

La CI ajoute la variante API à la matrice Python et deux jobs frontend, tout en
gardant base/Ollama/dashboard sous Windows/Linux : onze jobs au total. Les
installations de dépendances/outillage sont distinctes des tests d'application
hors ligne. Les tests navigateur lancent uniquement
`scripts/serve_workspace_fixture.py`, qui crée un nouvel espace synthétique ignoré
et ne charge jamais la configuration de l'opérateur. Aucun service privé, modèle
ou source réelle n'est appelé. Le pilote personnel complet et la validation
manuelle par l'utilisateur restent à réaliser.

## Correction du catalogue absent — 2026-12-02

Le lancement avec la configuration d'exemple et sans sa base reproduisait le
message générique « données non accessibles ». Le code fixe `catalog_missing`,
le diagnostic du lanceur et le choix explicite de configuration documenté plus
haut couvrent désormais ce cas, sans initialisation ou sélection automatique.
Une base corrompue et une erreur de permission restent distinctes de l'absence.

Vérifications Windows : Ruff, types générés, build/format/lint frontend,
12 tests Vitest, 12 parcours Playwright sur les trois largeurs, 1 495 tests Python
avec API (sept modules optionnels ignorés), et 1 470 tests en environnement de base
séparé (huit modules ignorés). Les roues de base et API sont validées hors dépôt.
L'évaluation synthétique et les tests de sauvegarde/restauration passent ; la revue
humaine de ces annotations reste en attente.

La lecture HTTP loopback d'un catalogue existant a également été vérifiée :
630 offres au total et 496 dans la vue d'exploration, sans modification des octets
de la base, du profil ou de la watchlist. Ces compteurs ne sont pas des labels de
pertinence humaine. Aucun appel de source externe ni inférence n'a été exécuté.
