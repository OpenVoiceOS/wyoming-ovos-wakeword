# wyoming-ovos-wakeword documentation
<!-- agent-hint
covers: the reading order of the docs and one line for each page
source: docs/
generated: no
verify: diff <(ls docs/*.md | grep -v index.md | xargs -n1 basename | sort) <(grep -o '([a-z_0-9-]*\.md)' docs/index.md | grep -v README | tr -d '()' | sort -u)
see: ../README.md
-->

Expose [OpenVoiceOS](https://openvoiceos.org) wake-word (hotword) plugins as a
[Wyoming protocol](https://github.com/OHF-voice/wyoming) wake service, for use
with Home Assistant, Rhasspy, and other Wyoming-compatible voice pipelines.

Each wake word under `hotwords` in `mycroft.conf` whose plugin is installed is
advertised, and the client can activate any of them. Engines load on demand and get 16 kHz /
16-bit / mono audio. A match sends a `Detection`, and a stream that ends with
no match sends `NotDetected`.

## Quickstart

```bash
python3 -m venv ~/wyoming-ovos-wakeword
. ~/wyoming-ovos-wakeword/bin/activate
pip install --pre "wyoming-ovos-wakeword>=0.2.1a4" "ovos-ww-plugin-precise-onnx>=0.1.3a1"
```

```bash
wyoming-ovos-wakeword --uri tcp://0.0.0.0:7893
```

Add the server in Home Assistant with its host and port. See [Home Assistant](home_assistant.md).

## Pages

- **[Configuration](configuration.md)**: the `mycroft.conf` `hotwords` section,
  the default wake word, and zeroconf.
- **[Home Assistant](home_assistant.md)**: adding the bridge as a Wyoming
  wake-word service, including zeroconf discovery.
- **[Wyoming protocol](protocol.md)**: the detection flow, `Detection`
  timestamps, and de-duplication.

## Container image

The `Dockerfile` of this repository installs the server without a plugin. Add the plugin in an
image of your own, for example:

```bash
docker build -t wyoming-ovos-wakeword .
printf 'FROM wyoming-ovos-wakeword\nRUN pip install --no-cache-dir --pre ovos-ww-plugin-precise-onnx\n' \
  | docker build -t wyoming-ovos-wakeword-precise -
docker run --rm -p 7893:7893 wyoming-ovos-wakeword-precise --uri tcp://0.0.0.0:7893
```

[ovos-wyoming-docker](https://github.com/OpenVoiceOS/ovos-wyoming-docker) builds such images
with compose.
