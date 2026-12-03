# RS-FSXCS-N01 Weather Station Tool

![LaskaKit](packaging/laskakit-logo.png)

Navrhla společnost **LaskaKit s.r.o.** ([www.laskakit.cz](https://www.laskakit.cz))

Malá desktopová aplikace pro čtení údajů a konfiguraci integrované ultrazvukové meteostanice **Renke RS-FSXCS-N01** (rychlost a směr větru, teplota, vlhkost, tlak a podle modelu také hluk, PM2.5/PM10 nebo CO2, osvětlení, srážky, sluneční záření a kompas) přes **převodník USB na RS485**, například běžné převodníky s čipem CH340. Jde o otevřenou náhradu výrobcova nástroje „485 Parameter Configuration Tool“, který funguje jen ve Windows. Aplikace běží na Linuxu, Windows i macOS a pro každý operační systém se distribuuje jako jediný přenosný soubor, takže není potřeba nic instalovat.

## Funkce

- Automatické rozpoznání převodníků USB na RS485 (CH340, CP2102, FTDI, Prolific)
- **Find sensor** (Najít senzor): prohledá všechny sériové porty USB při všech přenosových rychlostech (1200 až 115200) s adresami 1, 0xFF a broadcast, podobně jako tlačítko „test baud rate“ v nástroji výrobce. Nalezené stanice se zobrazí na začátku seznamu portů jako „Weather Station 1“, „Weather Station 2“ atd. a aplikace se automaticky připojí k první z nich
- Senzory, které stanice nemá, jsou zašedlé s označením „not detected“ (nezjištěno)
- Jednorázové čtení nebo průběžné dotazování v nastaveném intervalu
- Změna **adresy** Modbus a **přenosové rychlosti**
- Kalibrace: otočení směru větru o 180°, nulování rychlosti větru, vynulování srážek, citlivost optického srážkoměru
- Záznam do CSV s časovými značkami
- Volitelné zobrazení surových rámců Modbus pro hledání chyb v zapojení
- Korektní reakce na odpojení převodníku

## Ke stažení

Hotové soubory najdete ve složce `PC Program`, vedle této složky se zdrojovým kódem.

| Platforma | Soubor | Požadavky |
| --- | --- | --- |
| Linux (x86_64) | `RS-FSXCS-N01_Weather_Station-<verze>-x86_64.AppImage` | glibc 2.28 nebo novější (Fedora 29+, Ubuntu 18.10+, Debian 10+, RHEL 8+), X11 nebo Wayland |
| Windows (x64) | `RS-FSXCS-N01_Weather_Station-<verze>-windows-x64.exe` | Windows 10 (verze 1809 nebo novější) nebo Windows 11 |
| macOS | `RS-FSXCS-N01_Weather_Station-<verze>-macos-universal.zip` | macOS 12 Monterey nebo novější, Apple Silicon i Intel |

### Linux

```bash
chmod +x RS-FSXCS-N01_Weather_Station-*-x86_64.AppImage
./RS-FSXCS-N01_Weather_Station-*-x86_64.AppImage
```

AppImage funguje v prostředích s X11 i s Waylandem. V relaci Wayland běží jako nativní aplikace pro Wayland a v případě potřeby přejde na XWayland. Chcete-li vynutit jedno nebo druhé, spusťte ji s `QT_QPA_PLATFORM=xcb` (X11) nebo `QT_QPA_PLATFORM=wayland`.

Váš uživatel potřebuje přístup k sériovým portům. Na distribucích založených na Fedoře (včetně Ultramarine) a na většině ostatních:

```bash
sudo usermod -aG dialout $USER
```

Poté se odhlaste a znovu přihlaste. Pokud se převodník na vteřinu objeví a pak zmizí, může si ho zabírat služba pro Braillovo písmo `brltty`; pokud Braillský řádek nepoužíváte, pomůže `sudo dnf remove brltty` (nebo obdobný příkaz vaší distribuce).

Pokud váš systém AppImage vůbec neumí připojit (například v některých kontejnerech), spusťte ji s parametrem `--appimage-extract-and-run`.

### Windows

Soubor `.exe` spusťte přímo. První spuštění trvá několik sekund, protože se aplikace nejprve rozbalí. Windows obvykle nainstalují ovladač CH340 automaticky přes Windows Update; pokud se převodník ve Správci zařízení neobjeví jako port COM, nainstalujte ovladač CH340 z webu společnosti WCH. SmartScreen může varovat před nepodepsanou aplikací: zvolte „Další informace“ a pak „Přesto spustit“.

### macOS

Rozbalte archiv a přesuňte aplikaci do složky Aplikace. Stejná aplikace běží nativně na Macích s Apple Silicon i s procesorem Intel. macOS obsahuje ovladač CH340; převodník se zobrazí jako `cu.wchusbserial...` nebo `cu.usbserial...`.

Aplikace není podepsaná společností Apple, proto macOS první spuštění zablokuje. Zkuste ji jednou otevřít, pak přejděte do **Nastavení systému > Soukromí a zabezpečení**, sjeďte dolů a klikněte na **Přesto otevřít**. Případně před prvním spuštěním zadejte v Terminálu:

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

1. Připojte převodník (nebo převodníky) a stiskněte **Find sensor** (Najít senzor). Aplikace prohledá všechny sériové porty USB (a vybraný port, pokud nejde o port USB) a připojí se k první nalezené meteostanici s přenosovou rychlostí a adresou, na kterých stanice odpověděla. Během hledání mějte ke každému převodníku RS485 připojenou jen jednu stanici.
2. Pokud aplikace najde více stanic, přesunou se na začátek seznamu portů jako „Weather Station 1“, „Weather Station 2“ atd., například `/dev/ttyUSB0 - Weather Station 1` (ve Windows `COM3 - Weather Station 1`). Vyberte jinou stanici a stiskněte **Connect** (Připojit); její přenosová rychlost a adresa se vyplní automaticky.
3. Pokud port, přenosovou rychlost a adresu znáte, můžete hledání vynechat: vyberte port, nastavte hodnoty a stiskněte **Connect** (Připojit).
4. Na kartě **Measurements** (Měření) stiskněte **Read once** (Přečíst jednou) nebo **Start polling** (Spustit dotazování). Pomocí **Log to CSV...** (Záznam do CSV) můžete ukládat naměřené hodnoty do souboru.
5. Na kartě **Settings and calibration** (Nastavení a kalibrace) můžete změnit adresu a přenosovou rychlost a spustit kalibrace.

Hledání trvá přibližně 8 sekund pro každý port bez stanice, protože je nutné vyzkoušet všechny přenosové rychlosti. Hledání zrušíte tlačítkem **Stop search** (Zastavit hledání).

Zaškrtnutím **Show raw Modbus frames** (Zobrazit surové rámce Modbus) uvidíte každý požadavek a odpověď v šestnáctkovém tvaru, což pomáhá odhalit problémy se zapojením nebo adresou.

### Senzory, které stanice nemá

Stanice nemá žádný registr, ze kterého by šlo zjistit, jaké senzory obsahuje. Senzor, který daný model nemá, místo toho trvale hlásí klidovou hodnotu: 0, u hluku 30 dB. Aplikace kartu senzoru zašedí a označí jako „not detected“ (nezjištěno), dokud mají všechna čtení od připojení tuto klidovou hodnotu. Jakmile poprvé přijde skutečná hodnota, karta se natrvalo vrátí do normálního stavu. Po najetí myší na kartu se zobrazí, proč je zašedlá.

Osvětlení, sluneční záření a srážky mohou mít hodnotu 0 i u stanice, která tyto senzory má: osvětlení a záření ukazují v noci 0 a srážky ukazují 0, dokud nezaprší (nebo po vynulování srážek). Tyto karty proto mohou být zpočátku zašedlé a vrátí se do normálu, jakmile bude světlo nebo zaprší. Vítr se nikdy nezašedí, protože ho mají všechny modely.

U variant s CO2 obsahují registry PM2.5 a PM10 koncentraci CO2 v ppm.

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

Soubory pro vydání se sestavují skripty ve složce [`scripts/`](scripts/README.md). Všechny tři platformy se sestavují na jediném počítači s Linuxem x86_64:

- **Linux:** přenosný Python s osekaným PySide6, zabalený do AppImage. Záměrně používá grafické knihovny a knihovny C++ systému, takže funguje se současnými grafickými ovladači i na novějších distribucích.
- **Windows:** PyInstaller spuštěný pod Wine, výsledkem je jediný soběstačný soubor `.exe`.
- **macOS:** jedna univerzální aplikace `.app` s nativními interprety Pythonu pro Apple Silicon i Intel. K sestavení není potřeba Mac, ale po změnách je vhodné ji vyzkoušet na skutečném Macu.

Všechny tři sestavíte spuštěním tohoto příkazu ve složce `weather-station-source`:

```bash
scripts/build_all.sh
```

Skript si při prvním spuštění stáhne vše potřebné (pro sestavení pro Windows musí být nainstalováno Wine) a hotové balíčky uloží do `build/out/`. V [`scripts/README.md`](scripts/README.md) (v angličtině) najdete požadavky pro jednotlivé distribuce, postup pro sestavení jen jedné platformy a popis testovacích skriptů. Mezi testy je i simulovaná meteostanice pro testování hledání bez hardwaru.

Starší skripty zůstávají ve složce `packaging/` (`build_appimage.sh` pro Linux, `build.py` pro Windows a macOS) spolu s workflow pro GitHub v `.github/workflows/build.yml`. Používají PyInstaller na každém operačním systému zvlášť. Jejich AppImage přibaluje vlastní běhové prostředí C++ a vyžaduje glibc 2.35 nebo novější, proto se doporučují sestavení ze složky `scripts/`.

## Struktura projektu

```
src/weather_station.py          aplikace
scripts/                        sestavení vydání pro všechny tři platformy a testy (viz scripts/README.md)
packaging/build_appimage.sh     starší sestavení AppImage pro Linux
packaging/build.py              starší sestavení pro Windows / macOS
packaging/weather-station.*     ikona aplikace (zdrojové SVG, PNG) a položka pro plochu (.desktop)
packaging/laskakit-*.png        logo LaskaKit (dialog O aplikaci) a srdíčko (odznak na ikoně)
.github/workflows/build.yml     starší sestavení pro všechny platformy v CI
```

## Licence

Copyright (C) 2026 LaskaKit s.r.o.

Tento program je svobodný software: můžete jej šířit a upravovat podle podmínek GNU General Public License, jak ji zveřejnila Free Software Foundation, a to buď verze 3 této licence, nebo (podle vaší volby) kterékoli pozdější verze. Úplné znění najdete v souboru [LICENSE](LICENSE). (Tento překlad je pouze informativní; právně závazné je anglické znění licence.)

Název, logo a symbol srdce LaskaKit jsou ochranné známky společnosti LaskaKit s.r.o. Nevztahuje se na ně licence GPL a v upravených verzích je nelze používat způsobem, který by naznačoval podporu ze strany LaskaKit s.r.o. Renke a RS-FSXCS-N01 jsou názvy společnosti Shandong Renke Control Technology Co., Ltd.; tento projekt s ní není nijak spojen.

Spustitelné soubory obsahují Qt a PySide6, které jsou licencovány pod LGPL v3, a běhové prostředí Pythonu pod licencí PSF. Tyto licence jsou slučitelné s šířením tohoto programu pod GPL v3.
