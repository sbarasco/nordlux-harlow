# Historique de la rétro-ingénierie

1. L'appli officielle échoue à l'ajout (aussi en v2.2.1 sur un autre appareil) ; nRF Mesh ne donne rien.
2. Provisioning PB-GATT écrit en Python : fonctionne. BlueZ (`bluez-meshd`) provisionne aussi mais
   la configuration via ADV n'a pas répondu.
3. Contrôle via GATT Proxy : le service proxy n'est visible que ~60 s après provisioning
   → Config GATT Proxy Set.
4. Les Sets standard (OnOff, Lightness, CTL à l'échelle 65535) sont ignorés.
5. Décompilation de l'APK 2.6.2 (jadx, androguard) : messages vendeur `D2` (RVB) et CTL « virtuels »
   avec valeurs brutes et sentinelles (10000/15000, 101/901). Voir `PROTOCOL.md`.
6. Échelle de température déterminée à l'œil : 800 chaud … 900 froid.

Historique des versions de l'appli (APKPure, codes de version) : 135=2.6.0, 131=2.5.1, 124=2.4.3,
122=2.4.1, 120=2.4.0, 116=2.3.0, 108=2.2.3, 104=2.2.2, 98=2.2.1 ; le protocole de contrôle n'y diffère pas
de façon utile pour la lampe.
