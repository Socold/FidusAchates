# Signaux de frappe et de pointeur mesurés sur deux corpus publics

*Étude du 21 octobre 2026, rédigée le 28 décembre 2026. [Données et code](../results/2026-10-21-public-corpora/README.md). Non relu par des pairs.*

## Résumé

### Question

Une fois le texte et les codes de touches supprimés, dans quelle mesure la frappe et les mouvements du pointeur séparent-ils encore les personnes, sur des données que chacun peut télécharger ?

### Méthode

Le code du moteur est exécuté sur le corpus de frappe CMU (51 personnes, un mot de passe), avec le protocole publié, et sur le corpus de souris Balabit (10 personnes, 816 sessions de test étiquetées). Les intervalles sont des bootstraps à 95 % sur les personnes. Aucun paramètre n'est réglé sur les données de test.

### Résultats

- Le détecteur de référence donne un taux d'erreur égal (EER) de 0,096 (0,078 à 0,116), la valeur publiée : la chaîne de mesure est valide.
- Le modèle de frappe donne 0,115 avec les vraies paires de touches, et 0,129 (0,105 à 0,153) avec des classes à partir desquelles le texte ne peut pas être reconstitué.
- Le modèle de pointeur est faible : 0,377 par segment, 0,286 (0,191 à 0,379) par session. Deux utilisateurs sur dix sont au niveau du hasard.
- Un défaut dans l'appariement des appuis et des relâchements coûtait 9 points d'EER.

![Taux d'erreur égal moyen et intervalle à 95 % de chaque détecteur, sur CMU et Balabit](../figures/fr/eer-intervals.svg)

*Figure 1. Taux d'erreur égal moyen de chaque détecteur, avec les intervalles à 95 % sur les personnes.*

### Conclusion

Supprimer le contenu coûte peu sur la frappe. Le modèle de pointeur doit décrire la forme des mouvements.

### Limites

Un mot de passe tapé 400 fois n'est pas du texte libre. Les sessions Balabit passent par un bureau à distance, et seule la moitié de ses étiquettes est publique.

## 1. Frappe

Le protocole est celui de Killourhy et Maxion [1] : pour chacune des 51 personnes, 200 répétitions pour l'apprentissage, les 200 suivantes comme authentiques, et 5 répétitions de chacune des 50 autres comme imposteurs.

| Détecteur et représentation | Variables | EER moyen | Écart-type |
|---|---|---|---|
| Manhattan normalisée, toutes les durées | 31 | 0,0960 | 0,069 |
| Publié [1] | 31 | 0,096 | 0,069 |
| Manhattan normalisée, appuis et paires classées | 20 | 0,0941 | 0,074 |
| Manhattan normalisée, moyennes par classe | 10 | 0,1223 | 0,083 |
| Expert de frappe, classes de digraphes | | 0,1287 | 0,088 |
| Expert de frappe, vrais digraphes | | 0,1152 | 0,079 |

Le moteur ne voit jamais quelles touches sont pressées, seulement une classe biomécanique de la paire : même doigt, mains alternées, changement de rangée. Au sein de l'expert, les vraies paires gagnent 1,4 point. C'est modéré, et l'essentiel de l'écart avec le détecteur de référence vient du regroupement des durées d'appui.

Les erreurs vont de 0,009 à 0,325 selon la personne, sur le même mot de passe.

![EER de chacun des 51 sujets de CMU, triés](../figures/fr/cmu-subjects.svg)

*Figure 2. Erreur du détecteur de Manhattan normalisée pour chacune des 51 personnes.*

## 2. Un défaut trouvé par comparaison

L'expert associait le relâchement d'une touche au dernier appui de la même classe. Quand une lettre est enfoncée avant que la précédente soit relâchée, le premier appui était écrasé et deux durées étaient fausses. Cela concerne 53,5 % des répétitions de CMU.

| Expert de frappe | Avant | Après |
|---|---|---|
| Classes de digraphes | 0,2185 | 0,1287 |
| Vrais digraphes | 0,1968 | 0,1152 |

Les tests synthétiques ne l'avaient pas montré. La comparaison avec une valeur publiée l'a fait.

## 3. Pointeur

Le gabarit de chaque utilisateur est ajusté sur ses sessions d'apprentissage. Quatre signaux sont utilisés : vitesse, pause avant un clic, durée d'un clic, intervalle entre les crans de molette.

| EER moyen sur 10 utilisateurs | 1 segment | 5 segments | Session |
|---|---|---|---|
| Modèle élargi du propriétaire comme référence | 0,377 | 0,310 | 0,286 |
| Autres utilisateurs comme référence | 0,379 | 0,311 | 0,289 |

Accumuler les preuves aide, sans rattraper les utilisateurs les plus faibles. Construire la référence à partir des autres utilisateurs ne change rien ici, ce qui désigne les signaux eux-mêmes. Aucun ne décrit la forme, la courbure ou l'accélération des mouvements, sur lesquelles reposent les détecteurs publiés [2].

## 4. Conséquences pour le projet

- Les classes de digraphes restent le choix par défaut : elles coûtent peu et ne portent aucun contenu.
- La frappe porte la décision d'identité. Le pointeur ne doit pas décider seul.
- La forme des mouvements est la première piste parmi les nouveaux signaux de pointeur.

## 5. Limites

CMU couvre 9 paires de touches dans 6 classes, une petite partie des classes possibles. Les mouvements de Balabit sont regroupés par le bureau à distance et exprimés en pixels : les vitesses ne sont pas comparables à un enregistrement local. Ses imposteurs sont des données d'autres utilisateurs placées dans le dossier de chacun. Aucun taux d'alarme n'est donné, car fixer un seuil sur les sessions de test reviendrait à régler le système sur les données de test.

## Références

1. K. S. Killourhy et R. A. Maxion, *Comparing Anomaly-Detection Algorithms for Keystroke Dynamics*, DSN 2009, pp. 125-134, [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
2. Li, Devlen et Hou, 2026, [arXiv:2611.23859](https://arxiv.org/abs/2611.23859).
3. Balabit Mouse Dynamics Challenge jeu de données: [github.com/balabit/Mouse-Dynamics-Challenge](https://github.com/balabit/Mouse-Dynamics-Challenge).
