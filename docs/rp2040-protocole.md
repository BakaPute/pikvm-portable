# Protocole UART révision C · version 1

UART0 du RP2040 et UART primaire du Pi, 115 200 bauds, 8N1, sans contrôle de flux. La liaison physique interne est supposée de confiance. Le CRC vérifie l’intégrité du transport.

Chaque trame contient `version:u8 type:u8 session:u32 id:u32 données:0..224 CRC:u16` en hexadécimal ASCII majuscule, suivi de LF. Les entiers multi-octets sont en little endian. CRC-16/CCITT-FALSE sur l’en-tête et les données, polynôme `0x1021`, initialisation `0xffff`, sans réflexion ni XOR final. Le vecteur `123456789` donne `0x29b1`. Une trame mesure au plus 473 octets sur le fil. Le premier LF après une trame illisible permet de resynchroniser le décodeur. Une version différente, une session nulle ou un CRC invalide invalident la trame.

| Type | Émetteur | Charge utile |
|---|---|---|
| 1 PI_HELLO | Pi | Session RP2040 cible `u32`, version Portable OS ASCII |
| 2 MCU_HELLO | RP2040 | Indicateur banc `u8`, version firmware ASCII |
| 3 SYSTEM | Pi | Température en dixièmes de °C `u16` (65535 = absente), CPU % `u8` (255 = absent), RAM utilisée et totale en Kio `u32, u32`, uptime secondes `u32`, état `u8`, actions `u8`. RAM disponible = total − utilisée quand le total est connu. |
| 4 HARDWARE | RP2040 | Batterie en mV et centièmes de % `u16, u16`, PWM % `u8`, état `u8`, page `u8`, nombres d’appuis, de crans et d’erreurs RX `u32 × 3`, réglages `u8 × 10` |
| 5 REQUEST | RP2040 | Session Pi cible `u32`, action `u8` (1 arrêt, 2 redémarrage) |
| 6 ACK | Les deux | Session cible `u32`, action `u8` (3 pour SETTINGS), résultat `u8` (0 accepté, 1 refusé, 2 invalide, 3 périmé). L’en-tête reprend l’identifiant de commande. |
| 7 SETTINGS | Pi | Session RP2040 cible `u32`, 10 anciens réglages, 10 nouveaux réglages. L’écriture exige que l’ancien état corresponde encore à celui du RP2040. |
| 8 NETWORK | Pi | Trois chaînes UTF-8 préfixées par leur longueur `u8`, IPv4, SSID et signal dBm. Chaîne vide si inconnue, maximum 43 octets par champ. |
| 9 STORAGE | Pi | Deux chaînes UTF-8 préfixées par leur longueur `u8`, une par LUN. Nom de base seulement, maximum 47 octets par champ. |

Bits de `SYSTEM.état` de poids faible à fort. KVMD observé, KVMD-nginx observé, réservé, synchronisation HDMI observée, absence de signal HDMI observée, trois réservés. Bits 0 et 1 de `SYSTEM.actions`. Arrêt et redémarrage disponibles.

Bits de `HARDWARE.état`. Jauge valide, écran joignable, bouton enfoncé, arrêt demandé, séquence GPIO confirmée, firmware banc, sauvegarde flash en attente, réservé.

Ordre des réglages. Mode ventilateur (0 automatique, 1 manuel, 2 silencieux, 3 maximal), PWM manuel en %, contraste SSD1306 (1 à 255), profil (0 compact, 1 lisible), début et fin de courbe en °C, PWM minimal %, hystérésis °C, seuil faible %, seuil critique %. Les bornes sont dans `common/control.c`. Le RP2040 conserve les réglages dans deux secteurs flash alternés. Un ACK SETTINGS confirme l’application en RAM. La télémétrie indique la fin de la sauvegarde séparément.

Le RP2040 envoie MCU_HELLO et HARDWARE en alternance, chacun environ toutes les deux secondes, et n’envoie que MCU_HELLO avant le premier appairage. Le Pi répond à MCU_HELLO et publie SYSTEM chaque seconde, en alternant NETWORK et STORAGE. Une absence de heartbeat pendant 3,5 s rend la liaison indisponible. Le RP2040 exige aussi un SYSTEM récent pour utiliser la température. Le Pi rouvre le port après erreur matérielle.

Les commandes réutilisent leur identifiant à chaque tentative (650 ms, cinq envois maximum). Le récepteur mémorise le dernier résultat de la session et ignore ou rejette les identifiants plus anciens. Un redémarrage de l’un des processus change son identifiant de session. Le pont laisse la décision de coupure électrique au signal noyau séparé. Aucun contenu UART ne devient une commande shell.
