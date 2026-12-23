# Configuration
<!-- agent-hint
covers: the command line flags and the plugin settings
source: wyoming_ovos_wakeword/__main__.py
generated: no
verify: diff <(grep -o 'add_argument("--[a-z-]*\|^ *"--[a-z-]*",' wyoming_ovos_wakeword/__main__.py | grep -o -- '--[a-z-]*' | sort) <(grep -o '^| `--[a-z-]*' docs/configuration.md | grep -o -- '--[a-z-]*' | sort)
see: home_assistant.md
-->

CLI flags configure the bridge itself. The **wake words** come from
`mycroft.conf` (the standard OVOS config stack), read at startup.

## CLI

| Argument | Required | Default | Meaning |
| --- | --- | --- | --- |
| `--uri` | No | `stdio://` | `tcp://HOST:PORT`, `unix:///path`, or `stdio://` |
| `--zeroconf` | No | disabled | announce over mDNS/zeroconf (optional service name, default `ovos-ww-plugin`) |
| `--debug` | No | `False` | DEBUG-level logging |
| `--log-format` | No | `%(levelname)s:%(name)s:%(message)s` | Python log format |
| `--version` | No | none | print the version and exit |

`--zeroconf` requires a `tcp://` URI and the `zeroconf` package
(`pip install "wyoming[zeroconf]"`). The service registers as
`_wyoming._tcp.local.`.

## Wake words

Wake words are read from `mycroft.conf` under `hotwords`. An entry is
advertised in the `Info` response when its plugin, or the plugin of a
`fallback_ww`, is installed and `active` is not `false`. The engine for a
wake word is created the first time it is activated.

```json
{
  "listener": {
    "wake_word": "hey_mycroft"
  },
  "hotwords": {
    "hey_mycroft": {
      "module": "ovos-ww-plugin-precise-onnx",
      "model": "https://github.com/OpenVoiceOS/precise-lite-models/raw/master/wakewords/en/hey_mycroft.onnx",
      "trigger_level": 3,
      "sensitivity": 0.5,
      "listen": true
    },
    "hey_mycroft_vosk": {
      "module": "ovos-ww-plugin-vosk",
      "samples": ["hey mycroft"],
      "rule": "fuzzy",
      "listen": true
    }
  }
}
```

## Default wake word

When a client sends a `Detect` event without names (or never sends one), the
bridge uses `listener.wake_word` as the active wake word. A `Detect` that lists
names replaces the active set with exactly those.

## Supported engines

Any plugin that implements `HotWordEngine` from `ovos_plugin_manager.templates.hotwords`, for
example `ovos-ww-plugin-precise-onnx`, `ovos-ww-plugin-precise-lite`, `ovos-ww-plugin-vosk`,
`ovos-ww-plugin-precise` and `ovos-ww-plugin-pocketsphinx`. Install the plugin in the same
environment as the server. It is not a dependency of the server.

---
[Home](index.md) · [Home Assistant →](home_assistant.md)
