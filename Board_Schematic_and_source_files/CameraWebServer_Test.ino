#include <Arduino.h>
#include "esp_camera.h"
#include "img_converters.h"
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiUdp.h>
#include "board_config.h"

const char *ssid = "Jishnu";
const char *password = "7305479990";
// Laptop IPv4 address (from ipconfig).
const char *serverURL = "http://10.225.134.33:8000/capture";
const unsigned long CAPTURE_INTERVAL_MS = 3000;
const uint16_t UDP_PORT = 4210;

WiFiUDP udp;
uint32_t cycleID = 0;
unsigned long lastCaptureStart = 0;

bool initializeCamera() {
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM; config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM; config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM; config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM; config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM; config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM; config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM; config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM; config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_RGB565;
  config.frame_size = FRAMESIZE_QVGA;
  config.jpeg_quality = 12;
  config.fb_count = 1;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  if (psramFound()) {
    config.fb_count = 2;
    config.grab_mode = CAMERA_GRAB_LATEST;
    config.fb_location = CAMERA_FB_IN_PSRAM;
  } else {
    config.fb_location = CAMERA_FB_IN_DRAM;
  }
#if defined(CAMERA_MODEL_ESP_EYE)
  pinMode(13, INPUT_PULLUP); pinMode(14, INPUT_PULLUP);
#endif
  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed: 0x%x\n", err);
    return false;
  }
  sensor_t *sensor = esp_camera_sensor_get();
  if (sensor) Serial.printf("Camera sensor PID: 0x%04X\n", sensor->id.PID);
  Serial.println("Camera initialized (RGB565 QVGA).");
  return true;
}

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(ssid, password);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print('.'); }
  Serial.println("\nWi-Fi connected.");
  Serial.print("ESP32 IP: "); Serial.println(WiFi.localIP());
  udp.begin(UDP_PORT);
  Serial.printf("Listening for classification UDP packets on port %u\n", UDP_PORT);
}

void receiveClassification() {
  int packetSize = udp.parsePacket();
  if (packetSize <= 0) return;
  char packet[512];
  int len = udp.read(packet, sizeof(packet) - 1);
  if (len < 0) return;
  packet[len] = '\0';
  Serial.println("\n========== CLASSIFICATION RESULT ==========");
  Serial.println(packet);
  Serial.println("===========================================\n");
}

void captureAndSend() {
  if (WiFi.status() != WL_CONNECTED) { Serial.println("Wi-Fi disconnected; reconnecting..."); WiFi.reconnect(); return; }
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) { Serial.println("Camera capture failed."); return; }
  uint8_t *jpgBuf = nullptr; size_t jpgLen = 0;
  bool converted = frame2jpg(fb, 80, &jpgBuf, &jpgLen);
  esp_camera_fb_return(fb);
  if (!converted || !jpgBuf || jpgLen == 0) {
    Serial.println("RGB565-to-JPEG conversion failed."); if (jpgBuf) free(jpgBuf); return;
  }
  ++cycleID;
  Serial.printf("Captured cycle %lu: %u JPEG bytes\n", (unsigned long)cycleID, (unsigned int)jpgLen);
  HTTPClient http; http.setTimeout(10000);
  if (!http.begin(serverURL)) { Serial.println("Could not initialize HTTP connection."); free(jpgBuf); return; }
  http.addHeader("Content-Type", "image/jpeg");
  http.addHeader("X-Cycle-ID", String(cycleID));
  int code = http.POST(jpgBuf, jpgLen); free(jpgBuf);
  if (code > 0) {
    Serial.printf("Image upload HTTP response: %d\n", code);
    http.getString();
  } else Serial.printf("HTTP upload failed: %s\n", http.errorToString(code).c_str());
  http.end();
}

void setup() {
  Serial.begin(115200); delay(1000);
  Serial.println("\nESP32-S-CAM M3/M4 nut classification");
  if (!initializeCamera()) { Serial.println("Camera initialization failed. Halting."); while (true) delay(1000); }
  connectWiFi();
  Serial.println("Ready: uploading images and receiving classifications.");
  lastCaptureStart = millis() - CAPTURE_INTERVAL_MS;
}

void loop() {
  receiveClassification();
  unsigned long now = millis();
  if (now - lastCaptureStart >= CAPTURE_INTERVAL_MS) {
    lastCaptureStart = now;
    captureAndSend();
  }
  delay(5);
}
