# Protocole de la Nordlux Harlow

Établi par analyse de l'APK *Nordlux Smart Light* 2.6.2 (Silicon Labs Bluetooth Mesh ADK) et
confirmé par essais sur la lampe.

## Matériel

- SoC Silicon Labs EFR32BG21, Bluetooth Mesh : CID `0x02FF`, PID `0xF0B0`, features `0x7`.
- 2 éléments (adresses unicast `0x0010` et `0x0011` dans notre réseau).
- Élément 0 : modèles SIG `0000`, `0002`, `1000` (OnOff), `1300` (Lightness), `1301`, `1002`,
  `1006`, `1007`, `1004`, `1303` (CTL), `1304` ; modèle vendeur société `0x1111`, id `0x3333`.
- Élément 1 : `1002`, `1306` (CTL Temperature).
- Après provisioning, la lampe n'annonce le service Proxy (0x1828, node identity) que ~60 s,
  sauf si **Config GATT Proxy Set = 1** est envoyé dans cette fenêtre. Ensuite elle annonce
  le Network ID.

## Contrôle (AppKey 0, élément 0)

Toutes les valeurs sont **brutes** : les messages standard avec valeurs mises à l'échelle
(65535, OnOff 0x8203…) sont ignorés par le firmware.

### Blanc : Light CTL Set Unacknowledged (`82 5F`)

```
82 5F | lightness u16 LE | temperature u16 LE | deltaUV u16 (0) | TID | transition | delay
```

| Effet | lightness | temperature |
|---|---|---|
| Éteindre | 0 | 15000 |
| Allumer | 0 | 10000 |
| Luminosité | 1–100 (%) | 901 (= inchangée) |
| Température | 101 (= inchangée) | 800 (très chaud) … ~900 (froid) |
| Blanc complet | 1–100 | 800–900 |

`transition` = 4 (400 ms), `delay` = 1. Le TID doit varier entre messages.
Les valeurs 101 et 901 sont les sentinelles « inchangé » de l'appli.

### Couleur : message vendeur (`D2 11 11`)

```
D2 11 11 | R | G | B | uv_lo | uv_hi | time | room | brightness(0-100)
```

Opcode vendeur 0xD2, société 0x1111 (octets `11 11`), modèle 0x3333. `uv`=0, `time`=4 dans
l'appli ; `room`=0. Noir (0,0,0) éteint la lampe.

### Échelle de température (vérifiée à l'œil)

Variation continue entre **800** (blanc très chaud, aspect du premier allumage) et **900**
(blanc froid) ; valeurs testées : 800, 850, 875, 890, 900. Au-delà de 900 (1000, 2200, 6500)
la lampe reste au blanc froid maximum (saturation). Ce ne sont donc pas des kelvins.

## Lecture d'état

- Light CTL Get `82 5D` → status `82 60` : lightness u16, temperature u16 (valeurs brutes ci-dessus).
- Generic OnOff Get `82 01` → status `82 04` : 0/1.
- La température lue vaut **901 en mode RVB**, ce qui permet de détecter le mode. La couleur RVB
  et sa luminosité ne sont pas relues (aucun Get connu).
- Lightness Get `82 4B` → `82 4E` et CTL Temperature Get élément 1 `82 61` → `82 66` répondent aussi.

## Modes

La lampe a un **mode RVB** et un **mode blanc**. Le blanc obtenu en RVB (255,255,255) diffère en
teinte et en intensité du canal blanc. En mode RVB, les messages CTL de température sont ignorés ;
retour au blanc : envoyer OFF puis ON (c'est ce que fait `harlow.py white`).
L'état est conservé après coupure d'alimentation.

## Autres messages vus dans l'appli (non testés ou sans effet)

- « DoubleRing » (`C5`, `C3`, `C4`) : pour d'autres luminaires à deux anneaux ; sans effet visible ici.
- L'appli lie uniquement CTL Temperature, Lightness et CTL pour le type « Harlow Ceiling Colour ».
