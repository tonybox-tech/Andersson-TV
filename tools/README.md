# Verktyg och kommandon: ISP-läsning och flashning av W25Q32 (ef4016)

All läsning och skrivning av TV:ns Winbond W25Q32 (JEDEC `ef4016`, 4 MiB) gjordes med det egna verktyget **`mstar-isp-reader`**: en ESP32-C3-firmware som fungerar som MStar ISP-brygga över VGA-portens DDC-stift (ESP32-C3 **GPIO20 = SDA**, **GPIO21 = SCL**), plus Python-skript på ThinkPaden som pratar med ESP:n över USB-serieport.

> **flashrom användes inte.** flashrom är inte installerat på ThinkPaden och det finns inga flashrom-loggar. Chipet lästes och skrevs med `mstar-isp-reader`.

Källkoden ligger i [`mstar-isp-reader/`](mstar-isp-reader/):
- `main/main.c` – ESP32-C3-firmwaren (ESP-IDF, mål `esp32c3`).
- `isp_dump.py` – läser hela flashen två gånger (endast läsning).
- `resume_loop.py` – skrivskriptet som användes för V390HJ1-avbilden (fel firmware).
- `resume_loop_l48510.py` – skrivskriptet som användes för L48510-avbilden, med `--img`/`--sha256`, förkontroll och skydd mot 0x24.

Kopplingen beskrivs i [docs/wiring.md](../docs/wiring.md).

## Förutsättningar

- ThinkPad W540 (Linux) med ESP-IDF 5.5:s Python-miljö, som innehåller pyserial:
  `PY=/home/tony/.espressif/python_env/idf5.5_py3.12_env/bin/python`
- ESP32-C3 med `mstar-isp-reader` ansluten via USB. Standardport i skripten är `/dev/ttyACM0` (kan ändras med `--port`). Använd `/dev/serial/by-id/...` om flera kort är inkopplade.
- ESP:n kopplad till VGA-portens DDC-stift: GPIO20 → SDA, GPIO21 → SCL, GND → jord.
- TV:n med strömmen på, i standby.

## Kommandon

Kommandona nedan motsvarar skriptens argument. De exakta kommandoraderna från körningen finns inte sparade i någon historik, men loggarna visar samma skript, avbild och sha256.

### 1. Förkontroll (ingen skrivning)

Kontrollerar att avbildens sha256 stämmer, att ESP:n svarar och att chipet har id `ef4016`:

```bash
cd ~/esp/mstar-isp-reader
$PY resume_loop_l48510.py --preflight \
  --img /home/tony/Downloads/L48510_remont-aud_25Q32.bin \
  --sha256 c9fc04e1ba33f90f764fb69d8b909bb6e5d19c7cc55cf1ab7fb5dab0d3bd374a
```

Förkontrollen 14 dec 03:30:21 gav `ACK 49 yes`, `PREFLIGHT RDID D ef4016` och `RDSR D b8`.

### 2. Läsning av flashen (ISP-läsning)

```bash
cd ~/esp/mstar-isp-reader
$PY isp_dump.py --port /dev/ttyACM0 --out /home/tony/tv-isp-dump.bin --khz 50 --wait 60
```

Skriptet går in i ISP-läge (`MSTAR` till 0x49), läser JEDEC-id och läser sedan hela flashen två gånger i block om 256 byte. Pass 1 sparas som `tv-isp-dump.bin` och pass 2 som `tv-isp-dump.bin.pass2`. Om passen skiljer sig skrivs `RESULT: MISMATCH ...`. ISP exit (0x24) skickas aldrig. `--probe-only` gör bara identifieringen.

Originalets två läsningar (13 dec 2026) hade läsfel och skilde sig i 512 st 4K-block.

### 3. Skrivning av L48510-avbilden

```bash
cd ~/esp/mstar-isp-reader
$PY -u resume_loop_l48510.py \
  --img /home/tony/Downloads/L48510_remont-aud_25Q32.bin \
  --sha256 c9fc04e1ba33f90f764fb69d8b909bb6e5d19c7cc55cf1ab7fb5dab0d3bd374a \
  --port /dev/ttyACM0 --khz 100
```

- `--img` (obligatorisk) måste vara exakt 4 MiB. Om `--sha256` anges och inte stämmer avslutas skriptet med `RESULT FAIL image sha256 mismatch`.
- `--from <hex>` (standard `0`) anger startsektor. `--arm <sekunder>` (standard 3600) anger hur länge skriptet väntar på att ISP-läget ska gå att gå in i.
- Skriptet går in i ISP-läge, stoppar MCU:n via SERDB (0x59), rensar skrivskyddet och skriver sektor för sektor (4 KiB) med kontrolläsning av varje sektor. Vid ISP-bortfall försöker det gå in i ISP-läget igen.
- Därefter görs en full omläsning (scan) från 0 och till sist **två verifieringspass**. Klart och godkänt skrivs som `DONE OK - flash matches image in both verify passes`.

L48510-körningen 14 dec 2026: start 03:30:29, skrivpasset klart 03:50:42 med 0 dåliga block, omläsningen nådde 88 %. Den avslutande dubbelverifieringen avbröts på begäran 04:02.

### 4. Statuskontroll under skrivningen

Skriptet `~/tv-firmware/l48510_status.sh` visar om skrivningen körs och de sista 15 raderna i den senaste skrivloggen:

```bash
~/tv-firmware/l48510_status.sh
# eller manuellt:
pgrep -af resume_loop_l48510.py
tail -n 15 "$(ls -t ~/tv-firmware/logs/l48510_write_*.log | head -1)"
```

## Säkerhet

> **Skicka aldrig kommando 0x24 (ISP exit) till det här kortet.** Avsluta med en power-cycle av TV:n i stället.

- `resume_loop_l48510.py` vägrar skicka 0x24 (`GUARD: refusing to send 0x24 command`), och `isp_dump.py` hoppar över ISP exit.
- ESP-firmwaren `main.c` tillåter själv 0x24 om värden ber om det, så skicka det inte manuellt.
- Gör alltid en säkerhetskopia (ISP-läsning) innan något skrivs, och kontrollera sha256 på avbilden innan den skrivs.
