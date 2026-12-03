# Open LED Badge

Od [LaskaKit](https://www.laskakit.cz). Vytvořeno pro
[LED jmenovku LaskaKit](https://www.laskakit.cz/en/bluetooth-led-badge/) (11 x 46, jednobarevná),
funguje i s dalšími jmenovkami ze stejné rodiny.

Multiplatformní náhrada programu „LED Display Profession Program“ (`BmpBadge.exe`), který
běží jen ve Windows a slouží k programování LED jmenovek. Napsáno v Pythonu s PySide6 (Qt 6).

Podporované jmenovky:

* USB jmenovky s ID `0416:5020` (jednobarevné i RGB, 11, 12 nebo 16 řádků, nebo libovolná
  výška od 7 do 16 řádků).
* Starší sériové jmenovky, jednobarevné (1200 Bd) a barevné (115200 Bd).

## Přenosné sestavení

Každý skript vytvoří jeden samostatný soubor, který obsahuje Python, Qt a všechny knihovny,
a k tomu druhý soubor s nástrojem pro příkazový řádek (`ledbadge-cli-<verze>-<systém>`).
Spusťte ho na systému, pro který sestavujete:

| Systém                          | Příkaz                                                             | Výsledek                                        |
|---------------------------------|--------------------------------------------------------------------|-------------------------------------------------|
| Linux (X11 a Wayland)           | `packaging/build_linux.sh`                                         | `dist/OpenLedBadge-<verze>-linux-x86_64`        |
| macOS 14+                       | `packaging/build_macos.sh`                                         | `dist/OpenLedBadge.app` a k tomu `.dmg` a `.zip` |
| Windows 10 a 11                 | `powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1` | `dist\OpenLedBadge-<verze>-windows-x64.exe`     |

Poznámky:

* **Linux**: ve výchozím nastavení probíhá sestavení v kontejneru s Debianem 12 (podman nebo
  docker), takže výsledný program funguje na každé distribuci s glibc 2.36 nebo novější
  (Debian 12+, Ubuntu 24.04+, Fedora 37+ a další). Proměnnou `BUILD_IMAGE` lze zvolit jiný
  obraz založený na Debianu. Volba `--native` sestaví program místním Pythonem; výsledek pak
  potřebuje glibc minimálně tak novou, jako má počítač, na kterém se sestavoval.
  Program obsahuje platformní moduly pro X11 (`xcb`) a Wayland a knihovny X, které mnoha
  systémům chybí (například `libxcb-cursor`). Qt si samo vybere Wayland nebo X11; vynutit
  jedno z nich lze proměnnou `QT_QPA_PLATFORM=xcb` nebo `wayland`. Přístup k USB i tak
  vyžaduje pravidlo udev popsané níže.
* **macOS**: aplikace pro macOS je ze své podstaty složka, takže jediným výstupem je `.app`
  (dodávaná uvnitř `.dmg`). Bez `CODESIGN_IDENTITY` je podepsaná jen ad-hoc a uživatelé ji
  musí poprvé otevřít přes pravé tlačítko > Otevřít. Pro podepsané a notarizované vydání
  nastavte `CODESIGN_IDENTITY` a `NOTARY_PROFILE`. `TARGET_ARCH=universal2` vytvoří jedno
  sestavení pro Intel i Apple Silicon (vyžaduje Python universal2 z python.org).
* **Windows**: pro podepsání `.exe` nastavte `SIGN_CERT_THUMBPRINT`. Nepodepsané
  jednosouborové programy mohou vyvolat varování SmartScreen.
* Jednosouborové programy se při spuštění rozbalují do dočasné složky, takže se otevírají
  sekundu nebo dvě.
* Přenosná složka `userdata` se vytváří vedle spustitelného souboru (Linux, Windows). V macOS
  se nastavení ukládá do `~/Library/Application Support`.

## Spuštění ze zdrojových kódů

```bash
./run.sh
```

První spuštění vytvoří `.venv` a nainstaluje závislosti z `requirements.txt`.
Ručně se to dělá takto:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

### Oprávnění k USB (Linux)

Bez tohoto kroku odeslání skončí chybou oprávnění:

```bash
sudo cp 99-led-badge.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Potom jmenovku odpojte a znovu připojte. U sériových jmenovek se přidejte do skupiny
`dialout` (`sudo usermod -aG dialout $USER`), odhlaste se a znovu přihlaste.

## Přenosná data

Nastavení a poslední relace se ukládají do složky `userdata` vedle aplikace, pokud do ní
lze zapisovat, takže celou složku aplikace můžete přesouvat. Jinak aplikace použije běžnou
datovou složku uživatele. Relace se ukládá při ukončení a načítá při spuštění, stejně jako
v původním programu.

## Funkce ve srovnání s původním programem

| Původní program                                                       | Zde                                                         |
|-----------------------------------------------------------------------|-------------------------------------------------------------|
| 8 zpráv, každá se zaškrtnutím k odeslání                              | Stejné                                                      |
| Pro každou zprávu: rychlost 1-8, 9 režimů zobrazení, blikání, rámeček („lamp“) | Stejné                                             |
| Globální jas 100/75/50/25 %                                           | Stejné                                                      |
| Text systémovými písmy (písmo, velikost, tučné, kurzíva, posun nahoru/dolů) | Stejné                                                |
| „Auto“ pixelová písma pro ASCII/CJK, „Fall“ otočené znaky CJK          | Stejné, pokud je nastavena složka s písmy                   |
| Barvy jednotlivých znaků na RGB jmenovkách (7 barev)                  | Stejné                                                      |
| 16 vkládaných ikon (`~0`..`~f`)                                        | 16 ikon, nový vzhled                                         |
| Úpravy pixelů (levé tlačítko kreslí, pravé maže)                       | Stejné, navíc přiblížení a kreslení čar tažením              |
| Načtení BMP/JPG/GIF/ICO, animovaný GIF jako snímky po 48 sloupcích     | Stejné, navíc PNG/WebP, přizpůsobení výšce a inverze         |
| Uložení zprávy jako obrázku                                            | PNG nebo BMP                                                |
| Náhled posunu/animace                                                  | Přibližný náhled všech režimů                               |
| Typ jmenovky 11/12/16 řádků, jednobarevná nebo RGB, vlastní počet řádků | Stejné                                                     |
| Šířka náhledu, mřížka, kulaté/čtvercové body                           | Stejné                                                      |
| Adresa: zápis adresy, odeslání na adresu, ignorování adresy            | Stejné (zapíná se v nastavení)                              |
| Export souboru `.led`                                                  | Stejné bajty, jaké se posílají přes USB                     |
| Odesílání přes USB HID a sériový port                                  | Stejné                                                      |
| Nový/Otevřít/Uložit/Uložit jako (`.tls`)                               | Stejné, jako `.ledbadge` (JSON). Staré soubory `.tls` se nenačítají |
| Vzhledy (skiny), 8 jazyků rozhraní, nápověda ve formátu Word           | Není součástí; rozhraní v angličtině                         |
| Ověřování licence přes místní službu TCP                               | Není součástí; jeho „bezpečnostní kód“ lze nastavit v nastavení |

## Nástroj pro příkazový řádek

`ledbadge_cli.py` (v sestavení jako `ledbadge-cli`) posílá data do jmenovky bez grafického
rozhraní, pro skripty a automatizaci:

```bash
python3 ledbadge_cli.py list                                   # připojené jmenovky
python3 ledbadge_cli.py send "Jan Novák" --mode still           # jméno, které se nehýbe
python3 ledbadge_cli.py send -m "Ahoj" --mode left --speed 6 -m "~0 LaskaKit" --mode still
python3 ledbadge_cli.py send -i obrazek.png --scale --mode still
python3 ledbadge_cli.py send "Ahoj" --output ahoj.led            # uložit místo odeslání
python3 ledbadge_cli.py send "Ahoj" --dry-run                    # zobrazit bajty
python3 ledbadge_cli.py send-file ahoj.led                       # odeslat soubor .led nebo projekt .ledbadge
```

Každé `-m` (text) nebo `-i` (obrázek) začíná novou zprávu a volby uvedené za ním platí pro
tuto zprávu. `python3 ledbadge_cli.py send --help` vypíše všechny volby.

## Vlastní software

[PROTOCOL.md](PROTOCOL.md) podrobně popisuje komunikační protokol jmenovky včetně
vzorového příkladu. [examples/minimal_send.py](examples/minimal_send.py) je krátký program
pro odesílání bez dalších závislostí, ze kterého můžete vyjít. Stejně jako zbytek
repozitáře je licencován pod GNU GPL v3.

## Licence

Copyright (C) 2026 LaskaKit.

Tento program je svobodný software šířený pod licencí GNU General Public License,
verze 3 nebo novější. Viz [LICENSE](LICENSE).

Název LaskaKit, logo LaskaKit a další ochranné známky laskakit.cz licence GPL nepokrývá
a bez svolení je nelze používat. Komponenty třetích stran a jejich licence jsou uvedeny
v `ledbadge/resources/THIRD_PARTY_NOTICES.txt` a v dialogu O aplikaci (About).

## Testy

```bash
.venv/bin/pip install pytest
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest
```

Nastavením `LEDBADGE_TEST_FONTLIB=/cesta/k/fontlib` se otestují i pixelová písma.
