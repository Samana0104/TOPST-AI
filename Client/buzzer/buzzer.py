import argparse
import json
import time
from queue import Empty, Queue

import paho.mqtt.client as mqtt
from gpiozero import Buzzer

ALERT_TIMEOUT_S = 2.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--broker", default="10.10.16.136")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--frame-topic", action="append", required=True)
    parser.add_argument("--gpio", type=int, default=17)
    args = parser.parse_args()

    subscriptions = [(f"{topic}/alert", 1) for topic in args.frame_topic]
    last_seen: dict[str, float] = {}
    events: Queue[tuple[str, str, float]] = Queue()
    expires_at: dict[str, float] = {}
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    with Buzzer(args.gpio, active_high=True, initial_value=False) as buzzer:
        def on_connect(client, userdata, flags, reason_code, properties) -> None:
            if not reason_code.is_failure:
                client.subscribe(subscriptions)

        def on_message(client, userdata, msg) -> None:
            if msg.retain:
                return

            try:
                event = json.loads(msg.payload)
            except ValueError:
                return

            if not isinstance(event, dict) or event.get("type") not in ("fire", "clear"):
                return

            detected_at = event.get("detected_at")
            if type(detected_at) not in (int, float):
                return
            if not 0 <= time.time() - detected_at <= ALERT_TIMEOUT_S:
                return
            if detected_at <= last_seen.get(msg.topic, 0.0):
                return

            last_seen[msg.topic] = detected_at
            events.put((msg.topic, event["type"], time.monotonic()))

        client.on_connect = on_connect
        client.on_message = on_message
        client.connect_async(args.broker, args.port)
        client.loop_start()
        try:
            while True:
                # 해제 메시지가 유실되거나 카메라 연결이 끊겨도 부저를 끈다.
                timeout = max(0.0, min(expires_at.values()) - time.monotonic()) if expires_at else None
                try:
                    topic, event_type, received_at = events.get(timeout=timeout)
                except Empty:
                    now = time.monotonic()
                    expires_at = {key: end for key, end in expires_at.items() if end > now}
                else:
                    if event_type == "fire":
                        if topic not in expires_at:
                            print(f"[buzzer] 화재·연기 경고 {topic}", flush=True)
                        expires_at[topic] = received_at + ALERT_TIMEOUT_S
                    else:
                        expires_at.pop(topic, None)

                if expires_at and not buzzer.is_active:
                    buzzer.on()
                elif not expires_at and buzzer.is_active:
                    buzzer.off()
        except KeyboardInterrupt:
            pass
        finally:
            buzzer.off()
            client.disconnect()
            client.loop_stop()


if __name__ == "__main__":
    main()
