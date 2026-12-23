# Home Assistant integration
<!-- agent-hint
covers: how to add the server to Home Assistant, use it in an assistant, and what to do when it fails
source: wyoming_ovos_wakeword/__main__.py
generated: no
verify: grep -v '^verify:' docs/home_assistant.md | grep -q 'wyoming-ovos-wakeword --uri tcp://0.0.0.0:7893' && grep -q '"--uri"' wyoming_ovos_wakeword/__main__.py
see: protocol.md
-->

Home Assistant talks to the server through its
[Wyoming integration](https://www.home-assistant.io/integrations/wyoming/).

## Add the service

1. Start the server on a TCP address that Home Assistant can reach, see the
   [README](../README.md#home-assistant) for the installation:

   ```bash
   wyoming-ovos-wakeword --uri tcp://0.0.0.0:7893
   ```

2. In Home Assistant, open **Settings > Devices & services > Add integration > Wyoming
   Protocol**, and give the host and the port (`7893`). A Home Assistant container that uses
   the network of its host reaches a server on the same computer at `127.0.0.1`.

With `--zeroconf`, Home Assistant finds the server itself. This needs the `zeroconf` package:
`pip install "wyoming[zeroconf]"`. Confirm the discovered **Wyoming Protocol** entry.

## Use it in an assistant

Open **Settings > Voice assistants** and select **Add assistant**. Set the **Conversation
agent**, for example *Home Assistant*, and the **Language**. Then set:

- **Add streaming wake word** in the menu of the dialog, then **Wake word engine**: `ovos-wakeword-plugins`, and **Wake word**: `wake-word via ovos-ww-plugin-precise-onnx`. Home Assistant shows the plugin of a wake word and not its name, `hey_mycroft`

Press **Create**. The other parts of the pipeline are in the same dialog.

## Notes

- The wake words come from `hotwords` in `mycroft.conf`, see [Configuration](configuration.md).
- A wake word needs a voice device that sends its audio to Home Assistant. A device with a wake
  word engine of its own uses that engine instead.
- The server reports a wake word at most once in two seconds of audio, and keeps the stream
  open.

## Troubleshooting

| What you see | Cause | What to do |
| :--- | :--- | :--- |
| Home Assistant cannot connect | the server does not listen on an address that Home Assistant reaches | use `tcp://0.0.0.0:7893` and check the firewall |
| the server stops with `Cannot listen on tcp://0.0.0.0:7893` | the text after the address says it: another program uses the port, or the address is not one of this computer | stop that program or use another port here and in Home Assistant, or use `0.0.0.0` as the address |
| the wake word does nothing any more | the server stopped | start the server again. Home Assistant connects to it at the next request |
| `--zeroconf` stops with `--zeroconf needs the zeroconf package` | the optional package is missing | `pip install "wyoming[zeroconf]"` |
| no wake word in the list | no `hotwords` entry has an installed plugin | install the plugin of the entry |
| the first use takes long | the plugin downloads its model | wait for the download |
| the wake word is often missed | a limit of `ovos-ww-plugin-precise-onnx` | see [issue 30](https://github.com/OpenVoiceOS/ovos-ww-plugin-precise-onnx/issues/30) |

---
[← Configuration](configuration.md) · [Home](index.md) · [Wyoming protocol →](protocol.md)
