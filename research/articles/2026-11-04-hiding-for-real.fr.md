# Coût et visibilité du masquage d'un rythme de frappe

*4 novembre 2026, révisé le 28 décembre 2026. Fait suite à [kloak masque-t-il un rythme de frappe ?](2026-11-04-kloak.fr.md) [Données et code](../results/2026-11-04-input-paths/README.md). Non relu par des pairs.*

## Résumé

### Question

Un délai aléatoire laisse le rythme en place. Que coûte une séparation complète entre la sortie et la personne qui tape, et cette protection se voit-elle ?

### Méthode

Deux tampons qui redatent les touches sont simulés sur le corpus CMU (51 personnes) : une horloge fixe, et le rythme d'un autre sujet. Un tampon ne peut pas libérer une touche avant qu'elle soit tapée. L'identification est mesurée pour un observateur qui connaît le tampon et fait la moyenne d'au plus 20 répétitions.

### Résultats

- Les tampons résistent à la moyenne : 24 % d'identification après 220 touches avec une horloge de 150 ms, 14 % avec un donneur médian.
- Il reste une fuite : chaque touche tapée plus lentement que prévu porte son propre intervalle.
- Le niveau du hasard n'est atteint qu'avec un calendrier plus lent que presque tous les intervalles, soit 1,4 s de retard moyen.
- La protection est visible : une horloge fixe est détectée sans erreur, kloak à 100 ms avec un taux d'erreur égal (EER) de 0,047.

![Identification après 20 répétitions selon le retard moyen de chaque défense](../figures/fr/buffers.svg)

*Figure 1. Part des personnes identifiées après 220 frappes selon le retard moyen de chaque défense.*

### Conclusion

Masquer un rythme demande de la latence. C'est acceptable pour un texte rédigé hors ligne, pas pour une frappe en direct. Pour un vérificateur, une saisie redatée mérite son propre indice, distinct de l'automatisation.

### Limites

Un seul mot de passe fixe, donc une fuite qui dépend de la vitesse à laquelle il est tapé ; un seul donneur par calendrier ; des détecteurs simples, qui donnent une visibilité minimale.

## 1. Peut-on voir l'usage de kloak ?

L'observateur n'a pas besoin de savoir qui tape. kloak ajoute à chaque appui un bruit triangulaire d'écart-type D / sqrt(6), alors que les appuis humains varient peu (29 ms de dispersion entre répétitions sur CMU) : la dispersion des durées d'appui le trahit. À 100 ms, l'écart-type des appuis dans une répétition de 11 touches sépare kloak de son absence avec un EER de 0,11, et cinq répétitions (55 touches) l'amènent à 0,047. La part des appuis inférieurs à 30 ms fonctionne aussi, un peu moins bien. Un observateur qui détient déjà un gabarit propre de la personne obtient 0,09 sur une seule répétition, d'après la distance à ce gabarit.

À 25 ms, la détection est proche du hasard (0,42 à 0,48), mais c'est aussi le réglage qui ne masque plus rien dès que quelques répétitions sont moyennées. Un kloak assez fort pour brouiller un échantillon est visible ; un kloak assez faible pour passer inaperçu ne protège pas.

Le canal d'attribution du moteur ne classe pas kloak comme une automatisation (0 % des répétitions) : il cherche une régularité de métronome, et kloak produit l'inverse. C'est le résultat souhaité pour un outil de protection de la vie privée, et cela montre qu'un test « humain ou machine » n'est pas un test « redaté ou non ».

## 2. Redater avec un tampon

Un tampon retient les touches et les libère selon son propre calendrier. Une contrainte physique détermine tout : il ne peut pas libérer une touche avant qu'elle soit tapée. Si l'intervalle de la personne est plus court que prévu, la touche attend ; s'il est plus long, la touche part quand elle est tapée, et cet intervalle apparaît dans la sortie.

Deux calendriers sont testés. Une horloge fixe libère une touche toutes les P ms, chacune maintenue 90 ms. Un rythme de donneur copie les intervalles et les appuis d'une répétition aléatoire d'un autre sujet, soit le sujet de vitesse médiane du corpus, soit le plus lent.

| Chemin | Retard moyen | Touches laissant voir le vrai intervalle | Identification, k = 1 / 20 | Classé automatisation |
|---|---|---|---|---|
| Aucun | 0 | | 48 % / 75 % | 0 % |
| kloak 100 ms | 53 ms | | 22 % / 68 % | 0 % |
| Horloge, 150 ms | 29 ms | 55 % | 13 % / 24 % | 6 % |
| Horloge, 400 ms | 0,84 s | 5 % | 3,5 % / 8,6 % | 82 % |
| Donneur médian | 0,19 s | 38 % | 7 % / 14 % | 0 % |
| Donneur le plus lent | 1,4 s | 3 % | 2,0 % / 1,4 % | 0 % |

(Identification parmi 51 sujets, le hasard donne 2 %, par un observateur qui connaît le tampon et moyenne k répétitions.)

L'horloge de 150 ms maintient l'identification à 24 % après 20 répétitions, là où kloak la laisse remonter à 68 %. La moyenne n'aide plus guère, car la sortie n'est pas le rythme plus un bruit : c'est surtout le calendrier.

Chaque touche tapée plus lentement que prévu porte l'intervalle de la personne. Avec le donneur médian, 38 % des paires de touches fuient, assez pour maintenir l'identification à 14 %, sept fois le hasard. Seul un calendrier plus lent que presque toute la frappe supprime la fuite : le donneur le plus lent ramène l'identification au hasard, avec un retard moyen de 1,4 seconde par touche, et jusqu'à 13 secondes.

Une horloge fixe donne des appuis constants, qu'aucun humain ne produit : la séparation est parfaite. Le moteur classe l'horloge de 400 ms comme automatisation dans 82 % des cas, par le même indice de régularité. Les calendriers de donneurs passent pour humains, mais toutes les personnes derrière un même donneur partagent son rythme, et ce rythme se distingue de l'ensemble (EER de 0,05 à 0,07 sur 5 répétitions).

## 3. Discussion

- Le délai aléatoire ne convient pas au-delà d'un mot de passe : il est détectable aux réglages où il est utile, et la moyenne l'annule.
- Séparer la sortie de la personne fonctionne, avec une latence fixée par les intervalles les plus lents à couvrir. Pour un message rédigé hors ligne et envoyé en un bloc, ce coût est acceptable ; pour une frappe en direct, il ne l'est pas. Écrire ailleurs puis coller est le cas extrême du tampon : une seule libération, aucun rythme, et le collage comme seul indice.
- Un rythme partagé demande une grande population d'utilisateurs parmi laquelle se fondre, et un modèle génératif plutôt que les enregistrements d'un donneur.

## 4. Conséquences pour le projet

FidusAchates pose la question inverse : est-ce encore la même personne, et est-ce encore un humain ? Deux enseignements suivent. D'abord, une saisie redatée mérite son propre indice, distinct d'une saisie automatisée : la distance au gabarit du propriétaire détecte kloak à 100 ms sur une répétition (EER de 0,09), surtout par les durées d'appui, alors que l'indice de régularité ne le fera jamais. Ensuite, un tampon qui rejoue un autre rythme est le moyen classique de tromper une vérification comportementale, et il paraît humain par construction ; ce qui le trahit est la structure des retards (touches retenues, puis libérées selon un calendrier sans rapport avec celui du propriétaire).

## 5. Limites

Un seul mot de passe fixe tapé 400 fois : la part de fuite dépend de la vitesse à laquelle il est tapé ; le texte libre est plus rapide en moyenne, ce qui favorise les tampons. Le donneur correspond aux enregistrements d'un sujet réel. Les détecteurs sont volontairement simples ; de meilleurs détecteurs ne feraient qu'augmenter la visibilité.

## Références

1. K. S. Killourhy et R. A. Maxion, *Comparing Anomaly-Detection Algorithms for Keystroke Dynamics*, DSN 2009, pp. 125-134, [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
2. J. V. Monaco et C. C. Tappert, *Obfuscating Keystroke Time Intervals to Avoid Identification and Impersonation*, 2016, [arXiv:1609.07612](https://arxiv.org/abs/1609.07612).
3. kloak, code source : [github.com/vmonaco/kloak](https://github.com/vmonaco/kloak), [github.com/Whonix/kloak](https://github.com/Whonix/kloak).
