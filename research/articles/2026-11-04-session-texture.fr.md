# Détecter un rythme de frappe imité au cours d'une session

*4 novembre 2026, révisé le 28 décembre 2026. [Données et code](../results/2026-11-04-session/README.md). Non relu par des pairs.*

## Résumé

### Question

Un rythme imité passe essai par essai. Tient-il encore quand une session entière est examinée ?

### Méthode

Pour chacun des 51 sujets de CMU, un modèle avec la covariance complète entre les 21 durées du mot de passe est comparé à un modèle qui ne contient que les dispersions. La différence, appelée texture, est moyennée sur des fenêtres de 1 à 50 essais, pour cinq faussaires de plus en plus informés.

### Résultats

- Un gabarit habituel contient des centres et des dispersions, pas la façon dont les durées varient ensemble. L'erreur de détection (EER) de son faussaire passe de 0,20 à 0,01 sur 50 essais.
- Un faussaire qui a observé la victime est moins bien détecté : 0,22 après 5 répétitions observées, 0,35 après 50.
- Un faussaire qui détient la covariance complète échappe au test (0,66, pire que le hasard).

![Erreur de détection selon la longueur de la fenêtre, une courbe par faussaire](../figures/fr/texture.svg)

*Figure 1. Erreur de détection selon le nombre d'essais consécutifs, pour chaque faussaire.*

### Conclusion

La texture mérite d'être évaluée à l'échelle de la session. La covariance dont elle a besoin devient alors l'élément le plus précieux à voler : la défense dépend donc du chiffrement du gabarit.

### Limites

Toujours les mêmes onze touches ; la part de texture qui subsiste en texte libre n'est pas mesurée ; les EER sont regroupés sur les victimes et n'ont pas d'intervalle de confiance.

## 1. Texture

Chaque répétition du mot de passe de CMU comprend 21 durées : le temps d'appui de chaque touche, et l'intervalle entre l'appui d'une touche et le suivant. Un gabarit habituel enregistre, pour chaque durée, un centre et une dispersion. Il ne contient pas la façon dont les durées varient ensemble. Une répétition lente l'est presque partout, pas sur trois touches au hasard, et certaines paires sont liées parce que le même doigt ou la même main fait les deux. Un faussaire qui tire chaque durée séparément les obtient toutes justes, mais pas leur variation commune.

Pour chacune des 51 personnes, un modèle avec la covariance complète entre les durées est ajusté à côté d'un modèle qui ne contient que les dispersions. La texture d'un essai mesure combien il est plus vraisemblable sous le premier que sous le second : elle est positive quand l'essai porte les corrélations de la personne. Un second indice suit la façon dont la vitesse globale d'un essai suit celle du précédent, car une vraie séance dérive.

## 2. Résultats

Erreur de détection (EER) entre les répétitions ultérieures de la victime et celles du faussaire, sur des fenêtres d'essais consécutifs. 0,5 équivaut à un tirage à pile ou face.

| Faussaire | 1 essai | 10 essais | 50 essais |
|---|---|---|---|
| Gabarit de centres et de dispersions | 0,20 | 0,05 | 0,01 |
| Dispersions propres de la victime, tirées indépendamment | 0,22 | 0,10 | 0,04 |
| 5 répétitions observées | 0,33 | 0,27 | 0,22 |
| 50 répétitions observées | 0,38 | 0,35 | 0,35 |
| Détient la covariance complète | 0,48 | 0,61 | 0,66 |

La texture du faussaire muni du gabarit est plate, et la moyenne le rend plus net. Rien dans le gabarit ne l'aide : les corrélations n'y sont pas.

Cinq répétitions observées sont trop peu pour estimer 21 corrélations sur 21 : ce faussaire se rabat sur les dispersions et est détecté à 0,22 sur cinquante essais. Cinquante suffisent à retrouver une partie de la structure, et l'erreur monte à 0,35. Une page qui mesure les touches assez longtemps recueille la texture avec le rythme.

Au-dessus de 0,5, l'imitation ressemble davantage au modèle que la victime elle-même quelques jours plus tard : une personne s'éloigne de son propre apprentissage, un échantillon tiré du modèle ne le fait pas. Copier en plus la dérive de vitesse est facile pour un tel faussaire, et l'indice de vitesse seul n'a jamais fait mieux que 0,28 contre qui que ce soit.

## 3. Conséquences pour le projet

- Enregistrer la covariance et évaluer la texture. Cela coûte 21 nombres sur 21 par gabarit et détecte le faussaire muni d'un simple gabarit. Sa place est à côté de l'expert de frappe, comme signal de session, lu sur une fenêtre.
- Cette covariance est alors l'élément le plus précieux à voler. Un gabarit avec corrélations permet de meilleures imitations qu'un gabarit sans : la défense par la texture dépend donc du chiffrement au repos.
- La dérive de vitesse ne justifie pas un signal. Une vraie séance dérive, mais pas assez pour la distinguer de tirages indépendants, et un faussaire la reproduit facilement.
- La provenance reste déterminante face au faussaire le plus fort, qui n'est limité que par la façon dont les durées sont émises.

## 4. Limites

CMU est un seul mot de passe, donc les corrélations portent toujours sur les mêmes onze touches. En texte libre, il faut les regrouper par classe de digraphes, et la part de texture qui résiste à ce regroupement n'est pas mesurée ici. Les fenêtres authentiques sont les deux dernières sessions de CMU, enregistrées des jours après les quatre de l'apprentissage : la dérive d'un jour à l'autre est donc déjà dans les chiffres ; celle de plusieurs mois ne l'est pas. Les EER sont regroupés sur les victimes et n'ont pas d'intervalle de confiance.

## Références

1. K. S. Killourhy et R. A. Maxion, *Comparing Anomaly-Detection Algorithms for Keystroke Dynamics*, DSN 2009, pp. 125-134, [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
2. D. Stefan, X. Shu et D. Yao, *Robustness of Keystroke-Dynamics Based Biometrics against Synthetic Forgeries*, Computers & Security 31(1), 2012, pp. 109-121, [doi:10.1016/j.cose.2011.10.001](https://doi.org/10.1016/j.cose.2011.10.001).
