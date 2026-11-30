// Arduino Uno R3 / ATmega328P. See README.md before connecting hardware.
#include <SPI.h>
#include <SD.h>
#include <string.h>
#include <stdlib.h>
#include "Diagnostics.h"
Diagnostics diagnostics;

const uint8_t RELAY=7, BUTTON=2, GREEN=3, YELLOW=4, RED=5, CS=10;
const bool RELAY_ACTIVE_LOW=true; // Verify with your relay module.
const uint32_t WARMUP_MS=10UL*60*1000; // Routine warmup, NOT initial sensor aging.
const uint32_t MANUAL_MS=5UL*60*1000, HOLD_MS=60000, LOG_MS=10000;
const int ON_DELTA=80, OFF_DELTA=40; // ADC units, tune experimentally.
bool fan=false, manual=false, session=false, autoDemand=false, calibrated=false;
bool sdOK=false, sensorFault=false, calibrating=false;
uint32_t nowMs, lastTick, uptimeSec=0, remainderMs=0;
uint32_t fanSec=0, sessionSec=0, fanRemainder=0, sessionRemainder=0;
uint32_t manualStart=0,lastHigh=0,lastSample=0,lastLog=0,railStart=0;
bool rail=false;
int raw=0,filtered=0,baseline=0;
int32_t filterQ=0;
uint32_t calSum=0;
uint16_t calCount=0,calMin=1023,calMax=0;
char filename[13]="RUN00000.CSV", command[24];
uint8_t commandLen=0;
bool commandOverflow=false;
uint32_t epochAtSync=0, uptimeAtSync=0;
bool timeSet=false;

void row(Print &out,const __FlashStringHelper *event) {
  out.print(uptimeSec); out.print(',');
  if (timeSet) out.print(epochAtSync+uint32_t(uptimeSec-uptimeAtSync));
  out.print(','); out.print(event); out.print(',');
  out.print(raw); out.print(','); out.print(filtered); out.print(',');
  out.print(baseline); out.print(','); out.print(calibrated); out.print(',');
  out.print(sensorFault); out.print(','); out.print(fan); out.print(',');
  out.print(manual); out.print(','); out.print(session); out.print(',');
  out.print(fanSec); out.print(','); out.print(sessionSec); out.print(',');
  out.print(diagnostics.flags); out.print(','); out.print(diagnostics.fault); out.print(',');
  out.print(diagnostics.evaluated); out.print(','); out.print(diagnostics.result.count); out.print(',');
  out.print(diagnostics.result.mean()); out.print(',');
  out.print(diagnostics.result.count ? diagnostics.result.minimum : 0); out.print(',');
  out.println(diagnostics.result.maximum);
}
void logEvent(const __FlashStringHelper *event) {
  row(Serial,event);
  if (!sdOK) return;
  File f=SD.open(filename,FILE_WRITE);
  if (!f) { sdOK=false; Serial.println(F("ERR SD open; control continues")); return; }
  row(f,event);
  f.flush();
  if (f.getWriteError()) { sdOK=false; Serial.println(F("ERR SD write")); }
  f.close();
}
void initLog() {
  if (!SD.begin(CS)) { Serial.println(F("ERR SD init; control continues")); return; }
  bool found=false;
  for (uint32_t i=0;i<100000UL;i++) {
    snprintf(filename,sizeof(filename),"RUN%05lu.CSV",(unsigned long)i);
    if (!SD.exists(filename)) { found=true; break; }
  }
  if (!found) { Serial.println(F("ERR log names exhausted")); return; }
  File f=SD.open(filename,FILE_WRITE);
  if (!f) return;
  f.println(F("uptime_s,unix_s,event,mq_raw,mq_filtered,baseline,calibrated,sensor_fault,fan,manual,session,fan_total_s,session_total_s,diag_flags,diag_fault,diag_evaluated,diag_samples,diag_mean,diag_min,diag_max"));
  f.flush(); sdOK=!f.getWriteError(); f.close();
  logEvent(F("BOOT"));
}
void toggleSession() {
  session=!session;
  if (!session) { autoDemand=true; lastHigh=nowMs; }
  logEvent(session?F("SESSION_START"):F("SESSION_STOP"));
}
void toggleManual() {
  manual=!manual; manualStart=nowMs;
  logEvent(manual?F("MANUAL_START"):F("MANUAL_STOP"));
}
void calibrate() {
  if (uptimeSec<WARMUP_MS/1000 || session || manual || sensorFault) {
    Serial.println(F("ERR CAL: warm up, stop session/manual, check sensor")); return;
  }
  calibrated=false; calibrating=true; calSum=0; calCount=0; calMin=1023; calMax=0;
  logEvent(F("CAL_START"));
}
void handleCommand() {
  if (!strcmp(command,"STAT")) { Serial.println(filename); row(Serial,F("STAT")); }
  else if (!strcmp(command,"MANUAL")) toggleManual();
  else if (!strcmp(command,"START")) { if (!session) toggleSession(); }
  else if (!strcmp(command,"STOP")) { if (session) toggleSession(); }
  else if (!strcmp(command,"CAL")) calibrate();
  else if (!strcmp(command,"MARK")) logEvent(F("MARK"));
  else if (!strncmp(command,"TIME ",5)) {
    bool valid=strlen(command+5)==10;
    for (uint8_t i=5;command[i];i++) if (command[i]<'0' || command[i]>'9') valid=false;
    if (!valid || strcmp(command+5,"1700000000")<0 || strcmp(command+5,"4102444800")>0) {
      Serial.println(F("ERR TIME: Unix seconds 1700000000..4102444800")); return;
    }
    epochAtSync=strtoul(command+5,NULL,10); uptimeAtSync=uptimeSec; timeSet=true;
    logEvent(F("TIME_SYNC"));
  }
  else Serial.println(F("HELP STAT CAL MANUAL START STOP MARK TIME <unix_s>"));
}
void readSerial() {
  // Bounded work per loop. No String allocations or blocking readString().
  for (uint8_t i=0;i<16 && Serial.available();i++) {
    char c=Serial.read();
    if (c=='\r') continue;
    if (c=='\n') {
      command[commandLen]=0;
      if (commandOverflow) Serial.println(F("ERR command too long"));
      else if (commandLen) handleCommand();
      commandLen=0; commandOverflow=false;
    } else if (commandLen<sizeof(command)-1) command[commandLen++]=c;
    else commandOverflow=true;
  }
}
void readButton() {
  static bool previous=HIGH, stable=HIGH, longDone=false;
  static uint32_t changed=0,pressed=0;
  bool value=digitalRead(BUTTON);
  if (value!=previous) { previous=value; changed=nowMs; }
  if (value!=stable && uint32_t(nowMs-changed)>=40) {
    stable=value;
    if (!stable) { pressed=nowMs; longDone=false; }
    else if (!longDone) toggleManual();
  }
  if (!stable && !longDone && uint32_t(nowMs-pressed)>=2000) {
    longDone=true; toggleSession();
  }
}
void sampleSensor() {
  if (uint32_t(nowMs-lastSample)<100) return;
  lastSample=nowMs; raw=analogRead(A0);
  filterQ+=(int32_t(raw)*256-filterQ)/8; filtered=filterQ/256;
  bool atRail=raw<=2 || raw>=1021;
  if (atRail && !rail) railStart=nowMs;
  rail=atRail;
  bool fault=rail && uint32_t(nowMs-railStart)>=5000;
  if (fault!=sensorFault) {
    sensorFault=fault;
    if (fault) { calibrated=false; calibrating=false; }
    logEvent(fault?F("SENSOR_FAULT"):F("SENSOR_RECOVERED"));
  }
  if (calibrating) {
    calSum+=raw; calCount++;
    if (raw<calMin) calMin=raw;
    if (raw>calMax) calMax=raw;
    if (calCount>=100) {
      calibrating=false; baseline=calSum/calCount;
      calibrated=calMax-calMin<=30 && baseline>5 && baseline<900 && !rail;
      autoDemand=false;
      if (calibrated) diagnostics.reset(nowMs);
      logEvent(calibrated?F("CAL_OK"):F("CAL_FAILED"));
    }
  }
}
void checkDiagnostics() {
  static uint32_t sampledAt=0;
  if (sampledAt==lastSample) return;
  sampledAt=lastSample;
  bool wasFault=diagnostics.fault;
  if (diagnostics.add(nowMs,raw,calibrated && !calibrating && !sensorFault,
                      session || manual,fan,baseline)) {
    logEvent(!diagnostics.evaluated ? F("DIAG_SKIPPED") :
             (diagnostics.flags ? F("DIAG_WARNING") : F("DIAG_OK")));
    if (diagnostics.fault!=wasFault)
      logEvent(diagnostics.fault ? F("DIAG_FAULT") : F("DIAG_RECOVERED"));
  }
}
void controlFan() {
  if (manual && uint32_t(nowMs-manualStart)>=MANUAL_MS) {
    manual=false; logEvent(F("MANUAL_TIMEOUT"));
  }
  if (calibrated && !sensorFault) {
    if (filtered>=baseline+ON_DELTA) autoDemand=true;
    if (autoDemand) {
      if (filtered>baseline+OFF_DELTA) lastHigh=nowMs;
      else if (uint32_t(nowMs-lastHigh)>=HOLD_MS) autoDemand=false;
    }
  }
  // Fan on during warmup/un-calibrated/fault, and throughout marked soldering.
  bool desired=!calibrated || sensorFault || diagnostics.fault || autoDemand || manual || session;
  if (desired!=fan) {
    fan=desired;
    digitalWrite(RELAY,(fan!=RELAY_ACTIVE_LOW)?HIGH:LOW);
    logEvent(fan?F("FAN_ON"):F("FAN_OFF"));
  }
  digitalWrite(RED,fan);
  digitalWrite(GREEN,calibrated && !sensorFault && !fan);
  digitalWrite(YELLOW, !sdOK ? (nowMs/150)%2 :
    ((!calibrated || sensorFault || diagnostics.flags || diagnostics.fault) ? (nowMs/500)%2 : session));
}
void accountTime() {
  uint32_t dt=uint32_t(nowMs-lastTick); lastTick=nowMs;
  remainderMs+=dt; uptimeSec+=remainderMs/1000; remainderMs%=1000;
  if (fan) { fanRemainder+=dt; fanSec+=fanRemainder/1000; fanRemainder%=1000; }
  if (session) { sessionRemainder+=dt; sessionSec+=sessionRemainder/1000; sessionRemainder%=1000; }
}
void setup() {
  digitalWrite(RELAY,RELAY_ACTIVE_LOW?HIGH:LOW); pinMode(RELAY,OUTPUT);
  pinMode(BUTTON,INPUT_PULLUP); pinMode(GREEN,OUTPUT); pinMode(YELLOW,OUTPUT); pinMode(RED,OUTPUT);
  pinMode(CS,OUTPUT); Serial.begin(115200);
  raw=analogRead(A0); filtered=raw; filterQ=int32_t(raw)*256;
  nowMs=millis(); lastTick=nowMs;
  controlFan(); initLog();
  Serial.println(F("Warmup 10 min; then CAL in clean air. HELP for commands."));
}
void loop() {
  nowMs=millis(); accountTime(); readButton(); readSerial(); sampleSensor(); checkDiagnostics(); controlFan();
  if (uint32_t(nowMs-lastLog)>=LOG_MS) { lastLog=nowMs; logEvent(F("SAMPLE")); }
}
