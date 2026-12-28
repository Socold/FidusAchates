# Pourquoi un invité utilisant la même souris n'a jamais été signalé

*14 novembre 2026, révisé le 28 décembre 2026. [Données et code](../results/2026-11-14-mouse-vouching/README.md). Non relu par des pairs.*

## Résumé

### Question

Dans un pilote à un seul participant, un invité consentant a utilisé la souris du propriétaire sans jamais déclencher d'alarme. Pourquoi ?

### Méthode

La preuve attribuée à l'invité est décomposée signal par signal, et un plafond sur la preuve favorable varie de l'absence de plafond à 0 dB. Il est contrôlé en rejouant les traces du pilote avec des imposteurs simulés, puis sur le corpus Balabit (10 personnes).

### Résultats

- Quand aucune autre personne n'est enregistrée, le moteur compare son utilisateur à une copie élargie du modèle de ce même utilisateur. Toute main ordinaire ressemble alors au propriétaire.
- Plafonner cette preuve à 1 dB fait déclencher une alarme à l'invité dans 3 sessions sur 6 (IC à 95 % de 12 à 88 %), la première après 46 s.
- Les fausses alarmes doublent, et la reconnaissance du propriétaire prend 34 s au lieu de 14.
- Sur Balabit, le même plafond dégrade l'EER de session de 0,29 à 0,39.

![Fausses alarmes, imposteurs simulés détectés et sessions de l'invité avec alarme, pour chaque plafond](../figures/fr/vouch-cap.svg)

*Figure 1. Effet du plafond sur les fausses alarmes, sur les imposteurs simulés et sur l'invité.*

### Conclusion

Sans données sur d'autres personnes, le moteur ne peut pas distinguer un inconnu du propriétaire. Le plafond est provisoire. Le remède est une référence construite à partir de plusieurs personnes sur le même matériel.

### Limites

Un invité, une session, un usage, et un plafond choisi sur cette session. Les imposteurs simulés sont des copies déformées d'une seule personne, pas d'autres personnes.

## 1. Observation

Un invité a utilisé la machine de test avec son consentement, en mode invité, avec la souris et la molette seulement : quatorze minutes d'activité. Le moteur n'a déclenché aucune alarme, et sa preuve penchait nettement du côté du propriétaire. Sur la seule vitesse du pointeur, l'invité obtenait environ -60 dB par segment, plus près du modèle du propriétaire que les données du propriétaire lui-même mises de côté (environ -51 dB).

## 2. Cause

Sans données d'invités, l'expert de pointeur ne sait pas à quoi ressemblent les autres personnes. Il compare chaque observation au modèle du propriétaire et à une référence « large » : la même distribution, centrée sur la médiane du propriétaire, trois fois plus dispersée. Toute personne qui déplace la même souris sur le même écran produit des vitesses, des pauses et des durées de clic proches du milieu de cette distribution, et près du milieu le modèle étroit l'emporte toujours sur le large. Toute main ordinaire apporte donc une preuve en faveur du propriétaire. L'expert de frappe est construit de la même façon ; il n'a pas pu être testé ici, car l'invité n'a pas tapé.

Le seul signal de pointeur qui allait dans l'autre sens était l'intervalle de molette, positif pour l'invité et fortement négatif pour le propriétaire.

## 3. Intervention

Un signal comparé à la référence large peut toujours accuser sans limite, mais il ne peut confirmer que jusqu'à un plafond, par signal et par segment. Avec une vraie référence de population, rien ne change. Le plafond s'applique à l'expert de pointeur et aux habitudes de pointage.

À 1 dB, la valeur retenue, l'invité déclenche une alarme dans 3 sessions rejouées sur 6, la première après 46 secondes, et la part des imposteurs simulés détectés passe de 15 % à 37 %. Les fausses alarmes du propriétaire doublent (de 1,24 à 2,48 par heure), et le propriétaire est reconnu dans 87 % des sessions au lieu de toutes, en 34 secondes au lieu de 14, car la souris ne peut plus confirmer à elle seule.

## 4. Contrôle externe

Sur Balabit (10 personnes, souris seule), le même plafond aggrave les choses : l'EER de session passe de 0,29 à 0,39. Les imposteurs y sont d'autres personnes, sur d'autres machines, à travers RDP, et le pointeur d'un utilisateur authentique est plus proche de son propre modèle que de celui de tout autre. La confirmation forte portait la séparation, et le plafond la supprime.

Les deux résultats décrivent deux menaces différentes. Quand l'intrus utilise la souris du propriétaire, une confirmation tirée d'une référence sans information est un angle mort ; quand la comparaison se fait entre machines, elle constitue l'essentiel du signal. FidusAchates traite le premier cas, c'est pourquoi le plafond est actif par défaut. Il est provisoire : le remède est une référence de population construite à partir de plusieurs personnes enregistrées sur le même matériel.

## 5. Limites

Un invité, une session, un usage, et un plafond choisi sur cette session. Rien ici ne dit ce qu'il en serait d'une deuxième personne. Les imposteurs simulés sont des copies déformées des données du propriétaire, pas d'autres personnes.

## 6. Suite des travaux

- Plusieurs invités, avec la frappe en plus du pointage.
- La même question pour la référence de repli de la frappe.
- Une référence de repli calibrée au lieu d'un plafond : une référence dont la preuve attendue, pour une autre personne typique sur le même matériel, est nulle, si une telle chose peut être estimée sans autres personnes.

## Références

1. Balabit Mouse Dynamics Challenge jeu de données: [github.com/balabit/Mouse-Dynamics-Challenge](https://github.com/balabit/Mouse-Dynamics-Challenge).
2. S. Eberz, K. B. Rasmussen, V. Lenders et I. Martinovic, *Evaluating Behavioral Biometrics for Continuous Authentication*, ASIA CCS 2017, pp. 386-399, [doi:10.1145/3052973.3053032](https://doi.org/10.1145/3052973.3053032).
3. C. J. Clopper et E. S. Pearson, *The Use of Confidence or Fiducial Limits Illustrated in the Case of the Binomial*, Biometrika 26(4), 1934, pp. 404-413, [doi:10.1093/biomet/26.4.404](https://doi.org/10.1093/biomet/26.4.404).
