# RS-FSXCS-N01 Weather Station Tool

![LaskaKit](packaging/laskakit-logo.png)

Navrhla společnost **LaskaKit s.r.o.** ([www.laskakit.cz](https://www.laskakit.cz))

Malá desktopová aplikace pro čtení údajů a konfiguraci integrované ultrazvukové meteostanice **Renke RS-FSXCS-N01** (rychlost a směr větru, teplota, vlhkost, tlak a podle modelu také hluk, PM2.5/PM10 nebo CO2, osvětlení, srážky, sluneční záření a kompas) přes **převodník USB na RS485**, například běžné převodníky s čipem CH340. Jde o otevřenou náhradu výrobcova nástroje „485 Parameter Configuration Tool“, který funguje jen ve Windows. Aplikace běží na Linuxu, Windows i macOS a distribuuje se jako jediný přenosný spustitelný soubor, takže není potřeba nic instalovat.

## Funkce

- Automatické rozpoznání převodníků USB na RS485 (CH340, CP2102, FTDI, Prolific)
- **Find sensor** (Najít senzor): vyzkouší všechny přenosové rychlosti (1200 až 115200) a adresy 1, 0xFF a broadcast, podobně jako tlačítko „test baud rate“ v nástroji výrobce
- Jednorázové čtení nebo průběžné dotazování v nastaveném intervalu
- Změna **adresy** Modbus a **přenosové rychlosti**
- Kalibrace: otočení směru větru o 180°, nulování rychlosti větru, vynulování srážek, citlivost optického srážkoměru
- Záznam do CSV s časovými značkami
- Volitelné zobrazení surových rámců Modbus pro hledání chyb v zapojení
- Korektní reakce na odpojení převodníku

## Ke stažení

| Platforma | Soubor |
| --- | --- |
| Linux (x86_64) | `RS-FSXCS-N01_Weather_Station-<verze>-x86_64.AppImage` |
| Windows (x64) | `RS-FSXCS-N01_Weather_Station-<verze>-windows-x64.exe` |
| macOS | `RS-FSXCS-N01_Weather_Station-<verze>-macos-<architektura>.zip` |

### Linux

```bash
chmod +x RS-FSXCS-N01_Weather_Station-*-x86_64.AppImage
./RS-FSXCS-N01_Weather_Station-*-x86_64.AppImage
```

Váš uživatel potřebuje přístup k sériovým portům. Na distribucích založených na Fedoře (včetně Ultramarine) a na většině ostatních:

```bash
sudo usermod -aG dialout $USER
```

Poté se odhlaste a znovu přihlaste. Pokud se převodník na vteřinu objeví a pak zmizí, může si ho zabírat služba pro Braillovo písmo `brltty`; pokud Braillský řádek nepoužíváte, pomůže `sudo dnf remove brltty` (nebo obdobný příkaz vaší distribuce).

Pokud AppImage odmítne spustit s chybou FUSE, buď nainstalujte FUSE 2 (`sudo dnf install fuse fuse-libs`), nebo ji spusťte s parametrem `--appimage-extract-and-run`.

### Windows

Soubor `.exe` spusťte přímo. Windows obvykle nainstalují ovladač CH340 automaticky přes Windows Update; pokud se převodník ve Správci zařízení neobjeví jako port COM, nainstalujte ovladač CH340 z webu společnosti WCH. SmartScreen může varovat před nepodepsanou aplikací: zvolte „Další informace“ a pak „Přesto spustit“.

### macOS

Rozbalte archiv a přesuňte aplikaci do složky Aplikace. macOS 11 a novější obsahují ovladač CH340; převodník se zobrazí jako `cu.wchusbserial...` nebo `cu.usbserial...`. Protože aplikace není podepsaná, při prvním spuštění na ni klikněte pravým tlačítkem a zvolte „Otevřít“, případně použijte:

```bash
xattr -dr com.apple.quarantine "/Applications/RS-FSXCS-N01 Weather Station Tool.app"
```

## Zapojení

| Vodič senzoru | Připojit na |
| --- | --- |
| Hnědý | Napájení + (10 až 30 V DC) |
| Černý | Napájení - **a** GND převodníku |
| Žlutý (nebo zelený) | A převodníku (někdy označeno D+ nebo 485+) |
| Modrý | B převodníku (někdy označeno D- nebo 485-) |

Převodník USB senzor nenapájí. Pokud nic neodpovídá, nejčastěji pomůže prohodit A a B, protože je výrobci označují nejednotně.

Tovární nastavení: Modbus-RTU, **4800 Bd**, 8N1, adresa **1**.

## Používání aplikace

1. Připojte převodník, vyberte jeho port (obvykle je vybrán automaticky) a stiskněte **Connect** (Připojit).
2. Pokud si nejste jisti přenosovou rychlostí nebo adresou, stiskněte **Find sensor** (Najít senzor). Během hledání mějte připojený jen jeden senzor.
3. Na kartě **Measurements** (Měření) stiskněte **Read once** (Přečíst jednou) nebo **Start polling** (Spustit dotazování). Pomocí **Log to CSV...** (Záznam do CSV) můžete ukládat naměřené hodnoty do souboru.
4. Na kartě **Settings and calibration** (Nastavení a kalibrace) můžete změnit adresu a přenosovou rychlost a spustit kalibrace.

Zaškrtnutím **Show raw Modbus frames** (Zobrazit surové rámce Modbus) uvidíte každý požadavek a odpověď v šestnáctkovém tvaru, což pomáhá odhalit problémy se zapojením nebo adresou.

Modely, kterým některé senzory chybí, pro ně vracejí pevné hodnoty (například hluk 30 dB nebo 0). U variant s CO2 obsahují registry PM2.5 a PM10 koncentraci CO2 v ppm.

## Registry

Podle uživatelské příručky Renke RS-FSXCS-N01-* V1.8. Registry typu holding, funkce 0x03 (pro 500 až 515 funguje i 0x04), zápis funkcí 0x06.

| Registr | Obsah | Měřítko |
| --- | --- | --- |
| 500 (0x01F4) | Rychlost větru | m/s × 10 |
| 501 | Síla větru | stupeň Beaufortovy stupnice |
| 502 | Směr větru, 8 stupňů | 0 = S, 2 = V ... |
| 503 | Směr větru | stupně, 0 = sever, po směru hodinových ručiček |
| 504 | Vlhkost | %RH × 10 |
| 505 | Teplota | °C × 10, se znaménkem |
| 506 | Hluk | dB × 10 |
| 507 | PM2.5 (nebo CO2) | µg/m³ (ppm) |
| 508 | PM10 (nebo CO2) | µg/m³ (ppm) |
| 509 | Tlak vzduchu | kPa × 10 |
| 510, 511 | Osvětlení, horní a dolní slovo | lx |
| 512 | Osvětlení | stovky lx |
| 513 | Srážky | mm × 10 |
| 514 | Úhel elektronického kompasu | stupně × 100 |
| 515 | Celkové sluneční záření | W/m² |
| 0x6000 | Posun směru větru | 0 = normální, 1 = otočeno o 180° |
| 0x6001 | Nulování rychlosti větru | zapište 0xAA, počkejte 10 s |
| 0x6002 | Vynulování srážek | zapište 0x5A |
| 0x6003 | Citlivost optického srážkoměru | výchozí 0x11, nižší = citlivější |
| 0x07D0 | Adresa zařízení | 1 až 254 |
| 0x07D1 | Kód přenosové rychlosti | 0 = 2400, 1 = 4800, 2 = 9600, 3 = 19200, 4 = 38400, 5 = 57600, 6 = 115200, 7 = 1200 |

Registry adresy a přenosové rychlosti (0x07D0, 0x07D1) jsou společné konfigurační registry zařízení Renke. V příručce V1.8 uvedeny nejsou, proto je aplikace nejprve přečte a tlačítko **Write baud rate** (Zapsat přenosovou rychlost) zpřístupní jen tehdy, když kód hlášený senzorem odpovídá rychlosti, kterou skutečně komunikuje.

## Spuštění ze zdrojového kódu

Vyžaduje Python 3.9 nebo novější.

```bash
pip install -r requirements.txt
python3 src/weather_station.py
```

Na systémech založených na Fedoře můžete místo toho použít balíček distribuce: `sudo dnf install python3-pyside6`.

## Sestavení spustitelných souborů

PyInstaller neumí křížovou kompilaci, takže každý spustitelný soubor je nutné sestavit na jeho vlastním operačním systému.

**Linux AppImage** (při prvním spuštění potřebuje `python3`, `curl` a přístup k internetu):

```bash
./packaging/build_appimage.sh
```

Aby podpora X11 byla soběstačná, mějte na sestavovacím počítači nainstalovanou knihovnu `libxcb-cursor` (Fedora: `xcb-util-cursor`, Debian/Ubuntu: `libxcb-cursor0`); skript ji přibalí.

**Windows a macOS:**

```bash
pip install -r requirements.txt pyinstaller pillow
python packaging/build.py
```

Výsledky najdete ve složce `dist/`.

**Všechny tři najednou:** nahrajte projekt na GitHub. Workflow v `.github/workflows/build.yml` při každém push sestaví všechny platformy a když nahrajete tag, například `v1.0.0`, připojí spustitelné soubory k vydání (release).

## Struktura projektu

```
src/weather_station.py          aplikace
packaging/build_appimage.sh     sestavení AppImage pro Linux
packaging/build.py              sestavení pro Windows / macOS
packaging/weather-station.*     ikona aplikace (zdrojové SVG, PNG) a položka pro plochu (.desktop)
packaging/laskakit-*.png        logo LaskaKit (dialog O aplikaci) a srdíčko (odznak na ikoně)
.github/workflows/build.yml     sestavení pro všechny platformy v CI
```

## Licence

Copyright (C) 2026 LaskaKit s.r.o.

Tento program je svobodný software: můžete jej šířit a upravovat podle podmínek GNU General Public License, jak ji zveřejnila Free Software Foundation, a to buď verze 3 této licence, nebo (podle vaší volby) kterékoli pozdější verze. Úplné znění najdete v souboru [LICENSE](LICENSE). (Tento překlad je pouze informativní; právně závazné je anglické znění licence.)

Název, logo a symbol srdce LaskaKit jsou ochranné známky společnosti LaskaKit s.r.o. Nevztahuje se na ně licence GPL a v upravených verzích je nelze používat způsobem, který by naznačoval podporu ze strany LaskaKit s.r.o. Renke a RS-FSXCS-N01 jsou názvy společnosti Shandong Renke Control Technology Co., Ltd.; tento projekt s ní není nijak spojen.

Spustitelné soubory obsahují Qt a PySide6, které jsou licencovány pod LGPL v3, a běhové prostředí Pythonu pod licencí PSF. Tyto licence jsou slučitelné s šířením tohoto programu pod GPL v3.
