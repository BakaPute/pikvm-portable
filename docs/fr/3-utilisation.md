# 3. Utilisation

[← Installation](2-installation.md) · [Accueil](../../README.md) · [Fonctionnement →](4-fonctionnement.md) · [English](../en/3-usage.md)

## La molette

| Geste | Effet |
|---|---|
| Appuyer environ 2 s, appareil éteint | Allumer |
| Tourner / cliquer | Naviguer / ouvrir, valider |
| Appui de 0,5 s | Retour. Dans un réglage : annuler |
| Appui de 3 s, puis relâcher | Éteindre |
| Appuyer et tourner | Accueil : luminosité. Liste : sauter 4 lignes. Saisie : changer de caractères |

Quand l'écran est assombri ou éteint, le premier geste le réveille seulement. Dans une saisie de texte, l'appui de 0,5 s efface une lettre.

## L'écran

<img src="../images/ecran-pages.png" alt="Pages de l'écran">

| Page | Contenu |
|---|---|
| Accueil | Heure, adresse, réseau, processeur |
| Wi-Fi | QR codes, réseaux, saisie du mot de passe, point d'accès |
| Images ISO | Brancher, éjecter, déplacer, renommer, supprimer, images récentes, clé USB virtuelle, prêt du stockage |
| KVM | La molette pilote le PC, envoi de touches, anti-veille |
| Batterie | Charge, tension, autonomie, mode économie, alerte, arrêt automatique |
| Système | Processeur, mémoire, température, redémarrages, mise à jour |
| Écran | Luminosité, veille, sens de la molette, voyant, pages affichées |

L'accueil reste affiché. **Un clic ouvre les autres pages**, puis tourner passe de l'une à l'autre et un nouveau clic ouvre le menu de la page. Sans geste pendant 10 secondes, l'écran revient à l'accueil : le décompte s'affiche dans le bandeau, à gauche du signal Wi-Fi. Il ne joue pas dans les menus. Un appui de 0,5 s y ramène tout de suite. La durée se règle dans **Réglages > Écran**, ou sur l'écran dans **Écran > Retour accueil**.

L'ordre des pages se choisit dans **Réglages > Écran**, qui montre aussi l'écran en direct et permet de le piloter.

<img src="../images/web-ecran.png" alt="Réglages de l'écran dans la page web">

## La page web

<img src="../images/web-accueil.png" alt="Accueil de la page web">

Le menu de gauche ouvre chaque module. Un module reste ouvert en arrière-plan tant que tu ne le fermes pas avec sa croix. Sur téléphone, le menu passe en bas.

## Le KVM

**Sur ordinateur**, clique dans l'image et utilise ton clavier et ta souris. Le plein écran transmet aussi Alt+Tab et la touche Windows, si le navigateur le permet.

**Sur téléphone**, l'image devient un pavé tactile :

| Geste | Effet |
|---|---|
| Glisser | Déplacer le curseur |
| Toucher / toucher deux fois | Clic / double-clic |
| Toucher, puis glisser | Tenir le clic |
| Appui long, ou deux doigts d'un petit coup | Clic droit |
| Deux doigts | Défiler |
| Pincer | Agrandir, l'image suit le curseur |

Les outils :

- **Touches** : clavier du téléphone, Ctrl, Alt, flèches, F1 à F12. Un appui sur Ctrl vaut pour la touche suivante, deux appuis le gardent.
- **Raccourcis** : combinaisons Windows et Linux, raccourcis personnels, et **Entrer dans le BIOS**, qui envoie une touche en boucle pendant que le PC démarre.
- **Texte** : tape un texte collé sur le PC. Choisis la disposition du clavier du PC : un BIOS est presque toujours en anglais (US).
- **ISO** : branche ou éjecte une image sans quitter la page. Les dossiers et les images récentes y sont.
- **Clé USB** : échange des fichiers avec le PC, voir [plus bas](#la-clé-usb-virtuelle).
- **Options** : qualité, type de souris, vitesse, réparation du clavier et de la souris.

Si l'écran du PC n'est pas en 16:9, les bandes noires sont retirées et la souris va exactement d'un bord à l'autre. Si la détection se trompe, choisis le format dans **Options > Format de l'écran du PC**.

Si le curseur ne bouge pas dans un BIOS, passe **Options > Type de souris** sur Relative, si ce choix est proposé.

## Les images ISO

<img src="../images/web-iso.png" alt="Gestionnaire d'images">

- **Envoyer** : dépose les fichiers dans la page. Un envoi interrompu reprend où il s'était arrêté.
- **Brancher** : le PC voit un lecteur CD ou une clé USB et peut démarrer dessus.
- **Prêter tout le stockage au PC** : il le voit comme une clé et y copie lui-même de grosses images. Pour finir, éjecte la clé depuis le PC : le Pi reprend la main.

## La clé USB virtuelle

<img src="../images/web-cle.png" alt="Clé USB virtuelle branchée au PC">

Elle sert à passer des fichiers entre ton appareil et le PC contrôlé, pendant que le KVM et une image ISO restent en service.

1. Page **Clé USB**, **Créer la clé** : choisis une taille. La première fois, le KVM se coupe quelques secondes et il faut parfois se reconnecter.
2. **Envoie** tes fichiers, puis **Brancher au PC** : une clé « PIKVM » apparaît sur le PC.
3. Ce que le PC y copie s'affiche sur la page quelques secondes après la fin de la copie. **Télécharge**-le sans rien débrancher.
4. Pour finir, éjecte la clé depuis le PC, ou appuie sur **Débrancher**.

Tant que la clé est branchée, seul le PC peut la modifier. Si tu envoies un fichier à ce moment-là, la page propose de la débrancher le temps de l'envoi, puis la rebranche.

FAT32 est lisible partout mais limité à 4 Go par fichier. Choisis exFAT pour de plus gros fichiers. L'écran permet aussi de créer, brancher et débrancher la clé, dans **Images ISO > Clé USB**.

## Le Wi-Fi

Sans réseau connu autour, active **Point d'accès** depuis la page Wi-Fi de l'écran. Un QR code permet de rejoindre le Pi, puis la page web est sur `https://192.168.50.1/`. Le point d'accès s'arrête depuis l'écran, le web, ou au redémarrage.

Pour afficher les QR codes, les mots de passe Wi-Fi sont gardés en clair dans un fichier lisible seulement par root. Ça se désactive dans **Réglages > Wi-Fi**.

## La batterie

<img src="../images/web-batterie.png" alt="Suivi de la batterie">

- **Autonomie d'une charge** : calculée sur tes vraies utilisations, dès 15 % de batterie consommés. Elle s'affine avec le temps.
- **Consommation** : estimée. La jauge mesure la charge et la tension, pas le courant. Indique la capacité de ta batterie dans **Réglages > Batterie** pour que les watts soient justes.
- **Selon l'usage** : compare le repos, le KVM ouvert et le mode économie.
- **Alertes** : à 20 % sur l'écran et sur la page web, et quand la batterie est chargée.
- **Mode économie** : automatique à 15 %, ou choisi sur la page ou l'écran. Il ralentit le processeur, limite la vidéo à 15 images par seconde, met le Wi-Fi en économie et éteint l'écran après 30 s. Tout revient comme avant ensuite.

La courbe couvre 7 jours. Si tu changes de batterie, efface l'historique.

## Le voyant

La LED du RP2040 peut suivre la batterie, le processeur, la température, le Wi-Fi ou l'image branchée, garder une couleur fixe, ou obéir à un petit script Python écrit dans **Réglages > Écran**. Si le rouge s'affiche en vert, active **Échanger rouge et vert**.

## L'arrêt

L'arrêt passe toujours par Linux, puis l'alimentation est coupée. Si une image est branchée au PC, l'écran propose d'abord de l'éjecter. À 4 % de batterie **et** sous 3,5 V pendant 90 s, hors charge, l'appareil s'éteint tout seul. Ce seuil se règle.
