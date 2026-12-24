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
| Accueil | Heure, adresse, réseau, processeur. QR de la page web et du Wi-Fi |
| Wi-Fi | Réseaux, saisie du mot de passe, point d'accès |
| Images ISO | Brancher, éjecter, déplacer, renommer, supprimer, mode clé USB |
| KVM | La molette pilote le PC, envoi de touches, anti-veille |
| Batterie | Charge, tension, autonomie estimée, arrêt automatique |
| Système | Processeur, mémoire, température, redémarrages |
| Écran | Luminosité, veille, sens de la molette, voyant, pages affichées |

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
- **ISO** : branche ou éjecte une image sans quitter la page.
- **Options** : qualité, type de souris, vitesse, réparation du clavier et de la souris.

Si le curseur ne bouge pas dans un BIOS, passe **Options > Type de souris** sur Relative, si ce choix est proposé.

## Les images ISO

<img src="../images/web-iso.png" alt="Gestionnaire d'images">

- **Envoyer** : dépose les fichiers dans la page. Un envoi interrompu reprend où il s'était arrêté.
- **Brancher** : le PC voit un lecteur CD ou une clé USB et peut démarrer dessus.
- **Mode clé USB** : le PC voit tout le stockage comme une clé et gère les fichiers lui-même. Pour finir, éjecte la clé depuis le PC : le Pi reprend la main.

## Le Wi-Fi

Sans réseau connu autour, active **Point d'accès** depuis la page Wi-Fi de l'écran. Un QR code permet de rejoindre le Pi, puis la page web est sur `https://192.168.50.1/`. Le point d'accès s'arrête depuis l'écran, le web, ou au redémarrage.

Pour afficher les QR codes, les mots de passe Wi-Fi sont gardés en clair dans un fichier lisible seulement par root. Ça se désactive dans **Réglages > Wi-Fi**.

## Le voyant

La LED du RP2040 peut suivre la batterie, le processeur, la température, le Wi-Fi ou l'image branchée, garder une couleur fixe, ou obéir à un petit script Python écrit dans **Réglages > Écran**. Si le rouge s'affiche en vert, active **Échanger rouge et vert**.

## L'arrêt

L'arrêt passe toujours par Linux, puis l'alimentation est coupée. Si une image est branchée au PC, l'écran propose d'abord de l'éjecter. À 4 % de batterie **et** sous 3,5 V pendant 90 s, hors charge, l'appareil s'éteint tout seul. Ce seuil se règle.
