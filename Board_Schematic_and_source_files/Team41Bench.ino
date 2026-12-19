#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <esp_arduino_version.h>

WebServer web(80);
const int pins[] = {12,13,14};
const int channels[] = {4,2,3};
bool setupOutput(int i) {
  int hz=i?50:1000, bits=i?14:8;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  return ledcAttachChannel(pins[i],hz,bits,channels[i]);
#else
  if (!ledcSetup(channels[i],hz,bits)) return false;
  ledcAttachPin(pins[i],channels[i]);
  return true;
#endif
}
void pwmOut(int i,int value) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(pins[i],value);
#else
  ledcWrite(channels[i],value);
#endif
}
void pulseUs(int i,int us) { pwmOut(i,(us*16384+10000)/20000); }
void outputsOff() { for(int i=0;i<3;i++) pwmOut(i,0); }
const char page[] = R"HTML(
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{max-width:440px;margin:10% auto;padding:20px;font:18px system-ui;background:#102337;color:white}button{width:100%;font:bold 19px system-ui;padding:16px;margin:6px 0;border:0;border-radius:10px;background:#77e1ca;color:#102337}</style>
Team 41 / PS09<h1>Bench test</h1>
Free servo shafts and empty feeder only. Keep power cutoff within reach. No software stop.
<p><button onclick="run('center')">Center both for 2 s</button>
<button onclick="run('cycle')">Run one cycle</button>
<p id="msg">Waiting for command</p>
<script>
async function run(mode){
 const buttons=document.querySelectorAll('button');
 buttons.forEach(b=>b.disabled=true);
 const msg=document.querySelector('#msg');
 msg.textContent='Running...';
 try{
 const r=await fetch('/'+mode,{method:'POST'});
 msg.textContent=await r.text();
 }catch(e){msg.textContent='Connection lost. Cut power and check.';return;}
 buttons.forEach(b=>b.disabled=false);
}
</script>
)HTML";
void benchRun(bool cycle) {

  pulseUs(1, 1500);
  pulseUs(2, 1500);
  delay(1000);

  if (cycle) {

    // BO motor
    pwmOut(0, 153);
    delay(1000);
    pwmOut(0, 0);
    delay(1000);

    // Inspection servo
    pulseUs(1, 1250);
    delay(1000);

    pulseUs(1, 1500);
    delay(1000);

    // Sorting servo
    pulseUs(2, 1750);
    delay(1000);

    pulseUs(2, 1500);
    delay(1000);
  }
  else {
    delay(1000);
  }

  outputsOff();

  web.send(200, "text/plain", "Motor test completed");
}
bool readyToServe=false;
void setup(){
  pinMode(12,OUTPUT); digitalWrite(12,LOW);
  Serial.begin(115200);
  for(int i=0;i<3;i++){
    if(!setupOutput(i)){Serial.println("PWM setup failed");return;}
    pwmOut(i,0);
  }
  WiFi.mode(WIFI_AP);
  if(!WiFi.softAP("Team41-Bench","NutTest41",1,0,1)) return;
  Serial.println(WiFi.softAPIP());
  web.on("/",HTTP_GET,[]{web.send(200,"text/html",page);});
  web.on("/center",HTTP_POST,[]{benchRun(false);});
  web.on("/cycle",HTTP_POST,[]{benchRun(true);});
  web.begin();
  readyToServe=true;
}
void loop(){if(readyToServe) web.handleClient();delay(2);}
