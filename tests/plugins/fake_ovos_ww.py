"""OPM wake word plugin that fires on a marker in the audio."""

import time
from pathlib import Path

from ovos_plugin_manager.templates.hotwords import HotWordEngine
from ovos_utils.log import LOG

MARKER = b"WAKE"


class FakeWakeWord(HotWordEngine):
    def __init__(self, key_phrase, config=None):
        super().__init__(key_phrase, config)
        LOG.info("the OVOS logger writes to stdout")
        if self.config.get("fails"):
            raise ConnectionRefusedError("the plugin failed")
        time.sleep(self.config.get("load_seconds", 0))
        self.found = False

    def update(self, chunk):
        # like Vosk, the engine needs the chunks of an OVOS microphone
        self.found = len(chunk) == 4096 and MARKER in chunk

    def found_wake_word(self):
        return self.found

    def shutdown(self):
        if "shutdown_file" in self.config:
            Path(self.config["shutdown_file"]).touch()
