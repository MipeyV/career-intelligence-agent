# Artefacts de revue G1 — UX1

Ces fichiers documentent le [lot proposé](../../UX1-DEPENDENCIES.md), préparé le
2026-12-02 après l'accord architectural G0. **G1 a ensuite été approuvé à cette date.**
Ces fichiers conservent l'état historique de la revue, notamment les contrôles
effectués avant installation. Voir le [guide d'intégration](../../CAREER-WORKSPACE.md).
Les suffixes `candidate` évitent de créer un projet frontend/Python actif dans
la documentation. Aucun paquet du nouveau lot n'est installé par ces fichiers.

| Fichier | Contenu |
| --- | --- |
| [package.candidate.json](package.candidate.json) | 5 dépendances frontend de production, 22 de développement, Node/npm proposés |
| [package-lock.candidate.json](package-lock.candidate.json) | Graphe npm exact et intégrités, incluant variantes optionnelles et entrées embarquées |
| [npm-inventory.json](npm-inventory.json) | 327 entrées : métadonnées publiées, licences déclarées, moteurs, pairs, dépendances et scripts d'installation |
| [npm-audit.json](npm-audit.json) | Réponse du registre public à l'audit du graphe, aucune vulnérabilité connue signalée à cette date |
| [pyproject.candidate.toml](pyproject.candidate.toml) | Manifeste du projet avec le seul ajout de l'extra API |
| [uv.candidate.lock](uv.candidate.lock) | Verrou universel : 68 dépendances existantes préservées, trois ajouts |
| [api-additions.json](api-additions.json) | Métadonnées PyPI et SHA-256 des nouveaux artefacts Python |
| [toolchain.json](toolchain.json) | Versions Node/npm, sommes officielles des archives et révisions du navigateur/auxiliaires de test |
| [review-checks.json](review-checks.json) | Vérifications effectuées et distinction explicite avec les installations/tests non réalisés |

Les métadonnées ne sont ni un audit du contenu des archives ni une preuve de
compatibilité d'exécution. Six dépendances npm embarquées sont couvertes par
l'intégrité de leur archive parente, sans empreinte indépendante. L'accord G1
porterait sur ce lot précis ; une exception de script, mise à niveau supplémentaire
ou ajout significatif exige sa propre revue.
