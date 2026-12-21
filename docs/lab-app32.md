# Essais APP32 hors prototype

## Délais UART

Les journaux du Pi montrent des transactions `PING3X` et `INFO32` sans réponse valide dans le service Python V3.4. Le bref essai C antérieur a produit une télémétrie valide. La cause physique des délais reste inconnue. Les journaux ont été consultés en lecture seule et aucun client supplémentaire n’a ouvert l’UART.

Le pont C traitait les écritures courtes et les erreurs transitoires comme une rupture de transaction. Il termine désormais une écriture partielle, reprend après `EINTR` et attend que le port redevienne accessible après `EAGAIN`. Les lectures et écritures partagent une échéance monotone de 3 s. Après un échange de télémétrie sans réponse, une seule requête `PING3X` est retentée avec une séquence différente et sans acquittement de la précédente. Le cache devient indisponible et le geste du bouton repart de zéro. Une deuxième perte déclenche la reconnexion complète. Les commandes d’armement restent exclues de ce mécanisme.

Le job RP2040 compile aussi un binaire de test instrumenté par l’éditeur de liens. Seul ce binaire reçoit des lectures et écritures courtes, `EINTR` et `EAGAIN`. Le pseudo-terminal vérifie une perte suivie d’une reprise, puis un échec de la tentative, une réponse tardive ignorée et la reconnexion. La garde d’arrêt y est simulée. La correction C n’est pas installée sur le Pi.

## Tableau de bord et miroir OLED simulés

Lancer `python tests/oled_lab.py` après installation de Pillow et `qrcode==8.2`, puis ouvrir `http://127.0.0.1:8770/`. Les boutons du tableau de bord simulent les crans et l’appui de l’encodeur. Le menu ouvre l’accueil, la batterie et un QR Wi-Fi. Le réseau ouvert `PiKVM-Simulation` est fictif. Le rendu réutilise le moteur OLED RC13.2, produit un tampon SSD1306 de 1024 octets et le décode pour afficher le miroir Web.

Le modèle d’encodeur reçoit un événement par cran. Le brochage de référence reste GP3/GP4 pour l’encodeur, GP5 pour le bouton, GP6/GP7 pour l’I²C OLED, GP12/GP13 pour l’UART. Le banc n’instancie aucune broche et ne lit aucun secret Wi-Fi. L’intégration du miroir réel devra déterminer le transport des trames et maintenir le QR réel hors du miroir par défaut.

## Retour arrière simulé

Le banc virtuel V3.4 vérifie une interruption, un transfert invalide, les octets et l’empreinte des deux images archivées. Le modèle `tests/app32_update_lab.py` explore une future politique de démarrage. Il publie une image vérifiée comme candidate, l’essaie une fois et garde l’image stable jusqu’à une confirmation explicite liée à son empreinte et à un indicateur de santé. Après un essai interrompu ou refusé, le démarrage simulé suivant reprend l’image stable. Les tests injectent une interruption avant la publication, une image corrompue et un échec d’activation.

Ce modèle suppose des renommages atomiques sur un hôte Linux. Il ne valide pas la durabilité des métadonnées sur la flash, le chargeur V3.4 installé ou la reprise après une coupure réelle. L’activation de cette politique sur une carte nécessitera une implémentation du chargeur et des essais sur une carte isolée. Aucun firmware, `main.py` ou fichier du Pi n’a été modifié pendant cette étape.
