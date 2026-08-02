// cam_stream.h — HTTP frame polling
#ifndef CAM_STREAM_H_
#define CAM_STREAM_H_
#include <Arduino.h>
#include <WiFi.h>
#include <functional>

using FrameCallback = std::function<void(const uint8_t* jpegData, size_t jpegLen)>;

class CamStream {
public:
    CamStream();
    ~CamStream();
    bool begin(const String& url);
    void stop();
    bool isConnected();
    void loop();
    void setFrameCallback(FrameCallback cb);
    String getStatus() const;

private:
    WiFiClient _client;
    String _url, _host, _path;
    uint16_t _port;
    FrameCallback _frameCallback;

    enum class State { IDLE, RECV };
    State _state;
    uint8_t* _frameBuffer;
    size_t _frameBufferSize, _frameLen;
    unsigned long _lastFrameTime, _frameCount;

    bool parseUrl();
};
#endif
