# Un modèle de frappe par type d'application

*Étude du 21 octobre 2026, rédigée le 28 décembre 2026. [Données et code](../results/2026-10-21-usage-aware/README.md). Non relu par des pairs.*

## Résumé

### Question

Une personne ne tape pas de la même façon quand elle écrit et quand elle joue. Est-il utile de juger chaque fenêtre uniquement d'après les habitudes du même usage ?

### Méthode

Frappes synthétiques. Le propriétaire a un rythme d'écriture et un rythme de jeu. Un modèle unique à deux modes est comparé à un modèle par catégorie d'application, sur 30 sessions de 15 fenêtres par cas, avec le même apprentissage et les mêmes graines aléatoires.

### Résultats

- Avec un modèle pour tout, un imposteur qui écrit avec le rythme de jeu du propriétaire n'est jamais détecté (0 sur 30, IC à 95 % de 0 à 11 %).
- Avec un modèle par usage, cet imposteur est détecté dès la première fenêtre, à chaque session (30 sur 30, 89 à 100 %).
- La détection d'un imposteur qui mêle les deux rythmes passe de 3 à 100 %.
- Le propriétaire ne déclenche aucune alarme dans les deux cas, y compris quand il discute pendant un jeu.

![Part des sessions d'imposteurs synthétiques détectées, avec un modèle pour tous les usages et un par usage](../figures/fr/usage-aware.svg)

*Figure 1. Part des sessions d'imposteurs synthétiques détectées, avec un modèle pour tous les usages et un par usage.*

### Conclusion

Connaître la catégorie de l'application, et rien d'autre à son sujet, supprime un angle mort. L'enregistreur conserve donc une catégorie parmi huit, jamais un nom ni un titre.

### Limites

Données synthétiques, avec deux usages bien séparés par construction. Le gain sur des données réelles dépend de la différence entre les usages d'une personne, qui n'a pas été mesurée.

## 1. Problème

Une personne a plusieurs régimes de frappe. Un modèle qui les contient tous comme des modes interchangeables compare chaque fenêtre au plus proche. Il suffit alors à un imposteur de ressembler à l'un d'eux, à tout moment, y compris dans le mauvais contexte.

## 2. Dispositif

L'apprentissage du propriétaire comprend 40 fenêtres d'écriture dans une application de bureautique, 40 dans un jeu, et 20 tapées dans la discussion du jeu avec le rythme d'écriture. Le modèle unique retrouve deux modes. Le moteur par usage ajuste un mode pour la bureautique et deux pour le jeu. Aucune autre personne n'est enregistrée.

## 3. Résultats

| Cas | Un modèle | Un par usage |
|---|---|---|
| Propriétaire qui écrit | 0 % | 0 % |
| Propriétaire qui joue | 0 % | 0 % |
| Propriétaire qui discute dans un jeu | 0 % | 0 % |
| Imposteur qui écrit avec le rythme de jeu du propriétaire | 0 % | 100 % |
| Imposteur au rythme intermédiaire, qui écrit | 100 % | 100 % |
| Imposteur aux appuis longs et intervalles courts, qui écrit | 3 % | 100 % |

Le dernier cas est moins évident. La latence mesurée est une durée d'appui plus un intervalle : des appuis longs avec des intervalles courts tombent donc près du rythme de jeu sur ce signal. Face au seul gabarit d'écriture, ils sont loin.

Des modes restent nécessaires à l'intérieur d'un usage. Une première version, avec un seul gabarit par usage, déclenchait des alarmes sur le propriétaire dans la discussion du jeu.

## 4. Conséquences pour le projet

Un usage obtient ses propres gabarits après 30 fenêtres et 1 500 frappes, ou 3 000 mouvements pour le pointeur. Jusque-là, ses fenêtres sont jugées par le modèle général. La méthode dépend de la justesse de la catégorie : un navigateur recouvre des activités très différentes, et un jeu inconnu est classé dans « autre ».

## 5. Limites

Les deux usages sont éloignés par construction, et les sessions d'un même cas partagent le même apprentissage. Les intervalles ne reflètent donc que l'échantillonnage des sessions.
