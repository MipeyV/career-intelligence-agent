# UX1 — revue du lot exact G1

Date : 2026-12-02. **Lot G1 approuvé par l'utilisateur le 2026-12-02.**
L'architecture, la séquence UX0–UX6 et UX1 ont été approuvés à cette date (G0 de
[l'ADR 0001](adr/0001-career-workspace-frontend.md)). Cette revue prépare la porte
G1. Les sections de résolution ci-dessous conservent l'état de la revue avant
installation ; les candidats sont désormais promus vers les manifestes actifs.
Les résultats d'intégration et le lancement sont dans le [guide UX1](CAREER-WORKSPACE.md).

## Lot proposé

Construire la première tranche en lecture seule : navigation à sept espaces,
thèmes, liste/détail d'opportunités et états réellement disponibles. Le backend
Python et Streamlit sont conservés. Les critères [S1–S14](PRODUCT-REORIENTATION.md#6-premier-jalon-dimplémentation-proposé--ux1)
restent à démontrer ; la résolution des dépendances ne les valide pas.

| Partie | Choix exact | Usage UX1 |
| --- | --- | --- |
| Runtime de build | Node 24.23.0 LTS, npm 11.21.3 inclus | Développement, build et CI ; assets statiques servis par Python ensuite |
| Python optionnel | `api = ["fastapi==0.165.0", "uvicorn==0.55.0"]` | Adaptateur HTTP mince, serveur ASGI sans extras `standard` |
| Frontend | 5 dépendances directes, 22 outils de développement | Versions détaillées ci-dessous, 327 entrées verrouillées avec les transitives/variantes |
| Navigateur de test | Playwright 1.65.2, Chromium headless shell révision 1255 (159.0.8154.6) | Tests locaux/CI ; auxiliaires FFmpeg 1013 et winldd 1007 si sélectionnés par l'installateur |

L'accord demandé couvre ces dépendances et leurs transitives verrouillées, le
téléchargement du runtime Node **portable dans un répertoire local ignoré**, et
du navigateur de test avec ses auxiliaires. Il ne demande pas de remplacer
l'installation Node globale. Il permettrait ensuite l'implémentation UX1 et ses
contrôles Windows/Linux. Le choix de versions vient des métadonnées officielles,
pas des versions proposées dans les anciens documents.

## Versions frontend

Les [manifestes candidats](dependencies/ux1/package.candidate.json) fixent toutes
les versions directes sans `^` ou `~`. Le [verrou npm candidat](dependencies/ux1/package-lock.candidate.json)
fixe le graphe complet ; l'[inventaire](dependencies/ux1/npm-inventory.json)
contient versions, licences déclarées, moteurs, pairs, dépendances, scripts et
sources de métadonnées de chaque entrée.

| Paquet | Version | Licence déclarée | Usage |
| --- | --- | --- | --- |
| `react` (Production) | 19.3.1 | MIT | Composants de présentation |
| `react-dom` (Production) | 19.3.1 | MIT | Rendu navigateur |
| `react-router` (Production) | 8.5.3 | MIT | Routes et chargements Data |
| `@radix-ui/react-dialog` (Production) | 1.3.1 | MIT | Panneau mobile et gestion du focus |
| `@radix-ui/react-dropdown-menu` (Production) | 2.2.1 | MIT | Menu de thème au clavier |
| `typescript` (Développement/test) | 6.0.3 | Apache-2.0 | Types statiques, version compatible avec le linter |
| `vite` (Développement/test) | 8.4.1 | MIT | Serveur local de développement et build statique |
| `@vitejs/plugin-react` (Développement/test) | 6.3.1 | MIT | Intégration React dans Vite |
| `tailwindcss` (Développement/test) | 4.3.5 | MIT | Tokens et styles locaux |
| `@tailwindcss/vite` (Développement/test) | 4.3.5 | MIT | Compilation des styles par Vite |
| `@types/node` (Développement/test) | 24.19.4 | MIT | Types du runtime de build 24 |
| `@types/react` (Développement/test) | 19.3.3 | MIT | Types des composants React |
| `@types/react-dom` (Développement/test) | 19.3.0 | MIT | Types du rendu React DOM |
| `vitest` (Développement/test) | 5.1.2 | MIT | Tests unitaires et de composants |
| `jsdom` (Développement/test) | 31.0.1 | MIT | DOM synthétique pour les tests |
| `@testing-library/react` (Développement/test) | 16.3.3 | MIT | Tests des comportements visibles |
| `@testing-library/user-event` (Développement/test) | 14.6.14 | MIT | Interactions clavier/souris simulées |
| `@testing-library/jest-dom` (Développement/test) | 8.0.0 | MIT | Assertions DOM de Vitest |
| `@playwright/test` (Développement/test) | 1.65.2 | Apache-2.0 | Parcours navigateur synthétiques |
| `@axe-core/playwright` (Développement/test) | 4.14.1 | MPL-2.0 | Contrôles automatisés d'accessibilité |
| `eslint` (Développement/test) | 10.16.0 | MIT | Analyse statique frontend |
| `@eslint/js` (Développement/test) | 10.0.1 | MIT | Règles JavaScript standard |
| `typescript-eslint` (Développement/test) | 8.74.0 | MIT | Analyse des fichiers TypeScript |
| `eslint-plugin-react-hooks` (Développement/test) | 7.1.1 | MIT | Règles des hooks React |
| `eslint-plugin-react-refresh` (Développement/test) | 0.5.8 | MIT | Frontière des composants de développement |
| `globals` (Développement/test) | 17.15.0 | MIT | Déclaration explicite des globals navigateur/build |
| `prettier` (Développement/test) | 3.10.1 | MIT | Formatage déterministe |

Radix est limité à deux primitives : panneau mobile accessible et menu de thème.
Leur présence ne remplace pas les tests de focus/clavier. Les composants visuels
seront écrits dans le dépôt, avec les SVG monochromes détenus par le projet ;
aucun générateur shadcn, registre de composants, pack d'icônes ou police distante
n'est installé. Les classes CSS simples suffisent sans ajouter de bibliothèque
de variantes. Le routeur est `react-router`, sans doublon `react-router-dom`.

## Compatibilité et portée Python

Le [manifeste Python candidat](dependencies/ux1/pyproject.candidate.toml) ajoute
seulement l'extra `api`. Le [verrou universel candidat](dependencies/ux1/uv.candidate.lock)
garde **les 68 dépendances déjà verrouillées à leur version exacte**, ainsi que
la version du projet. Il ajoute trois paquets :

| Paquet ajouté | Version | Licence déclarée | Rôle |
| --- | --- | --- | --- |
| FastAPI | 0.165.0 | MIT | Adaptateur optionnel |
| annotated-doc | 0.0.7 | MIT | Métadonnées de documentation requises par FastAPI |
| opentelemetry-api | 1.45.3 | Apache-2.0 | Interface requise par FastAPI, sans SDK ni exporteur ajouté |

Uvicorn 0.55.0, Starlette 1.10.0, Pydantic 2.14.4, AnyIO 4.16.0,
typing-extensions 4.16.0 et typing-inspection 0.4.5 sont déjà verrouillés et
compatibles selon la résolution. L'[inventaire Python](dependencies/ux1/api-additions.json)
donne les exigences publiées et les SHA-256 des nouveaux artefacts. Python 3.12,
uv 0.12.12 et l'entrée CLI restent identiques. Aucun SDK optionnel ne doit entrer
dans les services métier ; les imports API resteront dans son adaptateur.

Les [notes FastAPI](https://fastapi.tiangolo.com/release-notes/#01650)
et les [métadonnées PyPI](https://pypi.org/pypi/fastapi/0.165.0/json) sont les
sources primaires. L'API OpenTelemetry est distincte du
[SDK et des exporteurs](https://opentelemetry.io/docs/languages/python/api/).
Le futur lanceur conservera la télémétrie désactivée et les tests devront prouver
l'absence de requêtes externes. L'absence d'exporteur dans ce lot n'est pas une
preuve d'absence de télémétrie dans un environnement arbitrairement enrichi.

## Résolution des moteurs et des pairs

La machine dispose actuellement de Node 24.13.0 et npm 11.6.2. Ils ont servi
uniquement à la résolution de métadonnées. npm a correctement signalé que ce
runtime ne satisfait pas le moteur de jsdom 31.0.1 et de w3c-xmlserializer 6.0.0
(`^22.22.2 || ^24.15.0 || >=26.0.0`). Le lot propose donc
[Node 24.23.0 LTS](https://nodejs.org/en/blog/release/v24.23.0), publié le
2026-11-30, avec npm 11.21.3 inclus. Les contraintes Node/npm des 327 entrées
acceptent ce couple selon une vérification semver des métadonnées.

TypeScript 7.0.2 n'est pas retenu : typescript-eslint 8.74.0 déclare
`>=4.8.4 <6.1.0`. TypeScript **6.0.3** satisfait cette borne. Les types Node
**24.19.4** suivent le runtime 24, au lieu du tag latest en 26. Les contraintes
Vite/plugin React, React/DOM/types, Vitest et Testing Library ont été résolues
avec `--strict-peer-deps`, sans `--force` ni `--legacy-peer-deps`.
Les pairs facultatifs non utilisés (compilateur React, Sass, canvas, couverture,
outils de développement) ne sont pas activés par défaut.

Ces contrôles de métadonnées ne prouvent pas encore le build, le fonctionnement
des modules natifs ou la compatibilité effective sous Windows/Linux. Le
[guide Vite](https://vite.dev/guide/) décrit l'outillage ; les contraintes exactes
revues ici viennent des versions publiées et sont conservées dans l'inventaire.

## Transitifs, code natif et licences

Le graphe compte **327 entrées npm**, dont les variantes optionnelles de
plateforme : il ne s'agit pas de 327 dépendances directes ni de 327 modules
nécessairement embarqués dans le navigateur. L'inventaire distingue outils de
développement, production et options. Rolldown, Tailwind Oxide et Lightning CSS
utilisent des binaires spécifiques à la plateforme. Une option Windows
`napi-windows-process-start-time` figure aussi dans le verrou. Leur chargement
réel, notamment sous la politique de contrôle d'applications de cette machine,
reste à tester après approbation.

Six entrées sont embarquées dans l'archive optionnelle
`@tailwindcss/oxide-wasm32-wasi` (`inBundle`). Elles n'ont pas d'intégrité npm
indépendante : elles sont couvertes par l'intégrité de l'archive parente. Leurs
métadonnées publiées ont été consultées ; leur contenu embarqué n'a pas été
inspecté. Les autres 321 entrées ont une URL de registre public et une intégrité
comparée à leurs métadonnées officielles.

Le seul script de cycle d'installation déclaré dans les métadonnées du graphe
est `fsevents@2.3.3: node-gyp rebuild`, option Darwin. La future installation
proposée utilise `npm ci --ignore-scripts` ; aucun script de dépendance ne serait
autorisé implicitement. Si le build exige une exception, revoir précisément cette
exception avant de l'activer. Les binaires précompilés restent du code exécuté
pendant le build même lorsque les scripts d'installation sont désactivés.

| Licence npm déclarée | Entrées |
| --- | --- |
| 0BSD | 2 |
| Apache-2.0 | 21 |
| BSD-2-Clause | 8 |
| BSD-3-Clause | 3 |
| BlueOak-1.0.0 | 4 |
| CC-BY-4.0 | 1 |
| ISC | 11 |
| MIT | 263 |
| MPL-2.0 | 14 |

Il s'agit des licences **déclarées par les paquets**, pas d'une revue juridique
ni d'un audit de leur code. MPL-2.0 concerne notamment axe et Lightning CSS ;
CC-BY-4.0 concerne caniuse-lite. Conserver les notices, attributions et obligations
de source applicables lors de la préparation du bundle/distribuable. Les licences
Node/npm et leurs composants embarqués sont référencées dans
[l'inventaire d'outillage](dependencies/ux1/toolchain.json). Chromium, FFmpeg et
les auxiliaires ont leurs propres notices tierces à conserver ; leur manifeste
officiel est lié à [Playwright 1.65.2](https://github.com/microsoft/playwright/blob/v1.65.2/packages/playwright-core/browsers.json).
Le navigateur reste un outil de test séparé de l'application livrée.

`npm audit --package-lock-only --ignore-scripts` ne signale **aucune vulnérabilité
connue** dans la réponse du registre du 2026-12-02 ; son
[résultat](dependencies/ux1/npm-audit.json) est conservé. Cela ne garantit pas
l'absence de défaut, ne couvre pas les navigateurs ni tout l'environnement
Python, et n'est pas une validation du produit.

## Méthode et reproductibilité

La préparation s'est faite sous `.pytest_cache/ux1-dependency-review/`, sans
`node_modules`, installation Python de l'extra API, exécution de scripts npm,
build frontend ou téléchargement de Node/navigateur. Les manifestes actifs
`pyproject.toml` et `uv.lock` sont inchangés. Aucun répertoire applicatif `web/`
n'a été créé. Les fichiers suffixés `candidate` sont des **artefacts de revue**,
pas des points d'entrée actifs.

Dans un nouveau répertoire temporaire ignoré, copier les deux candidats npm sous
les noms `package.json` et `package-lock.json`. Avec des configurations utilisateur
et globale npm vides, un cache temporaire et le registre public explicite :

```powershell
npm.cmd install --package-lock-only --ignore-scripts --strict-peer-deps --no-audit --no-fund --registry https://registry.npmjs.org
```

Cette commande de [résolution seule](https://docs.npmjs.com/cli/v11/commands/npm-install/#description)
n'installe pas les paquets. Elle a été exécutée avec npm 11.6.2 ; elle devra aussi
être vérifiée avec le couple proposé après approbation. La validation semver du
runtime cible ne prétend pas avoir exécuté ce runtime. Conserver le verrou fourni
pour rejouer ce graphe, plutôt que de résoudre à nouveau les tags `latest`.

Pour Python, une copie de travail du manifeste/verrou existants a reçu l'extra
API. Une première résolution avec contraintes sur les 68 versions existantes,
puis une seconde avec le manifeste candidat sans ces contraintes temporaires,
ont donné le même ensemble de versions. Commande de résolution :

```powershell
uv lock --project .pytest_cache/ux1-dependency-review/api --python .venv/Scripts/python.exe --no-python-downloads --no-build
```

Le candidat final conserve le manifeste normal avec le seul ajout de l'extra
API ; les contraintes temporaires ne seront pas ajoutées au projet. Les licences,
exigences et intégrités npm/PyPI sont extraites par lectures HTTPS de métadonnées
publiques. Les empreintes Node sont celles des sommes officielles, sans prétendre
avoir déjà vérifié des archives téléchargées.

## Plan de vérification après G1

1. Installer le runtime portable proposé et vérifier son archive contre le
   SHA-256 consigné. Promouvoir les candidats vers le frontend et l'extra API
   dans une branche dédiée, en conservant toutes les versions Python existantes.
2. Installer le frontend par `npm ci --ignore-scripts` avec contrôle strict des
   moteurs et pairs, puis exécuter types, lint, format, tests et build. Aucun
   générateur ou script téléchargé par `npx latest`.
3. Installer explicitement le seul Chromium headless shell pour Playwright avec
   `playwright install chromium --only-shell` et ses auxiliaires nécessaires ;
   exécuter les parcours synthétiques, clavier, thèmes, trois largeurs et axe.
   Les prérequis système du runner Linux restent à vérifier, sans modification
   silencieuse de la machine personnelle.
4. Tester l'API sur fixtures publiques/synthétiques, origine/hôte/session,
   bornes et erreurs sûres. Vérifier les projections, réponses périmées, inconnus
   et absence de mutation/inférence/collecte sur les lectures.
5. Ajouter les contrôles frontend et la variante Python API à la CI Windows/Linux,
   y compris roue isolée sans accès au checkout. Retenir les variantes
   base/Ollama/dashboard et leurs contrôles existants. Lancer les contrôles
   appropriés au code effectivement livré, sans annoncer UX1 terminé au bootstrap.

Le lot ne comprend ni LangGraph, parseur CV, base supplémentaire, service cloud,
hébergement, notification, collecte réelle, modèle à télécharger ou partage de
profil. Ces portes restent celles de l'ADR ; leur absence ne réduit pas les
critères de livraison P0–P7/R1–R11.

## Vérification de cette revue

- Résolutions npm à pairs stricts et uv universelle réussies ; verrou uv candidat
  vérifié hors ligne avec `uv lock --check --offline`.
- Cohérence des manifestes/verrous/inventaires vérifiée : 27 versions directes
  npm exactes, 327 entrées dont six embarquées, 68 versions Python préservées et
  trois ajouts. Les fichiers actifs sont identiques à HEAD selon Git.
- Contrôle semver des moteurs Node/npm cibles réussi pour les 327 entrées ;
  absence de `node_modules` dans le répertoire de résolution confirmée.
- `uv sync --locked --dev`, Ruff lint et format : réussis sur le socle existant.
- `uv run --locked --offline python -m pytest --basetemp .pytest_cache/ux1-dependency-review-pytest` :
  **1 462 réussis, sept modules optionnels ignorés**, en 97,50 s sous Windows et
  Python 3.12.14 ; sauvegarde/restauration incluses dans cette suite existante.

Les [résultats structurés](dependencies/ux1/review-checks.json) distinguent ces
vérifications des validations d'exécution futures.

Ce bilan historique précède l'accord G1. Les vérifications d'exécution réalisées
après cet accord sont consignées dans le [guide UX1](CAREER-WORKSPACE.md).
Une résolution seule n'est pas présentée comme un test d'interface/API.
