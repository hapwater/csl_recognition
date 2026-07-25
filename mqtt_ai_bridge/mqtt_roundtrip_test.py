from __future__ import annotations

import argparse
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="测试 csl/result -> AI bridge -> csl/reply"
    )
    parser.add_argument("--word", default="你好")
    parser.add_argument("--confidence", type=float, default=0.92)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()

    broker = os.getenv("MQTT_BROKER", "broker.emqx.io")
    port = int(os.getenv("MQTT_PORT", "1883"))
    result_topic = os.getenv("MQTT_RESULT_TOPIC", "csl/result")
    reply_topic = os.getenv("MQTT_REPLY_TOPIC", "csl/reply")
    username = os.getenv("MQTT_USERNAME", "")
    password = os.getenv("MQTT_PASSWORD", "")

    request_id = str(uuid.uuid4())
    done = threading.Event()
    received: dict[str, Any] = {}

    def on_connect(
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        if reason_code.is_failure:
            print(f"[失败] MQTT 连接失败：{reason_code}")
            done.set()
            return

        result, _ = client.subscribe(reply_topic, qos=1)
        if result != mqtt.MQTT_ERR_SUCCESS:
            print(f"[失败] 无法订阅 {reply_topic}，错误码：{result}")
            done.set()
            return

        # 给 Broker 一点时间完成订阅，再发布测试消息。
        time.sleep(0.5)
        payload = json.dumps(
            {
                "word": args.word,
                "confidence": args.confidence,
                "request_id": request_id,
            },
            ensure_ascii=False,
        )
        client.publish(result_topic, payload, qos=1)
        print(f"[发送] {result_topic}: {payload}")

    def on_message(
        client: mqtt.Client,
        userdata: Any,
        message: mqtt.MQTTMessage,
    ) -> None:
        try:
            data = json.loads(message.payload.decode("utf-8"))
        except Exception:
            return

        # 公共 Broker 可能存在其他消息，只接收本次测试的回复。
        if data.get("request_id") != request_id:
            return

        received.update(data)
        done.set()

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"csl-roundtrip-test-{os.getpid()}",
        protocol=mqtt.MQTTv311,
    )

    if username:
        client.username_pw_set(username, password)

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(broker, port, keepalive=30)
    client.loop_start()

    try:
        if not done.wait(args.timeout):
            print(
                "[失败] 超时：没有收到与 request_id 匹配的回复。"
            )
            print(
                "请确认 mqtt_ai_bridge.py "
                "正在另一个终端运行。"
            )
            return 1

        if not received:
            return 1

        print("[成功] 收到回复：")
        print(
            json.dumps(
                received,
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    raise SystemExit(main())
