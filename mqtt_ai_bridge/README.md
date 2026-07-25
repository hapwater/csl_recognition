# MQTT + DeepSeek AI Bridge

本模块完成：

```text
ESP32-S3 / 测试脚本
  -> MQTT csl/result
  -> Python mqtt_ai_bridge.py
  -> DeepSeek 国产大模型 API
  -> MQTT csl/reply
```

## 输入主题

`csl/result`

```json
{
  "word": "你好",
  "confidence": 0.92,
  "request_id": "可选"
}
```

## 输出主题

`csl/reply`

```json
{
  "word": "你好",
  "confidence": 0.92,
  "reply": "你好！有什么我可以帮你的吗？",
  "source": "deepseek",
  "request_id": "原样返回",
  "timestamp": 1785000000
}
```

## 安装

在项目根目录运行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\mqtt_ai_bridge\requirements-mqtt.txt
```

## 配置

```powershell
Copy-Item .\mqtt_ai_bridge\.env.example .\mqtt_ai_bridge\.env -Force
notepad .\mqtt_ai_bridge\.env
```

修改：

```dotenv
AI_MODE=deepseek
DEEPSEEK_API_KEY=你的DeepSeek_API密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
```

`.env` 只能保存在本机，禁止上传 GitHub。

## 启动 Bridge

终端 A：

```powershell
.\.venv\Scripts\python.exe .\mqtt_ai_bridge\mqtt_ai_bridge.py
```

## 往返测试

终端 B：

```powershell
.\.venv\Scripts\python.exe .\mqtt_ai_bridge\mqtt_roundtrip_test.py --word "谢谢" --confidence 0.93
```

成功结果应包含：

```json
"source": "deepseek"
```

## Mock 测试

不使用 API 时：

```dotenv
AI_MODE=mock
```

## 上传前检查

```powershell
git check-ignore .\mqtt_ai_bridge\.env
git status --short
```

暂存区中不得出现 `mqtt_ai_bridge/.env`。
