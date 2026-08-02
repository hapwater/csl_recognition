// cam_stream.cpp — Simple HTTP frame polling
// Double-buffered frame processing in a separate task to avoid loopTask stack overflow

#include "cam_stream.h"
#include "config.h"
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/semphr.h>

// Double-buffer frame processing
static TaskHandle_t s_procTask = nullptr;
static SemaphoreHandle_t s_frameReady = nullptr;  // Main → Task: frame available
static SemaphoreHandle_t s_frameDone = nullptr;   // Task → Main: processing done
static uint8_t* s_bufs[2] = {nullptr, nullptr};
static size_t s_bufLens[2] = {0, 0};
static int s_writeIdx = 0;
static FrameCallback s_procCb = nullptr;

static void frameProcTask(void* param) {
    while (true) {
        xSemaphoreTake(s_frameReady, portMAX_DELAY);
        int readIdx = 1 - s_writeIdx;  // Read the OTHER buffer (the one just written)
        if (s_procCb && s_bufs[readIdx] && s_bufLens[readIdx] > 0) {
            s_procCb(s_bufs[readIdx], s_bufLens[readIdx]);
        }
        xSemaphoreGive(s_frameDone);  // Signal: done, ready for next frame
    }
}

CamStream::CamStream()
    : _port(80), _state(State::IDLE)
    , _frameBuffer(nullptr), _frameBufferSize(FRAME_BUFFER_SIZE)
    , _frameLen(0), _lastFrameTime(0), _frameCount(0)
{
    _frameBuffer = (uint8_t*)malloc(_frameBufferSize);
    if (!s_bufs[0]) s_bufs[0] = (uint8_t*)malloc(16 * 1024);
    if (!s_bufs[1]) s_bufs[1] = (uint8_t*)malloc(16 * 1024);
    if (!s_frameReady) {
        s_frameReady = xSemaphoreCreateBinary();
        s_frameDone = xSemaphoreCreateBinary();
        xSemaphoreGive(s_frameDone);  // Initially "done"
        xTaskCreate(frameProcTask, "frameProc", 16384, nullptr, 1, &s_procTask);
    }
}

CamStream::~CamStream() { stop(); if (_frameBuffer) free(_frameBuffer); }

void CamStream::setFrameCallback(FrameCallback cb) { _frameCallback = cb; }

bool CamStream::begin(const String& url) { _url = url; stop(); return parseUrl(); }
void CamStream::stop() { _client.stop(); _state = State::IDLE; _frameLen = 0; }
bool CamStream::isConnected() { return _state != State::IDLE; }

void CamStream::loop() {
    static unsigned long lastPoll = 0;

    if (_state == State::IDLE) {
        if (millis() - lastPoll > CAM_POLL_MS) {
            lastPoll = millis();
            _client.stop();
            if (_client.connect(_host.c_str(), _port, 5000)) {
                String r = "GET " + _path + " HTTP/1.1\r\nHost: " + _host + ":" + _port + "\r\nConnection: close\r\n\r\n";
                _client.print(r);
                _client.flush();
                _frameLen = 0;
                _state = State::RECV;
            }
        }
        return;
    }

    // RECV: read all available data into buffer
    while (_client.available() && _frameLen < _frameBufferSize) {
        _frameBuffer[_frameLen++] = _client.read();
    }

    // Parse HTTP response: find \r\n\r\n separating headers from body
    int bodyStart = -1;
    int contentLen = -1;
    for (int i = 0; i < (int)_frameLen - 15; i++) {
        if ((memcmp(_frameBuffer+i, "content-length:", 15) == 0) ||
            (memcmp(_frameBuffer+i, "Content-Length:", 15) == 0)) {
            contentLen = atoi((const char*)(_frameBuffer + i + 15));
        }
    }
    for (int i = 0; i < (int)_frameLen - 3 && bodyStart < 0; i++) {
        if (_frameBuffer[i]=='\r' && _frameBuffer[i+1]=='\n' &&
            _frameBuffer[i+2]=='\r' && _frameBuffer[i+3]=='\n') {
            bodyStart = i + 4;
        }
    }
    if (bodyStart < 0) {
        for (int i = 0; i < (int)_frameLen - 1 && bodyStart < 0; i++) {
            if (_frameBuffer[i]=='\n' && _frameBuffer[i+1]=='\n') bodyStart = i + 2;
        }
    }

    // Only process if we have the full body (headers found + all body bytes received)
    if (bodyStart > 0 && contentLen > 0 &&
        (int)_frameLen >= bodyStart + contentLen) {
        _frameCount++;
        _lastFrameTime = millis();
        if (_frameCallback && contentLen <= 16*1024 && s_bufs[s_writeIdx]) {
            if (xSemaphoreTake(s_frameDone, 0) == pdTRUE) {
                // Debug: occasionally verify Content-Length matches
                static int dbgCount = 0;
                if (++dbgCount % 10 == 0) {
                    Serial.printf("[Cam] CL=%d bodyStart=%d frameLen=%d\n", contentLen, bodyStart, (int)_frameLen);
                }
                s_procCb = _frameCallback;
                s_bufLens[s_writeIdx] = contentLen;
                memcpy(s_bufs[s_writeIdx], _frameBuffer + bodyStart, contentLen);
                xSemaphoreGive(s_frameReady);
                s_writeIdx = 1 - s_writeIdx;
            }
        }
        // Done with this response — reset for next
        _client.stop();
        _state = State::IDLE;
        _frameLen = 0;
    }

    // Timed out waiting for complete response — discard and try again
    static unsigned long recvStart = 0;
    if (_frameLen == 0) recvStart = millis();
    if (millis() - recvStart > 2000 || (!_client.connected() && _frameLen > 0)) {
        _client.stop();
        _state = State::IDLE;
        _frameLen = 0;
    }
}

bool CamStream::parseUrl() {
    if (!_url.startsWith("http://")) return false;
    String rest = _url.substring(7);
    int ps = rest.indexOf('/');
    _host = (ps < 0) ? rest : rest.substring(0, ps);
    _path = (ps < 0) ? "/" : rest.substring(ps);
    int cp = _host.indexOf(':');
    if (cp >= 0) { _port = _host.substring(cp+1).toInt(); _host = _host.substring(0,cp); }
    return true;
}

String CamStream::getStatus() const {
    char buf[80];
    snprintf(buf, sizeof(buf), "CAM: frm=%lu", _frameCount);
    return String(buf);
}
