# Andersson-TV

Dokumentation av läsning och flashning av SPI-flashen i en **Andersson L48510 FHD PVR** via ISP över VGA-portens DDC-stift, med en ESP32-C3 som brygga.

> Repot innehåller bara dokumentation, verktygskällkod och foton. **Inga firmware-dumpar eller arkiv finns här** – de är upphovsrättsskyddade. Filerna refereras bara med namn, storlek och SHA-256 (se [Filreferenser](#filreferenser) och [checksums.sha256](checksums.sha256)). Dumparna finns i det **privata** repot [tonybox-tech/Andersson-TV-dumps](https://github.com/tonybox-tech/Andersson-TV-dumps).

## TV:n

| | |
|---|---|
| Modell | Andersson L48510 FHD PVR |
| Moderkort | T.MSD309.BA3T (MStar MSD309) |
| Panel | LSC480HN02-G01 enligt listningen på remont-aud.net. Panelnamnet finns inte lagrat som text i firmwaren, så det är **inte bekräftat ur själva avbilden**. |
| Flash | Winbond W25Q32, JEDEC-id `ef4016`, 4 MiB (4 194 304 byte) |
| ISP-åtkomst | VGA-portens DDC-stift (I²C), MStar ISP på adress 0x49, SERDB på 0x59 |

## Problemet

- TV:n hade fastnat i **kanalsökningsläge**.
- Tidigare hade en **felaktig firmware, V390HJ1** (byggd för en annan TV/panel, DNS 39"), skrivits till flashen.

## Vad som gjordes

**Man pluggar in ESP32-C3 via VGA-porten och behöver därför inte ta isär panelen eller baksidan alls.**

![ESP32-C3 Super Mini inkopplad i VGA-portens DDC-stift för ISP-flashning – ingen demontering behövs.](images/vga-esp32-connection.jpg)

*ESP32-C3 Super Mini inkopplad i VGA-portens DDC-stift för ISP-flashning – ingen demontering behövs.*

Tidslinje, 13–14 december 2026 (svensk tid, Europe/Stockholm):

| När | Händelse |
|---|---|
| 13 dec, ca 22:42–23:01 | **ISP-läsning av originalflashen** över VGA-portens DDC-stift med ESP32-C3 som I²C-ISP-brygga (GPIO20 = SDA, GPIO21 = SCL). Två läsningar gjordes (`tv-isp-dump.bin` och `tv-isp-dump.bin.pass2`); båda hade läsfel och stämde inte överens inbördes (avvikelse i 512 st 4K-block). |
| 13 dec kväll – 14 dec 00:37 | **Skrivning av V390HJ1-avbilden** – fel firmware. Skrivningen fick göras om i flera omgångar. Slutverifieringen blev klar 00:37 den 14 dec med 0/0 avvikelser, dvs. den felaktiga avbilden låg korrekt skriven på chipet. |
| 14 dec, ca 03:20 | **Nedladdning av rätt L48510-dump** från remont-aud.net. |
| 14 dec, före 03:30 | **Analys:** L48510-avbilden är 4 194 304 byte och har giltiga CRC:er för MStar-segmenten. Den har samma layout och kod som originalets ISP-läsning. Nyckel- och inställningsområdena är unika per enhet och skiljer sig därför. Mot V390HJ1 skiljer sig ca **90,7 %** av bytena. |
| 14 dec 03:30 | **Flashning av hela L48510-avbilden** startade (förkontroll 03:30:21 bekräftade chip-id `ef4016`). |
| 14 dec 03:50:42 | Skrivpasset klart, **0 dåliga block**. |
| 14 dec 03:50–04:01 | Full omläsning (scan) från 0; nådde 88 % kl. 04:00:10 utan loggade fel. |
| 14 dec 04:02 | Den avslutande **dubbelverifieringen avbröts på begäran** innan den gav något resultat. |

### Resultat

TV:n startar nu med fungerande firmware och menyer. **Kanalsökningslåset är borta** – det åtgärdades genom att rätt firmware (L48510) flashades.

## Foton

### Översikt

![Baksidan av TV:n med moderkortet och kopplingen till VGA-porten där ISP-flashningen gjordes.](images/photo-1797217733833-0.jpg)

*Baksidan av TV:n med moderkortet och kopplingen till VGA-porten där ISP-flashningen gjordes.*

Flashningen görs genom VGA-portens DDC-stift (ESP32-C3 GPIO20 = SDA, GPIO21 = SCL, plus GND) **utan att chassit öppnas**. På fotot är bakstycket borttaget enbart för dokumentationens skull.

## Verktyg

- **ESP32-C3** med den egna firmwaren **`mstar-isp-reader`**, som fungerar som MStar ISP över VGA DDC – en I²C-brygga liknande en CH341A-programmerare, men över DDC. Källkod: [`tools/mstar-isp-reader/`](tools/mstar-isp-reader/).
- **Python-skript** `resume_loop.py` / `resume_loop_l48510.py` (samt det läsande `isp_dump.py`) med **pyserial**, körda i ESP-IDF 5.5:s Python-miljö. Ligger i [`tools/mstar-isp-reader/`](tools/mstar-isp-reader/).
- **Lenovo ThinkPad W540** (Linux) som värddator.
- **flashrom** nämndes, men det var inte flashrom som skrev chipet i den här körningen. flashrom är inte installerat på ThinkPaden och det finns inga flashrom-loggar i `~/tv-firmware`. Firmwarens källkod hänvisar till flashroms `mstarddc_spi`-protokoll och linux-chenxing.org:s SERDB-kommandon som referens för protokollet.

Kopplingen beskrivs i [docs/wiring.md](docs/wiring.md). Kommandona för förkontroll, ISP-läsning, skrivning och statuskontroll finns i [tools/README.md](tools/README.md).

### Säkerhet

> **Skicka aldrig kommando 0x24 (ISP exit) till det här kortet.** Avsluta i stället genom att bryta och slå på strömmen igen (power-cycle).
> `resume_loop_l48510.py` vägrar skicka 0x24, och `isp_dump.py` hoppar över ISP exit. Observera att ESP-firmwaren själv tillåter 0x24 om värden ber om det.

## Filreferenser

Inga av filerna nedan finns i repot. De finns i det privata repot [tonybox-tech/Andersson-TV-dumps](https://github.com/tonybox-tech/Andersson-TV-dumps) (kräver behörighet).

> **Vill du ha firmwarefilerna som faktiskt fungerar?** Säg bara till, så släpper Tony dem. Hör av dig via en [issue](https://github.com/tonybox-tech/Andersson-TV/issues) i det här repot.

| Fil | Storlek (byte) | SHA-256 | Kommentar |
|---|---:|---|---|
| `L48510_remont-aud_25Q32.rar` | 3 601 965 | `bf6283c8a5a0d8be8ec4df6527df2996c15390818cefaacc018d6f44c674cc10` | Nedladdat arkiv från remont-aud.net |
| `!--L48510.bin` (i arkivet) | 4 194 304 | `c9fc04e1ba33f90f764fb69d8b909bb6e5d19c7cc55cf1ab7fb5dab0d3bd374a` | Rätt firmware för L48510, flashad 14 dec |
| `~/Downloads/L48510_remont-aud_25Q32.bin` (ThinkPad) | 4 194 304 | `c9fc04e1ba33f90f764fb69d8b909bb6e5d19c7cc55cf1ab7fb5dab0d3bd374a` | Uppackad kopia på ThinkPaden, samma innehåll som `!--L48510.bin` |
| `tv-isp-dump.bin` | 4 194 304 | `4e5ba73d8a8a543b9275d85256e9298de97d033fba1cd2af9a8292c07473b89d` | Originalets ISP-läsning, pass 1 (läsfel) |
| `tv-isp-dump.bin.pass2` | 4 194 304 | `f297ba7073047e95ed2a511b1c17c36205870e6c3aab5752806d708d139cb9d8` | Originalets ISP-läsning, pass 2 (läsfel) |
| `T.MSD309.BA3T-V390HJ1-LE1_W25Q32B.BIN` | 4 194 304 | `4d20e77d875aa02bd765c3ec52677ebdc56bb56ce990f90b4db1b618f16cb91e` | **Fel firmware** (V390HJ1), skrevs tidigare |

Källa för L48510-dumpen: <https://remont-aud.net/dump/lcd_pdp_tv/prochee/anderson_l48510fhd_pvr_shassi_main_board_t_msd309_ba3t/248-1-0-69911>
