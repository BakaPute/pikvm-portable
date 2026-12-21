# Banc MicroPython V3.4 · révision C soudée

Sauvegarde expérimentale du 21 décembre 2026. Aucun changement dans le firmware C, les UF2 ou le déploiement Portable OS. Ne pas activer un deuxième service sur ttyAMA0 ou GPIO17.

## Matériel du banc

GP12 TX vers GPIO15 RX, GP13 RX depuis GPIO14 TX, UART0 à 115200 8N1 sur /dev/ttyAMA0. GP11 reçoit GPIO17 (fin d'arrêt). GP2 maintient l'alimentation commune. GP5 bouton actif haut, GP3/4 encodeur, GP6 SDA et GP7 SCL, GP16 LED. OLED et jauge en lecture. Variante MAX non confirmée. Ventilateur absent. Les anciens profils GP0/1/9 ne correspondent pas au câblage soudé.

## Restauration

1. Sur RP2040 isolé du Pi et de la batterie, avec MicroPython opérationnel, enregistrer RP2040_V3_2.py comme main.py via Thonny sur un système de fichiers propre. Ne jamais réinitialiser le RP2040 pendant que Linux dépend de GP2. Débrancher l'USB avant de reconnecter le montage.
2. Sur le Pi du banc, conserver UART libéré (console série retirée, serial-getty@ttyAMA0 masqué), enable_uart=1 et dtoverlay=disable-bt. Le fichier /boot/config.txt doit finir par le bloc exact défini par section dans le script, avec gpio-poweroff sur GPIO17, 100/100/10000 ms. Sauvegarder la configuration avant modification. Ne pas activer cet overlay seul sur un Pi sans contrôleur de coupure.
3. Depuis SSH en root, UART libre et MSD éjecté, exécuter python3 PiKVM_V3_4.py prepare puis suivre la demande d'appui physique. Vérifier le SHA-256 V3.4 ci-dessous. Terminer les transferts et retirer les alimentations externes. Utiliser python3 PiKVM_V3_4.py activate pour un arrêt réel puis rallumer au bouton.
4. Relancer le script côté Pi avec info, puis test (sans coupure), puis install sur installation vierge. Le programme installe /root/PiKVM_V3_4.py et pikvm-bouton34.service. Pour contrôler le service actif, utiliser journalctl -b -u pikvm-bouton34.service. Les diagnostics UART directs exigent un port libre.
5. Pour revenir à l'application V3.2, lancer python3 /root/PiKVM_V3_4.py rollback puis activate avec le même chemin après transfert vérifié. Le service reste désactivé et les fichiers installés sont conservés. Une erreur de transfert peut laisser le service arrêté. Vérifier la version avant de le relancer.

## Limites et observations

Appui de 3 s puis relâchement. L'armement UART expire après 120 s. Seule la séquence de fin d'arrêt du noyau avec bouton relâché autorise la coupure. Un poweroff Linux direct ne commande pas l'armement. Le contrôle MSD et le verrou /run/pikvm-stop.lock ne détectent pas tous les transferts réseau. SHA-256 contrôle l'intégrité, pas l'origine du logiciel. Utiliser uniquement des applications de confiance. Une panne de démarrage peut nécessiter Thonny.

Essais physiques rapportés sur le prototype : arrêt et rallumage V3.2, appui long V3.3, transfert V3.4, OLED, démarrage du service V3.4 et reconnexion après démarrage (application=2, NRestarts=0, PSS 8401 Kio, throttled=0x0). Pas de mesure longue durée ni de qualification électrique ou vidéo. Tests locaux de cette archive : compilation syntaxique Python, contrôle des deux empreintes, quatre scénarios simulés du bouton, systemd-analyze verify. Les scripts sont archivés depuis les fichiers de livraison, sans extraction de la carte.

SHA-256 des applications intégrées dans PiKVM_V3_4.py

- V3.2 `14014c73c6e00a991c4699ab8ce68de7d5557e884cac2631bbe3f545c92020e3`
- V3.4 `e6f1b4926caafeb5fc293f33fc99bbb3d6cbf8dac1dcfce014a94e9a43297f03`
