# ZH-SOIL7 Soil Monitor

![LaskaKit](packaging/laskakit-logo.png)

Navrženo společností **LaskaKit s.r.o.** ([www.laskakit.cz](https://www.laskakit.cz))

[English version](README.md)

Malá desktopová aplikace pro čtení půdního senzoru **ZH-SOIL7** 7v1 (teplota, vlhkost, vodivost, pH a k tomu odhadovaná salinita a N/P/K) přes **převodník USB na RS485**, například běžné převodníky s čipem CH340. Běží na Linuxu, Windows i macOS a distribuuje se jako jediný přenosný spustitelný soubor, takže není potřeba nic instalovat.

## Funkce

- Automatické rozpoznání převodníků USB na RS485 (CH340, CP2102, FTDI, Prolific)
- Tlačítko "Find sensor" (Najít senzor), které zkusí adresu 0x02 (výchozí podle datasheetu), 0x01 a broadcast 0x00
- Jednorázové čtení nebo průběžné dotazování v nastaveném intervalu
- Funguje ve všech třech pracovních režimech senzoru, včetně úsporného režimu 2, který vyžaduje probouzecí dotaz
- Záznam do CSV s časovými značkami
- Volitelné zobrazení surových Modbus rámců pro hledání chyb v zapojení
- Korektní reakce na odpojení převodníku

Salinitu ani dusík, fosfor a draslík senzor přímo neměří. Odhaduje je z vodivosti, proto je aplikace označuje "est." (odhad) a je třeba je brát jen jako orientační hodnoty.

## Ke stažení

| Platforma | Soubor |
| --- | --- |
| Linux (x86_64) | `ZH-SOIL7_Soil_Monitor-<verze>-x86_64.AppImage` |
| Windows (x64) | `ZH-SOIL7_Soil_Monitor-<verze>-windows-x64.exe` |
| macOS | `ZH-SOIL7_Soil_Monitor-<verze>-macos-<architektura>.zip` |

### Linux

```bash
chmod +x ZH-SOIL7_Soil_Monitor-*-x86_64.AppImage
./ZH-SOIL7_Soil_Monitor-*-x86_64.AppImage
```

Váš uživatel potřebuje přístup k sériovým portům. Na distribucích založených na Fedoře (včetně Ultramarine) a na většině ostatních:

```bash
sudo usermod -aG dialout $USER
```

Poté se odhlaste a znovu přihlaste. Pokud se převodník na vteřinu objeví a pak zmizí, může si ho zabírat služba pro braillské displeje `brltty`. Pokud braillský displej nepoužíváte, problém vyřeší `sudo dnf remove brltty` (nebo obdobný příkaz vaší distribuce).

Pokud se AppImage odmítne spustit s chybou FUSE, nainstalujte FUSE 2 (`sudo dnf install fuse fuse-libs`), nebo ji spusťte s parametrem `--appimage-extract-and-run`.

AppImage je sestavena proti poměrně nové verzi glibc. Verze sestavená přiloženým workflow GitHub Actions (na základě Ubuntu 22.04) běží na většině distribucí z roku 2022 a novějších.

### Windows

Soubor `.exe` stačí přímo spustit. Windows obvykle nainstaluje ovladač CH340 automaticky přes Windows Update. Pokud se převodník ve Správci zařízení nezobrazí jako port COM, nainstalujte ovladač CH340 z webu výrobce WCH. SmartScreen může varovat před nepodepsanou aplikací: zvolte "Další informace" a poté "Přesto spustit".

### macOS

Rozbalte archiv a přesuňte aplikaci do složky Aplikace. macOS 11 a novější obsahuje ovladač CH340, převodník se zobrazí jako `cu.wchusbserial...` nebo `cu.usbserial...`. Protože aplikace není podepsaná, je při prvním spuštění potřeba kliknout pravým tlačítkem a zvolit "Otevřít", případně použít:

```bash
xattr -dr com.apple.quarantine "/Applications/ZH-SOIL7 Soil Monitor.app"
```

## Zapojení

| Vodič senzoru | Připojit na |
| --- | --- |
| Červený | Napájení + (3,3 až 24 V DC) |
| Černý | Napájení - **a zároveň** GND převodníku |
| Žlutý | A převodníku (někdy značeno D+ nebo 485+) |
| Zelený | B převodníku (někdy značeno D- nebo 485-) |
| Hnědý, bílý | Nepoužívá se (analogové výstupy u analogových verzí) |

Převodník USB senzor nenapájí. Pokud senzor neodpovídá, nejčastěji pomůže prohodit A a B, protože výrobci je neoznačují jednotně.

Výchozí nastavení komunikace: Modbus-RTU, 9600 Bd, 8N1, adresa 0x02.

## Používání aplikace

1. Připojte převodník, vyberte jeho port (obvykle se vybere automaticky) a stiskněte **Connect** (Připojit).
2. Pokud si nejste jisti adresou, stiskněte **Find sensor** (Najít senzor).
3. Stiskněte **Read once** (Přečíst jednou) nebo **Start polling** (Spustit dotazování).
4. Tlačítkem **Log to CSV...** (Záznam do CSV) ukládáte měření do souboru.

Zaškrtnutím **Show raw Modbus frames** (Zobrazit surové Modbus rámce) uvidíte každý dotaz a odpověď v hexadecimálním tvaru, což pomáhá odhalit problémy se zapojením nebo adresou.

## Spuštění ze zdrojového kódu

Vyžaduje Python 3.9 nebo novější.

```bash
pip install -r requirements.txt
python3 src/soil_monitor.py
```

Na systémech založených na Fedoře můžete místo toho použít balíček distribuce: `sudo dnf install python3-pyside6`.

## Sestavení spustitelných souborů

PyInstaller neumí křížovou kompilaci, takže každý spustitelný soubor je nutné sestavit na jeho vlastním operačním systému.

**Linux AppImage** (vyžaduje `python3`, `curl` a při prvním spuštění přístup k internetu):

```bash
./packaging/build_appimage.sh
```

Aby byla podpora X11 soběstačná, mějte na sestavovacím stroji nainstalovanou knihovnu `libxcb-cursor` (Fedora: `xcb-util-cursor`, Debian/Ubuntu: `libxcb-cursor0`). Skript ji přibalí.

**Windows a macOS:**

```bash
pip install -r requirements.txt pyinstaller pillow
python packaging/build.py
```

Výsledky najdete ve složce `dist/`.

**Všechny tři najednou:** nahrajte projekt na GitHub. Workflow v `.github/workflows/build.yml` při každém pushi sestaví všechny platformy a když nahrajete tag, například `v1.0.0`, přiloží spustitelné soubory k vydání (release).

## Struktura projektu

```
src/soil_monitor.py          samotná aplikace
packaging/build_appimage.sh  sestavení Linux AppImage
packaging/build.py           sestavení pro Windows / macOS
packaging/soil-monitor.*     ikona aplikace (zdrojové SVG, PNG) a položka pro menu (.desktop)
packaging/laskakit-*.png     logo LaskaKit (okno O aplikaci) a srdce (odznak na ikoně)
.github/workflows/build.yml  sestavení pro všechny platformy v CI
```

## Licence

Copyright (C) 2026 LaskaKit s.r.o.

Tento program je svobodný software: můžete jej šířit a/nebo upravovat za podmínek GNU General Public License, jak ji zveřejnila Free Software Foundation, a to buď verze 3 této licence, nebo (podle vaší volby) kterékoli pozdější verze. Plné znění najdete v souboru [LICENSE](LICENSE).

Název LaskaKit, logo a symbol srdce jsou ochranné známky společnosti LaskaKit s.r.o. Nevztahuje se na ně licence GPL a v upravených verzích je nelze používat způsobem, který by naznačoval podporu ze strany LaskaKit s.r.o.

Spustitelné soubory obsahují Qt a PySide6 pod licencí LGPL v3 a běhové prostředí Pythonu pod licencí PSF. Tyto licence jsou slučitelné s šířením tohoto programu pod GPL v3.

*Právně závazné je anglické znění licence GPL v3 v souboru LICENSE. Tento překlad slouží pouze pro informaci.*
