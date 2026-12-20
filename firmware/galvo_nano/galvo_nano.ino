/*
  galvo_nano.ino  -  Laptop -> Nano -> MCP4922 -> TL084 (+/-5 V) -> galvo driver
  Serial: 115200 baud, one command per line, every command answers "ok..." or "err...".
  Coordinates: 0..4095 per axis. Which code is the mirror centre depends on DIRECT_DRIVE below:
    DIRECT_DRIVE 1: DAC wired straight to the driver (no TL084). 0 = 0 V = centre, 4095 = +5 V.
                    Only one quadrant of the scan field is reachable.
    DIRECT_DRIVE 0: through the TL084 level shifter. 2048 = 0 V = centre, 0 = -5 V, 4095 = +5 V.
  The mode is reported in the ready line and in the '?' status ("mode=direct" or "mode=shift").

  Commands:
    P x y [l]  stop pattern, ramp smoothly to (x,y), laser l=0/1 on arrival
    L l        laser on/off (only when no pattern is running)
    C          clear pattern buffer
    A x y [l]  append point (l = laser on for that point)
    R pps      run stored pattern at pps points/second (100..20000)
    S          stop pattern, laser off, hold position
    H          stop, laser off, return to centre
    ?          status

  Wiring:
    D13 SCK  -> MCP4922 pin 4 (SCK)
    D11 MOSI -> MCP4922 pin 5 (SDI)
    D10      -> MCP4922 pin 3 (/CS)
    D8       -> MCP4922 pin 8 (/LDAC)
    D5       -> laser TTL input (optional)
    5V       -> MCP4922 pins 1, 9, 11, 13     GND -> MCP4922 pin 12
*/
#include <SPI.h>
#include <ctype.h>
#include <stdlib.h>

#define CS_LOW()    (PORTB &= ~_BV(PB2))   // D10
#define CS_HIGH()   (PORTB |=  _BV(PB2))
#define LDAC_LOW()  (PORTB &= ~_BV(PB0))   // D8
#define LDAC_HIGH() (PORTB |=  _BV(PB0))
#define LASER_ON()  (PORTD |=  _BV(PD5))   // D5
#define LASER_OFF() (PORTD &= ~_BV(PD5))

const uint16_t MAX_PTS   = 300;     // 1.2 KB of the Nano's 2 KB RAM
const uint16_t LASER_BIT = 0x8000;  // stored in bit 15 of X

// 1 = no TL084 yet (DAC -> driver directly). Set to 0 once the TL084 level shifter is fitted.
#define DIRECT_DRIVE 1
#if DIRECT_DRIVE
const uint16_t CENTER_CODE = 0;      // 0 V
#define MODE_STR "direct"
#else
const uint16_t CENTER_CODE = 2048;   // 2.5 V from the DAC = 0 V after the TL084
#define MODE_STR "shift"
#endif

volatile uint16_t bufX[MAX_PTS];
volatile uint16_t bufY[MAX_PTS];
volatile uint16_t nPts = 0;
volatile uint16_t idx = 0;
volatile bool running = false;
uint16_t curX = CENTER_CODE;
uint16_t curY = CENTER_CODE;

static inline void spi16(uint16_t w) {
  SPDR = w >> 8;   while (!(SPSR & _BV(SPIF)));
  SPDR = w & 0xFF; while (!(SPSR & _BV(SPIF)));
}

// MCP4922 control bits: A/B select, BUF=0 (Vref = VDD), GA=1 (1x gain), SHDN=1 (active)
static inline void setXY(uint16_t x, uint16_t y) {
  CS_LOW(); spi16(0x3000 | (x & 0x0FFF)); CS_HIGH();   // channel A = X
  CS_LOW(); spi16(0xB000 | (y & 0x0FFF)); CS_HIGH();   // channel B = Y
  LDAC_LOW();
  __asm__ __volatile__("nop\n\tnop\n\t");
  LDAC_HIGH();                                          // both outputs change together
}

ISR(TIMER1_COMPA_vect) {
  uint16_t x = bufX[idx];
  uint16_t y = bufY[idx];
  setXY(x, y);
  if (x & LASER_BIT) LASER_ON(); else LASER_OFF();
  if (++idx >= nPts) idx = 0;
}

void stopPattern() {
  TIMSK1 &= ~_BV(OCIE1A);
  LASER_OFF();
  if (running && nPts) {
    uint16_t last = idx ? idx - 1 : nPts - 1;
    curX = bufX[last] & 0x0FFF;
    curY = bufY[last];
  }
  running = false;
}

bool startPattern(long pps) {
  if (nPts == 0 || pps < 100 || pps > 20000) return false;
  stopPattern();
  TCCR1A = 0;
  TCCR1B = _BV(WGM12) | _BV(CS11);          // CTC mode, prescaler 8 -> 2 MHz tick
  OCR1A  = (uint16_t)(2000000UL / (unsigned long)pps - 1);
  TCNT1  = 0;
  idx    = 0;
  TIFR1  = _BV(OCF1A);
  running = true;
  TIMSK1 |= _BV(OCIE1A);
  return true;
}

void moveTo(uint16_t tx, uint16_t ty) {      // ramp so the mirrors are not slammed
  int32_t dx = (int32_t)tx - (int32_t)curX;
  int32_t dy = (int32_t)ty - (int32_t)curY;
  int32_t adx = labs(dx);
  int32_t ady = labs(dy);
  int32_t dist = (adx > ady) ? adx : ady;
  uint16_t steps = (uint16_t)(dist / 40 + 1);
  for (uint16_t i = 1; i <= steps; i++) {
    int32_t nx = (int32_t)curX + dx * (int32_t)i / (int32_t)steps;
    int32_t ny = (int32_t)curY + dy * (int32_t)i / (int32_t)steps;
    setXY((uint16_t)nx, (uint16_t)ny);
    delayMicroseconds(100);
  }
  curX = tx;
  curY = ty;
}

uint16_t clampCode(long v) {
  if (v < 0) return 0;
  if (v > 4095) return 4095;
  return (uint16_t)v;
}

void handle(char *s) {
  char c = toupper(s[0]);
  long v[3] = {0, 0, 0};
  int n = 0;
  char *p = s + 1;
  while (n < 3) {
    char *e;
    long t = strtol(p, &e, 10);
    if (e == p) break;
    v[n++] = t;
    p = e;
  }

  switch (c) {
    case 'P':
      if (n < 2) { Serial.println(F("err P x y [l]")); return; }
      stopPattern();
      moveTo(clampCode(v[0]), clampCode(v[1]));
      if (n >= 3 && v[2]) LASER_ON();
      Serial.println(F("ok"));
      break;
    case 'L':
      if (running) { Serial.println(F("err running")); return; }
      if (n >= 1 && v[0]) LASER_ON(); else LASER_OFF();
      Serial.println(F("ok"));
      break;
    case 'C':
      stopPattern();
      nPts = 0;
      Serial.println(F("ok"));
      break;
    case 'A':
      if (n < 2) { Serial.println(F("err A x y [l]")); return; }
      if (running) stopPattern();
      if (nPts >= MAX_PTS) { Serial.println(F("err full")); return; }
      bufX[nPts] = clampCode(v[0]) | ((n >= 3 && v[2]) ? LASER_BIT : 0);
      bufY[nPts] = clampCode(v[1]);
      nPts++;
      Serial.println(F("ok"));
      break;
    case 'R':
      if (n < 1 || !startPattern(v[0])) {
        Serial.println(F("err R pps (100..20000), need points"));
        return;
      }
      Serial.println(F("ok"));
      break;
    case 'S':
      stopPattern();
      Serial.println(F("ok"));
      break;
    case 'H':
      stopPattern();
      moveTo(CENTER_CODE, CENTER_CODE);
      Serial.println(F("ok"));
      break;
    case '?':
      Serial.print(F("ok run="));
      Serial.print(running ? 1 : 0);
      Serial.print(F(" n="));
      Serial.print((unsigned int)nPts);
      Serial.print(F(" x="));
      Serial.print(curX);
      Serial.print(F(" y="));
      Serial.print(curY);
      Serial.println(F(" mode=" MODE_STR));
      break;
    default:
      Serial.println(F("err unknown"));
  }
}

char line[48];
uint8_t len = 0;

void setup() {
  pinMode(8, OUTPUT);
  pinMode(5, OUTPUT);
  LDAC_HIGH();
  LASER_OFF();
  SPI.begin();                                        // D10/D11/D13 become outputs
  SPI.beginTransaction(SPISettings(8000000, MSBFIRST, SPI_MODE0));
  CS_HIGH();
  setXY(CENTER_CODE, CENTER_CODE);                    // centre on boot
  Serial.begin(115200);
  Serial.println(F("ok galvo ready mode=" MODE_STR));
}

void loop() {
  while (Serial.available()) {
    char ch = (char)Serial.read();
    if (ch == '\n' || ch == '\r') {
      if (len) { line[len] = 0; handle(line); len = 0; }
    } else if (len < sizeof(line) - 1) {
      line[len++] = ch;
    }
  }
}
