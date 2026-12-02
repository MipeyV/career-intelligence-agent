# Référence produit fournie par l'utilisateur

`career-workspace-sample.html` est une copie inchangée de la maquette fournie le
2026-12-01. Elle sert à discuter navigation, hiérarchie et parcours. Elle n'est ni
une application livrée ni une source de faits candidats/offres.

SHA-256 : `923f7a8e7f47d442a685ff44145221e793e1f2e9d7194552aca2a5adf9b1cc3d`.
Un attribut Git limité à ce fichier désactive la conversion des fins de ligne
pour conserver les octets de la référence sur Windows et Linux.

## Revue effectuée

- Les sept sections ont été ouvertes dans le navigateur à 1 440 pixels ; le
  Copilote a aussi été inspecté à 390 pixels, sans débordement horizontal constaté.
- La structure fixe de bureau, les titres, le panneau conversationnel centré,
  l'accent violet et le découpage liste/détail constituent de bonnes références.
- Une demande fictive « Data Engineer à Berlin » produit encore la proposition
  fixe « ML Engineer, Research Engineer ». C'est une simulation, pas une extraction.
- Les candidatures, tâches et indicateurs sont des données de démonstration ; les
  actions modifient seulement des tableaux JavaScript. Aucune persistance serveur
  ou intégration au dépôt n'a été identifiée dans le fichier.
- Le Kanban illustre quatre colonnes ; il ne définit pas le cycle métier complet.
  La déduplication société/titre du prototype ne convient pas à l'identité des offres.
- Les lignes d'offres sont des `div` cliquables sans rôle ni accès Tab
  (`tabIndex = -1`). Le thème sombre, la navigation clavier complète et les états
  chargement/erreur restent à concevoir. Leur absence n'est pas corrigée dans la référence.
- Aucun chargement de ressource externe n'a été observé. La consultation locale
  a produit une erreur 404 pour `favicon.ico`, sans erreur applicative observée.

Le fichier conserve son code inline de démonstration. Ne pas importer ses handlers,
statistiques, `innerHTML`, données fictives ou propositions fixes dans l'application.
En particulier, les actions « Préparation » et « Ajouter au suivi » illustrent des
intentions de parcours, pas des services déjà disponibles.

La revue et les décisions proposées sont dans
[la réorientation produit](../PRODUCT-REORIENTATION.md) et
[l'ADR frontend](../adr/0001-career-workspace-frontend.md).
