#!/usr/bin/env python3
import argparse
import asyncio
import logging
import os
import signal
import sys
import time
from pathlib import Path
from typing import Dict, List, Set, TextIO

from ovos_config import Configuration
from ovos_plugin_manager.templates.hotwords import HotWordEngine
from ovos_plugin_manager.wakewords import OVOSWakeWordFactory, find_wake_word_plugins
from wyoming.audio import AudioChunk, AudioChunkConverter, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.event import Event
from wyoming.info import Attribution, Describe, Info, WakeModel, WakeProgram
from wyoming.server import AsyncEventHandler, AsyncServer, AsyncTcpServer
from wyoming.wake import Detect, Detection, NotDetected

from wyoming_ovos_wakeword.version import __version__

_LOGGER = logging.getLogger()
_DIR = Path(__file__).parent

# The chunk of the OVOS microphone plugins: 128 ms at 16 kHz. Engines are written for it, and
# some do not detect anything in the 10 ms chunks of Home Assistant.
_ENGINE_CHUNK_BYTES = 4096
_ENGINE_CHUNK_MS = 128

# Time without a second report of a wake word, as in wyoming-openwakeword. It is a period and
# not the rest of the stream, because a client can drop a detection and keep the stream.
_REFRACTORY_MS = 2000


def _reserve_stdout() -> TextIO:
    """Return stdout, and point file descriptor 1 at stderr.

    The OVOS logger and some plugins print to stdout, where ``stdio://`` sends its events.
    """
    events = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)
    return events


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--uri", default="stdio://",
                        help="unix:// or tcp:// (default: stdio://)")
    parser.add_argument(
        "--zeroconf",
        nargs="?",
        const="ovos-ww-plugin",
        help="Enable discovery over zeroconf with optional name (default: ovos-ww-plugin)",
    )
    parser.add_argument("--debug", action="store_true", help="Log DEBUG messages")
    parser.add_argument(
        "--log-format", default=logging.BASIC_FORMAT,
        help="Format for log messages",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=__version__,
        help="Print version and exit",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format=args.log_format,
    )
    _LOGGER.debug(args)

    stdout = sys.stdout
    events = _reserve_stdout() if args.uri.startswith("stdio:") else stdout

    installed_plugins = set(find_wake_word_plugins())
    if not _available_hotwords(installed_plugins):
        _LOGGER.warning("No hotword of the configuration has an installed plugin")

    _LOGGER.info("Ready")

    server = AsyncServer.from_uri(args.uri)

    if args.zeroconf:
        if not isinstance(server, AsyncTcpServer):
            raise ValueError("Zeroconf requires tcp:// uri")
        tcp_server: AsyncTcpServer = server
        from wyoming.zeroconf import HomeAssistantZeroconf
        await HomeAssistantZeroconf(
            name=args.zeroconf,
            port=tcp_server.port,
            # clients cannot connect to a wildcard address; None finds the address of this host
            host=None if tcp_server.host in ("0.0.0.0", "::") else tcp_server.host,
        ).register_server()
        _LOGGER.debug("Zeroconf discovery enabled")

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, lambda: asyncio.ensure_future(server.stop()))

    load_lock = asyncio.Lock()

    def make_handler(reader, writer) -> OVOSWakeWordEventHandler:
        sys.stdout = stdout
        return OVOSWakeWordEventHandler(args, installed_plugins, load_lock, reader, writer)

    # wyoming opens sys.stdout for stdio:// before it makes the handler
    sys.stdout = events
    try:
        await server.run(make_handler)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass


# -----------------------------------------------------------------------------


def _available_hotwords(installed_plugins: Set[str]) -> Dict[str, dict]:
    """Hotwords that are not disabled and whose plugin, or a fallback, is installed."""
    hotwords = Configuration().get("hotwords", {})

    def can_load(name: str) -> bool:
        tried = set()
        while name in hotwords and name not in tried:
            if hotwords[name].get("module") in installed_plugins:
                return True
            tried.add(name)
            name = hotwords[name].get("fallback_ww")
        return False

    return {name: config for name, config in hotwords.items()
            if config.get("active") is not False and can_load(name)}


class OVOSWakeWordEventHandler(AsyncEventHandler):
    """Wyoming event handler for wake word detection.

    Loads OVOS hotword engines on demand and feeds them audio chunks
    from the client. Sends ``Detection`` on match, ``NotDetected``
    when the audio stream ends without a match.

    Engines keep the state of one audio stream, so each connection has its own.
    They load and run in threads.
    """

    def __init__(
            self,
            cli_args: argparse.Namespace,
            installed_plugins: Set[str],
            load_lock: asyncio.Lock,
            *args,
            **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)

        self.cli_args = cli_args
        self.installed_plugins = installed_plugins
        # One load at a time, for all hotwords. Two hotwords can use one model: the Vosk plugin
        # unpacks it in place, and a second load would read the part that is there. A lock for
        # each plugin is not enough, because a load can go on to a fallback of another plugin.
        self.load_lock = load_lock
        self.client_id = str(time.monotonic_ns())
        self.converter = AudioChunkConverter(rate=16000, width=2, channels=1)
        self.default_ww = Configuration().get("listener", {}).get(
            "wake_word", "hey_mycroft"
        )
        if self.default_ww not in Configuration().get("hotwords", {}):
            # the OVOS listener accepts "hey mycroft" for the hotword hey_mycroft
            self.default_ww = self.default_ww.replace(" ", "_")
        self.models: Dict[str, HotWordEngine] = {}
        self.active_detectors = [self.default_ww]
        self._audio = bytes()
        # Milliseconds of audio since AudioStart. Clients do not always stamp AudioChunk.
        self._audio_timestamp: int = 0
        # Timestamp of the last report of each wake word in the current stream
        self._reported: Dict[str, int] = {}

        _LOGGER.debug("Client connected: %s", self.client_id)

    async def load_wakewords(self, names):
        """Ensure all named wake-word engines are loaded."""
        ww_definitions = Configuration().get("hotwords", {})
        for ww_name in names:
            if ww_name in self.models:
                continue
            if ww_name not in ww_definitions:
                raise ValueError(f"Unknown hotword {ww_name}")
            async with self.load_lock:
                self.models[ww_name] = await asyncio.to_thread(
                    OVOSWakeWordFactory.create_hotword, ww_name
                )
            _LOGGER.debug("Loaded model: %s", ww_name)

    def _detect(self, audio: bytes) -> List[str]:
        """Feed the active engines and return the wake words that they found; blocking."""
        found = []
        for name in self.active_detectors:
            engine = self.models[name]
            engine.update(audio)
            if engine.found_wake_word():
                found.append(name)
        return found

    async def _process_audio(self, audio: bytes) -> None:
        self._audio_timestamp += len(audio) * _ENGINE_CHUNK_MS // _ENGINE_CHUNK_BYTES
        for name in await asyncio.to_thread(self._detect, audio):
            last = self._reported.get(name)
            if last is not None and self._audio_timestamp - last < _REFRACTORY_MS:
                continue
            self._reported[name] = self._audio_timestamp
            _LOGGER.debug("Detected %s from client %s", name, self.client_id)
            await self.write_event(
                Detection(name=name, timestamp=self._audio_timestamp).event()
            )

    async def handle_event(self, event: Event) -> bool:
        try:
            if Describe.is_type(event.type):
                wyoming_info = self._get_info()
                await self.write_event(wyoming_info.event())
                _LOGGER.debug("Sent info to client: %s", self.client_id)
                return True

            if Detect.is_type(event.type):
                detect = Detect.from_event(event)
                self.active_detectors = detect.names or [self.default_ww]
                await self.load_wakewords(self.active_detectors)
                return True

            if AudioStart.is_type(event.type):
                self.converter = AudioChunkConverter(rate=16000, width=2, channels=1)
                self._audio = bytes()
                self._audio_timestamp = 0
                self._reported.clear()
                await self.load_wakewords(self.active_detectors)
                for name in self.active_detectors:
                    self.models[name].reset()

            elif AudioChunk.is_type(event.type):
                # AudioStart is missing when the engines are not loaded here
                await self.load_wakewords(self.active_detectors)
                self._audio += self.converter.convert(AudioChunk.from_event(event)).audio
                while len(self._audio) >= _ENGINE_CHUNK_BYTES:
                    audio = self._audio[:_ENGINE_CHUNK_BYTES]
                    self._audio = self._audio[_ENGINE_CHUNK_BYTES:]
                    await self._process_audio(audio)

            elif AudioStop.is_type(event.type):
                if self._audio:
                    await self._process_audio(self._audio)
                    self._audio = bytes()
                if not self._reported:
                    await self.write_event(NotDetected().event())
                    _LOGGER.debug(
                        "Audio stopped without detection from client: %s",
                        self.client_id,
                    )
            else:
                _LOGGER.debug(
                    "Unexpected event: type=%s, data=%s", event.type, event.data
                )

            return True

        except Exception as err:
            _LOGGER.exception("Wake word handler error")
            await self.write_event(
                Error(text=str(err), code=err.__class__.__name__).event()
            )
            return False

    async def disconnect(self) -> None:
        _LOGGER.debug("Client disconnected: %s", self.client_id)
        for name, engine in self.models.items():
            try:
                await asyncio.to_thread(engine.shutdown)
            except Exception:
                _LOGGER.exception("Failed to shut down the engine of %s", name)

    def _get_info(self) -> Info:
        return Info(
            wake=[
                WakeProgram(
                    name="ovos-wakeword-plugins",
                    description="Wake word detection via OpenVoiceOS plugins",
                    attribution=Attribution(
                        name="OpenVoiceOS",
                        url="https://github.com/OpenVoiceOS/ovos-plugin-manager",
                    ),
                    installed=True,
                    version=__version__,
                    models=[
                        WakeModel(
                            name=ww_name,
                            description=f"wake-word via {ww_cfg.get('module', '?')}",
                            phrase=ww_name.replace("_", " ").title(),
                            attribution=Attribution(
                                name="OpenVoiceOS",
                                url="https://github.com/OpenVoiceOS/ovos-plugin-manager",
                            ),
                            installed=True,
                            languages=[
                                ww_cfg.get("lang", Configuration().get("lang", "en"))
                            ],
                            version=__version__,
                        )
                        for ww_name, ww_cfg in _available_hotwords(self.installed_plugins).items()
                    ],
                )
            ],
        )


# -----------------------------------------------------------------------------


def run() -> None:
    asyncio.run(main())


if __name__ == "__main__":
    run()
