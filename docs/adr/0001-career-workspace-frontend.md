# ADR 0001 — Interface produit et frontière applicative

Date : 2026-12-01. **Architecture acceptée par l'utilisateur le 2026-12-02 (G0),
avec la séquence UX0–UX6 et le jalon UX1 en lecture seule.**
Le [lot exact G1](../UX1-DEPENDENCIES.md) a ensuite été approuvé le 2026-12-02.
La première [tranche UX1](../CAREER-WORKSPACE.md) implémente les lectures ; les
contrats d'écriture restent à spécifier/tester. Aucun modèle, nouveau stockage
ou déploiement n'est activé par ces accords.

## Contexte

La [réorientation](../PRODUCT-REORIENTATION.md) vise un espace carrière à sept
sections avec conversation, propositions, suivi et préparation. Le monolithe Python
dispose déjà de services, règles, stockage, budgets et tests. PR #39 ne fournit
qu'une conversation lexicale ; la qualité d'un agent sémantique reste à établir.
Le [prototype](../design/career-workspace-sample.html) définit des intentions UX,
pas des contrats ni une implémentation à migrer telle quelle.

## Alternatives et choix retenu (G0)

| Dimension | A — Streamlit comme produit principal | B — React/TypeScript + API Python | Variante B — Next.js + API Python |
| --- | --- | --- | --- |
| Continuité immédiate | Réutilisation directe de l'adaptateur actuel | Nouvelle tranche frontend/API, socle conservé | Même travail d'adaptation et conventions supplémentaires |
| Navigation et design system | Possible, mais moins de maîtrise fine avec les widgets actuels | Contrôle des routes, composants, focus, panneaux et densité | Contrôle comparable avec layouts/routes du framework |
| Conversation structurée | Chat disponible ; état/reruns à gérer, persistance à construire | Composition libre et contrat d'événements/propositions explicite | Composition libre ; choix client/serveur à cadrer |
| Kanban et table riches | Réalisables avec composants personnalisés à maintenir/revoir | Primitives accessibles et interactions contrôlées | Capacité comparable ; aucune logique métier ne doit passer dans les Server Actions |
| Déploiement local | Un runtime Python actuel | Build Node puis assets statiques et API locale ; Node nécessaire au développement/build | Export statique possible ; fonctionnalités serveur exigent une stratégie adaptée |
| Coût de maintenance | Moins d'outillage au départ, risque de composants spécifiques et contournements | Deux langages, contrats et CI frontend à maintenir | Plus de conventions utiles si des besoins de rendu serveur apparaissent |
| Règles/protection existantes | Déjà raccordées | À conserver derrière un adaptateur HTTP mince | Même exigence, avec vigilance sur les caches et endpoints Node |

Streamlit n'est pas incapable de produire une bonne interface. Ses sessions et
réexécutions font cependant partie du modèle à gérer ; ce ne sont ni un stockage
durable ni une isolation utilisateur. Voir sa
[documentation de session](https://docs.streamlit.io/develop/concepts/architecture/session-state).
Le coût des adaptations devient ici un choix produit, pas une impossibilité technique.
Sa [navigation multipage native](https://docs.streamlit.io/develop/api-reference/navigation/st.navigation)
permet une vraie sidebar : les radios du code actuel ne sont donc pas une contrainte
imposée par le framework.

**Recommandation : option B, SPA React/TypeScript construite avec Vite, routage
React Router, design system Tailwind et sous-ensemble revu de composants
shadcn/ui ou primitives accessibles équivalentes ; API FastAPI locale.**

C'est une inférence à partir du besoin actuel : application privée interactive,
backend Python existant et absence de besoin établi de SEO/rendu serveur. React
[recommande généralement un framework](https://react.dev/learn/creating-a-react-app)
et expose les compromis d'une
[application construite avec un outil de build](https://react.dev/learn/build-a-react-app-from-scratch).
Nous acceptons explicitement de maintenir routage, données et tests, en utilisant
des outils standards plutôt qu'un framework maison. Un besoin avéré de SSR,
pré-rendu public ou RSC justifierait de réexaminer Next.js.

[Next.js permet aussi un export statique](https://nextjs.org/docs/app/guides/static-exports) :
il n'impose donc pas systématiquement un serveur Node en production. Ce n'est pas
la raison de l'écarter ici. La proposition privilégie un nombre réduit de concepts
pour cette application locale, tout en évitant un second backend métier en JavaScript.

[Vite](https://vite.dev/guide/) sert au développement et à la construction des assets ;
il n'est pas l'API métier. Les
[tokens Tailwind](https://tailwindcss.com/docs/theme) et les
[composants shadcn](https://ui.shadcn.com/docs) sont des outils proposés : le code
des composants intégrés, leurs primitives et leurs licences doivent être revus,
pas importés en bloc depuis un registre.

Le [mode Data de React Router](https://reactrouter.com/start/modes) est proposé
pour les routes, chargements et états d'attente. Ses loaders/actions seraient
des clients des contrats Python ; ils n'implémenteraient pas les règles métier.

## Architecture cible acceptée (G0)

```mermaid
flowchart LR
    F["React / TypeScript : présentation"] --> A["FastAPI : contrats et contexte serveur"]
    A --> W["workflows Python existants"]
    C["CLI conservée"] --> W
    S["Streamlit : validation / transition"] --> W
    W --> D["Domaines déterministes et adaptateurs autorisés"]
    D --> P["Persistance / fichiers privés / budgets"]
    G["LangGraph futur : outils bornés et propositions"] -.-> W
```

- `web/` contiendrait la présentation et les tests frontend ; `src/career_intelligence/api/`
  serait un adaptateur optionnel. Ces dossiers applicatifs ne sont pas créés par l'ADR.
- Le frontend gère affichage, navigation, brouillons et interactions accessibles.
  Il ne calcule pas l'éligibilité, les scores, la rémunération ou les identités.
- L'API résout le contexte opérateur côté serveur et appelle les services existants.
  Elle ne transmet jamais `LoadedConfiguration`, `ProfileSnapshot`, chemins,
  credentials, exceptions brutes ou `raw_record` au navigateur.
- Les [modèles de réponse FastAPI](https://fastapi.tiangolo.com/tutorial/response-model/)
  peuvent filtrer/valider la sortie ; ils ne remplacent pas une projection dédiée
  explicitement revue. Les types TypeScript proviennent du contrat, pas d'une
  réécriture indépendante du domaine.
- Python reste le modular monolith ; SQLite et les fichiers privés restent derrière
  ses services. Pas de microservice métier, file de tâches, base vectorielle ou
  stockage SaaS introduit pour construire la coquille.
- CLI et Streamlit restent utilisables. React n'est promu interface principale
  qu'après parité des parcours réellement migrés, reprise et tests des protections.

## Frontière navigateur, lecture et commandes

Le build local serait servi avec l'API sur la même origine. Le développement peut
utiliser un proxy Vite contrôlé ; une ouverture CORS universelle n'est pas une
solution. Les [origines incluent le port](https://fastapi.tiangolo.com/tutorial/cors/).
Les détails localhost/origines/hôtes/session et protection contre les requêtes
inter-sites doivent être définis/testés avant de livrer l'API. Loopback et CORS
ne constituent pas une authentification multi-utilisateur.

Premier jalon : routes de consultation seulement, sans modèle ni migration sur GET.
Le contexte désigne un espace choisi au lancement par l'opérateur. Aucun paramètre
client ne sélectionne une base, un fichier, un endpoint modèle ou un URL à récupérer.
Une capacité locale de session par lancement, des origines/hôtes explicites et la
protection des commandes contre CSRF doivent être examinées ; aucun secret ne doit
être injecté dans des variables frontend ou dans `localStorage`.

Les futurs aperçus restent liés aux snapshots serveur. Une confirmation utilise un
identifiant opaque borné, un contexte de session et une commande explicite ; ni un
hash client ni le nom d'un reviewer ne constituent une autorisation. La sauvegarde
du profil et le refiltrage restent deux effets séparés. Un accusé incertain reste
incertain ; ne pas relancer une écriture ou une inférence automatiquement.

Les caches frontend privés restent en mémoire, liés au contexte et purgés au
changement d'espace/session. Pas de cache public de profil, conversation ou résultat
personnalisé ; pas de stockage offline/service worker privé sans décision dédiée.
Les dates partielles restent des chaînes précises, les décimaux monétaires des
chaînes exactes et `null` distinct de liste vide. React rend les contenus non fiables
comme du texte ou des blocs de source validés ; pas de `dangerouslySetInnerHTML` de
description brute ni de média distant issu d'un message.

## Copilote : évolution, pas permission implicite

Le repli lexical peut être exposé sous son nom réel. La future orchestration
LangChain/LangGraph appelle des outils bornés de lecture et de proposition ; une
sortie du modèle n'est jamais un ordre d'écriture. Le service de confirmation
revalide profil/révision/politique courants, indépendamment du graphe.

[LangGraph fournit des mécanismes de persistance et d'interruption](https://docs.langchain.com/oss/python/langgraph/overview).
Ils ne donnent ni consentement, ni vérité sémantique, ni isolation. Checkpoints,
historique privé, annulation/reprise, limites et budget nécessitent un contrat
distinct avant installation. Un flux de tokens ne devient pas une proposition
acceptée avant validation complète. Pas de traçage externe, modèle téléchargé,
profil partagé ou appel réel autorisé par cette ADR.

## Dépendances et décisions à approuver

| Porte | Décision nécessaire | Ce dossier autorise-t-il l'installation ? |
| --- | --- | --- |
| G0 | Architecture SPA + API, rôle de Streamlit, séquence et UX1 | Architecture approuvée le 2026-12-02 ; installation encore soumise à G1 |
| G1 | Versions/compatibilité/licences/transitives : React, TypeScript, Vite/plugin, routeur, Tailwind, primitives UI ; FastAPI/ASGI ; outils de tests et Node/package manager verrouillés | [Lot exact](../UX1-DEPENDENCIES.md) approuvé le 2026-12-02, runtime portable et navigateur de test inclus |
| G2 | Modèle/persistance des candidatures, onboarding, conversations et roadmap ; migration, rétention, sauvegarde de l'espace complet | Non : ADR de données avant les interfaces d'écriture |
| G3 | Parseur PDF borné et cycle des fichiers privés | Non : ancien gate P3 maintenu |
| G4 | Dépendances LangGraph éventuelles, modèle déjà disponible, données autorisées, quotas, évaluation et activation | Non : l'extra Ollama approuvé ne suffit pas |
| G5 | Sources réelles supplémentaires, notifications, services/canaux externes | Non : sélection et essais explicites |
| G6 | Hébergement partagé, authentification, autorisation, isolation, coûts et exploitation | Non : hors périmètre du pilote local |

Le 2026-12-02, l'utilisateur a ensuite approuvé la [parité UX2a](../SEARCH-COPILOT.md)
des critères de recherche via les services P2 existants. Cette tranche ajoute les
commandes HTTP bornées d'aperçu/confirmation et refiltrage séparé, sans nouveau
stockage. G2 reste requis pour les nouvelles données durables, notamment
onboarding, conversations, candidatures et roadmap ; il n'est pas déclaré acquis.

Les versions exactes G1 sont approuvées. Leur revue inclut
les commandes de résolution et le plan de vérification Windows/Linux,
les nouveaux verrous, la stratégie de bundle/roue optionnelle et les dépendances
nécessaires seulement au build. Base/Ollama/dashboard et le point d'entrée CLI
`career_intelligence.cli:main` doivent rester indépendants et vérifiés.

## Conséquences, risques et réversibilité

Le bénéfice attendu est une maîtrise du produit sans dupliquer le domaine. Le coût
est réel : outillage Node, API, types, CI frontend, accessibilité et deux interfaces
temporaires. Ce gain est à prouver sur UX1, pas à supposer à partir de la maquette.

La transition se fait par parcours : d'abord lecture des offres, puis propositions
et confirmation, ensuite suivi. Un échec du nouveau frontend laisse CLI/Streamlit
et les données existantes utilisables. Aucun effacement de l'ancien adaptateur,
changement de stockage ou activation de provider n'est nécessaire pour accepter
l'architecture. Les critères UX1 et la carte des contrats sont dans
[la revue produit](../PRODUCT-REORIENTATION.md#6-premier-jalon-dimplémentation-proposé--ux1)
et [le dossier de contrats](../contracts/CAREER-WORKSPACE.md).
