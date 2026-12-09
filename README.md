# QCY Earbuds (`io.github.rabiulrahat.qcy-buds`)

Native Omarchy bar widget and keyboard-driven popup for controlling QCY JieLi `JL_NEW` Bluetooth earbuds directly over Classic Bluetooth (`BTPROTO_RFCOMM` channel 1 / `JL_SPP`) alongside A2DP audio.

![Preview](preview.png)

## Features

- **Live Bar Indicator:** Displays earbud icon and lowest earbud battery percentage when connected (highlights at `<= 20%`).
- **Noise Control:** Switch **ANC**, **Transparency (Aware)**, or **Off**, pick ANC scenes (**Noisy**, **Commute**, **Indoor**, **Wind**, **Auto**), and adjust **Low / Mid / High** strength.
- **Sound & EQ:** Apply factory EQ presets (**Default**, **Pop**, **Heavy Bass**, **Rock**, **Soft**, **Classic**, **Spatial**, **Game**) and adjust Left/Right **Sound Balance**.
- **Device Controls:** Toggle **LDAC** and **Multipoint** (with automatic mutual-exclusion handling), **Touch Lock** (sleep mode), **Tone Volume**, and **Auto Power-Off** timer.
- **Zero Idle Polling:** Watches connected Bluetooth/PipeWire state and starts no background polling timers when disconnected.
- **Keyboard Navigation:** `j`/`k` or `Up`/`Down` moves rows, `h`/`l` or `Left`/`Right` adjusts values, `Enter`/`Space` activates, `r` refreshes, `Esc` closes.

## Verified Hardware

- **QCY MeloBuds N20 Pro** (`HT20S`, JieLi `0x05D6`, Bluetooth 6.0 / `LMP 0x0E`, PID `0x8079`, firmware `2.2.11`)
- Other QCY JieLi `JL_NEW` models using `CMD_CUSTOM` (`0xFF`) over RFCOMM channel 1 may also work.

## Installation

```bash
omarchy plugin add https://github.com/rabiulrahat/omarchy-qcy-buds --enable
omarchy bar put io.github.rabiulrahat.qcy-buds --section right
```

## Removal

```bash
omarchy plugin remove io.github.rabiulrahat.qcy-buds
```

## External Dependencies

- `python3` (standard library only — `socket.AF_BLUETOOTH`, `fcntl`, `json`, `select`)
- `bluez` (`bluetoothctl`, included with Omarchy)

No sudo or pkexec is required.

The RCSP wire codec and QCY `JL_NEW` dialect are provided by the bundled pure-Python stdlib core of [OpenRCSP-SDK](https://github.com/JonyBepary/OpenRCSP-SDK) (`QcyJlNewDialect`, MIT License — see [openrcsp_sdk/LICENSE](openrcsp_sdk/LICENSE)).

## Optional CLI Usage

You can also invoke the bundled helper directly from a terminal:

```bash
python3 ~/.config/omarchy/plugins/io.github.rabiulrahat.qcy-buds/qcy_ctl_cli.py status
python3 ~/.config/omarchy/plugins/io.github.rabiulrahat.qcy-buds/qcy_ctl_cli.py anc indoor --strength 2
python3 ~/.config/omarchy/plugins/io.github.rabiulrahat.qcy-buds/qcy_ctl_cli.py eq preset rock
```

## License

MIT — see [LICENSE](LICENSE).
