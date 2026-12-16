import argparse
import json
import time

import paho.mqtt.client as mqtt
from gpiozero import Buzzer

BEEP_S = 2.0
MAX_ALERT_AGE_S = 10.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--broker", default="10.10.16.136")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--frame-topic", action="append", required=True)
    parser.add_argument("--gpio", type=int, default=17)
    args = parser.parse_args()

    subscriptions = [(f"{topic}/alert", 1) for topic in args.frame_topic]
    last_seen: dict[str, float] = {}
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

            if not isinstance(event, dict) or event.get("type") != "fire":
                return

            detected_at = event.get("detected_at")
            if type(detected_at) not in (int, float):
                return
            if not 0 <= time.time() - detected_at <= MAX_ALERT_AGE_S:
                return
            if detected_at <= last_seen.get(msg.topic, 0.0):
                return

            last_seen[msg.topic] = detected_at
            print(f"[buzzer] 화재·연기 경고 {msg.topic}", flush=True)
            buzzer.beep(on_time=BEEP_S, n=1, background=True)

        client.on_connect = on_connect
        client.on_message = on_message
        client.connect_async(args.broker, args.port)
        try:
            client.loop_forever(retry_first_connection=True)
        except KeyboardInterrupt:
            pass
        finally:
            client.disconnect()


if __name__ == "__main__":
    main()