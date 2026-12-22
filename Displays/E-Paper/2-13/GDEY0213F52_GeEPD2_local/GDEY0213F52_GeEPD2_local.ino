/* Display test for Good Display GDEY0213F52
 * example from GxEPD2 library is used
 *
 * Board:   LaskaKit ESPink ESP32 e-Paper   https://www.laskakit.cz/laskakit-espink-esp32-e-paper-pcb-antenna/
 *          ESPink v2.x (ESP32) and v3.x (ESP32-S3) – pins are selected automatically by the chip
 * Display: Good Display GDEY0213F52        https://www.laskakit.cz/good-display-gdey0213f51-2-13--250x122--epaper-displej-4-barvy/
 *          2.13" 250x122, black/white/yellow/red, controller JD79676A
 *
 * GDEY0213F52 is NOT supported by the GxEPD2 driver GxEPD2_213c_GDEY0213F51 (JD79661).
 * It needs the driver files GxEPD2_213c_GDEY0213F52.h and GxEPD2_213c_GDEY0213F52.cpp,
 * which must be in the same folder as this sketch.
 * The panel supports full refresh only (no partial update), one refresh takes approx. 16 s.
 *
 * Arduino IDE: ESPink v2 -> "ESP32 Dev Module", ESPink v3 -> "ESP32S3 Dev Module"
 *              (for serial output over native USB on S3 enable "USB CDC On Boot")
 *
 * Email:podpora@laskakit.cz
 * Web:laskakit.cz
 */

// Display Library example for SPI e-paper panels from Dalian Good Display.
// Requires Adafruit_GFX and https://github.com/ZinggJM/GxEPD2 Author: Jean-Marc Zingg

#define ENABLE_GxEPD2_GFX 0

#include <GxEPD2_4C.h>
#include <SPI.h>
#include <Fonts/FreeMonoBold9pt7b.h>
#include "GxEPD2_213c_GDEY0213F52.h"   // local driver in the sketch folder

// ---------- Pins – selected automatically by the chip in Arduino IDE board settings ----------
#if defined(CONFIG_IDF_TARGET_ESP32S3)
  // ESPink v3.0 and above (ESP32-S3)
  #define BOARD_NAME "ESPink v3 (ESP32-S3)"
  #define EPD_MOSI  11
  #define EPD_SCK   12
  #define EPD_CS    10
  #define DC        48
  #define RST       45
  #define BUSY      38
  #define POWER     47
#elif defined(CONFIG_IDF_TARGET_ESP32)
  // ESPink v2.6 and earlier (ESP32)
  #define BOARD_NAME "ESPink v2 (ESP32)"
  #define EPD_MOSI  23
  #define EPD_SCK   18
  #define EPD_CS    5
  #define DC        17
  #define RST       16
  #define BUSY      4
  #define POWER     2
#else
  #error "Unsupported chip – select an ESP32 or ESP32-S3 board in Arduino IDE"
#endif
// ---------------------------------------------------------------------------------------------

GxEPD2_4C<GxEPD2_213c_GDEY0213F52, GxEPD2_213c_GDEY0213F52::HEIGHT> display(GxEPD2_213c_GDEY0213F52(EPD_CS, DC, RST, BUSY)); // GDEY0213F52 122x250, JD79676A

const char HelloWorld[] = "Hello World!";
const char HelloArduino[] = "Hello Arduino!";
const char HelloEpaper[] = "Hello E-Paper!";

void setup()
{
  Serial.begin(115200);
  Serial.println();
  Serial.println("setup");
  Serial.print("Board: "); Serial.println(BOARD_NAME);
  delay(100);

  // turn on power to display
  pinMode(POWER, OUTPUT);
  digitalWrite(POWER, HIGH);
  Serial.println("Display power ON");
  delay(1000);

  // SPI with explicit pins, so it works regardless of the board variant selected in Arduino IDE
  SPI.begin(EPD_SCK, -1, EPD_MOSI, EPD_CS); // SCK, MISO (not used), MOSI, CS
  display.init(115200, true, 2, false, SPI, SPISettings(4000000, MSBFIRST, SPI_MODE0));

  helloWorld();
  delay(1000);
  helloUpdateMode();
  delay(1000);
  helloColor(HelloArduino, GxEPD_RED);
  delay(1000);
  helloColor(HelloEpaper, GxEPD_YELLOW);
  delay(1000);
  showFont("FreeMonoBold9pt7b", &FreeMonoBold9pt7b);
  delay(1000);
  colorTest();
  delay(1000);
  deepSleepTest();

  display.hibernate();          // controller to deep sleep before cutting its power
  delay(100);
  digitalWrite(POWER, LOW);     // disable power supply for ePaper
  Serial.println("setup done");
}

void loop()
{
}

void helloWorld()
{
  display.setRotation(1);
  display.setFont(&FreeMonoBold9pt7b);
  display.setTextColor(GxEPD_BLACK);
  int16_t tbx, tby; uint16_t tbw, tbh;
  display.getTextBounds(HelloWorld, 0, 0, &tbx, &tby, &tbw, &tbh);
  // center bounding box by transposition of origin:
  uint16_t x = ((display.width() - tbw) / 2) - tbx;
  uint16_t y = ((display.height() - tbh) / 2) - tby;
  display.setFullWindow();
  display.firstPage();
  do
  {
    display.fillScreen(GxEPD_WHITE);
    display.setCursor(x, y);
    display.print(HelloWorld);
  }
  while (display.nextPage());
  Serial.println("helloWorld done");
}

// shows which update mode the driver reports (GDEY0213F52: "no partial mode")
void helloUpdateMode()
{
  const char fullscreen[] = "full screen update";
  const char* updatemode;
  if (display.epd2.hasFastPartialUpdate) updatemode = "fast partial mode";
  else if (display.epd2.hasPartialUpdate) updatemode = "slow partial mode";
  else updatemode = "no partial mode";
  display.setRotation(1);
  display.setFont(&FreeMonoBold9pt7b);
  display.setTextColor(GxEPD_BLACK);
  int16_t tbx, tby; uint16_t tbw, tbh;
  display.getTextBounds(fullscreen, 0, 0, &tbx, &tby, &tbw, &tbh);
  uint16_t utx = ((display.width() - tbw) / 2) - tbx;
  uint16_t uty = ((display.height() / 4) - tbh / 2) - tby;
  display.getTextBounds(updatemode, 0, 0, &tbx, &tby, &tbw, &tbh);
  uint16_t umx = ((display.width() - tbw) / 2) - tbx;
  uint16_t umy = ((display.height() * 3 / 4) - tbh / 2) - tby;
  display.getTextBounds(HelloWorld, 0, 0, &tbx, &tby, &tbw, &tbh);
  uint16_t hwx = ((display.width() - tbw) / 2) - tbx;
  uint16_t hwy = ((display.height() - tbh) / 2) - tby;
  display.setFullWindow();
  display.firstPage();
  do
  {
    display.fillScreen(GxEPD_WHITE);
    display.setCursor(hwx, hwy);
    display.print(HelloWorld);
    display.setCursor(utx, uty);
    display.print(fullscreen);
    display.setCursor(umx, umy);
    display.print(updatemode);
  }
  while (display.nextPage());
  Serial.println("helloUpdateMode done");
}

// centered text in the given color (full refresh, the panel has no partial update)
void helloColor(const char text[], uint16_t color)
{
  display.setRotation(1);
  display.setFont(&FreeMonoBold9pt7b);
  display.setTextColor(color);
  int16_t tbx, tby; uint16_t tbw, tbh;
  display.getTextBounds(text, 0, 0, &tbx, &tby, &tbw, &tbh);
  uint16_t x = ((display.width() - tbw) / 2) - tbx;
  uint16_t y = ((display.height() - tbh) / 2) - tby;
  display.setFullWindow();
  display.firstPage();
  do
  {
    display.fillScreen(GxEPD_WHITE);
    display.setCursor(x, y);
    display.print(text);
  }
  while (display.nextPage());
  Serial.print(text); Serial.println(" done");
}

void showFont(const char name[], const GFXfont* f)
{
  display.setFullWindow();
  display.setRotation(0);
  display.firstPage();
  do
  {
    display.fillScreen(GxEPD_WHITE);
    display.setTextColor(GxEPD_BLACK);
    display.setFont(f);
    display.setCursor(0, 0);
    display.println();
    display.println(name);
    display.println(" !\"#$%&'()*+,-./");
    display.println("0123456789:;<=>?");
    display.println("@ABCDEFGHIJKLMNO");
    display.println("PQRSTUVWXYZ[\\]^_");
    display.setTextColor(GxEPD_RED);
    display.println("`abcdefghijklmno");
    display.setTextColor(GxEPD_YELLOW);
    display.println("pqrstuvwxyz{|}~ ");
  }
  while (display.nextPage());
  Serial.println("showFont done");
}

// four horizontal bars: black, white, red, yellow – checks all colors of the panel
void colorTest()
{
  display.setRotation(1);
  display.setFullWindow();
  uint16_t h = display.height() / 4;
  display.firstPage();
  do
  {
    display.fillScreen(GxEPD_WHITE);
    display.fillRect(0, 0,     display.width(), h, GxEPD_BLACK);
    display.fillRect(0, h,     display.width(), h, GxEPD_WHITE);
    display.fillRect(0, 2 * h, display.width(), h, GxEPD_RED);
    display.fillRect(0, 3 * h, display.width(), display.height() - 3 * h, GxEPD_YELLOW);
    display.drawRect(0, 0, display.width(), display.height(), GxEPD_BLACK);
  }
  while (display.nextPage());
  Serial.println("colorTest done");
}

// prints text centered on 1 or 2 lines (helper for deepSleepTest)
void showTwoLines(const char line1[], const char line2[])
{
  display.setRotation(1);
  display.setFont(&FreeMonoBold9pt7b);
  display.setTextColor(GxEPD_BLACK);
  int16_t tbx, tby; uint16_t tbw, tbh;
  display.getTextBounds(line1, 0, 0, &tbx, &tby, &tbw, &tbh);
  uint16_t x1 = ((display.width() - tbw) / 2) - tbx;
  uint16_t y1 = ((display.height() / 3) - tbh / 2) - tby;
  display.getTextBounds(line2, 0, 0, &tbx, &tby, &tbw, &tbh);
  uint16_t x2 = ((display.width() - tbw) / 2) - tbx;
  uint16_t y2 = ((display.height() * 2 / 3) - tbh / 2) - tby;
  display.setFullWindow();
  display.firstPage();
  do
  {
    display.fillScreen(GxEPD_WHITE);
    display.setCursor(x1, y1);
    display.print(line1);
    display.setCursor(x2, y2);
    display.print(line2);
  }
  while (display.nextPage());
}

// controller deep sleep (hibernate) and wake up by the next drawing
void deepSleepTest()
{
  showTwoLines("hibernating ...", "");
  display.hibernate();
  delay(5000);
  showTwoLines("woke up", "from deep sleep");   // driver resets and re-inits the controller
  delay(5000);
  showTwoLines("hibernating ...", "again");
  Serial.println("deepSleepTest done");
}
