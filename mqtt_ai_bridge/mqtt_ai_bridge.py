from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

# 始终读取本脚本同目录下的 .env，避免从错误目录加载配置。
load_dotenv(Path(__file__).with_name(".env"))

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(message)s",
)
LOGGER = logging.getLogger("mqtt-ai-bridge")


@dataclass(frozen=True)
class Settings:
    # MQTT
    mqtt_broker: str = os.getenv("MQTT_BROKER", "broker.emqx.io")
    mqtt_port: int = int(os.getenv("MQTT_PORT", "1883"))
    result_topic: str = os.getenv("MQTT_RESULT_TOPIC", "csl/result")
    reply_topic: str = os.getenv("MQTT_REPLY_TOPIC", "csl/reply")
    mqtt_username: str = os.getenv("MQTT_USERNAME", "")
    mqtt_password: str = os.getenv("MQTT_PASSWORD", "")

    # 识别结果过滤
    min_confidence: float = float(os.getenv("MIN_CONFIDENCE", "0.75"))
    cooldown_seconds: float = float(os.getenv("COOLDOWN_SECONDS", "2.0"))
    max_reply_chars: int = int(os.getenv("MAX_REPLY_CHARS", "180"))

    # AI：mock 或 deepseek
    ai_mode: str = os.getenv("AI_MODE", "mock").strip().lower()

    # DeepSeek 官方 API
    deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
    deepseek_base_url: str = os.getenv(
        "DEEPSEEK_BASE_URL",
        "https://api.deepseek.com",
    )
    deepseek_model: str = os.getenv(
        "DEEPSEEK_MODEL",
        "deepseek-v4-flash",
    )


SETTINGS = Settings()
_last_seen: dict[str, float] = {}


def _mock_reply(word: str) -> str:
    """无需 API Key 的本地演示回复。"""
    replies = {
        "你好": "你好！很高兴见到你。",
        "谢谢": "不客气，很高兴能帮到你。",
        "再见": "再见，祝你今天顺利！",
        "帮助": "我收到了求助信息，请告诉我你需要什么帮助。",
        "我": "我识别到了手势“我”。",
    }
    return replies.get(word, f"我识别到了手势“{word}”。")


def _deepseek_reply(word: str) -> str:
    """通过 DeepSeek 官方 OpenAI 兼容接口生成简短中文回复。"""
    api_key = SETTINGS.deepseek_api_key.strip()
    if not api_key:
        raise RuntimeError(
            "AI_MODE=deepseek，但没有设置 DEEPSEEK_API_KEY。"
        )

    # 这里使用 openai Python 包作为兼容客户端；
    # 请求实际发送到 SETTINGS.deepseek_base_url 指定的 DeepSeek 服务。
    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=SETTINGS.deepseek_base_url,
        timeout=30.0,
        max_retries=2,
    )

    response = client.chat.completions.create(
        model=SETTINGS.deepseek_model,
        messages=[
            {
                "role": "system",
                "content": (
                    "你是中文手语交互助手。"
                    "用户输入是设备识别出的一个手语词语。"
                    "请给出自然、友好、简短的中文回复，不超过两句话。"
                    "不要声称你看到了视频，只根据识别出的词语回复。"
                ),
            },
            {
                "role": "user",
                "content": f"识别到的手语词语：{word}",
            },
        ],
        stream=False,
        max_tokens=120,
        # DeepSeek V4 默认开启思考模式。
        # 简短交互无需思考链，关闭后响应更直接。
        extra_body={"thinking": {"type": "disabled"}},
    )

    if not response.choices:
        raise RuntimeError("DeepSeek 返回结果中没有 choices。")

    reply = response.choices[0].message.content
    reply = (reply or "").strip()
    if not reply:
        raise RuntimeError("DeepSeek 返回了空内容。")

    return reply


def generate_reply(word: str) -> tuple[str, str]:
    """返回 (回复文本, 来源)。"""
    if SETTINGS.ai_mode == "deepseek":
        return _deepseek_reply(word), "deepseek"

    if SETTINGS.ai_mode == "mock":
        return _mock_reply(word), "mock"

    raise ValueError(
        f"不支持的 AI_MODE：{SETTINGS.ai_mode}；"
        "可用值为 mock 或 deepseek。"
    )


def parse_result(payload: bytes) -> dict[str, Any]:
    """解析 ESP32-S3 发布到 csl/result 的 JSON。"""
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("消息不是有效的 UTF-8。") from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"消息不是有效 JSON：{exc.msg}") from exc

    if not isinstance(data, dict):
        raise ValueError("JSON 顶层必须是对象。")

    word = str(data.get("word", "")).strip()
    if not word:
        raise ValueError("缺少非空字段 word。")

    try:
        confidence = float(data.get("confidence"))
    except (TypeError, ValueError) as exc:
        raise ValueError("confidence 必须是数字。") from exc

    if not 0.0 <= confidence <= 1.0:
        raise ValueError("confidence 必须位于 0 到 1 之间。")

    request_id_raw = data.get("request_id")
    request_id = (
        str(request_id_raw).strip()
        if request_id_raw is not None
        else ""
    )

    return {
        "word": word,
        "confidence": confidence,
        "request_id": request_id or None,
    }


def should_process(word: str, confidence: float) -> tuple[bool, str]:
    """过滤低置信度和短时间内重复出现的同一手势。"""
    if confidence < SETTINGS.min_confidence:
        return (
            False,
            f"置信度 {confidence:.2f} "
            f"低于阈值 {SETTINGS.min_confidence:.2f}",
        )

    now = time.monotonic()
    previous = _last_seen.get(word)
    if (
        previous is not None
        and now - previous < SETTINGS.cooldown_seconds
    ):
        return (
            False,
            f"重复手势仍在 "
            f"{SETTINGS.cooldown_seconds:.1f}s 冷却时间内",
        )

    _last_seen[word] = now
    return True, ""


def on_connect(
    client: mqtt.Client,
    userdata: Any,
    flags: mqtt.ConnectFlags,
    reason_code: mqtt.ReasonCode,
    properties: mqtt.Properties | None,
) -> None:
    if reason_code.is_failure:
        LOGGER.error("MQTT 连接失败：%s", reason_code)
        return

    LOGGER.info(
        "已连接 MQTT：%s:%s",
        SETTINGS.mqtt_broker,
        SETTINGS.mqtt_port,
    )
    result, _ = client.subscribe(SETTINGS.result_topic, qos=1)
    if result == mqtt.MQTT_ERR_SUCCESS:
        LOGGER.info("已订阅：%s", SETTINGS.result_topic)
    else:
        LOGGER.error("订阅失败，错误码：%s", result)


def on_disconnect(
    client: mqtt.Client,
    userdata: Any,
    disconnect_flags: mqtt.DisconnectFlags,
    reason_code: mqtt.ReasonCode,
    properties: mqtt.Properties | None,
) -> None:
    if reason_code.is_failure:
        LOGGER.warning(
            "MQTT 意外断开，将自动尝试重连：%s",
            reason_code,
        )
    else:
        LOGGER.info("MQTT 已断开。")


def on_message(
    client: mqtt.Client,
    userdata: Any,
    message: mqtt.MQTTMessage,
) -> None:
    try:
        result = parse_result(message.payload)
        word = result["word"]
        confidence = result["confidence"]

        allowed, reason = should_process(word, confidence)
        if not allowed:
            LOGGER.info("忽略 %r：%s", word, reason)
            return

        LOGGER.info(
            "收到识别结果：word=%r confidence=%.2f",
            word,
            confidence,
        )

        reply, source = generate_reply(word)
        reply = reply[: SETTINGS.max_reply_chars]

        output = {
            "word": word,
            "confidence": confidence,
            "reply": reply,
            "source": source,
            "request_id": result["request_id"],
            "timestamp": int(time.time()),
        }
        payload = json.dumps(output, ensure_ascii=False)

        info = client.publish(
            SETTINGS.reply_topic,
            payload,
            qos=1,
            retain=False,
        )
        info.wait_for_publish(timeout=10)

        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(
                f"MQTT 发布失败，错误码：{info.rc}"
            )

        LOGGER.info(
            "已发布到 %s：%s",
            SETTINGS.reply_topic,
            payload,
        )

    except Exception as exc:
        LOGGER.exception("处理消息失败：%s", exc)


def main() -> None:
    LOGGER.info(
        "启动桥接程序 | AI_MODE=%s | %s -> %s",
        SETTINGS.ai_mode,
        SETTINGS.result_topic,
        SETTINGS.reply_topic,
    )

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"csl-ai-bridge-{os.getpid()}",
        protocol=mqtt.MQTTv311,
    )

    if SETTINGS.mqtt_username:
        client.username_pw_set(
            SETTINGS.mqtt_username,
            SETTINGS.mqtt_password,
        )

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    try:
        client.connect(
            SETTINGS.mqtt_broker,
            SETTINGS.mqtt_port,
            keepalive=60,
        )
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        LOGGER.info("收到退出指令。")
    finally:
        try:
            client.disconnect()
        except Exception:
            pass


if __name__ == "__main__":
    main()
