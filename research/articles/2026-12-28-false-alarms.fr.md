# Causes et réduction des fausses alarmes

*28 décembre 2026. [Données et code](../results/2026-12-28-false-alarms/README.md). Non relu par des pairs.*

## Résumé

### Question

Qu'est-ce qui déclenchait les fausses alarmes du pilote, et que coûte leur suppression ?

### Méthode

Dix jours d'un pilote à un seul participant (79 heures d'horloge avec activité) sont rejoués, chaque jour étant jugé par un modèle qui ne l'a pas vu. Les imposteurs sont les données du participant déformées de 10 à 40 %. Les mêmes réglages sont appliqués à Balabit, avec dix personnes réelles.

### Résultats

- Un signal pouvait accuser sans limite, jusqu'à 120 dB dans une fenêtre pour une alarme à 25. Sur 79 alarmes, 68 sont survenues sans une seule touche tapée.
- Limiter chaque signal à 10 dB contre le propriétaire et à 1 dB en sa faveur, avec une alarme à 35 dB, fait passer un modèle récent de 4,2 à 0,6 alarme par 8 heures (IC à 95 % de 0,2 à 1,3), et la détection de 32 à 27 %.
- Sur Balabit, les alarmes passent de 31,1 à 1,9 par 8 heures actives, et la détection de 58 à 35 %.

![Part des séquences d'imposteurs détectées selon les fausses alarmes par 8 heures, pour chaque seuil](../figures/fr/false-alarms.svg)

*Figure 1. Part des séquences d'imposteurs détectées selon les fausses alarmes par 8 heures, pour chaque seuil d'alarme.*

### Conclusion

Une somme de log-rapports de vraisemblance dépend des queues de chaque modèle, là où il est le moins exact. Limiter chaque terme réduit davantage les fausses alarmes que relever le seuil.

### Limites

Les limites et le seuil ont été choisis sur les jours présentés. Six alarmes forment un petit effectif. Les imposteurs simulés ne sont pas d'autres personnes. Rejoué avec le reste de la dernière journée, le taux monte à 1,7 (section 6).

## 1. Observation

Dans sa version déployée, le détecteur a déclenché 8,0 alarmes par 8 heures, 79 en 79 heures, avec un modèle enregistré et une référence construite à partir d'un seul invité. Le rejeu retrouve le taux du journal réel, ce qui permet d'étudier les causes.

## 2. Causes

| Cause | Éléments |
|---|---|
| Un signal pouvait accuser sans limite | 68 alarmes sur 79 sans une touche tapée, 19 en une seule fenêtre ; la vitesse du pointeur et le rythme de la molette en apportent presque la totalité |
| Un seul invité servait de référence | Sans lui, 3,7 alarmes par 8 heures au lieu de 8,0 |
| Le modèle utilisé était ancien | Avec les corrections, 1,7 avec le modèle enregistré, 0,6 avec un modèle récent |

## 3. Correction

Dans la version déployée, 61 imposteurs simulés sur 116 étaient détectés (53 %). Avec un modèle récent et sans la référence tirée de l'invité :

| Modèle récent, sans référence de l'invité | Fausses alarmes par 8 h | Imposteurs simulés détectés (IC à 95 %) |
|---|---|---|
| Sans limite, 25 dB | 4,15 | 37 sur 116 (24 à 41 %) |
| Deux limites, 25 dB | 1,62 | 43 sur 116 (29 à 46 %) |
| Deux limites, 30 dB | 1,11 | 38 sur 116 (25 à 42 %) |
| Deux limites, 35 dB, retenu | 0,61 | 31 sur 116 (20 à 35 %) |
| Deux limites, 40 dB | 0,41 | 25 sur 116 (15 à 30 %) |

Au même seuil de 25 dB, les limites seules divisent les alarmes par plus de deux sans réduire la détection. Le seuil échange ensuite l'un contre l'autre. Limiter seulement ce qui accuse, sans limiter ce qui confirme, donne les mêmes 0,61 alarme mais ne détecte que 8 imposteurs sur 116 : la preuve favorable doit être limitée aussi.

## 4. Contrôle externe

Sur Balabit, le réglage retenu dans le pilote est appliqué sans modification. Les alarmes passent de 31,1 à 1,9 par 8 heures actives, soit de 66 à 4 alarmes en 17 heures. La part des séquences détectées passe de 58 à 35 %. Le sens est le même avec des personnes réelles ; la perte de détection est plus forte.

## 5. Discussion

La limite sur ce qui accuse est proche des statistiques robustes : aucune observation ne peut peser plus qu'une quantité fixée. Elle a un coût, car un signal vraiment décisif est limité lui aussi. Ce coût est accepté ici parce que les fausses alarmes sont certaines et fréquentes, alors que les modèles ne sont pas assez fiables pour mériter une confiance sans limite.

L'objectif du projet est de moins d'une alarme par 8 heures. Il est atteint sur ces jours, pas démontré : l'intervalle monte jusqu'à 1,3. Une confirmation demande de nouveaux jours, un réglage figé à l'avance et une étiquette sur chaque alarme.

## 6. Suite : le résultat n'a pas tenu sur le reste de la journée

Le soir même, le reste de la journée a été ajouté et tout a été rejoué : 17 alarmes en 82 heures d'horloge, soit 1,7 par 8 heures, dont 14 sur cette seule journée. L'objectif de moins d'une n'est donc pas atteint ([données](../results/2026-12-28-calibration/README.md)).

Deux causes ont été trouvées. Un bouton de souris était programmé pour envoyer un raccourci par un clavier virtuel, avec des touches tenues 0 ms : le moteur y voyait une autre main. Ces entrées sont désormais écartées, ce qui donne 1,2 par 8 heures. L'autre cause demeure : un signal peut accuser de 10 dB mais confirmer de 1 dB seulement, si bien qu'un geste normal mais moins fréquent, comme un défilement lent, s'accumule contre le propriétaire. Environ un tiers des fenêtres avec défilement étaient dans ce cas.

Donner moins de poids aux signaux qui accusent leur propriétaire a été testé. Il reste 1 alarme, mais seuls 9 imposteurs simulés sur 140 sont détectés au lieu de 44. À nombre d'alarmes proche, le résultat n'est pas meilleur : ce remède n'est pas retenu.

## 7. Limites

Un seul participant. Les limites et le seuil ont été choisis sur les jours où ils sont mesurés. Les intervalles sur la détection traitent les séquences comme indépendantes, ce qu'elles ne sont pas entièrement. Les imposteurs simulés sont des déformations d'une seule personne et mesurent une sensibilité, pas la détection d'autrui.

## Références

1. E. S. Page, *Continuous Inspection Schemes*, Biometrika 41(1-2), 1954, pp. 100-115, [doi:10.1093/biomet/41.1-2.100](https://doi.org/10.1093/biomet/41.1-2.100).
2. G. V. Moustakides, *Optimal Stopping Times for Detecting Changes in Distributions*, Annals of Statistics 14(4), 1986, pp. 1379-1387, [doi:10.1214/aos/1176350164](https://doi.org/10.1214/aos/1176350164).
3. E. B. Wilson, *Probable Inference, the Law of Succession, and Statistical Inference*, JASA 22(158), 1927, pp. 209-212, [doi:10.1080/01621459.1927.10502953](https://doi.org/10.1080/01621459.1927.10502953).
