/*
 * Shanktuary Force Plate — ESP32 Firmware
 *
 * Reads 8 bar load cells via ADS1256 (SPI) and 2 beam load cells via HX711 (GPIO).
 * Sends binary frames over USB serial at ~80 Hz.
 *
 * Frame format (little-endian):
 *   0xAA 0x55           sync header       (2 bytes)
 *   uint32 timestamp_us micros()          (4 bytes)
 *   int32  ch0..ch7     ADS1256 counts    (32 bytes)  — bar cells
 *   int32  beam0        HX711 #1 counts   (4 bytes)   — left foot beam
 *   int32  beam1        HX711 #2 counts   (4 bytes)   — right foot beam
 *   uint8  checksum     XOR of bytes 0-45 (1 byte)
 *   Total: 47 bytes per frame
 *
 * ADS1256 channel mapping:
 *   CH0 = left foot top-left      CH4 = right foot top-left
 *   CH1 = left foot top-right     CH5 = right foot top-right
 *   CH2 = left foot bottom-left   CH6 = right foot bottom-left
 *   CH3 = left foot bottom-right  CH7 = right foot bottom-right
 *
 * Wiring:
 *   ADS1256     ESP32
 *   -------     -----
 *   SCLK        GPIO 18
 *   DIN (MOSI)  GPIO 23
 *   DOUT (MISO) GPIO 19
 *   CS           GPIO 5
 *   DRDY         GPIO 4
 *   PDWN        tie to 5V (or leave unconnected)
 *   5V          ESP32 VIN (5V)
 *   GND         ESP32 GND
 *
 *   HX711 #1 (left beam)   HX711 #2 (right beam)
 *   -----------------       ------------------
 *   DOUT  GPIO 25           DOUT  GPIO 27
 *   SCK   GPIO 26           SCK   GPIO 14
 */

#include <Arduino.h>
#include <SPI.h>
#include <cstring>

// --- Pin Definitions ---
#define ADS_CS    5
#define ADS_DRDY  4
// No RESET pin on this board — uses PDWN (tie to 5V or leave floating)

#define HX711_1_DOUT 25
#define HX711_1_SCK  26
#define HX711_2_DOUT 27
#define HX711_2_SCK  14

// --- ADS1256 Registers ---
#define REG_STATUS  0x00
#define REG_MUX     0x01
#define REG_ADCON   0x02
#define REG_DRATE   0x03

// --- ADS1256 Commands ---
#define CMD_RREG    0x10
#define CMD_WREG    0x50
#define CMD_RDATA   0x01
#define CMD_SYNC    0xFC
#define CMD_WAKEUP  0x00
#define CMD_SELFCAL 0xF0
#define CMD_SDATAC  0x0F

// --- ADS1256 Data Rates ---
// Using 1000 SPS: scanning 8 channels = ~125 Hz per channel (plenty for 80 Hz output)
#define DRATE_1000SPS  0xA1
#define DRATE_2000SPS  0xB0
#define DRATE_500SPS   0x92

// --- ADS1256 PGA Gain ---
// PGA=64 is good for load cells (~20mV full scale output)
#define PGA_1   0x00
#define PGA_2   0x01
#define PGA_4   0x02
#define PGA_8   0x03
#define PGA_16  0x04
#define PGA_32  0x05
#define PGA_64  0x06

#define ACTIVE_PGA PGA_64

// --- Frame Constants ---
#define SYNC_0       0xAA
#define SYNC_1       0x55
#define FRAME_SIZE   47
#define NUM_CHANNELS 8

// --- Timing ---
#define TARGET_HZ       80
#define FRAME_INTERVAL  (1000000UL / TARGET_HZ)  // microseconds

// --- Globals ---
int32_t adc_values[NUM_CHANNELS];
int32_t beam_values[2];
uint8_t frame_buf[FRAME_SIZE];
uint32_t last_frame_us = 0;

// ============================================================
// ADS1256 Low-Level
// ============================================================

void ads_write_reg(uint8_t reg, uint8_t value) {
    digitalWrite(ADS_CS, LOW);
    SPI.transfer(CMD_WREG | reg);
    SPI.transfer(0x00);  // write 1 register
    SPI.transfer(value);
    digitalWrite(ADS_CS, HIGH);
    delayMicroseconds(10);
}

uint8_t ads_read_reg(uint8_t reg) {
    digitalWrite(ADS_CS, LOW);
    SPI.transfer(CMD_RREG | reg);
    SPI.transfer(0x00);
    delayMicroseconds(10);
    uint8_t val = SPI.transfer(0x00);
    digitalWrite(ADS_CS, HIGH);
    return val;
}

void ads_send_cmd(uint8_t cmd) {
    digitalWrite(ADS_CS, LOW);
    SPI.transfer(cmd);
    digitalWrite(ADS_CS, HIGH);
    delayMicroseconds(10);
}

bool ads_wait_drdy(uint32_t timeout_ms = 500) {
    uint32_t start = millis();
    while (digitalRead(ADS_DRDY) == HIGH) {
        if (millis() - start > timeout_ms) {
            return false;  // timed out — ADS1256 not responding
        }
    }
    return true;
}

int32_t ads_read_data() {
    digitalWrite(ADS_CS, LOW);
    SPI.transfer(CMD_RDATA);
    delayMicroseconds(10);

    uint32_t msb  = SPI.transfer(0x00);
    uint32_t mid  = SPI.transfer(0x00);
    uint32_t lsb  = SPI.transfer(0x00);
    digitalWrite(ADS_CS, HIGH);

    // 24-bit two's complement → sign-extend to 32-bit
    int32_t value = (msb << 16) | (mid << 8) | lsb;
    if (value & 0x800000) {
        value |= 0xFF000000;  // sign extend
    }
    return value;
}

void ads_set_channel(uint8_t ch) {
    // This board has per-channel GND pins (differential pairs).
    // Each load cell connects to AINx(+) and its adjacent GND(-).
    // For the ADS1256 MUX: positive = AIN(ch), negative = AINCOM (0x08).
    // The board ties each channel's GND to AINCOM internally.
    uint8_t mux = (ch << 4) | 0x08;  // 0x08 = AINCOM
    ads_write_reg(REG_MUX, mux);
    ads_send_cmd(CMD_SYNC);
    delayMicroseconds(4);
    ads_send_cmd(CMD_WAKEUP);
}

int32_t ads_read_channel(uint8_t ch) {
    ads_set_channel(ch);
    if (!ads_wait_drdy(100)) return 0;
    return ads_read_data();
}

bool ads_ok = false;

void ads_init() {
    pinMode(ADS_CS, OUTPUT);
    pinMode(ADS_DRDY, INPUT);

    digitalWrite(ADS_CS, HIGH);

    // Wait for ADS1256 power-on reset (min 30ms, be generous)
    delay(500);

    Serial.println("ADS1256: init start");
    Serial.print("ADS1256: DRDY pin = ");
    Serial.println(digitalRead(ADS_DRDY));

    // Wait for DRDY to go low (power-on self-cal complete)
    if (!ads_wait_drdy(2000)) {
        Serial.println("ADS1256: initial DRDY timeout");
    }

    // Stop continuous read mode
    ads_send_cmd(CMD_SDATAC);
    delay(50);

    // Write all config registers in a single multi-register write
    // This is more reliable than individual writes on some boards.
    // Write 4 registers starting at STATUS (0x00): STATUS, MUX, ADCON, DRATE
    digitalWrite(ADS_CS, LOW);
    SPI.transfer(CMD_WREG | REG_STATUS);  // start at STATUS
    SPI.transfer(0x03);                    // write 4 registers (n-1 = 3)
    SPI.transfer(0x06);                    // STATUS: buffer enabled, auto-cal off
    SPI.transfer(0x08);                    // MUX: AIN0 vs AINCOM (default)
    SPI.transfer(ACTIVE_PGA);             // ADCON: PGA gain
    SPI.transfer(DRATE_1000SPS);          // DRATE: 1000 SPS
    digitalWrite(ADS_CS, HIGH);
    delay(10);

    // Read back all 4 registers to verify
    uint8_t regs[4];
    digitalWrite(ADS_CS, LOW);
    SPI.transfer(CMD_RREG | REG_STATUS);
    SPI.transfer(0x03);  // read 4 registers
    delayMicroseconds(10);
    for (int i = 0; i < 4; i++) {
        regs[i] = SPI.transfer(0x00);
    }
    digitalWrite(ADS_CS, HIGH);

    Serial.print("ADS1256: STATUS=0x"); Serial.print(regs[0], HEX);
    Serial.print(" MUX=0x"); Serial.print(regs[1], HEX);
    Serial.print(" ADCON=0x"); Serial.print(regs[2], HEX);
    Serial.print(" DRATE=0x"); Serial.println(regs[3], HEX);

    if (regs[3] != DRATE_1000SPS) {
        Serial.println("ADS1256: WARNING — DRATE did not stick, retrying...");
        ads_write_reg(REG_DRATE, DRATE_1000SPS);
        delay(10);
        uint8_t drate2 = ads_read_reg(REG_DRATE);
        Serial.print("ADS1256: DRATE retry = 0x");
        Serial.println(drate2, HEX);
    }

    // Self-calibrate
    ads_send_cmd(CMD_SELFCAL);
    delay(100);
    if (ads_wait_drdy(2000)) {
        Serial.println("ADS1256: init OK");
        ads_ok = true;
    } else {
        Serial.println("ADS1256: DRDY timeout after selfcal — check wiring!");
        ads_ok = false;
    }

    // Read one channel as a sanity check
    int32_t test_val = ads_read_channel(0);
    Serial.print("ADS1256: CH0 test read = ");
    Serial.println(test_val);
}

void ads_read_all_channels() {
    for (uint8_t ch = 0; ch < NUM_CHANNELS; ch++) {
        adc_values[ch] = ads_read_channel(ch);
    }
}

// ============================================================
// HX711 Low-Level
// ============================================================

void hx711_init(int dout_pin, int sck_pin) {
    pinMode(dout_pin, INPUT);
    pinMode(sck_pin, OUTPUT);
    digitalWrite(sck_pin, LOW);
}

bool hx711_ready(int dout_pin) {
    return digitalRead(dout_pin) == LOW;
}

int32_t hx711_read(int dout_pin, int sck_pin) {
    // Wait for ready (non-blocking check — caller should verify ready first)
    if (!hx711_ready(dout_pin)) {
        return 0;
    }

    int32_t value = 0;

    // Read 24 bits
    for (int i = 0; i < 24; i++) {
        digitalWrite(sck_pin, HIGH);
        delayMicroseconds(1);
        value = (value << 1) | digitalRead(dout_pin);
        digitalWrite(sck_pin, LOW);
        delayMicroseconds(1);
    }

    // 25th pulse: set gain to 128 for next read (channel A, gain 128)
    digitalWrite(sck_pin, HIGH);
    delayMicroseconds(1);
    digitalWrite(sck_pin, LOW);
    delayMicroseconds(1);

    // Sign-extend 24-bit to 32-bit
    if (value & 0x800000) {
        value |= 0xFF000000;
    }

    return value;
}

void read_beam_cells() {
    if (hx711_ready(HX711_1_DOUT)) {
        beam_values[0] = hx711_read(HX711_1_DOUT, HX711_1_SCK);
    }
    if (hx711_ready(HX711_2_DOUT)) {
        beam_values[1] = hx711_read(HX711_2_DOUT, HX711_2_SCK);
    }
}

// ============================================================
// Frame Builder
// ============================================================

void build_frame() {
    uint8_t idx = 0;

    // Sync header
    frame_buf[idx++] = SYNC_0;
    frame_buf[idx++] = SYNC_1;

    // Timestamp (microseconds)
    uint32_t ts = micros();
    memcpy(&frame_buf[idx], &ts, 4);
    idx += 4;

    // 8 bar cell channels (ADS1256)
    for (int i = 0; i < NUM_CHANNELS; i++) {
        memcpy(&frame_buf[idx], &adc_values[i], 4);
        idx += 4;
    }

    // 2 beam cells (HX711)
    memcpy(&frame_buf[idx], &beam_values[0], 4);
    idx += 4;
    memcpy(&frame_buf[idx], &beam_values[1], 4);
    idx += 4;

    // Checksum: XOR of all preceding bytes
    uint8_t chk = 0;
    for (int i = 0; i < idx; i++) {
        chk ^= frame_buf[i];
    }
    frame_buf[idx++] = chk;
}

// ============================================================
// Setup & Loop
// ============================================================

void setup() {
    Serial.begin(921600);  // fast baud for 80 Hz binary frames

    SPI.begin();
    // ADS1256 max SCLK = f_CLKIN/4 = 7.68MHz/4 = 1.92MHz
    // Start conservative at 1MHz for reliability with breadboard wiring
    SPI.beginTransaction(SPISettings(1000000, SPI_MSBFIRST, SPI_MODE1));

    ads_init();

    hx711_init(HX711_1_DOUT, HX711_1_SCK);
    hx711_init(HX711_2_DOUT, HX711_2_SCK);

    beam_values[0] = 0;
    beam_values[1] = 0;

    last_frame_us = micros();
}

void loop() {
    uint32_t now = micros();

    if (now - last_frame_us >= FRAME_INTERVAL) {
        last_frame_us = now;

        ads_read_all_channels();
        read_beam_cells();
        build_frame();

        Serial.write(frame_buf, FRAME_SIZE);
    }
}
