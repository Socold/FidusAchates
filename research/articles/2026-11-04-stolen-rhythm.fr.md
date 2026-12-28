# Imiter un rythme de frappe à partir d'un gabarit volé ou observé

*4 novembre 2026, révisé le 28 décembre 2026. [Données et code](../results/2026-11-04-mimicry/README.md). Non relu par des pairs.*

## Résumé

### Question

Si un vérificateur reconnaît une personne à son rythme de frappe, que devient ce rythme entre les mains de quelqu'un qui en détient une copie ?

### Méthode

Sur le corpus CMU (51 personnes), chaque personne est la victime à tour de rôle. Les seuils sont fixés au taux d'erreur égal face à des imposteurs ordinaires. Des faussaires font ensuite 200 essais chacun, à partir du gabarit enregistré ou de répétitions observées, contre le détecteur de Manhattan normalisée et l'expert de frappe du moteur.

### Résultats

- Un gabarit volé passe dans 96 % des cas face à la distance de Manhattan normalisée, et dans 89 % face à l'expert.
- Il n'est pas nécessaire de le voler : cinq répétitions observées donnent 91 % et 79 %.
- Aucune imitation n'est classée comme automatisation, car chacune porte une variation d'ampleur humaine.
- kloak n'arrête qu'un faussaire qui l'ignore. Un faussaire averti passe encore dans 78 % et 56 % des cas après 50 observations.

![Part des essais imités acceptés par chaque détecteur, pour chaque faussaire](../figures/fr/forgery.svg)

*Figure 1. Part des essais imités acceptés, pour chaque faussaire et chaque détecteur.*

### Conclusion

Un gabarit comportemental est un moyen d'accès, et il fuit vers toute page qui mesure les touches. Il doit être chiffré au repos, et le rythme ne doit jamais être la seule défense : l'origine de la saisie compte autant.

### Limites

Un seul mot de passe fixe, ce qui facilite l'imitation ; le faussaire émet des durées parfaites ; le texte libre n'est pas mesuré ; les chiffres sont des moyennes sur 51 victimes.

## 1. Dispositif

Sur le corpus CMU (51 personnes, un mot de passe, 400 répétitions chacune), chaque personne est la victime à tour de rôle. Le vérificateur, soit le détecteur de Manhattan normalisée, soit l'expert de frappe du moteur, apprend sur les 200 premières répétitions de la victime. Son seuil est placé là où il commet autant de fausses acceptations que de faux rejets face à des imposteurs ordinaires. Les faussaires font ensuite 200 essais chacun :

- Sans effort : d'autres personnes qui tapent simplement, l'imposteur habituel.
- Gabarit volé : le faussaire détient le modèle enregistré et en tire chaque essai.
- Observation : le faussaire n'a jamais vu le modèle, mais a enregistré n répétitions de la victime, comme peut le faire toute page web qui mesure les touches, et construit un modèle à partir d'elles. Une fois avec la victime tapant normalement, une fois avec la victime derrière kloak.

## 2. Résultats

| Faussaire | Manhattan normalisée | Expert de frappe |
|---|---|---|
| Sans effort | 10 % | 13 % |
| Gabarit volé | 96 % | 89 % |
| 5 répétitions observées (55 touches) | 91 % | 79 % |
| 50 répétitions observées | 94 % | 79 % |
| 50 observées à travers kloak, faussaire qui ignore kloak | 16 % | 2 % |
| 5 observées à travers kloak, faussaire qui connaît kloak | 52 % | 29 % |
| 50 observées à travers kloak, faussaire qui connaît kloak | 78 % | 56 % |

(Part des essais imités acceptés.)

De 89 à 96 % des essais tirés du gabarit volé passent. Les imitations ne sont pas grossières : le canal d'attribution n'en classe aucune comme automatisation, car elles portent une variation d'ampleur humaine.

Cinquante-cinq frappes enregistrées par une page suffisent à construire une imitation qui passe dans 79 % des cas face à l'expert. Davantage d'observations n'aident presque pas, car cinq répétitions fixent déjà les moyennes. Un gabarit comportemental n'est pas secret comme l'est un mot de passe : il en reste des copies sur chaque site qui mesure les touches.

## 3. kloak aide-t-il contre les faussaires ?

Contre un faussaire naïf, entièrement : la dispersion vue à travers kloak est gonflée, donc les essais qui en sont tirés sont bien trop bruités, et presque aucun ne passe (2 % face à l'expert). kloak laisse les moyennes en place, et sa variance est connue (D^2 / 6 sur chaque appui et chaque intervalle) : un faussaire qui sait que kloak était présent la retire. Avec 50 répétitions observées à travers kloak, ce faussaire passe dans 78 % des cas face à la distance de Manhattan normalisée et dans 56 % face à l'expert. kloak impose au faussaire davantage d'observations ; il ne l'arrête pas.

## 4. Conséquences pour le projet

- Le rythme ne peut pas être toute la défense. Un faussaire doit encore émettre les durées : par un périphérique virtuel, que l'enregistreur marque comme tel, par un microcontrôleur qui se fait passer pour un clavier (visible quand il est branché pendant une session), ou par un boîtier entre le clavier et la machine, qui est le cas difficile. Les signaux de provenance ont ici un vrai poids, et le score comportemental ne doit jamais être lu seul.
- Le gabarit doit être protégé au repos. Ce résultat est la raison mesurée de chiffrer les gabarits avec une clé conservée hors du dossier de données, dans l'esprit de la norme ISO/IEC 24745 ([docs/10](../../docs/10-SECURITY-REVIEW.md), section 2).
- La cohérence dans le temps est le test suivant. Ces imitations sont jugées une répétition à la fois. Un faussaire doit aussi garder la bonne variance et les bonnes corrélations entre touches pendant toute une session, ce qu'examine [l'article suivant](2026-11-04-session-texture.fr.md).

## 5. Limites

CMU est un seul mot de passe fixe, ce qui facilite l'imitation : chaque essai porte sur les mêmes onze touches, et cinq répétitions sont un échantillon presque complet. En texte libre, un faussaire doit couvrir de nombreuses paires de touches, que l'expert regroupe en classes, et ce regroupement aide le faussaire. Le faussaire émet ici des durées parfaites ; un boîtier physique ajoute son propre bruit, qui peut l'aider ou lui nuire.

## Références

1. K. S. Killourhy et R. A. Maxion, *Comparing Anomaly-Detection Algorithms for Keystroke Dynamics*, DSN 2009, pp. 125-134, [doi:10.1109/dsn.2009.5270346](https://doi.org/10.1109/dsn.2009.5270346).
2. A. Serwadda et V. V. Phoha, *Examining a Large Keystroke Biometrics Dataset for Statistical-Attack Openings*, ACM TISSEC 16(2), 2013, [doi:10.1145/2516960](https://doi.org/10.1145/2516960).
3. D. Stefan, X. Shu et D. Yao, *Robustness of Keystroke-Dynamics Based Biometrics against Synthetic Forgeries*, Computers & Security 31(1), 2012, pp. 109-121, [doi:10.1016/j.cose.2011.10.001](https://doi.org/10.1016/j.cose.2011.10.001).
4. ISO/IEC 24745, *Biometric information protection*.
