# Aperçu local

Dans PowerShell 5.1, depuis la racine du dépôt, lancer

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\apercu.ps1
```

Ouvrir http://127.0.0.1:8770/. Le script utilise Python et installe Pillow et qrcode dans le profil utilisateur si nécessaire. Arrêter le serveur avec Ctrl+C.

L'aperçu utilise des valeurs fictives explicitement indiquées. Les fonctions de console, ISO, partage, réseau et utilisateurs ne sont pas connectées. L'écran OLED utilise le moteur de rendu historique à 128 × 64 pixels. Les flèches gauche et droite, Entrée et Échap simulent l'encodeur. Les mêmes actions sont disponibles à la souris.

![Tableau de bord](images/apercu/tableau.jpg)
![Page OLED système](images/apercu/oled-systeme.jpg)
![Page OLED Wi-Fi](images/apercu/oled-qr.jpg)
