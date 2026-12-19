// Unified Nut Sorter firmware - shared physical controller for modes 1, 2 and 3.
// Laptop owns mode-specific decisions; ESP32 executes one validated physical cycle.
// close shutter -> dispense -> stop motor -> capture+upload -> classify (laptop, UDP)
// -> align chute -> open shutter -> release -> close shutter -> confirm -> next cycle
// Put alongside board_config.h and camera_pins.h from your working sketch.
#include <Arduino.h>
#include "esp_camera.h"
#include "img_converters.h"
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiUdp.h>
#include <WebServer.h>
#include "board_config.h"

// ---------- network ----------
const char *WIFI_SSID = "Jishnu";
const char *WIFI_PASS = "7305479990";
const char *SERVER_URL = "http://10.225.134.33:8000/capture";
const uint16_t UDP_PORT = 4210;

// ---------- pins / PWM (camera XCLK keeps LEDC timer0/ch0) ----------
// GPIO12 is an ESP32 strapping pin: verify the motor driver does not pull it to the wrong boot level.
const int PIN_GATE = 13, PIN_CHUTE = 14, PIN_MOTOR = 12;
const int CH_GATE = 2, CH_CHUTE = 3;     // 50 Hz, shared timer1
const int CH_MOTOR = 4;                  // 20 kHz, timer2

// ---------- calibration (EDIT after bench tests) ----------
// Servo calibration: 1000 us = 0 deg, 2000 us = 180 deg.
const int GATE_OPEN_US = 2000;    // shutter open = 180 degrees
const int GATE_CLOSED_US = 1444; // shutter closed = 80 degrees
// Cycle interlock: shutter is closed before motor starts and is closed again after release.
const int BIN_US[5] = {900, 1200, 1500, 1800, 2100};   // chute aim for bins 0..4
const int BIN_REJECT_DEFAULT = 3; // configured destination arrives from laptop
// Low initial PWM for slow rotary-disc dispensing. Increase only if the
// motor cannot start reliably under the actual hopper load.
const int MOTOR_DUTY = 60;                 // 0..255 (~23.5% duty)
const uint32_t DISPENSE_MS = 1200, STOP_SETTLE_MS = 500, SERVO_MOVE_MS = 600,
               CHUTE_MOVE_MS = 700, RELEASE_MS = 800, NEXT_GAP_MS = 500,
               CLASS_TIMEOUT_MS = 10000;
const int MAX_EMPTY = 30;                   // consecutive "no nut" -> stop

enum State { IDLE, CLOSE_SHUTTER, DISPENSE, STOP_MOTOR, CAPTURE, WAIT_CLASS, ALIGN,
             OPEN_SHUTTER, RELEASE, CLOSE_AFTER_RELEASE, CONFIRM, FAULT };
const char *NAMES[] = {"IDLE","CLOSE_SHUTTER","DISPENSE","STOP_MOTOR","CAPTURE","WAIT_CLASS",
                       "ALIGN","OPEN_SHUTTER","RELEASE","CLOSE_AFTER_RELEASE","CONFIRM","FAULT"};

WebServer web(80);
WiFiUDP udp;
State state = IDLE;
uint32_t tState = 0, cycle = 0, done = 0, empties = 0, binCount[5] = {0}, imgSeq = 0;
bool continuous = false, servosReady = false, gotClass = false;
uint32_t lastAcceptedCycle = 0;
char lastClass[12] = "-", faultMsg[48] = "";
int curBin = -1;
bool stopAfterCycle = false;
char activeMode[20] = "UNSET";
uint8_t *lastJpg = nullptr; size_t lastLen = 0;

struct Ev { uint32_t id, ms; char txt[56]; } ring[20];
uint32_t evId = 0;
void evt(const char *fmt, ...) {
  Ev &e = ring[evId % 20]; e.id = ++evId; e.ms = millis();
  va_list a; va_start(a, fmt); vsnprintf(e.txt, sizeof(e.txt), fmt, a); va_end(a);
  Serial.printf("[%lu] %s\n", (unsigned long)e.ms, e.txt);
}

// ---------- PWM ----------
void pwmAttach(int pin, int ch, int hz, int bits) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttachChannel(pin, hz, bits, ch);
#else
  ledcSetup(ch, hz, bits); ledcAttachPin(pin, ch);
#endif
}
void pwmWrite(int pin, int ch, uint32_t d) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(pin, d);
#else
  ledcWrite(ch, d);
#endif
}
void servoUs(int pin, int ch, int us) {
  us = constrain(us, 600, 2400);
  pwmWrite(pin, ch, (uint32_t)us * 16383UL / 20000UL);
}

// Non-blocking gradual servo movement. The main state machine keeps running
// while each servo advances by a small pulse-width increment.
const int SERVO_STEP_US = 20;             // smaller = gentler/slower movement
const uint32_t SERVO_STEP_INTERVAL_MS = 20;
int gateCurrentUs = GATE_OPEN_US;
int chuteCurrentUs = BIN_US[BIN_REJECT_DEFAULT];
int gateTargetUs = GATE_OPEN_US;
int chuteTargetUs = BIN_US[BIN_REJECT_DEFAULT];
uint32_t gateNextStepMs = 0, chuteNextStepMs = 0;
bool gateMoving = false, chuteMoving = false;

void beginServoMove(bool gate, int targetUs) {
  targetUs = constrain(targetUs, 600, 2400);
  if (gate) {
    gateTargetUs = targetUs;
    gateMoving = (gateCurrentUs != gateTargetUs);
    gateNextStepMs = millis();
    if (!gateMoving) servoUs(PIN_GATE, CH_GATE, gateCurrentUs);
  } else {
    chuteTargetUs = targetUs;
    chuteMoving = (chuteCurrentUs != chuteTargetUs);
    chuteNextStepMs = millis();
    if (!chuteMoving) servoUs(PIN_CHUTE, CH_CHUTE, chuteCurrentUs);
  }
}

void updateServoMoves() {
  uint32_t now = millis();

  if (gateMoving && (int32_t)(now - gateNextStepMs) >= 0) {
    int delta = gateTargetUs - gateCurrentUs;
    if (abs(delta) <= SERVO_STEP_US) {
      gateCurrentUs = gateTargetUs;
      gateMoving = false;
    } else {
      gateCurrentUs += (delta > 0) ? SERVO_STEP_US : -SERVO_STEP_US;
    }
    servoUs(PIN_GATE, CH_GATE, gateCurrentUs);
    gateNextStepMs = now + SERVO_STEP_INTERVAL_MS;
  }

  if (chuteMoving && (int32_t)(now - chuteNextStepMs) >= 0) {
    int delta = chuteTargetUs - chuteCurrentUs;
    if (abs(delta) <= SERVO_STEP_US) {
      chuteCurrentUs = chuteTargetUs;
      chuteMoving = false;
    } else {
      chuteCurrentUs += (delta > 0) ? SERVO_STEP_US : -SERVO_STEP_US;
    }
    servoUs(PIN_CHUTE, CH_CHUTE, chuteCurrentUs);
    chuteNextStepMs = now + SERVO_STEP_INTERVAL_MS;
  }
}

bool servosMoving() { return gateMoving || chuteMoving; }

void motor(int duty) { pwmWrite(PIN_MOTOR, CH_MOTOR, duty); if (duty) evt("GPIO12 motor duty %d", duty); }

// ---------- camera ----------
bool cameraInitialised = false;

bool initCamera() {
  // Do not initialise the driver twice. A second esp_camera_init() without
  // a successful deinit can produce "GPIO isr service already installed".
  if (cameraInitialised) return true;

  if (!psramFound()) {
    evt("camera init blocked: PSRAM not detected");
    return false;
  }

  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM; c.pin_d1 = Y3_GPIO_NUM;
  c.pin_d2 = Y4_GPIO_NUM; c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM; c.pin_d5 = Y7_GPIO_NUM;
  c.pin_d6 = Y8_GPIO_NUM; c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM;
  c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM;
  c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM;
  c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM;
  c.pin_reset = RESET_GPIO_NUM;

  // This sensor reports that JPEG is unsupported. Capture QVGA RGB565,
  // then convert the completed frame to JPEG on the ESP32 before upload.
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_RGB565;
  c.frame_size = FRAMESIZE_QVGA;
  c.jpeg_quality = 12;       // used only if the sensor itself encodes JPEG
  c.fb_count = 1;
  c.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  c.fb_location = CAMERA_FB_IN_PSRAM;

  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    evt("camera init failed: 0x%x", (unsigned)err);
    return false;
  }

  cameraInitialised = true;
  sensor_t *sensor = esp_camera_sensor_get();
  if (sensor) {
    evt("camera sensor PID=0x%04x, RGB565 QVGA, PSRAM=yes",
        (unsigned)sensor->id.PID);
  } else {
    evt("camera ready: RGB565 QVGA, PSRAM=yes");
  }
  return true;
}

bool captureUpload() {
  if (WiFi.status() != WL_CONNECTED) return false;
  if (!cameraInitialised && !initCamera()) {
    evt("capture aborted: camera is not initialised");
    return false;
  }

  // Acquire one frame only. With one buffer, do not prefetch/discard a
  // second frame: that can exhaust the available frame buffer.
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    evt("camera capture failed: no frame buffer");
    return false;
  }

  if (fb->format != PIXFORMAT_RGB565 || fb->len < 320U * 240U * 2U) {
    evt("camera frame invalid: format=%d len=%u",
        (int)fb->format, (unsigned)fb->len);
    esp_camera_fb_return(fb);
    return false;
  }

  uint8_t *jpg = nullptr;
  size_t len = 0;
  bool converted = frame2jpg(fb, 80, &jpg, &len);
  esp_camera_fb_return(fb);

  if (!converted || !jpg || len == 0) {
    if (jpg) free(jpg);
    evt("RGB565 to JPEG conversion failed");
    return false;
  }

  HTTPClient http;
  http.setTimeout(10000);
  if (!http.begin(SERVER_URL)) {
    free(jpg);
    return false;
  }
  http.addHeader("Content-Type", "image/jpeg");
  http.addHeader("X-Cycle-ID", String(cycle));
  int code = http.POST(jpg, len);
  http.end();

  evt("upload cycle %lu: %u B, HTTP %d",
      (unsigned long)cycle, (unsigned)len, code);

  if (code != 200) {
    free(jpg);
    return false;
  }

  if (lastJpg) free(lastJpg);
  lastJpg = jpg;
  lastLen = len;
  imgSeq++;
  return true;
}

// ---------- state machine ----------
void fault(const char *m) { strlcpy(faultMsg, m, sizeof(faultMsg)); continuous = false; motor(0);
  state = FAULT; tState = millis(); evt("FAULT: %s", m); }

void setState(State s) {
  state = s; tState = millis(); evt("-> %s", NAMES[s]);
  switch (s) {
    case DISPENSE:      motor(MOTOR_DUTY); break;
    case STOP_MOTOR:    motor(0); break;
    case CLOSE_SHUTTER:
    case CLOSE_AFTER_RELEASE:
      motor(0); // interlock: motor must remain OFF whenever the shutter is moving
      beginServoMove(true, GATE_CLOSED_US);
      break;
    case ALIGN:         beginServoMove(false, BIN_US[curBin]); break;
    case OPEN_SHUTTER:  beginServoMove(true, GATE_OPEN_US); break;
    case CONFIRM:
      done++;
      if (!strcmp(lastClass, "NONE")) empties++;
      else empties = 0;
      if (curBin >= 0 && curBin < 5) binCount[curBin]++;
      if (stopAfterCycle) { continuous = false; evt("operation completion received"); }
      evt("cycle %lu complete (%s)", (unsigned long)cycle, lastClass);
      break;
    default: break;
  }
}

void startCycle() {
  if (state != IDLE) { evt("start ignored: %s", NAMES[state]); return; }
  if (!servosReady) {            // attach outputs on first explicit command
    pwmAttach(PIN_GATE, CH_GATE, 50, 14);
    pwmAttach(PIN_CHUTE, CH_CHUTE, 50, 14);
    // Establish known starting positions before the first gradual movement.
    gateCurrentUs = GATE_OPEN_US;
    chuteCurrentUs = BIN_US[BIN_REJECT_DEFAULT];
    servoUs(PIN_GATE, CH_GATE, gateCurrentUs);
    servoUs(PIN_CHUTE, CH_CHUTE, chuteCurrentUs);
    servosReady = true;
  }
  cycle++; curBin = -1; strcpy(lastClass, "-"); faultMsg[0] = 0;
  // Every cycle begins by closing the inspection shutter. Dispensing is
  // not allowed until this state has completed its servo settling interval.
  setState(CLOSE_SHUTTER);
}

void stopAll() {
  motor(0); continuous = false;
  if (state == IDLE) { evt("STOP - already idle"); return; }
  fault("operator stop - inspect fastener and reset");
}

void stepMachine() {
  updateServoMoves();
  uint32_t el = millis() - tState;
  switch (state) {
    case CLOSE_SHUTTER:
      if (!gateMoving) setState(DISPENSE);
      break;
    case DISPENSE:
      if (el >= DISPENSE_MS) setState(STOP_MOTOR);
      break;
    case STOP_MOTOR:
      if (el >= STOP_SETTLE_MS) setState(CAPTURE);
      break;
    case CAPTURE:
      gotClass = false;
      if (captureUpload()) setState(WAIT_CLASS); else fault("capture/upload failed");
      break;
    case WAIT_CLASS:
      if (gotClass) {
        // NONE is routed to the configured reject bin too; always align before release.
        setState(ALIGN);
      } else if (el >= CLASS_TIMEOUT_MS) fault("classification timeout");
      break;
    case ALIGN:
      if (!chuteMoving) setState(OPEN_SHUTTER);
      break;
    case OPEN_SHUTTER:
      if (!gateMoving) setState(RELEASE);
      break;
    case RELEASE:
      if (el >= RELEASE_MS) setState(CLOSE_AFTER_RELEASE);
      break;
    case CLOSE_AFTER_RELEASE:
      if (!gateMoving) setState(CONFIRM);
      break;
    case CONFIRM:
      if (el >= NEXT_GAP_MS) {
        if (stopAfterCycle) { continuous = false; state = IDLE; stopAfterCycle = false; evt("operation complete - machine stopped"); }
        else if (continuous && empties >= MAX_EMPTY) { continuous = false; evt("no nut x%d - hopper empty?", MAX_EMPTY); state = IDLE; }
        else if (continuous) { state = IDLE; startCycle(); }
        else { state = IDLE; }
      }
      break;
    default: break;
  }
}

// ---------- UDP from laptop ----------
void handleUdp() {
  int n = udp.parsePacket();
  if (n <= 0) return;

  char b[512];
  int len = udp.read(b, sizeof(b) - 1);
  if (len <= 0) return;
  b[len] = 0;

  // Protocol v1: cycle_id + class + destination bin + optional mode/completion.
  char *pCycle = strstr(b, "\"cycle_id\":");
  char *pClass = strstr(b, "\"class\":\"");
  char *pBin = strstr(b, "\"bin\":");
  if (!pCycle || !pClass || !pBin) {
    evt("UDP ignored: incomplete result packet");
    return;
  }

  uint32_t id = strtoul(pCycle + 11, nullptr, 10);
  int dest = atoi(pBin + 6);
  // Re-ACK a previously accepted result: the laptop retries if an ACK was lost.
  if (id == lastAcceptedCycle && id != 0) {
    udp.beginPacket(udp.remoteIP(), udp.remotePort());
    udp.printf("ACK:%lu", (unsigned long)id);
    udp.endPacket();
    evt("duplicate cycle %lu re-acknowledged", (unsigned long)id);
    return;
  }
  if (state != WAIT_CLASS || id != cycle) {
    evt("stale/unexpected UDP cycle %lu", (unsigned long)id);
    return;
  }
  if (dest < 0 || dest > 4) {
    fault("invalid destination bin");
    return;
  }

  pClass += 9;
  int i = 0;
  while (*pClass && *pClass != '"' && i < (int)sizeof(lastClass) - 1)
    lastClass[i++] = *pClass++;
  lastClass[i] = 0;

  if (strcmp(lastClass, "M3") && strcmp(lastClass, "M4") &&
      strcmp(lastClass, "UNKNOWN") && strcmp(lastClass, "REJECT") &&
      strcmp(lastClass, "NONE")) {
    fault("invalid classification label");
    return;
  }

  char *pMode = strstr(b, "\"mode\":\"");
  if (pMode) {
    pMode += 8;
    int m = 0;
    while (*pMode && *pMode != '"' && m < (int)sizeof(activeMode) - 1)
      activeMode[m++] = *pMode++;
    activeMode[m] = 0;
  }

  curBin = dest;
  stopAfterCycle = (strstr(b, "\"stop_after_cycle\":true") != nullptr) ||
                   (strstr(b, "\"kit_complete\":true") != nullptr);
  gotClass = true;
  lastAcceptedCycle = id;
  udp.beginPacket(udp.remoteIP(), udp.remotePort());
  udp.printf("ACK:%lu", (unsigned long)id);
  udp.endPacket();
  evt("classification %s -> bin %d%s (ACK sent)", lastClass, curBin + 1,
      stopAfterCycle ? " (stop after release)" : "");
}

// ---------- web API ----------
void cors() { web.sendHeader("Access-Control-Allow-Origin", "*"); web.sendHeader("Cache-Control", "no-store"); }
void hStatus() {
  String s; s.reserve(2200); char t[300];
  snprintf(t, sizeof(t),
    "{\"state\":\"%s\",\"cycle\":%lu,\"done\":%lu,\"cont\":%d,\"cls\":\"%s\",\"bin\":%d,\"fault\":\"%s\","
    "\"bins\":[%lu,%lu,%lu,%lu,%lu],\"img\":%lu,\"rssi\":%d,\"up\":%lu,\"ev\":[",
    NAMES[state], (unsigned long)cycle, (unsigned long)done, continuous, lastClass, curBin, faultMsg,
    (unsigned long)binCount[0], (unsigned long)binCount[1], (unsigned long)binCount[2],
    (unsigned long)binCount[3], (unsigned long)binCount[4], (unsigned long)imgSeq, WiFi.RSSI(), (unsigned long)millis());
  s += t;
  uint32_t first = evId > 20 ? evId - 19 : 1; bool f = true;
  for (uint32_t i = first; i <= evId; i++) {
    Ev &e = ring[(i - 1) % 20]; if (e.id != i) continue;
    snprintf(t, sizeof(t), "%s{\"id\":%lu,\"ms\":%lu,\"t\":\"%s\"}", f ? "" : ",", (unsigned long)e.id, (unsigned long)e.ms, e.txt);
    s += t; f = false;
  }
  s += "]}"; cors(); web.send(200, "application/json", s);
}
void hCmd() {
  String c = web.arg("c"); cors();
  if (c == "once" || c == "start") {
    if (state != IDLE) {
      web.send(409, "text/plain", "machine not idle");
      evt("command rejected: %s while %s", c.c_str(), NAMES[state]);
      return;
    }
    if (c == "once") { continuous = false; startCycle(); }
    else { continuous = true; empties = 0; stopAfterCycle = false; startCycle(); }
  }
  else if (c == "stop") stopAll();
  else if (c == "reset" && state == FAULT) {
    state = IDLE; faultMsg[0] = 0; stopAfterCycle = false;
    evt("fault cleared - operator inspection required");
  }
  else if (c != "stop" && c != "reset") {
    web.send(400, "text/plain", "unknown command");
    return;
  }
  web.send(200, "text/plain", "ok");
}
void hImg() {
  if (!lastJpg) { cors(); web.send(404, "text/plain", "none"); return; }
  web.setContentLength(lastLen); cors(); web.send(200, "image/jpeg", "");
  web.client().write(lastJpg, lastLen);
}

void setup() {
  Serial.begin(115200); delay(300);
  pinMode(PIN_MOTOR, OUTPUT); digitalWrite(PIN_MOTOR, LOW);     // keep GPIO12 low
  if (!initCamera()) Serial.println("Camera init FAILED");
  pwmAttach(PIN_MOTOR, CH_MOTOR, 20000, 8); pwmWrite(PIN_MOTOR, CH_MOTOR, 0);
  WiFi.mode(WIFI_STA); WiFi.setSleep(false); WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) { delay(400); Serial.print('.'); }
  Serial.print("\nESP32 IP: "); Serial.println(WiFi.localIP());
  udp.begin(UDP_PORT);
  web.on("/status", hStatus); web.on("/cmd", hCmd); web.on("/latest.jpg", hImg);
  web.begin();
  evt("ready, idle. Serial: o=once c=continuous x=stop");
}

void loop() {
  web.handleClient(); handleUdp();
  while (Serial.available()) {
    char k = Serial.read();
    if (k == 'o') { continuous = false; startCycle(); }
    else if (k == 'c') { continuous = true; empties = 0; startCycle(); }
    else if (k == 'x') stopAll();
  }
  if (WiFi.status() != WL_CONNECTED) WiFi.reconnect();
  stepMachine();
}
