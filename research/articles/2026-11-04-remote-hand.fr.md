# Détecter une prise en main à distance d'après le rythme des touches

*4 novembre 2026, révisé le 28 décembre 2026. Données et code : [research/results/2026-11-04-input-paths](../results/2026-11-04-input-paths/README.md), section 3. Non relu par des pairs.*

## Résumé

### Question

Un enregistreur placé sur la machine cible peut-il distinguer un opérateur distant d'un opérateur local, d'après le seul rythme des touches et sans apprentissage ?

### Méthode

La transmission par bureau à distance est simulée sur le corpus CMU (51 personnes) : trames de 16 ms, paquets ordonnés, délai log-normal, pour un réseau local, un réseau étendu et un chemin lointain. La statistique est la part des événements clavier arrivant à moins de 1 ms du précédent.

### Résultats

- Un paquet en retard retient le suivant : des touches distinctes arrivent donc ensemble. La frappe locale ne le fait presque jamais.
- Sur un chemin lointain, cette part détecte le relais avec un taux d'erreur égal (EER) de 0,035 sur 11 touches et de 0,001 sur 55.
- Sur un réseau étendu, il faut 55 touches pour atteindre 0,08. Sur un réseau local, le même nombre donne 0,11.
- Le relais ne masque la personne qu'à un observateur qui l'ignore : 9 % d'identification au départ, 63 % une fois le chemin connu et 220 touches moyennées.

![Erreur de deux détecteurs d'un relais distant, sur 11 et 55 touches, pour trois chemins réseau](../figures/fr/remote-hop.svg)

*Figure 1. Erreur de détection de deux statistiques sur trois chemins réseau.*

### Conclusion

Les rafales sont un premier signal peu coûteux de session distante, plus net pour un opérateur éloigné. Il faut les combiner avec ce que le bureau sait lui-même des sessions ouvertes.

### Limites

Un modèle de réseau, pas des liaisons mesurées ; une frappe lente de texte imposé ; un opérateur qui lisse la transmission efface les rafales, ce qui est mesuré dans un autre article.

## 1. Modèle

La personne tape sur sa propre machine. Le client de bureau à distance regroupe les événements en trames de 16 ms et envoie un paquet par trame. Chaque paquet traverse le réseau avec un délai aléatoire (log-normal ; réseau local 2 ± 1 ms, étendu 40 ± 10 ms, lointain 150 ± 40 ms), les paquets arrivent dans l'ordre, et le serveur injecte les événements d'un paquet l'un après l'autre, à 0,05 ms d'écart. C'est à peu près ce que fait un injecteur X11 ou `uinput`. Les données sont celles de CMU : 51 personnes, un mot de passe, 400 répétitions chacune.

## 2. Détecter le relais

L'indice n'est pas la latence elle-même, que l'enregistreur ne peut pas voir, mais ses variations. Quand un paquet est en retard, le suivant ne peut pas le dépasser : des événements séparés au départ arrivent à moins d'une milliseconde l'un de l'autre.

| Chemin | Retard moyen | Part d'événements quasi simultanés, EER sur 1 / 5 répétitions | Dispersion des appuis, 5 répétitions | Face au gabarit du propriétaire, 1 répétition |
|---|---|---|---|---|
| Réseau local | 11 ms | 0,29 / 0,11 | 0,47 | 0,44 |
| Réseau étendu | 49 ms | 0,24 / 0,08 | 0,33 | 0,31 |
| Lointain | 162 ms | 0,035 / 0,001 | 0,014 | 0,058 |

Sur un long chemin, une seule répétition suffit, et cinq séparent presque parfaitement. Sur un réseau local, le relais est presque transparent, comme attendu. Sur un bon réseau étendu, 55 touches donnent déjà 0,08.

## 3. Effet sur l'identité

Le relais masque un peu la personne, et seulement à un observateur qui en ignore l'existence. Avec un gabarit propre pris localement, un relais lointain fait passer l'identification de 48 % à 9 % sur une répétition, car les variations brouillent les appuis comme le fait kloak. Un observateur qui connaît le chemin et moyenne 20 répétitions revient à 63 %. Comme pour kloak, la variation du réseau est un bruit de moyenne nulle ajouté à un rythme stable.

## 4. Conséquences pour le projet

Le signal de session distante peut utiliser la part d'événements quasi simultanés comme première statistique : elle ne demande aucun apprentissage, coûte peu et est la plus nette pour un opérateur éloigné. Deux réserves s'appliquent. Sous Wayland, la saisie du bureau à distance n'atteint jamais `evdev` : les bons signaux y sont ceux de l'environnement de bureau, une activité sans saisie ou une session distante ouverte. Et un opérateur qui lisse la transmission efface les rafales ; ce cas est mesuré dans [un autre article](2026-11-04-delivery.fr.md).

## 5. Limites

Un flux ordonné unique avec des délais indépendants par paquet est une simplification : les systèmes réels retransmettent, regroupent les mouvements et ont leurs propres horloges. CMU est une frappe lente de texte imposé, avec environ un événement par paquet ; une frappe plus rapide en regroupe davantage et rend les rafales plus fréquentes, donc ces chiffres sont prudents.

## Références

1. K. S. Killourhy et R. A. Maxion, *Comparing Anomaly-Detection Algorithms for Keystroke Dynamics*, DSN 2009, pp. 125-134, [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
