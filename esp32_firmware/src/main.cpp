// main.cpp — CSL Recognition ESP32-S3 固件
#include <Arduino.h>
#include "config.h"
#include "inference.h"
#include "wifi_manager.h"
#include "mqtt_manager.h"
#include "cam_stream.h"
#include "frame_processor.h"

WiFiClient wifiClient;
InferenceEngine inferenceEngine;
WiFiManager wifiManager;
MqttManager mqttManager(wifiClient);
CamStream camStream;
FrameProcessor frameProcessor;

enum class SystemState { INIT, WIFI_CONN, MQTT_CONN, CAM_CONN, RUNNING, ERROR };
SystemState state = SystemState::INIT;
unsigned long stateEnterTime = 0;
unsigned long lastStatusPublish = 0;
unsigned long lastInferencePublish = 0;

void enterState(SystemState s) {
    state = s;
    stateEnterTime = millis();
    switch (s) {
        case SystemState::INIT:     Serial.println("[状态] INIT"); break;
        case SystemState::WIFI_CONN: Serial.println("[状态] WIFI_CONN"); break;
        case SystemState::MQTT_CONN: Serial.println("[状态] MQTT_CONN"); break;
        case SystemState::CAM_CONN:  Serial.println("[状态] CAM_CONN"); break;
        case SystemState::RUNNING:   Serial.println("[状态] RUNNING"); break;
        case SystemState::ERROR:     Serial.println("[状态] ERROR"); break;
    }
}

void onInferenceResult(const InferenceResult& result) {
    if (!mqttManager.isConnected()) return;
    unsigned long now = millis();
    if (now - lastInferencePublish < 500 && !result.valid) return;
    lastInferencePublish = now;
    String json = "{\"word\":\"" + String(result.valid ? result.className : "?") + "\",";
    json += "\"confidence\":" + String(result.valid ? result.confidence : 0.0, 4) + ",";
    json += "\"fps\":" + String(frameProcessor.getFps(), 1) + "}";
    if (mqttManager.publish(MQTT_TOPIC_RESULT, json)) {
        Serial.printf("[MQTT] 已发布: %s\n", json.c_str());
    }
}

void onCameraFrame(const uint8_t* jpeg, size_t len) {
    frameProcessor.processFrame(jpeg, len);
}

void onMqttCommand(const String& topic, const String& payload) {
    if (payload.indexOf("reset") >= 0) ESP.restart();
    if (payload.indexOf("reconnect") >= 0) { camStream.stop(); camStream.begin(CAM_STREAM_URL); }
}

void publishStatus() {
    if (!mqttManager.isConnected()) return;
    String json = "{\"device\":\"esp32s3\",\"ip\":\"" + wifiManager.getLocalIP() + "\",";
    json += "\"rssi\":" + String(wifiManager.getRSSI()) + ",";
    json += "\"uptime\":" + String(millis() / 1000) + ",";
    json += "\"fps\":" + String(frameProcessor.getFps(), 1) + ",";
    json += "\"buffer\":" + String(frameProcessor.getBufferProgress() * 100, 0) + "}";
    mqttManager.publish(MQTT_TOPIC_STATUS, json);
}

void setup() {
    Serial.begin(115200);
    delay(500);
    Serial.println("\n=== CSL Recognition - ESP32-S3 ===");
    Serial.printf("CAM: %s\nMQTT: %s\n", CAM_STREAM_URL, MQTT_BROKER);

    Serial.println("[系统] 初始化帧处理器...");
    if (!frameProcessor.begin()) {
        Serial.println("[系统] 帧处理器初始化失败");
    }
    frameProcessor.setInferenceCallback(onInferenceResult);
    camStream.setFrameCallback(onCameraFrame);
    enterState(SystemState::WIFI_CONN);
}

void loop() {
    switch (state) {
        case SystemState::INIT: break;
        case SystemState::WIFI_CONN:
            if (wifiManager.connect()) enterState(SystemState::MQTT_CONN);
            else delay(5000);
            break;
        case SystemState::MQTT_CONN:
            if (mqttManager.connect()) {
                mqttManager.setCallback(onMqttCommand);
                enterState(SystemState::CAM_CONN);
            } else delay(5000);
            break;
        case SystemState::CAM_CONN:
            if (camStream.begin(CAM_STREAM_URL)) enterState(SystemState::RUNNING);
            else delay(3000);
            break;
        case SystemState::RUNNING: {
            if (!wifiManager.isConnected()) { enterState(SystemState::WIFI_CONN); return; }
            mqttManager.loop();
            camStream.loop();
            frameProcessor.loop();
            if (millis() - lastStatusPublish > 30000) { publishStatus(); lastStatusPublish = millis(); }
            // Debug: print status every 5s
            static unsigned long lastDbg = 0;
            if (millis() - lastDbg > 5000) {
                lastDbg = millis();
                Serial.printf("[状态] %s | %s | FPS:%.1f Buff:%d%% Heap:%dKB\n",
                    wifiManager.isConnected() ? "WiFi:OK" : "WiFi:X",
                    camStream.getStatus().c_str(),
                    frameProcessor.getFps(),
                    (int)(frameProcessor.getBufferProgress() * 100),
                    ESP.getFreeHeap() / 1024);
            }
            break;
        }
        case SystemState::ERROR: delay(10000); ESP.restart(); break;
    }
}
