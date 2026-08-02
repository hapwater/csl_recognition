// inference.cpp — TFLite Micro 推理引擎实现

#include "inference.h"
#include "model_data.h"     // g_model_data, g_model_data_len
#include "classes.h"        // CLASS_NAMES, NUM_CLASSES
#include "config.h"         // TENSOR_ARENA_SIZE, INPUT_FLAT_SIZE

// ── TFLite Micro 头文件 ─────────────────────────────────────
#include <TensorFlowLite.h>
#include "tensorflow/lite/micro/all_ops_resolver.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "tensorflow/lite/version.h"

// ── 自定义 ErrorReporter：输出到串口而不是调用 abort() ──────
#include "tensorflow/lite/core/api/error_reporter.h"

class SerialErrorReporter : public tflite::ErrorReporter {
public:
    int Report(const char* format, va_list args) override {
        char buf[256];
        int n = vsnprintf(buf, sizeof(buf), format, args);
        Serial.print("[TFLite] ");
        Serial.println(buf);
        return n;
    }
};

// ── TFLite Micro 内部实现（PIMPL 模式隐藏细节） ─────────────
// 全局张量内存池：避免堆分配导致的对齐问题
__attribute__((aligned(16))) static uint8_t g_tensorArena[TENSOR_ARENA_SIZE];

struct InferenceEngine::Impl {
    SerialErrorReporter errorReporter;
    tflite::AllOpsResolver resolver;
    const tflite::Model* model = nullptr;
    tflite::MicroInterpreter* interpreter = nullptr;

    ~Impl() {
        if (interpreter) {
            delete interpreter;
            interpreter = nullptr;
        }
    }
};

// ── 实现 ─────────────────────────────────────────────────────
InferenceEngine::InferenceEngine()
    : _ready(false)
    , _lastInferenceTime(0)
    , _inputScale(1.0f)
    , _inputZeroPoint(0)
    , _outputScale(1.0f)
    , _outputZeroPoint(0)
    , _impl(nullptr)
{
}

bool InferenceEngine::begin() {
    Serial.printf("[Infer] Step 1: allocating Impl (free heap=%d KB)...\n", ESP.getFreeHeap()/1024);
    _impl = new Impl();
    if (!_impl) {
        Serial.println("[Infer] 内存分配失败");
        return false;
    }
    Serial.println("[Infer] Step 2: Impl OK");

    // 加载模型
    Serial.println("[Infer] Step 3: loading model...");
    _impl->model = tflite::GetModel(g_model_data);
    if (_impl->model->version() != TFLITE_SCHEMA_VERSION) {
        Serial.printf("[Infer] 模型版本不匹配 (schema %d, 预期 %d)\n",
                      _impl->model->version(), TFLITE_SCHEMA_VERSION);
        return false;
    }

    // 创建解释器
    Serial.println("[Infer] Step 4: creating interpreter...");
    _impl->interpreter = new tflite::MicroInterpreter(
        _impl->model,
        _impl->resolver,
        g_tensorArena,
        TENSOR_ARENA_SIZE,
        &_impl->errorReporter,
        nullptr,
        nullptr
    );

    if (!_impl->interpreter) {
        Serial.println("[Infer] 解释器创建失败");
        return false;
    }

    // 分配张量
    Serial.println("[Infer] Step 5: allocating tensors...");
    TfLiteStatus status = _impl->interpreter->AllocateTensors();
    if (status != kTfLiteOk) {
        Serial.println("[Infer] 张量分配失败");
        return false;
    }

    // 读取输入张量的量化参数
    TfLiteTensor* input = _impl->interpreter->input(0);
    _inputScale = input->params.scale;
    _inputZeroPoint = input->params.zero_point;

    // 读取输出张量的量化参数
    TfLiteTensor* output = _impl->interpreter->output(0);
    _outputScale = output->params.scale;
    _outputZeroPoint = output->params.zero_point;

    // 验证输入形状 — 支持 [1, 1890] 或 [1, 30, 63]
    {
        int totalElements = 1;
        for (int i = 1; i < input->dims->size; i++) {
            totalElements *= input->dims->data[i];
        }
        if (input->dims->size < 2 || input->dims->data[0] != 1 ||
            totalElements != INPUT_FLAT_SIZE) {
            Serial.printf("[Infer] 输入形状不匹配: 期望 %d 元素 (batch=1), 实际 [",
                          INPUT_FLAT_SIZE);
            for (int i = 0; i < input->dims->size; i++) {
                Serial.printf("%d ", input->dims->data[i]);
            }
            Serial.println("]");
            return false;
        }
    }

    // 验证输出形状
    if (output->dims->size != 2 ||
        output->dims->data[1] != NUM_CLASSES) {
        Serial.printf("[Infer] 输出形状不匹配: 期望 [1,%d]\n", NUM_CLASSES);
        return false;
    }

    Serial.printf("[Infer] 模型加载成功 (%d 类, arena=%d KB)\n",
                  NUM_CLASSES, TENSOR_ARENA_SIZE / 1024);
    Serial.printf("  Input:  scale=%f, zero_point=%d\n", _inputScale, _inputZeroPoint);
    Serial.printf("  Output: scale=%f, zero_point=%d\n", _outputScale, _outputZeroPoint);

    _ready = true;
    return true;
}

InferenceResult InferenceEngine::run(const float* input) {
    InferenceResult result;
    result.classIndex = -1;
    result.confidence = 0.0f;
    result.className = "?";
    result.valid = false;

    if (!_ready || !_impl || !_impl->interpreter) {
        Serial.println("[Infer] 引擎未就绪");
        return result;
    }

    unsigned long startTime = millis();

    // ── 设置输入张量 ──
    TfLiteTensor* inputTensor = _impl->interpreter->input(0);
    int8_t* inputData = inputTensor->data.int8;

    // 浮点数 → INT8 量化
    for (int i = 0; i < INPUT_FLAT_SIZE; i++) {
        float q_val = input[i] / _inputScale + _inputZeroPoint;
        inputData[i] = static_cast<int8_t>(constrain(q_val, -128.0f, 127.0f));
    }

    // ── 执行推理 ──
    TfLiteStatus status = _impl->interpreter->Invoke();
    if (status != kTfLiteOk) {
        Serial.println("[Infer] 推理失败");
        return result;
    }

    // ── 读取输出 ──
    TfLiteTensor* outputTensor = _impl->interpreter->output(0);
    int8_t* outputData = outputTensor->data.int8;

    // INT8 → 浮点反量化 + softmax 等效 argmax
    float maxVal = -INFINITY;
    int maxIdx = -1;

    for (int i = 0; i < NUM_CLASSES; i++) {
        float deqVal = (outputData[i] - _outputZeroPoint) * _outputScale;
        if (deqVal > maxVal) {
            maxVal = deqVal;
            maxIdx = i;
        }
    }

    // 人为约束置信度到 [0, 1]
    float confidence = constrain(maxVal, 0.0f, 1.0f);
    if (confidence < 0.3f) {
        maxIdx = -1;
    }

    _lastInferenceTime = millis() - startTime;

    result.classIndex = maxIdx;
    result.confidence = confidence;
    result.className = (maxIdx >= 0 && maxIdx < NUM_CLASSES) ? CLASS_NAMES[maxIdx] : "?";
    result.valid = (maxIdx >= 0);

    Serial.printf("[Infer] %s (%.2f) — %lu ms\n",
                  result.className, result.confidence, _lastInferenceTime);

    return result;
}

bool InferenceEngine::isReady() const {
    return _ready;
}

unsigned long InferenceEngine::getLastInferenceTime() const {
    return _lastInferenceTime;
}
