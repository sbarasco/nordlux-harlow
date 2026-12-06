# Architecture

```
harlow.py ─┐
setup_lamp.py ─► provision.py ─► ProxyLink (SAR GATT, char 2ADB/2ADC)
             └─► mesh.py ─► ProxyLink (service 0x1828, char 2ADD/2ADE)
configure.py ─► mesh.py.request()
meshcrypto.py : s1, k1, k2, k3, k4, AES-CMAC, AES-CCM
```

## Réseau mesh

- Un seul réseau, NetKey et AppKey aléatoires (index 0), IV index 0.
- Nous : adresse `0x0001` ; lampe : `0x0010` (éléments `0x0010`, `0x0011`).
- `~/.config/harlow/state.json` : adresse BLE, netkey, appkey, devkey, unicast, éléments, iv index, seq.
  **Secret** — ne pas committer.

## Modules

- **provision.py** — `provision(dev)` : invite, start (sans OOB), échange de clés P-256,
  confirmation/random, provisioning data chiffrée. `ProxyLink` fait le SAR et sérialise les écritures.
- **mesh.py** — classe `Mesh` : trouve la lampe (Network ID ou adresse stockée), se connecte,
  envoie un filtre proxy, chiffre/obfusque les PDU réseau, segmente (12 octets) avec acks
  et retransmissions, déchiffre les réponses (`request`, `send_access`).
- **configure.py** — Config Composition Get, AppKey Add, Model App Bind (SIG + vendeur),
  GATT Proxy Set.
- **harlow.py** — CLI construisant les messages décrits dans `PROTOCOL.md`.
- **probe.py** — banc d'essai : un message nommé par exécution.

## Points délicats

- Fenêtre proxy de ~60 s après provisioning : provisioning et configuration en une exécution.
- Messages segmentés (AppKey Add) : acks de segments obligatoires.
- Séquence (`seq`) persistée dans `state.json` pour éviter le rejeu.
