# Limites du moteur de décision sur des frappes synthétiques

*Étude du 20 septembre 2026, rédigée le 28 décembre 2026. Données et code : [première validation](../results/2026-09-20-synthetic-validation/README.md), [validation hors modèle](../results/2026-09-20-off-model-validation/README.md), [remèdes](../results/2026-09-20-off-model-remedies/README.md). Non relu par des pairs.*

## Résumé

### Question

Le moteur de décision fonctionne sur des données tirées du modèle qu'il suppose. Que se passe-t-il quand le propriétaire ne suit pas ce modèle ?

### Méthode

Uniquement des frappes synthétiques. Après un premier contrôle sur des frappes log-normales, le propriétaire est remplacé par un autre, construit pour contredire les hypothèses : deux régimes de durée d'appui, rafales, longues pauses, corrections, valeurs aberrantes. Deux imposteurs sont testés, un distinct et un proche, sur 60 sessions chacun, puis deux remèdes avec les mêmes graines aléatoires.

### Résultats

- Sur des données conformes au modèle, l'erreur est de 0,9 % par segment. Cela contrôle le programme, pas ses performances.
- Hors du modèle, il n'y a aucune fausse alarme (0 sur 60), mais l'imposteur proche n'est jamais détecté (0 sur 60, IC à 95 % de 0 à 6 %).
- Un mélange à deux composantes par signal porte la détection à 47 % (35 à 59 %).
- Un gabarit par régime détecte tous les imposteurs qui mêlent les deux régimes du propriétaire, un cas où les mélanges seuls n'en détectent aucun.

![Part des imposteurs synthétiques détectés avant et après chaque remède](../figures/fr/synthetic-remedies.svg)

*Figure 1. Part des imposteurs synthétiques détectés avant et après chaque remède.*

### Conclusion

Un modèle trop large ne lève aucune fausse alarme, mais laisse entrer des imposteurs. Combler le reste de l'écart demande une référence construite à partir d'autres personnes.

### Limites

Données entièrement synthétiques. De vrais utilisateurs à deux régimes et de vrais imposteurs proches peuvent être de nature différente. Les intervalles reflètent l'échantillonnage des sessions, pas celui des personnes.

## 1. Première validation

Deux dactylographes synthétiques, aux durées d'appui et aux intervalles log-normaux, représentent un propriétaire et un imposteur. Sur 40 sessions de chacun, par segments d'environ 40 frappes, le taux d'erreur égal est de 0,9 % par segment. L'imposteur est détecté après 1,1 segment en moyenne, sans fausse alarme sur 320 segments authentiques.

Ces chiffres montrent que les éléments fonctionnent ensemble. Ils ne mesurent pas les performances, car le générateur est le modèle même que le moteur suppose.

## 2. Sortir du modèle

Le second propriétaire a des durées d'appui bimodales, des intervalles en rafales avec de longues pauses, une part de corrections et des valeurs très éloignées. Aucune autre personne n'est enregistrée, ce qui est la situation d'une vraie machine au départ. La référence est alors une copie élargie du modèle du propriétaire.

| | Résultat |
|---|---|
| Fausses alarmes, 60 sessions authentiques | 0 % |
| Imposteur distinct, 60 sessions | 100 %, après 1 segment |
| Imposteur proche, 60 sessions | 0 % |

Deux mécanismes s'ajoutent. Un propriétaire bimodal gonfle la dispersion estimée, si bien que la zone acceptée englobe toute personne proche du centre. Et la référence élargie contredit à peine le modèle du propriétaire près de ce centre : la preuve reste voisine de zéro quelle que soit la personne qui tape.

## 3. Deux remèdes

Un mélange par signal, quand les deux régimes sont mêlés dans un même segment. Il n'est retenu que s'il l'emporte selon le critère d'information bayésien et si ses composantes sont séparées. La référence est calculée à partir de la dispersion à l'intérieur d'un régime, et non plus de l'enveloppe. La détection de l'imposteur proche passe de 0 à 47 %, avec un délai médian de 6 segments. Le reste est un recouvrement que les données elles-mêmes ne séparent pas.

Un gabarit par régime, quand un segment entier appartient à un seul régime, comme avec deux claviers. Un mélange rend chaque signal bimodal séparément : un imposteur qui a les durées d'appui d'un régime et le rythme de l'autre est donc plausible signal par signal. Aucun régime du propriétaire ne présente cette combinaison. La détection passe de 0 à 100 %, après 1 segment.

## 4. Enseignements

- Le défaut était invisible tant que les propriétaires synthétiques n'avaient qu'un régime et que les imposteurs étaient éloignés.
- Les signaux mesurés ne sont pas indépendants : la latence entre deux appuis est une durée d'appui plus un intervalle. Un imposteur mixte doit être construit sur les signaux mesurés ; un premier essai avait été détecté pour une mauvaise raison.
- Les régimes n'aident que s'ils sont bien séparés. Avec 1,2 écart-type entre eux sur un signal, l'imposteur emprunte le régime où l'écart est faible.
- La référence élargie est provisoire. Son coût a été mesuré plus tard sur un véritable invité, dans [un autre article](2026-11-14-mouse-vouching.fr.md).

## 5. Limites

Tout est synthétique. Les sessions d'une même condition partagent le même apprentissage, donc les intervalles sous-estiment l'incertitude. Les 47 % sont un résultat à dépasser avec une vraie population d'autres personnes, pas une performance attendue.
