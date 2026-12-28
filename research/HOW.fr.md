# Comment cette recherche est menée

FidusAchates est un projet de recherche indépendant. Cette page explique d'où viennent les résultats, comment ils sont vérifiés et ce qu'il est permis d'en faire.

## Données

Les taux d'erreur sont mesurés sur des corpus publics. Les premières études utilisent CMU pour la frappe (51 personnes) et Balabit pour le pointeur (10 personnes). Depuis décembre 2026, Aalto, neuroQWERTY et Tappy s'y ajoutent pour la frappe, et SapiMouse et un corpus de tests en ligne (1 755 personnes) pour le pointeur. Chacun peut les télécharger et refaire le même calcul. Ils ne sont pas copiés ici.

Un pilote à un seul participant sert à mesurer l'usage quotidien, comme le nombre de fausses alarmes. Il décrit un cas et ne s'applique pas à d'autres personnes. Chaque article indique les données qu'il utilise.

## Mesure

Chaque étude part d'une question. Le [protocole d'évaluation](EVALUATION-PROTOCOL.md) (en anglais) fixe les règles : les données d'apprentissage sont séparées des données de test, aucun réglage n'est choisi sur les données de test d'un corpus public, et les imposteurs simulés sont présentés séparément des personnes réelles. Quand une étude s'écarte du protocole, sa section sur les limites l'indique.

Les résultats qui ne fonctionnent pas sont publiés avec les autres.

## Vérification

Le code et les résultats se trouvent dans le [dépôt public](https://github.com/Socold/FidusAchates). Chaque [dossier de résultats](results) donne la commande, les graines aléatoires et les limites de l'étude. Les figures sont tracées à partir de ces fichiers, et un test automatique vérifie qu'elles y correspondent. Le [dictionnaire des données](DATA-DICTIONARY.md) (en anglais) explique les champs.

Les articles n'ont pas été relus par des pairs, et les études n'ont pas été préenregistrées. Pour les deux études sur le transfert et sur ce que révèle un ordinateur, le plan d'analyse a été déposé dans le dépôt avant le premier résultat.

## Données personnelles

La frappe et les mouvements du pointeur sont des données biométriques. Les enregistrements du pilote restent sur une seule machine, chiffrés, et ne sont jamais publiés. Seuls des totaux et des moyennes le sont. Un invité ne participe qu'avec son consentement explicite, donné avant l'enregistrement, et peut faire supprimer la session. Les détails figurent dans le [document sur la vie privée](../docs/05-PRIVACY.md) (en anglais).

## Usage de l'IA

L'IA est utilisée pour la traduction en français et pour la relecture des articles. Depuis 2026, l'IA aide aussi à la rédaction et à la relecture du code, en mode assisté.

## Dates et corrections

Chaque article porte le mois de son étude. Le jour exact figure dans les [fichiers sources](https://github.com/Socold/FidusAchates/tree/main/research/articles). Quand le texte a été rédigé ou révisé plus tard, l'article l'indique. Pour signaler une erreur, ouvrir un [ticket](https://github.com/Socold/FidusAchates/issues). Une correction qui change un résultat est mentionnée dans l'article.

## Licence

Les textes, les figures et les résultats publiés sont sous licence [Creative Commons BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.fr). Ils peuvent être cités, partagés, traduits et adaptés pour la recherche et l'enseignement, à trois conditions : nommer l'auteur et renvoyer à la source, n'en faire aucun usage commercial, et partager les versions adaptées sous la même licence.

Le code est sous licence [PolyForm Noncommercial 1.0.0](../LICENSE). Il peut être étudié, exécuté et modifié pour la recherche, mais pas utilisé commercialement.

Pour tout autre usage, faire la demande par le [dépôt](https://github.com/Socold/FidusAchates/issues).
