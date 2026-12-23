"""The server in a running Home Assistant, added as a user adds it.

The container is https://github.com/OpenVoiceOS/ha-testbed.
"""

import json
import os
import threading
import time
import urllib.request

import pytest
import websocket

HA = os.environ.get("TESTBED_HA")
CONTROL = os.environ.get("TESTBED_CONTROL")
RUNNER = os.environ.get("TESTBED_RUNNER", "127.0.0.1")  # this computer, seen from the container
pytestmark = pytest.mark.skipif(not HA, reason="needs the ha-testbed container")
FLOWS = "/api/config/config_entries/flow"


def http(path, token, body=None, method=None, headers=None):
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}", **(headers or {})}
    data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(HA + path, data, headers, method=method), timeout=30) as reply:
        return reply.read()


@pytest.fixture
def token():
    with urllib.request.urlopen(CONTROL + "/token", timeout=10) as reply:
        return json.load(reply)["token"]


@pytest.fixture
def add_server(token):
    """Add a Wyoming server to Home Assistant, and wait for its entity."""
    entries = []

    def add(port, entity):
        flow = json.loads(http(FLOWS, token, {"handler": "wyoming"}))
        result = json.loads(http(f"{FLOWS}/{flow['flow_id']}", token, {"host": RUNNER, "port": port}))
        assert result["type"] == "create_entry", result
        entries.append(result["result"]["entry_id"])
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if entity in [state["entity_id"] for state in json.loads(http("/api/states", token))]:
                return entity
            time.sleep(0.1)
        raise AssertionError(f"Home Assistant has no {entity}")

    yield add
    for entry in entries:
        http(f"/api/config/config_entries/entry/{entry}", token, method="DELETE")


class Socket:
    """The WebSocket API of Home Assistant."""

    def __init__(self, token):
        self.socket = websocket.create_connection(HA.replace("http", "ws", 1) + "/api/websocket", timeout=20)
        self.socket.recv()
        self.socket.send(json.dumps({"type": "auth", "access_token": token}))
        self.socket.recv()
        self.number = 0

    def send(self, **command):
        self.number += 1
        self.socket.send(json.dumps({"id": self.number, **command}))

    def read(self):
        """The next message for the last command. An earlier pipeline can still send an error after its end."""
        while True:
            message = json.loads(self.socket.recv())
            if message["id"] == self.number:
                return message

    def ask(self, **command):
        self.send(**command)
        answer = self.read()
        assert answer["success"], answer
        return answer["result"]


def wake_word_output(socket, pipeline, audio):
    """Stream audio to a voice pipeline that waits for a wake word, at the speed of a microphone."""
    done = threading.Event()

    def microphone(handler):
        for part in audio:
            if done.wait(0.01):
                return
            socket.socket.send_binary(handler + part)
        socket.socket.send_binary(handler)  # the end of the audio

    socket.send(type="assist_pipeline/run", start_stage="wake_word", end_stage="wake_word", pipeline=pipeline,
                input={"sample_rate": 16000, "timeout": 10})
    while True:
        message = socket.read()
        event = message.get("event")
        if event is None:
            assert message["success"], message
        elif event["type"] == "run-start":
            handler = bytes([event["data"]["runner_data"]["stt_binary_handler_id"]])
        elif event["type"] == "wake_word-start":
            thread = threading.Thread(target=microphone, args=[handler])
            thread.start()
        elif event["type"] == "error":
            raise AssertionError(event["data"])
        elif event["type"] == "wake_word-end":
            output = event["data"]["wake_word_output"]
        elif event["type"] == "run-end":
            done.set()
            thread.join()
            return output


def test_home_assistant_hears_the_wake_word(start_server, add_server, token):
    port = start_server(config={"lang": "en-US", "listener": {"wake_word": "hey_test"},
                                "hotwords": {"hey_test": {"module": "fake-ww"}}})
    entity = add_server(port, "wake_word.ovos_wakeword_plugins")
    socket = Socket(token)
    words = socket.ask(type="wake_word/info", entity_id=entity)["wake_words"]
    assert [word["id"] for word in words if word["name"].endswith("fake-ww")] == ["hey_test"]

    pipeline = socket.ask(
        type="assist_pipeline/pipeline/create", name="Test", language="en",
        conversation_engine="conversation.home_assistant", conversation_language="en",
        stt_engine="stt.not_used", stt_language="en", tts_engine=None, tts_language=None, tts_voice=None,
        wake_word_entity=entity, wake_word_id="hey_test")["id"]
    silence = [b"\0" * 320] * 100  # one second
    try:
        output = wake_word_output(socket, pipeline, silence + [b"WAKE" * 80] + silence * 5)
        assert output["wake_word_id"] == "hey_test"
        assert wake_word_output(socket, pipeline, silence) == {}
    finally:
        socket.ask(type="assist_pipeline/pipeline/delete", pipeline_id=pipeline)
