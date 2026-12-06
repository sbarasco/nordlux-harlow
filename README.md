# Harlow — contrôle PC de la Nordlux Harlow (Bluetooth Mesh)

Petit contrôleur Linux pour le plafonnier **Nordlux Harlow (« Harlow 60 RGB »)**, utile
quand l'application officielle *Nordlux Smart Light* échoue à ajouter la lampe.
Le projet implémente lui-même le Bluetooth Mesh (provisioning, configuration, contrôle)
via Bluetooth Low Energy, sans application mobile ni passerelle.

## Installation

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

Il faut un adaptateur Bluetooth LE et BlueZ (Ubuntu : déjà présent). Testé sous Ubuntu, Python 3.14.

## Binaire autonome (PyInstaller)

```bash
./build.sh                      # produit dist/harlow/ (~175 Mo, interpréteur et dépendances inclus)
dist/harlow/harlow status       # mêmes commandes que harlow.py
dist/harlow/harlow gui          # interface graphique
dist/harlow/harlow setup        # ajout de la lampe (après réinitialisation)
```

Sans argument, `harlow` ouvre la fenêtre graphique ; `harlow --help` liste les commandes.

**Lanceur de bureau** (menu des applications, avec icône) :

```bash
./install-desktop.sh     # écrit ~/.local/share/applications/harlow.desktop et l'icône
```

À refaire si `dist/harlow/` est déplacé. Le dossier `dist/harlow/` est déplaçable tel quel (lancer `harlow` à l'intérieur). BlueZ doit être présent
sur la machine. Binaire lié à la glibc de la machine de build.

## Configuration

L'état du réseau (clés, compteur de séquence) est dans `~/.config/harlow/state.json`
(`$XDG_CONFIG_HOME` respecté, droits 600). Un ancien `state.json` du dossier du projet est copié
automatiquement au premier lancement. **Secret : ne jamais le partager.**

## Interface graphique

```bash
./venv/bin/python harlow.py gui
```

Fenêtre Qt (PySide6) : allumer/éteindre, curseurs de luminosité et de température du blanc,
sélecteur de couleur RVB avec luminosité. La connexion BLE reste ouverte et se rétablit seule.
Le passage RVB → blanc prend ~4 s (off puis on).

## Première utilisation : ajouter la lampe

1. **Réinitialiser la lampe** : 5 cycles rapides interrupteur éteint/allumé, en finissant allumée
   (la lampe clignote). Elle est alors prête à être provisionnée.
2. Lancer immédiatement :
   ```bash
   ./venv/bin/python harlow.py setup
   ```
   Le script provisionne la lampe avec des clés aléatoires, la configure et écrit
   `~/.config/harlow/state.json` (**secret** : contient les clés du réseau).

À refaire après chaque réinitialisation de la lampe.

## Utilisation

```bash
./venv/bin/python harlow.py on | off
./venv/bin/python harlow.py level 40         # luminosité du blanc, 1-100
./venv/bin/python harlow.py temp 0           # 0 = blanc très chaud, 100 = froid
./venv/bin/python harlow.py white 100 0      # repasse en mode blanc (lum, temp)
./venv/bin/python harlow.py rgb 255 0 0 80   # couleur 0-255, luminosité 0-100
./venv/bin/python harlow.py status           # allumée ?, mode, luminosité et température du blanc
```

La lampe a deux modes, **blanc** (canal blanc dédié) et **RVB**. Les commandes
`on/off/level/temp` agissent sur le blanc ; `rgb` bascule en RVB ; `white` revient au blanc.

## Fichiers

| Fichier | Rôle |
|---|---|
| `harlow.py` | CLI de contrôle |
| `gui.py` | fenêtre Qt (PySide6) |
| `build.sh`, `install-desktop.sh`, `assets/` | binaire PyInstaller, lanceur de bureau, icône |
| `setup_lamp.py` | provisioning + configuration en une passe |
| `provision.py` | provisioning PB-GATT (ECDH P-256, AES-CCM/CMAC) |
| `configure.py` | Config Client : AppKey, binding des modèles, GATT Proxy |
| `mesh.py` | couches réseau/transport/accès via GATT Proxy |
| `meshcrypto.py` | primitives crypto Mesh (s1, k1–k4, CCM) |
| `probe.py` | envoi d'un message de test nommé (outil de recherche) |

## Documentation

- [`docs/PROTOCOL.md`](docs/PROTOCOL.md) — protocole de la lampe (messages, valeurs, modes)
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — architecture du code et du réseau mesh
- [`docs/HISTORY.md`](docs/HISTORY.md) — méthode de rétro-ingénierie et problèmes rencontrés

## Limites connues

- `status` relit allumée/éteinte, le mode et le blanc ; la couleur RVB n'est pas relue.
- L'échelle de température (800–900) a été établie à l'œil (voir `docs/PROTOCOL.md`).
- Cause de l'échec de l'application Android non élucidée.
- Projet non affilié à Nordlux. À utiliser sur votre propre matériel.
