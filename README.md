# Zoom G6 NAM A2 Lite

**AI-generated, vibe-coded research prototype.** AI helped generate the code and documentation. The project owner operated the pedal during testing. The hardware results below come from recordings and device readback.

The goal is to run a NAM A2 Lite guitar capture on the Zoom G6 DSP. The full model builds and matches the reference on a computer. On one physical G6, the dry and sample-rate-conversion tests passed, but the full NAM build produced audio discontinuities. **There is no working pedal release.** This is an independent project. Zoom is not affiliated with it.

- [Build and test the C DSP prototype](dsp/README.md)
- [Inspect the physical USB measurements](evidence/README.md)
- [Try the touchscreen demo](https://zoom-g6-nam-engineering.gigglymole16.chatgpt.site/demo/index.html) or [view its screenshot](g6-nam-preview.png)

## What happened on the pedal

**1 December 2026.** One G6 played a six-second stereo test loop before the effects. USB preset readback confirmed the effect states. A large jump is an adjacent-sample change greater than 0.25 of full scale.

| System | Test | Measured result |
| --- | --- | --- |
| 67.3 | Empty preset, then NAM bypass | Clean empty control. Bypass produced 103 large jumps per channel. |
| 67.4 | Switchable dry effect | About half level when active and full level in bypass relative to the 67.2 empty reference. No large jumps or PCM rail samples. |
| 67.5 | Sample-rate conversion test | Clean active and bypass recordings. Active correlation was about 0.99982 against the host waveform. Both wet outputs used the left input. The fixture cannot fully distinguish the conversion response from delayed dry mono audio. |
| 67.6 | Full NAM | 2,268 large jumps per channel. Correlations against the host waveform were about 0.063 and 0.025 over two repeats. No PCM rail samples. |
| 67.6 | Bypass, then NAM removed | 72 and 79 large jumps per channel, respectively, during the same power cycle. A cold boot with an empty preset was not measured. |

The strongest envelope repeat in the last two captures was about 6.122 seconds, compared with a six-second fixture. That observation does not identify a DSP timing fault. Physical clock and per-block cycle counts remain unmeasured. The pedal's 0% load display was a placeholder. [Measurement notes and JSON](evidence/README.md)

An earlier 67.1 run on 29 November showed why the empty preset and fixed level matter. The original recording level clipped the empty control. At a lower level, the empty control correlated at 0.99982 with the fixture, while active NAM still produced 2,396 large jumps per channel. Effect state in that run came from the owner, before USB preset readback was added.

## What runs on a computer

The C99 kernel supports one three-channel, 23-layer A2 Lite WaveNet topology with 1,871 float32 weights. It renders **44.1 kHz → 48 kHz → A2 Lite → 44.1 kHz**. The wet path models the left input and sends it to both outputs. Bypass preserves stereo. The packer retains the sample rate and weights and adds a CRC for accidental corruption.

The local compatibility check accepted one of nine upstream examples, the 48 kHz A2 reference. The other eight failed the version or topology checks. This describes the tested sample only. The public host tests cover rendering, loaders, resampling, and PCM blocks. Model transfer and activation on the G6 remain open. [Build instructions](dsp/README.md) · [Pinned NeuralAmpModelerCore](https://github.com/sdatkinson/NeuralAmpModelerCore/tree/0b3d3c97b0859a3a8c92a8628c4dd89a25eb5842)

Two offline optimizations were tested and dropped. Reordering weights preserved exact samples but slowed the host median while leaving the target inner-loop schedule unchanged. Parallel accumulation introduced small rounding differences and made the target loop schedule worse. Those are host and compiler results.

## Reproducing the audio test

1. Copy the six-second stereo PCM16 fixture to `G6_Looper` on the SD card and exit card reader mode. Set the looper to **PRE-EFFECTS**. Computer USB playback is mixed downstream of the effects.
2. Start with an empty preset and lower the looper level until two complete recorded loops have no clipping. Keep the same looper, patch and USB gains for the remaining captures.
3. On a device with a test effect already installed, record it bypassed and then active. Compare each complete repeat, both channels, gain, polarity, PCM rail samples and the worst 10 ms residual. Use the left-derived reference for both wet outputs. [Zoom G6 looper manual](https://zoomcorp.com/documents/1952/E_G6_v2.pdf#page=37)

From the repository root on Windows, with Python and NumPy:

```text
python tools/g6_usb_loop_test.py preflight
python tools/g6_usb_loop_test.py record bypass.wav
python tools/g6_usb_loop_test.py record enabled.wav
python tools/g6_usb_loop_test.py compare G6ST6701.WAV host-nam-reference.wav bypass.wav enabled.wav
```

[Asymmetric stereo fixture](G6ST6701.WAV) · [Identical-channel fixture](G6AB6701.WAV) · [Desktop reference WAV](host-nam-reference.wav) · [Capture and analysis source](tools/)

## Hardware and recovery

Board markings on the photographed unit include MAIN PCB 1259-01, PANEL 1260-01, FOOT SW 1261-01, ENCODER 1262-01, SUB PANEL R 1265-01, PEDAL 1266-01 and ANALOG 1267-01. The main processor is a TI OMAP-L138 with an ARM926EJ-S and C674x DSP. The adjacent EM68B16CWQK-25H is 64 MiB DDR2. Live memory ownership and operating clocks are unverified. An isolated display emulation produced 480 × 272 at two bytes per pixel with a 32-byte header. Native LCD and touch bring-up remain open. [TI datasheet](https://www.ti.com/lit/ds/symlink/omap-l138.pdf) · [Etron DDR2 catalog](https://etron.com/app-product/commercial-related/ddr2-sdram/)

The 67.5 → 67.4 rollback on 1 December booted and produced a clean half-level dry test over USB. An earlier rollback restored IR slot 120 according to the owner. On 4 December, a return-to-2.00 package was copied to an SD card and its checksum was verified. Installation and audio after that return were not confirmed. Physical readback of the entire flash and recovery from an unbootable state remain unverified. [Zoom G6 support](https://zoomcorp.com/en/gb/multi-effects/guitar-effects/g6/g6-support/) · [Factory update guide](https://zoomcorp.com/documents/1957/G6_Firmware_Update_Guide_E.pdf)

## What would settle the open questions

- Measure an empty preset from a cold start, then repeat after turning NAM on, bypassing it and removing it.
- Read the actual DSP clock and measure at least 4,096 post-warm-up blocks. At 44.1 kHz, a 16-sample block is 362.81 µs.
- Once the loop test is clean, test live guitar, measure analog round-trip latency and run a 30-minute standalone soak.
- Verify model changes and persistence on the pedal, and test the display separately from audio.

## Related implementations

[HeadRush NAM Mod](https://github.com/lolgab/mods-for-legacy-headrush/blob/cf70ea7efc38badb2782136cc74a760f00252e86/docs/TECHNICAL.md) documents per-instance state. [Pico 2 NAM results](https://github.com/oyama/pico-neural-amp-modeler-demo/blob/main/RESULTS.md) show how another target reports timing. [Daisy Seed DIY](https://github.com/tone-3000/t3k-diy-pedal) keeps presets separate from firmware. [G6 Control](https://github.com/emapasq/g6-control/tree/897a4770a352f63552f861a74a4c1cdc67e6693c) documents stock-device controls.

For a new measurement, record the board, firmware and model hashes, input, gain settings and exact result. Label owner observations, USB recordings, host results and emulation separately.
