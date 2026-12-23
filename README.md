# Wyoming OVOS Wake Word Bridge
<!-- agent-hint
covers: what the server does and how to use it with Home Assistant
source: wyoming_ovos_wakeword/__main__.py, pyproject.toml
generated: no
verify: grep -q 'ovos-ww-plugin-precise-onnx' README.md && grep -v '^verify:' README.md | grep -q 'wyoming-ovos-wakeword --uri tcp://0.0.0.0:7893' && grep -q '^wyoming-ovos-wakeword = ' pyproject.toml && for f in $(grep -o '(docs/[a-z_]*\.md)' README.md | tr -d '()'); do test -f $f || exit 1; done
see: docs/index.md
-->

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](pyproject.toml)
[![Wyoming](https://img.shields.io/badge/wyoming-1.9+-blueviolet.svg)](https://github.com/OHF-voice/wyoming)
[![OVOS](https://img.shields.io/badge/OVOS-plugin--manager-ff69b4.svg)](https://github.com/OpenVoiceOS/ovos-plugin-manager)

Use [OpenVoiceOS](https://openvoiceos.org) wake word plugins as a
[Wyoming](https://github.com/OHF-voice/wyoming) wake word server, for Home Assistant and other
Wyoming clients.

## Home Assistant

These steps add a wake word server to an Assist voice pipeline. You need Python 3.11 or later on
the computer that runs the server.

1. Install the server and a plugin:

   ```bash
   python3 -m venv ~/wyoming-ovos-wakeword
   . ~/wyoming-ovos-wakeword/bin/activate
   pip install --pre "wyoming-ovos-wakeword>=0.2.1a4" "ovos-ww-plugin-precise-onnx>=0.1.3a1"
   ```

2. The default OVOS configuration has the wake word `hey_mycroft` for this plugin, so you need no
   configuration file.

3. Start the server:

   ```bash
   wyoming-ovos-wakeword --uri tcp://0.0.0.0:7893
   ```

   The server stops when you close the terminal. The first use
   downloads the model.
   [ovos-wyoming-docker](https://github.com/OpenVoiceOS/ovos-wyoming-docker) runs the servers as
   services that start again by themselves.

4. In Home Assistant, open **Settings > Devices & services > Add integration > Wyoming
   Protocol**. In **Host**, give the address of the computer that runs the server. In **Port**,
   give `7893`.

5. Open **Settings > Voice assistants**, select **Add assistant**, and set the part below.
   Use one assistant for the three servers of a voice pipeline.

   **Add streaming wake word** in the menu of the dialog, then **Wake word engine**:
   `ovos-wakeword-plugins`, and **Wake word**:
   `wake-word via ovos-ww-plugin-precise-onnx`

A voice pipeline needs speech-to-text and text-to-speech, and a wake word for hands-free use:

| Part | Server | Plugin | Port |
| :--- | :--- | :--- | :--- |
| speech-to-text | [wyoming-ovos-stt](https://github.com/OpenVoiceOS/wyoming-ovos-stt#home-assistant) | `ovos-stt-plugin-fasterwhisper` | 7891 |
| text-to-speech | [wyoming-ovos-tts](https://github.com/OpenVoiceOS/wyoming-ovos-tts#home-assistant) | `ovos-tts-plugin-espeakng` | 7892 |

Tested with Home Assistant 2026.12.3: it accepts the three servers, and recordings of "hey mycroft"
and "what time is it" go through wake word, speech-to-text and text-to-speech with these three
plugins. A microphone and a speaker are not tested.

[Home Assistant](docs/home_assistant.md) has the details and what to do when a step fails.

Known limit: the server gives the plugin audio in blocks of 128 ms, and
`ovos-ww-plugin-precise-onnx` misses some speech with blocks of that size, see
[ovos-ww-plugin-precise-onnx#30](https://github.com/OpenVoiceOS/ovos-ww-plugin-precise-onnx/issues/30).

## Documentation

| Page | What you get there |
| :--- | :--- |
| [Configuration](docs/configuration.md) | the command line and the wake words |
| [Home Assistant](docs/home_assistant.md) | the integration, the assistant and troubleshooting |
| [Wyoming protocol](docs/protocol.md) | the events of a detection |

## Related projects

- [ovos-wyoming-docker](https://github.com/OpenVoiceOS/ovos-wyoming-docker): compose services that run these servers in containers.
- [ovos-plugin-manager](https://github.com/OpenVoiceOS/ovos-plugin-manager): loads the OVOS plugins.

## Credits

Developed by [TigreGótico](https://tigregotico.pt) for [OpenVoiceOS](https://openvoiceos.org).

[![NGI0 Commons Fund](./ngi.png)](https://nlnet.nl/project/OpenVoiceOS)

This project was funded through the [NGI0 Commons Fund](https://nlnet.nl/commonsfund),
a fund established by [NLnet](https://nlnet.nl) with financial support from the
European Commission's [Next Generation Internet](https://ngi.eu) programme, under
the aegis of [DG Communications Networks, Content and Technology](https://commission.europa.eu/about-european-commission/departments-and-executive-agencies/communications-networks-content-and-technology_en)
under grant agreement No [101135429](https://cordis.europa.eu/project/id/101135429).
