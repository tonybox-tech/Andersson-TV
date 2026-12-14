# ISP-koppling: ESP32-C3 till VGA-portens DDC-stift

ISP-flashningen görs genom TV:ns VGA-port (DE-15), som exponerar MStar-chipets DDC/I²C-buss. Chassit behöver inte öppnas.

| ESP32-C3 | VGA DE-15-stift | Signal |
|---|---|---|
| GPIO20 | **stift 12** | DDC SDA (I²C-data) |
| GPIO21 | **stift 15** | DDC SCL (I²C-klocka) |
| GND | **stift 5 eller 10** | Jord |

## Kontroll mot standardens DE-15-pinout

Enligt VESA DDC2-pinouten för DE-15 gäller:

- stift 12 = SDA (I²C-data)
- stift 15 = SCL (I²C-klocka)
- stift 5 och 10 = jord
- stift 9 = +5 V (DDC)

Källa: <https://pinoutguide.com/Video/VGA15_pinout.shtml>

> **Obs:** I arbetsanteckningarna stod stift 15 som SDA och stift 12 som SCL. Det är **omvänt** mot standarden. Tabellen ovan följer standarden: SDA på stift 12, SCL på stift 15. Vilka stift som faktiskt användes på den här TV:n är inte dokumenterat med mätning i loggarna.

## Övrigt

- ESP-firmwaren `mstar-isp-reader` använder SDA = GPIO20 och SCL = GPIO21, open-drain, med interna pull-ups avstängda.
- MStar ISP svarar på I²C-adress 0x49 och SERDB (stoppa MCU) på 0x59. Flashens JEDEC-id är `ef4016`.
- **Skicka aldrig 0x24 (ISP exit).** Gör en power-cycle av TV:n i stället.
- TV:n ska ha strömmen på (standby) under ISP-arbetet.

Foto av inkopplingen: [images/vga-esp32-connection.jpg](../images/vga-esp32-connection.jpg).
