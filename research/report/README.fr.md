# Authentification continue par la frappe et les mouvements du pointeur : résultats et limites

*28 décembre 2026. Données et code : [research/results](../results), [lab](../../lab). Méthode : [protocole d'évaluation](../EVALUATION-PROTOCOL.md). Non relu par des pairs.*

## Résumé

### Question

Un ordinateur peut-il constater seul, sans lire de contenu, que son utilisateur habituel a été remplacé, et jusqu'où peut-on se fier à la réponse ?

### Méthode

Les preuves tirées de la frappe et du pointeur sont additionnées sous forme de log-rapports de vraisemblance et suivies par un test séquentiel. Les taux d'erreur viennent de deux corpus publics, CMU (51 personnes, frappe) et Balabit (10 personnes, pointeur), avec des intervalles bootstrap sur les personnes. La gêne est mesurée dans un pilote à un seul participant (n = 1, 79 heures d'activité).

### Résultats

- La frappe sépare les personnes aussi bien que l'indique la littérature : taux d'erreur égal (EER) de 0,096 (IC à 95 % de 0,078 à 0,116). Le pointeur le fait mal : 0,286 (0,191 à 0,379).
- Un rythme de frappe est un moyen d'accès : un faussaire est accepté dans 79 % des cas après avoir observé 55 frappes.
- Limiter ce qu'un signal peut dire divise les fausses alarmes par sept dans le pilote, et fait passer la part des imposteurs détectés de 32 à 27 %.
- Les habitudes après un déverrouillage ne sont pas démontrées (EER de 0,36).

![Taux d'erreur égal moyen et intervalle à 95 % de chaque détecteur, sur CMU et Balabit](../figures/fr/eer-intervals.svg)

*Figure 1. Taux d'erreur égal moyen de chaque détecteur, avec les intervalles à 95 % sur les personnes.*

### Conclusion

La frappe porte des preuves utilisables sans contenu. Le modèle de pointeur est faible, et un système qui ne connaît que son propriétaire ne peut pas reconnaître un inconnu. Le prochain gain viendra d'autres personnes enregistrées sur le même matériel, pas de signaux supplémentaires.

### Limites

Aucun imposteur indépendant n'a été mesuré sur la machine du pilote. Les seuils ont été choisis sur les jours où ils sont présentés. CMU est un seul mot de passe.

## 1. Introduction

Un mot de passe ou une empreinte digitale vérifie une personne une fois. Ce qui se passe ensuite, dans une session laissée ouverte, n'est pas vérifié. L'authentification continue répond à ce manque en observant la façon dont une personne tape et déplace le pointeur [1, 2, 3]. Elle pose deux difficultés : un tel outil pourrait tout lire, et les taux d'erreur publiés décrivent rarement l'usage quotidien.

FidusAchates est un prototype de recherche conçu autour de ces deux points. Il fonctionne sur un seul ordinateur, n'ouvre aucune connexion réseau et supprime les codes de touches et le texte avant tout enregistrement ; la frappe est réduite à des durées entre classes de touches. Ses décisions sont des sommes de preuves lisibles signal par signal. Ce rapport rassemble ce que ses études ont mesuré entre septembre et décembre 2026, y compris ce qui n'a pas fonctionné.

### Questions de recherche

| | Question | Section |
|---|---|---|
| RQ1 | Dans quelle mesure des signaux de frappe et de pointeur sans contenu séparent-ils les personnes ? | 5.1 |
| RQ2 | Quelle est la gêne pour l'utilisateur légitime, et qu'est-ce qui la réduit ? | 5.2 |
| RQ3 | Que se passe-t-il quand aucune autre personne n'a été enregistrée ? | 5.3 |
| RQ4 | Un rythme de frappe résiste-t-il au masquage, à l'imitation et à la transmission à distance ? | 5.4 |
| RQ5 | Les habitudes (ouvrir une session, lire) ajoutent-elles des preuves utilisables ? | 5.5 |

## 2. Travaux existants

Killourhy et Maxion ont comparé quatorze détecteurs sur 51 personnes tapant un même mot de passe, et publié les données et le protocole [1]. Leur détecteur de Manhattan normalisée, avec un EER de 0,096, sert ici de référence. Le texte libre est plus difficile à comparer ; Gunetti et Picardi en ont posé les bases [2]. Une synthèse récente couvre le domaine [4].

Ahmed et Traore ont introduit la dynamique de la souris comme biométrie [3]. Sur les données de Balabit, Li, Devlen et Hou rapportent des EER moyens de 5,21 % et 12,70 % selon le protocole, et jugent un seul échantillon de 125 événements inutilisable à lui seul [5]. Les chiffres de ce rapport en sont loin, avec un modèle bien plus simple.

Le test de Wald décide entre deux hypothèses vraies dès le départ [6]. Ici, le changement survient à un moment inconnu, ce qui est le problème traité par la somme cumulée de Page [7], dont l'optimalité asymptotique a été montrée par Lorden [8], et l'optimalité au sens de Lorden par Moustakides [9].

On sait depuis longtemps que des imitations synthétiques, construites à partir de statistiques de population ou de la victime, affaiblissent la vérification de la frappe [10, 11], et des trajectoires générées échappent aux modèles de pointeur [12]. Dans l'autre sens, des délais aléatoires ont été proposés pour protéger les personnes de l'identification [13].

Eberz et ses collègues ont passé le domaine en revue et montré que des pratiques courantes, comme apprendre sur des données futures ou sur les imposteurs du test, sous-estiment les erreurs [14]. TWOS propose des sessions où une personne prend réellement la place d'une autre [15] ; son accès demande un accord, et il n'est pas utilisé ici.

Les composants utilisés ici sont connus. Ce travail les combine sous des contraintes strictes : local, sans contenu, additif et reproductible à partir de fichiers publiés.

## 3. Système étudié

![Des événements du périphérique à deux sorties distinctes](../figures/fr/pipeline.svg)

*Figure 2. Chaîne de traitement.*

Pour chaque fenêtre d'activité, chaque signal *i* apporte un log-rapport de vraisemblance, exprimé en décibans. E est la somme de ces apports, et S sa valeur cumulée :

```
E = somme de 10 log10( p(x_i | autre personne) / p(x_i | propriétaire) )
S = max(0, S + E), alarme quand S atteint 35 dB
```

Une preuve positive accuse, une preuve négative confirme. Comme E est une somme, la contribution de chaque signal à une alarme se lit directement. Deux limites ont été ajoutées après les mesures de la section 5.2 : un signal ne peut pas accuser de plus de 10 dB par fenêtre, et ne peut pas confirmer de plus de 1 dB quand aucune autre personne n'est disponible pour la comparaison (section 5.3).

Un second canal, l'attribution, recherche une saisie distante ou automatisée à partir de faits structurels (périphériques virtuels, événements quasi simultanés, activité sans saisie). Il ne demande aucun apprentissage et n'est jamais fusionné avec l'identité.

## 4. Matériel et méthode

### 4.1 Données

| Source | Personnes | Contenu | Usage |
|---|---|---|---|
| Corpus de frappe CMU [1] | 51 | Un mot de passe, 400 répétitions chacune | Frappe, masquage, imitation, transmission à distance |
| Corpus de souris Balabit [16] | 10 | Sessions d'administration à distance, 816 sessions de test étiquetées | Pointeur, habitudes de lecture, population de référence |
| Tests en ligne [20] | 1 755, dont 964 utilisées | Événements de souris sur des jours à des années | Taille de la référence, âge d'un modèle |
| Pilote à un seul participant | 1, et 1 invité | Traces réduites : 79 heures d'horloge avec activité sur 10 jours pour les fausses alarmes ; une session d'invité de 14 minutes, pointeur seul | Gêne, habitudes, étude de cas |

Aucun corpus n'est redistribué. Les traces du pilote sont des données personnelles et ne sont pas publiées ; seuls des agrégats le sont ([comment cette recherche est menée](../HOW.fr.md)).

### 4.2 Protocoles

- CMU. Le protocole publié : apprentissage sur les 200 premières répétitions, test sur les 200 dernières, avec les 5 premières répétitions de chaque autre personne comme imposteurs.
- Balabit. Gabarit ajusté sur les sessions d'apprentissage de chaque utilisateur ; test sur les sessions dont l'étiquette est publique.
- Pilote. Chaque jour est jugé par un modèle qui ne l'a pas vu. Les imposteurs simulés sont les données du participant déformées de 10 à 40 %.
- Les attaques simulées (kloak, tampons, chemins distants, imitations) sont appliquées à CMU avec des graines fixes.

### 4.3 Statistiques

- Le taux d'erreur égal (EER) est calculé par personne, puis moyenné.
- Intervalles sur les personnes. Quand les résultats par personne sont disponibles, les intervalles à 95 % viennent d'un bootstrap par percentiles de 10 000 tirages sur les personnes, avec une graine fixe. Quand seuls la moyenne et l'écart-type ont été conservés, un intervalle de Student sur les 51 sujets est donné.
- Effectifs. Les proportions portent un intervalle de Wilson [17] ou de Clopper-Pearson [18], selon ce qui est indiqué ; les taux d'alarme, un intervalle de Poisson.
- Les taux d'identification et d'acceptation de la section 5.4 sont des moyennes sur 51 personnes sans intervalle, car les résultats par personne n'ont pas été conservés. C'est un écart au protocole du projet.

## 5. Résultats

### 5.1 Séparer les personnes (RQ1)

| Corpus | Détecteur | EER moyen | IC à 95 % | Pire personne |
|---|---|---|---|---|
| CMU | Manhattan normalisée, 31 variables | 0,096 | 0,078 à 0,116 | 0,325 |
| CMU | Expert de frappe, vrais digraphes | 0,115 | 0,094 à 0,138 | 0,300 |
| CMU | Expert de frappe, classes de digraphes | 0,129 | 0,105 à 0,153 | 0,336 |
| Balabit | Expert de pointeur, un segment | 0,377 | 0,307 à 0,438 | 0,494 |
| Balabit | Expert de pointeur, session entière | 0,286 | 0,191 à 0,379 | 0,514 |

Le détecteur de référence reproduit la valeur publiée de 0,096 [1].

Remplacer les paires de touches par des classes biomécaniques, pour qu'aucun texte ne puisse être reconstitué, fait passer l'EER moyen de 0,115 à 0,129. Les deux intervalles se recouvrent largement ; la différence est une estimation, pas un effet démontré.

Les erreurs individuelles vont de 0,009 à 0,325 sur le même mot de passe (figure 3). Une décision de déploiement fondée sur la moyenne serait mauvaise pour une partie des utilisateurs.

![EER de chacun des 51 sujets de CMU, triés](../figures/fr/cmu-subjects.svg)

*Figure 3. Erreur du détecteur de Manhattan normalisée pour chacune des 51 personnes.*

Sur le pointeur, accumuler une session aide (de 0,377 à 0,286) sans rattraper les deux utilisateurs au niveau du hasard. Le modèle décrit des vitesses, des pauses et des clics, pas la forme des mouvements, sur laquelle reposent de meilleurs résultats [5].

Un défaut a été trouvé par cette comparaison. Les durées d'appui étaient associées à la mauvaise touche quand deux touches de même classe se chevauchaient, ce qui concerne 53,5 % des répétitions de CMU. La correction a fait passer l'expert de 0,218 (0,183 à 0,254) à 0,129. Le défaut n'était pas apparu dans les tests synthétiques.

### 5.2 Gêne pour l'utilisateur légitime (RQ2)

Dans sa première version déployée dans le pilote, le détecteur a déclenché 8,0 alarmes par 8 heures. Parmi ses 79 alarmes, 68 sont survenues sans une seule touche tapée, et 19 venaient d'une seule fenêtre. Deux causes en expliquent l'essentiel : un signal pouvait accuser sans limite, et la référence d'imposteur était un seul invité.

![Part des séquences d'imposteurs détectées selon les fausses alarmes par 8 heures, pour chaque seuil](../figures/fr/false-alarms.svg)

*Figure 4. Part des séquences d'imposteurs détectées selon les fausses alarmes par 8 heures, pour chaque seuil d'alarme.*

| Configuration (modèle récent, sans la référence de l'invité) | Fausses alarmes par 8 h | Imposteurs simulés détectés |
|---|---|---|
| Sans limite, 25 dB | 4,15 | 37 sur 116, 32 % (24 à 41) |
| Deux limites, 25 dB | 1,62 | 43 sur 116, 37 % (29 à 46) |
| Deux limites, 35 dB, retenu | 0,61 | 31 sur 116, 27 % (20 à 35) |

Sur Balabit, avec de vraies autres personnes, le même changement fait passer les fausses alarmes de 31,1 à 1,9 par 8 heures actives, et la part des séquences détectées de 58 à 35 %.

Au réglage retenu, six alarmes en 79 heures donnent un intervalle à 95 % de 0,2 à 1,3 par 8 heures. L'objectif de moins d'une est atteint sur ces jours, pas démontré : les limites et le seuil ont été choisis sur les mêmes jours.

### 5.3 La population manquante (RQ3)

Un rapport de vraisemblance a besoin d'un modèle de « l'autre personne ». À défaut, le moteur utilise une copie élargie du modèle du propriétaire. Toute main ordinaire se trouve alors près du centre et apporte une preuve en faveur du propriétaire : un invité consentant n'a jamais été signalé ([article](../articles/2026-11-14-mouse-vouching.fr.md)).

![Fausses alarmes, imposteurs simulés détectés et sessions de l'invité avec alarme, pour chaque plafond](../figures/fr/vouch-cap.svg)

*Figure 5. Effet du plafond sur les fausses alarmes, sur les imposteurs simulés et sur l'invité.*

Plafonner cette preuve à 1 dB fait déclencher une alarme à l'invité dans 3 sessions rejouées sur 6 (IC à 95 % de 12 à 88 %), avec deux fois plus de fausses alarmes.

L'autre solution est une référence construite à partir d'autres personnes. Sur Balabit, avec des signaux qui dépendent peu du matériel, elle fait passer l'EER de session moyen de 0,402 à 0,280. La différence moyenne est de -0,121 (IC à 95 % de -0,181 à -0,062), et neuf utilisateurs sur dix y gagnent.

![EER de session de chaque utilisateur de Balabit, avec le modèle élargi et avec d'autres personnes comme référence](../figures/fr/balabit-users.svg)

*Figure 6. Erreur de session de chaque utilisateur, avec le modèle élargi du propriétaire et avec d'autres personnes comme référence.*

Sur la machine du pilote, la même référence publique n'élargit pas l'écart entre l'invité et le propriétaire (1,65 dB par tour de signaux, contre 1,73 avec la référence de repli). Elle est donc désactivée. Le niveau de 0,402 n'est pas comparable aux 0,286 de la section 5.1 : les signaux et le calcul diffèrent.

Sur un corpus de souris plus grand, deux personnes de référence font passer l'EER moyen sur dix fenêtres de 0,319 à 0,247, et 150 personnes à 0,194. Une seule personne ne suffit pas. Au seuil utilisé, cependant, les fausses alarmes passent de 3,2 à 13,2 par 8 heures avec deux personnes, et à gêne égale deux personnes n'apportent aucun gain mesurable. Un modèle vieillit aussi : l'EER va de 0,113 la première semaine à 0,242 après trois à six mois ([article](../articles/2026-12-28-long-run.md)).

### 5.4 Masquer, imiter et relayer un rythme (RQ4)

Avec kloak à ses 100 ms par défaut, l'identification parmi 51 personnes passe de 48 à 22 % sur 11 touches, et revient à 68 % après 220 touches. L'EER correspondant est de 0,062 (0,041 à 0,083), contre 0,048 (0,029 à 0,067) sans protection ([article](../articles/2026-11-04-kloak.fr.md)).

![Identification selon le nombre de répétitions moyennées](../figures/fr/kloak-averaging.svg)

*Figure 7. Part des personnes identifiées selon le nombre de répétitions moyennées.*

Masquer complètement un rythme demande un retard moyen de 1,4 s par touche ([article](../articles/2026-11-04-hiding-for-real.fr.md)).

Un faussaire qui détient le gabarit est accepté dans 89 % des cas par l'expert de frappe, et dans 79 % après 55 frappes observées, contre 13 % pour un imposteur ordinaire ([article](../articles/2026-11-04-stolen-rhythm.fr.md)).

![Part des essais imités acceptés par chaque détecteur](../figures/fr/forgery.svg)

*Figure 8. Part des essais imités acceptés, pour chaque faussaire et chaque détecteur.*

Les corrélations entre durées, évaluées sur 50 essais, détectent un faussaire muni du gabarit avec un EER de 0,01, mais pas un faussaire qui détient la covariance complète (0,66) ([article](../articles/2026-11-04-session-texture.fr.md)).

Des événements quasi simultanés révèlent un chemin de 150 ms avec un EER de 0,035 sur 11 touches. Un tampon de gigue de 250 ms efface cette trace, mais laisse l'imposteur aussi exposé qu'en local : 9,0 % acceptés, contre 9,6 % ([relais](../articles/2026-11-04-remote-hand.fr.md), [lissage](../articles/2026-11-04-delivery.fr.md)).

### 5.5 Habitudes (RQ5)

Sur 20 ouvertures jugées dans le pilote, les premières actions après un déverrouillage se distinguent des retours ordinaires avec un EER de 0,362, et 3 sur 20 sont jugées inhabituelles à tort (IC à 95 % de 3 à 38 %, Clopper-Pearson). Le critère fixé à l'avance était de 0,25 et 10 %. L'indication est affichée et ne compte pas dans la décision.

Pour la lecture, six signaux ont été mesurés sur Balabit par groupes de dix épisodes.

![EER moyen et du pire utilisateur pour chaque signal de lecture](../figures/fr/reading-signals.svg)

*Figure 9. Erreur moyenne et erreur du pire utilisateur pour chaque signal de lecture.*

Le pointeur au repos et le style de défilement font mieux que le suivi de la ligne ou le surlignage, ce qui concorde avec les études d'oculométrie, où le pointeur ne suit le texte que 2,5 % du temps [19]. Les six ensemble atteignent 0,285. Les trois meilleurs atteignent 0,340, un chiffre optimiste, car ils ont été choisis sur les mêmes utilisateurs.

## 6. Discussion

Le plus grand gain sur la gêne est venu de la limite imposée à ce qu'un seul signal peut dire. Les log-rapports de vraisemblance supposent que les modèles sont justes dans leurs queues ; ils ne le sont pas, et une somme sans limite laisse décider le signal le moins bien modélisé.

Trois résultats distincts vont dans le même sens : l'invité jamais signalé, la référence publique qui ne s'est pas transposée, et les signaux de lecture qui échouent sans autres personnes. Ajouter des signaux comparés à une référence sans information ajouterait du bruit.

Un gabarit comportemental doit être chiffré au repos, et le rythme doit être lu avec l'origine de la saisie.

Les résultats ne montrent pas que le prototype détecte un véritable intrus sur un véritable poste de travail. Aucun imposteur indépendant n'y a été mesuré.

## 7. Limites de validité

- Externe. Un mot de passe sur CMU, dix personnes sur Balabit, un participant dans le pilote. Le texte libre, les autres langues, les pavés tactiles et les handicaps moteurs ne sont pas couverts.
- De construction. Les imposteurs simulés sont des copies déformées d'une seule personne. Ce ne sont pas des personnes indépendantes, et ils mesurent une sensibilité, pas une détection. Les chemins réseau et les boîtiers simulés sont des modèles.
- Interne. Le plafond sur la confirmation a été choisi sur la session de l'invité, et les limites et le seuil sur les jours présentés. Les signaux de lecture ont été choisis sur les utilisateurs où ils sont évalués. Le taux de 0,61 n'a pas tenu quand le reste de la dernière journée a été ajouté : 1,7 alarme par 8 heures, puis 1,2 une fois écartées les entrées venant de périphériques virtuels ([article](../articles/2026-12-28-false-alarms.md), section 6).
- Statistique. Les intervalles sur Balabit reposent sur dix personnes qui servent aussi d'imposteurs les unes aux autres : ils sont donc probablement trop étroits. Aucune correction pour comparaisons multiples n'est appliquée. Les EER de texture sont regroupés sur les victimes et n'ont pas d'intervalle.
- Chercheur. L'auteur du système en est aussi l'évaluateur, et les études n'ont pas été préenregistrées. La publication des résultats et du code en réduit l'effet.

## 8. Éthique et vie privée

L'invité a donné un consentement explicite, enregistré avant la collecte. Les gabarits comportementaux sont des données biométriques au sens de l'article 4(14) du RGPD ; le projet ne prétend pas qu'ils sont anonymes. Les fichiers publiés ne contiennent que des agrégats. L'outil n'est pas conçu pour mesurer le travail, la présence ou la performance ([vie privée](../../docs/05-PRIVACY.md)).

Les résultats d'attaque sont publiés parce qu'ils portent sur des techniques connues, sur un corpus public, et parce qu'ils justifient des protections déjà en place dans le prototype.

## 9. Reproductibilité

Chaque figure est tracée par [`research/figures/build.py`](../figures/build.py) à partir des fichiers versionnés dans [`research/results`](../results), avec la bibliothèque standard de Python. La suite de tests vérifie que les tracés correspondent aux données. Chaque dossier de résultats donne sa commande, ses graines et ses limites. Les résultats sur CMU et Balabit peuvent être recalculés après téléchargement des corpus ; ceux du pilote ne le peuvent pas, car les traces sont privées.

## 10. Conclusion et suite

La frappe porte des preuves utilisables sans contenu ; le pointeur, tel qu'il est modélisé, en porte peu ; et un système qui ne connaît que son propriétaire ne peut pas reconnaître un inconnu. Par ordre de priorité :

1. Enregistrer au moins deux invités consentants sur la même machine, cinq si possible, frappe et pointage, et mesurer les fausses alarmes avec eux comme référence.
2. Confirmer le taux de fausses alarmes sur de nouveaux jours, avec un réglage figé à l'avance.
3. Modéliser la forme des mouvements du pointeur.
4. Conserver les résultats par personne dans chaque étude, pour que chaque taux porte son intervalle.
5. Demander l'accès à TWOS pour de vraies sessions de prise en main.

## Références

1. K. S. Killourhy et R. A. Maxion, *Comparing Anomaly-Detection Algorithms for Keystroke Dynamics*, DSN 2009, pp. 125-134. [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346)
2. D. Gunetti et C. Picardi, *Keystroke Analysis of Free Text*, ACM TISSEC 8(3), 2005, pp. 312-347. [doi:10.1145/1085126.1085129](https://doi.org/10.1145/1085126.1085129)
3. A. A. E. Ahmed et I. Traore, *A New Biometric Technology Based on Mouse Dynamics*, IEEE TDSC 4(3), 2007, pp. 165-179. [doi:10.1109/tdsc.2007.70207](https://doi.org/10.1109/tdsc.2007.70207)
4. Shadman et al., *Keystroke Dynamics: Concepts, Techniques, and Applications*, ACM Computing Surveys 57(11), 2025. [doi:10.1145/3733103](https://doi.org/10.1145/3733103)
5. Li, Devlen et Hou, 2026. [arXiv:2611.23859](https://arxiv.org/abs/2611.23859)
6. A. Wald, *Sequential Tests of Statistical Hypotheses*, Annals of Mathematical Statistics 16(2), 1945, pp. 117-186. [doi:10.1214/aoms/1177731118](https://doi.org/10.1214/aoms/1177731118)
7. E. S. Page, *Continuous Inspection Schemes*, Biometrika 41(1-2), 1954, pp. 100-115. [doi:10.1093/biomet/41.1-2.100](https://doi.org/10.1093/biomet/41.1-2.100)
8. G. Lorden, *Procedures for Reacting to a Change in Distribution*, Annals of Mathematical Statistics 42(6), 1971, pp. 1897-1908. [doi:10.1214/aoms/1177693055](https://doi.org/10.1214/aoms/1177693055)
9. G. V. Moustakides, *Optimal Stopping Times for Detecting Changes in Distributions*, Annals of Statistics 14(4), 1986, pp. 1379-1387. [doi:10.1214/aos/1176350164](https://doi.org/10.1214/aos/1176350164)
10. D. Stefan, X. Shu et D. Yao, *Robustness of Keystroke-Dynamics Based Biometrics against Synthetic Forgeries*, Computers & Security 31(1), 2012, pp. 109-121. [doi:10.1016/j.cose.2011.10.001](https://doi.org/10.1016/j.cose.2011.10.001)
11. A. Serwadda et V. V. Phoha, *Examining a Large Keystroke Biometrics Dataset for Statistical-Attack Openings*, ACM TISSEC 16(2), 2013. [doi:10.1145/2516960](https://doi.org/10.1145/2516960)
12. Tan, Iacovazzi, Homoliak, Elovici et Binder, 2019. [arXiv:1905.11831](https://arxiv.org/abs/1905.11831)
13. J. V. Monaco et C. C. Tappert, *Obfuscating Keystroke Time Intervals to Avoid Identification and Impersonation*, 2016. [arXiv:1609.07612](https://arxiv.org/abs/1609.07612)
14. S. Eberz, K. B. Rasmussen, V. Lenders et I. Martinovic, *Evaluating Behavioral Biometrics for Continuous Authentication*, ASIA CCS 2017, pp. 386-399. [doi:10.1145/3052973.3053032](https://doi.org/10.1145/3052973.3053032)
15. Harilal et al., *TWOS*, International Workshop on Managing Insider Security Threats, 2017, pp. 45-56. [doi:10.1145/3139923.3139929](https://doi.org/10.1145/3139923.3139929)
16. Balabit, *Mouse Dynamics Challenge* jeu de données. [github.com/balabit/Mouse-Dynamics-Challenge](https://github.com/balabit/Mouse-Dynamics-Challenge)
17. E. B. Wilson, *Probable Inference, the Law of Succession, and Statistical Inference*, JASA 22(158), 1927, pp. 209-212. [doi:10.1080/01621459.1927.10502953](https://doi.org/10.1080/01621459.1927.10502953)
18. C. J. Clopper et E. S. Pearson, *The Use of Confidence or Fiducial Limits Illustrated in the Case of the Binomial*, Biometrika 26(4), 1934, pp. 404-413. [doi:10.1093/biomet/26.4.404](https://doi.org/10.1093/biomet/26.4.404)
19. J. Huang, R. W. White et G. Buscher, *User See, User Point: Gaze and Cursor Alignment in Web Search*, CHI 2012, pp. 1341-1350. [doi:10.1145/2207676.2208591](https://doi.org/10.1145/2207676.2208591)
20. A. Popkov, *Mouse Dynamics Dataset for Behavioral User Substitution Detection in Electronic Testing*, Mendeley Data, 2026, [doi:10.17632/3rfsbcmgfw.1](https://doi.org/10.17632/3rfsbcmgfw.1).
