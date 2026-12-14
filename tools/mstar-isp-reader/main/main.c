#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/i2c_master.h"
#include "driver/gpio.h"
#include "driver/usb_serial_jtag.h"
#include "esp_log.h"
#include "esp_mac.h"

/* MStar ISP reader/writer. SDA=GPIO20 SCL=GPIO21 open-drain, pullups OFF.
 * flashrom mstarddc_spi + linux-chenxing.org SERDB 0x37 Stop MCU. */
#define SDA_IO 20
#define SCL_IO 21
#define ISP_ADDR 0x49
#define SERDB_ADDR 0x59

static i2c_master_bus_handle_t bus;
static uint32_t clk_hz = 100000;
static int pullups = 0;

static void out(const char *s) { usb_serial_jtag_write_bytes(s, strlen(s), pdMS_TO_TICKS(1000)); }

static esp_err_t bus_init(void) {
    if (bus) { i2c_del_master_bus(bus); bus = NULL; }
    i2c_master_bus_config_t c = {
        .i2c_port = 0, .sda_io_num = SDA_IO, .scl_io_num = SCL_IO,
        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = pullups,
    };
    return i2c_new_master_bus(&c, &bus);
}

static i2c_master_dev_handle_t dev_for(uint8_t a) {
    i2c_device_config_t d = { .dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = a, .scl_speed_hz = clk_hz };
    i2c_master_dev_handle_t h = NULL;
    if (i2c_master_bus_add_device(bus, &d, &h) != ESP_OK) return NULL;
    return h;
}

static int hexval(char c){ if(c>='0'&&c<='9')return c-'0'; c|=0x20; if(c>='a'&&c<='f')return c-'a'+10; return -1; }
static int parse_hex(const char *s, uint8_t *b, int max){ int n=0; while(*s==' ')s++; while(s[0]&&s[1]&&n<max){ int h=hexval(s[0]),l=hexval(s[1]); if(h<0||l<0)break; b[n++]=(h<<4)|l; s+=2; } return n; }

/* Allow ISP enter/exit/SPI bridge, and SERDB halt/control. SPI opcodes: read + WREN/WRDI/WRSR/SE/BE/PP. */
static int allowed_write(uint8_t a, const uint8_t *b, int n) {
    if (n < 1) return 0;
    if (a == SERDB_ADDR) {
        if (n==5 && memcmp(b,"SERDB",5)==0) return 1;
        /* single-byte SERDB cmds from linux-chenxing.org */
        if (n==1 && (b[0]==0x34||b[0]==0x35||b[0]==0x36||b[0]==0x37||
                     b[0]==0x45||b[0]==0x51||b[0]==0x53||b[0]==0x61||
                     b[0]==0x70||b[0]==0x71||
                     (b[0]>=0x80 && b[0]<=0x85))) return 1;
        /* bus access 0x10 + 2/4 addr + optional data */
        if (b[0]==0x10 && n>=3 && n<=68) return 1;
        return 0;
    }
    if (a != ISP_ADDR) return 0;
    if (n==5 && memcmp(b,"MSTAR",5)==0) return 1;
    if (n==1 && (b[0]==0x11 || b[0]==0x12 || b[0]==0x20 || b[0]==0x21 ||
                 b[0]==0x22 || b[0]==0x23 || b[0]==0x24 || b[0]==0x25)) return 1;
    if (b[0]!=0x10 || n<2 || n>270) return 0;
    uint8_t op=b[1];
    if (op==0x03||op==0x0B||op==0x9F||op==0x05||op==0x06||op==0x04||
        op==0x01||op==0x20||op==0xD8||op==0xC7||op==0x02||op==0x35) return 1;
    return 0;
}

static char line[1600];
static uint8_t buf[700];
static char hexout[1600];

static void send_hex(const char *pfx, const uint8_t *d, int n) {
    static const char *H="0123456789abcdef"; int p=0;
    p += sprintf(hexout, "%s", pfx);
    for (int i=0;i<n;i++){ hexout[p++]=H[d[i]>>4]; hexout[p++]=H[d[i]&15]; }
    hexout[p++]='\n'; hexout[p]=0; out(hexout);
}

static esp_err_t isp_xfer(i2c_master_dev_handle_t h, const uint8_t *w, int wn, uint8_t *r, int rn) {
    if (rn) return i2c_master_transmit_receive(h, w, wn, r, rn, 500);
    return i2c_master_transmit(h, w, wn, 500);
}

static esp_err_t spi_read(i2c_master_dev_handle_t h, uint32_t addr, uint8_t *dst, int len) {
    uint8_t w[5] = {0x10, 0x03, (addr>>16)&0xff, (addr>>8)&0xff, addr&0xff};
    uint8_t rd = 0x11, end = 0x12;
    esp_err_t e = isp_xfer(h, w, 5, NULL, 0);
    if (e==ESP_OK) e = isp_xfer(h, &rd, 1, dst, len);
    esp_err_t e2 = isp_xfer(h, &end, 1, NULL, 0);
    return e!=ESP_OK ? e : e2;
}

static void handle(char *l) {
    char cmd = l[0]; char tmp[96];
    if (cmd=='P') { uint8_t m[6]; esp_read_mac(m, ESP_MAC_BASE);
        sprintf(tmp,"PONG mstar-isp-reader mac=%02x:%02x:%02x:%02x:%02x:%02x clk=%lu pu=%d\n",m[0],m[1],m[2],m[3],m[4],m[5],(unsigned long)clk_hz,pullups); out(tmp); return; }
    if (cmd=='C') { clk_hz = strtoul(l+1,NULL,10)*1000; if(clk_hz<10000)clk_hz=10000; if(clk_hz>400000)clk_hz=400000; sprintf(tmp,"OK clk=%lu\n",(unsigned long)clk_hz); out(tmp); return; }
    if (cmd=='U') { pullups = atoi(l+1)?1:0; esp_err_t e=bus_init(); sprintf(tmp,"OK pu=%d init=%s\n",pullups,esp_err_to_name(e)); out(tmp); return; }
    if (cmd=='L') {
        if (bus) { i2c_del_master_bus(bus); bus=NULL; }
        gpio_reset_pin(SDA_IO); gpio_reset_pin(SCL_IO);
        gpio_set_direction(SDA_IO, GPIO_MODE_INPUT); gpio_set_direction(SCL_IO, GPIO_MODE_INPUT);
        gpio_set_pull_mode(SDA_IO, GPIO_FLOATING); gpio_set_pull_mode(SCL_IO, GPIO_FLOATING);
        vTaskDelay(pdMS_TO_TICKS(5)); int sh=0,ch=0;
        for(int i=0;i<1000;i++){ sh+=gpio_get_level(SDA_IO); ch+=gpio_get_level(SCL_IO); esp_rom_delay_us(100);}
        gpio_set_pull_mode(SDA_IO, GPIO_PULLDOWN_ONLY); gpio_set_pull_mode(SCL_IO, GPIO_PULLDOWN_ONLY);
        vTaskDelay(pdMS_TO_TICKS(5)); int sd=0,cd=0;
        for(int i=0;i<1000;i++){ sd+=gpio_get_level(SDA_IO); cd+=gpio_get_level(SCL_IO); esp_rom_delay_us(100);}
        gpio_set_pull_mode(SDA_IO, GPIO_FLOATING); gpio_set_pull_mode(SCL_IO, GPIO_FLOATING);
        esp_err_t e=bus_init();
        sprintf(tmp,"LEVELS float sda=%d scl=%d pulldown sda=%d scl=%d (of 1000) init=%s\n",sh,ch,sd,cd,esp_err_to_name(e)); out(tmp); return; }
    if (cmd=='S') { int p=sprintf(hexout,"SCAN");
        for (int a=0x08;a<0x78;a++) if (i2c_master_probe(bus,a,50)==ESP_OK) p+=sprintf(hexout+p," %02x",a);
        hexout[p++]='\n'; hexout[p]=0; out(hexout); return; }
    if (cmd=='A') { int a=strtol(l+1,NULL,16); esp_err_t e=i2c_master_probe(bus,a,50); sprintf(tmp,"ACK %02x %s\n",a,e==ESP_OK?"yes":esp_err_to_name(e)); out(tmp); return; }
    if (cmd=='W' || cmd=='X') {
        char *p=l+1; int a=strtol(p,&p,16); int rn=0; if(cmd=='X') rn=strtol(p,&p,10);
        int n=parse_hex(p,buf,270);
        if (!allowed_write(a,buf,n) || rn>512) { out("ERR forbidden\n"); return; }
        i2c_master_dev_handle_t h=dev_for(a); if(!h){out("ERR dev\n");return;}
        esp_err_t e=isp_xfer(h,buf,n,buf+280,rn); i2c_master_bus_rm_device(h);
        if (e!=ESP_OK){ sprintf(tmp,"ERR %s\n",esp_err_to_name(e)); out(tmp); return; }
        if (rn) send_hex("D ",buf+280,rn); else out("OK\n"); return; }
    if (cmd=='F') {
        char *p=l+1; uint32_t addr=strtoul(p,&p,16); int len=strtol(p,&p,10); if(len<1||len>512){out("ERR len\n");return;}
        i2c_master_dev_handle_t h=dev_for(ISP_ADDR); if(!h){out("ERR dev\n");return;}
        esp_err_t e=ESP_FAIL; for(int t=0;t<3&&e!=ESP_OK;t++) e=spi_read(h,addr,buf,len);
        i2c_master_bus_rm_device(h);
        if (e!=ESP_OK){ sprintf(tmp,"ERR %s\n",esp_err_to_name(e)); out(tmp); return; }
        send_hex("D ",buf,len); return; }
    out("ERR unknown\n");
}

void app_main(void) {
    usb_serial_jtag_driver_config_t uc = { .rx_buffer_size = 2048, .tx_buffer_size = 4096 };
    usb_serial_jtag_driver_install(&uc);
    esp_log_level_set("*", ESP_LOG_NONE);
    gpio_set_pull_mode(SDA_IO, GPIO_FLOATING); gpio_set_pull_mode(SCL_IO, GPIO_FLOATING);
    esp_err_t e = bus_init();
    char b[80]; sprintf(b,"\nREADY mstar-isp-writer init=%s\n", esp_err_to_name(e)); out(b);
    int n=0; uint8_t c;
    while (1) {
        if (usb_serial_jtag_read_bytes(&c,1,portMAX_DELAY)!=1) continue;
        if (c=='\r') continue;
        if (c=='\n') { line[n]=0; if(n) handle(line); n=0; continue; }
        if (n < (int)sizeof(line)-1) line[n++]=c;
    }
}
