"""The server process, with an OPM plugin, driven by the ``wyoming`` client.

The events are the ones of the wake word entity of Home Assistant.
"""

import asyncio
import json
import socket
import subprocess
import sys
import time

from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.client import AsyncTcpClient
from wyoming.info import Describe, Info
from wyoming.wake import Detect

SILENCE = b"\x00\x00" * 160  # 10 ms, the chunk of a Home Assistant pipeline
WAKE = b"WAKE" * 80


def config(**hotwords):
    return {
        "lang": "en-US",
        "listener": {"wake_word": "hey_test"},
        "hotwords": {"hey_test": {"module": "fake-ww"}, **hotwords},
    }


def chunk(audio):
    return AudioChunk(rate=16000, width=2, channels=1, audio=audio).event()


async def detect(port, audio, names=None, start=True):
    """The events that answer a stream of 10 ms chunks."""
    async with AsyncTcpClient("127.0.0.1", port, read_timeout=20) as client:
        await client.write_event(Detect(names=names).event())
        return await send(client, audio, start)


async def send(client, audio, start=True):
    if start:
        await client.write_event(AudioStart(rate=16000, width=2, channels=1).event())
    for part in audio:
        await client.write_event(chunk(part))
    await client.write_event(AudioStop().event())
    # the answer to Describe comes after the answers to the audio
    await client.write_event(Describe().event())
    events = []
    while True:
        event = await client.read_event()
        if event is None or event.type == "info":
            return events
        events.append((event.type, event.data.get("name"), event.data.get("timestamp")))


async def test_default_wake_word_is_detected(start_server):
    port = start_server(config=config())
    # the marker is in the second block of 128 ms
    assert await detect(port, [SILENCE] * 15 + [WAKE] + [SILENCE] * 20) == [
        ("detection", "hey_test", 256)]
    assert await detect(port, [SILENCE] * 30) == [("not-detected", None, None)]


async def test_default_wake_word_can_have_spaces(start_server):
    port = start_server(config={**config(), "listener": {"wake_word": "hey test"}})
    assert await detect(port, [WAKE] + [SILENCE] * 20) == [("detection", "hey_test", 128)]


async def test_audio_without_audio_start(start_server):
    port = start_server(config=config())
    assert await detect(port, [WAKE] + [SILENCE] * 20, start=False) == [("detection", "hey_test", 128)]


async def test_detect_without_names_goes_back_to_the_default(start_server):
    port = start_server(config=config(other={"module": "fake-ww"}))
    audio = [WAKE] + [SILENCE] * 20
    async with AsyncTcpClient("127.0.0.1", port, read_timeout=20) as client:
        await client.write_event(Detect(names=["other"]).event())
        assert await send(client, audio) == [("detection", "other", 128)]
        await client.write_event(Detect(names=None).event())
        assert await send(client, audio) == [("detection", "hey_test", 128)]


async def test_wake_word_is_reported_again_after_the_refractory_period(start_server):
    port = start_server(config=config())
    # one second of matches, then a match three seconds after the first one
    audio = ([WAKE] * 100 + [SILENCE] * 200 + [WAKE] * 13 + [SILENCE] * 20)
    events = await detect(port, audio)
    assert events == [("detection", "hey_test", 128), ("detection", "hey_test", 3072)]


async def test_load_does_not_block_another_client(start_server):
    port = start_server(config=config(slow={"module": "fake-ww", "load_seconds": 3}))
    async with AsyncTcpClient("127.0.0.1", port, read_timeout=20) as loading:
        await loading.write_event(Detect(names=["slow"]).event())
        await asyncio.sleep(0.5)
        start = time.monotonic()
        async with AsyncTcpClient("127.0.0.1", port, read_timeout=20) as client:
            await client.write_event(Describe().event())
            assert (await client.read_event()).type == "info"
        assert time.monotonic() - start < 1.5


async def test_engine_shuts_down_when_the_client_leaves(start_server, tmp_path):
    shutdown_file = tmp_path / "shutdown"
    port = start_server(config=config(tracked={"module": "fake-ww", "shutdown_file": str(shutdown_file)}))
    assert await detect(port, [SILENCE], names=["tracked"]) == [("not-detected", None, None)]
    for _ in range(50):
        if shutdown_file.exists():
            break
        await asyncio.sleep(0.1)
    assert shutdown_file.exists()


async def test_load_error_reaches_the_client(start_server):
    port = start_server(config=config(broken={"module": "fake-ww", "fails": True}))
    for name, text in (("broken", "the plugin failed"), ("nope", "Unknown hotword nope")):
        async with AsyncTcpClient("127.0.0.1", port, read_timeout=20) as client:
            await client.write_event(Detect(names=[name]).event())
            event = await client.read_event()
            assert (event.type, event.data["text"]) == ("error", text)


async def test_info_offers_only_the_wake_words_that_can_load(start_server):
    port = start_server(config=config(
        missing={"module": "not-installed"},
        disabled={"module": "fake-ww", "active": False},
        with_fallback={"module": "not-installed", "fallback_ww": "hey_test"},
        loop={"module": "not-installed", "fallback_ww": "loop"},
    ))
    async with AsyncTcpClient("127.0.0.1", port, read_timeout=20) as client:
        await client.write_event(Describe().event())
        info = Info.from_event(await client.read_event())
    offered = {model.name for model in info.wake[0].models}
    assert offered & {"hey_test", "missing", "disabled", "with_fallback", "loop"} == {
        "hey_test", "with_fallback"}


def test_stdio_carries_only_events(server_env):
    result = subprocess.run(
        [sys.executable, "-m", "wyoming_ovos_wakeword"],
        input=b'{"type": "detect"}\n{"type": "audio-stop"}\n', capture_output=True, timeout=60,
        env=server_env(config()),
    )
    assert json.loads(result.stdout.splitlines()[0])["type"] == "not-detected"


def test_zeroconf_without_its_package_stops_the_start_with_the_remedy(server_env):
    result = subprocess.run(
        [sys.executable, "-m", "wyoming_ovos_wakeword", "--uri", "tcp://127.0.0.1:1",
         "--zeroconf"],
        capture_output=True, text=True, timeout=60, env=server_env(config()),
    )
    assert result.returncode == 1
    assert result.stderr.splitlines()[-1] == (
        "--zeroconf needs the zeroconf package: pip install 'wyoming[zeroconf]'")


def test_a_port_in_use_stops_the_start_with_the_address(server_env):
    with socket.create_server(("127.0.0.1", 0)) as other:
        uri = f"tcp://127.0.0.1:{other.getsockname()[1]}"
        result = subprocess.run(
            [sys.executable, "-m", "wyoming_ovos_wakeword", "--uri", uri],
            env=server_env(config()), capture_output=True, text=True, timeout=60)
    assert result.returncode == 1
    assert result.stderr.splitlines()[-1].startswith(f"Cannot listen on {uri}: ")
    assert "Traceback" not in result.stderr


def test_an_address_of_another_computer_is_named_as_the_reason(server_env):
    result = subprocess.run(
        [sys.executable, "-m", "wyoming_ovos_wakeword", "--uri", "tcp://192.0.2.1:17891"],
        env=server_env(config()), capture_output=True, text=True, timeout=60)
    assert result.returncode == 1
    assert result.stderr.splitlines()[-1].startswith("Cannot listen on tcp://192.0.2.1:17891: could not bind")
