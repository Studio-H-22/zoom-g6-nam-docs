# Engineering guide

This guide follows the prototype from model input to physical USB output. [Project status and quick start](../README.md)

## What happened on the pedal

**1 December 2026.** One G6 played a six-second stereo test loop before the effects. USB preset readback confirmed the effect states. A large jump is an adjacent-sample change greater than 0.25 of full scale.

| System | Test | Measured result |
| --- | --- | --- |
| 67.3 | Empty preset, then NAM bypass | Clean empty control. Bypass produced 103 large jumps per channel. |
| 67.4 | Switchable dry effect | About half level when active and full level in bypass relative to the 67.2 empty reference. No large jumps or PCM rail samples. |
| 67.5 | Sample-rate conversion test | Clean active and bypass recordings. Active correlation was about 0.99982 against the host waveform. Both wet outputs used the left input. The fixture cannot fully distinguish the conversion response from delayed dry mono audio. |
| 67.6 | Full NAM | 2,268 large jumps per channel. Correlations against the host waveform were about 0.063 and 0.025 over two repeats. No PCM rail samples. |
| 67.6 | Bypass, then NAM removed | 72 and 79 large jumps per channel, respectively, during the same power cycle. A cold boot with an empty preset was not measured. |

The strongest envelope repeat in the last two captures was about 6.122 seconds, compared with a six-second fixture. That observation does not identify a DSP timing fault. Physical clock and per-block cycle counts remain unmeasured. The pedal's 0% load display was a placeholder. [Measurement notes and JSON](../evidence/README.md)

An earlier 67.1 run on 29 November showed why the empty preset and fixed level matter. The original recording level clipped the empty control. At a lower level, the empty control correlated at 0.99982 with the fixture, while active NAM still produced 2,396 large jumps per channel. Effect state in that run came from the owner, before USB preset readback was added.

## What runs on a computer

The C99 kernel supports one three-channel, 23-layer A2 Lite WaveNet topology with 1,871 float32 weights. It renders **44.1 kHz → 48 kHz → A2 Lite → 44.1 kHz**. The wet path models the left input and sends it to both outputs. Bypass preserves stereo. The packer retains the sample rate and weights and adds a CRC for accidental corruption.

The local compatibility check accepted one of nine upstream examples, the 48 kHz A2 reference. The other eight failed the version or topology checks. This describes the tested sample only. The public host tests cover rendering, loaders, resampling, and PCM blocks. Model transfer and activation on the G6 remain open. [Build instructions](../dsp/README.md) · [Pinned NeuralAmpModelerCore](https://github.com/sdatkinson/NeuralAmpModelerCore/tree/0b3d3c97b0859a3a8c92a8628c4dd89a25eb5842)

Two offline optimizations were tested and dropped. Reordering weights preserved exact samples but slowed the host median while leaving the target inner-loop schedule unchanged. Parallel accumulation introduced small rounding differences and made the target loop schedule worse. Those are host and compiler results.

## Signal path and source map

The prototype receives stereo blocks at 44.1 kHz. In the wet path the left channel feeds the input converter, then the 48 kHz model, then the output converter. The resulting mono signal goes to both output channels. In bypass the two input channels remain independent. That distinction matters when comparing USB captures from the asymmetric stereo test loop.

| Stage | Source | What to check |
| --- | --- | --- |
| Source model | [nam_loader.c](../dsp/nam_loader.c), [a2_lite_shape.json](../dsp/a2_lite_shape.json) | Validate the expected version, topology and sample rate before comparing any output. |
| Packed model | [pack_model.py](../dsp/pack_model.py), [packed_model.h](../dsp/packed_model.h) | The file is 7,516 bytes. A 32-byte header precedes 1,871 little-endian float32 weights. Header and payload CRCs catch accidental corruption. |
| Stateful processing | [a2_lite_c.c](../dsp/a2_lite_c.c), [g6_chain.c](../dsp/g6_chain.c) | Keep model history across blocks. A short block boundary is a scheduling detail and should not reset the model. |
| Sample-rate conversion | [rate_converter.c](../dsp/rate_converter.c), [generate_rate_tables.py](../dsp/generate_rate_tables.py) | Check both converters, the resulting frame count and startup behavior. Measure timing with both converters in the chain. |
| PCM boundary | [dry adapter](../dsp/g6_dry_dma_block.c), [wet adapter](../dsp/g6_wet_dma_block.c) | Verify channel order, scaling and saturation with predictable test data before comparing model tone. Host tests exercise these adapters in isolation. |

The board photos establish chip markings. Host tests exercise compiled code on a computer. The hardware captures establish what came back over USB for the recorded conditions. Those three kinds of evidence answer different questions. For example, the OMAP-L138 package marking does not establish the running DSP clock, and a passing host PCM test does not establish the firmware callback's buffer layout.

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

[Asymmetric stereo fixture](../G6ST6701.WAV) · [Identical-channel fixture](../G6AB6701.WAV) · [Desktop reference WAV](../host-nam-reference.wav) · [Capture and analysis source](../tools/)

## Hardware and recovery

Board markings on the photographed unit include MAIN PCB 1259-01, PANEL 1260-01, FOOT SW 1261-01, ENCODER 1262-01, SUB PANEL R 1265-01, PEDAL 1266-01 and ANALOG 1267-01. The main processor is a TI OMAP-L138 with an ARM926EJ-S and C674x DSP. The adjacent EM68B16CWQK-25H is 64 MiB DDR2. Live memory ownership and operating clocks are unverified. An isolated display emulation produced 480 × 272 at two bytes per pixel with a 32-byte header. Native LCD and touch bring-up remain open. [TI datasheet](https://www.ti.com/lit/ds/symlink/omap-l138.pdf) · [Etron DDR2 catalog](https://etron.com/app-product/commercial-related/ddr2-sdram/)

The 67.5 → 67.4 rollback on 1 December booted and produced a clean half-level dry test over USB. An earlier rollback restored IR slot 120 according to the owner. On 4 December, a return-to-2.00 package was copied to an SD card and its checksum was verified. Installation and audio after that return were not confirmed. Physical readback of the entire flash and recovery from an unbootable state remain unverified. [Zoom G6 support](https://zoomcorp.com/en/gb/multi-effects/guitar-effects/g6/g6-support/) · [Factory update guide](https://zoomcorp.com/documents/1957/G6_Firmware_Update_Guide_E.pdf)

## Related implementations

[HeadRush NAM Mod](https://github.com/lolgab/mods-for-legacy-headrush/blob/cf70ea7efc38badb2782136cc74a760f00252e86/docs/TECHNICAL.md) documents per-instance state. [Pico 2 NAM results](https://github.com/oyama/pico-neural-amp-modeler-demo/blob/main/RESULTS.md) show how another target reports timing. [Daisy Seed DIY](https://github.com/tone-3000/t3k-diy-pedal) keeps presets separate from firmware. [G6 Control](https://github.com/emapasq/g6-control/tree/897a4770a352f63552f861a74a4c1cdc67e6693c) documents stock-device controls.

For a new measurement, record the board, firmware and model hashes, input, gain settings and exact result. Label owner observations, USB recordings, host results and emulation separately.

## Interpreting a capture

Compare two complete repeats and keep the raw captures when possible. Clip checks should come first. The loud 67.1 empty-preset control clipped, so comparing that run directly with a clean model reference would put the capture path and the model under test at the same time.

| Observation | What to check next |
| --- | --- |
| High correlation with the wrong level | Check the fitted gain and the expected value. The 67.4 active diagnostic deliberately produced about half the bypass amplitude. |
| Large jumps with zero rail samples | Inspect the waveform around each jump and compare the same point in the repeat. A rail count alone misses discontinuities below full scale. |
| Wet left and right match each other | Compare both against the reference made from the left input. A right-derived reference would flag the expected channel routing as a mismatch. |
| Glitches remain after removing NAM | Record an empty preset after a cold start, then capture active, bypass and removed states in the same session. The December 1 removal record cannot distinguish a persistent baseline fault from a state carried over during that power cycle. |
| Clean synthetic loop | Follow with live guitar, a timing run and an extended standalone capture. Each checks behavior the six-second loop cannot establish. |

Treat the 0.25 jump threshold as specific to this fixture and level. A louder transient can cross it legitimately. A high correlation over a whole loop can hide a short audible glitch, so keep local residuals and listen to the result as well.

## Evidence needed before an installation guide

- **Audio.** Demonstrate stable live guitar with a real A2 Lite model on the G6. Match model, sample rate and gain when comparing with the host. Measure round-trip latency against the initial 10 ms target.
- **Timing.** Verify the device clock and block size. Record at least 4,096 post-warm-up blocks with model and both converters active. Report the worst block and available headroom under actual system load.
- **Model changes.** Load a second supported model without rebuilding firmware, verify the active data and repeat after reboot. Test invalid models, interrupted transfer and failed activation with a known-good model already active.
- **Long run and recovery.** Complete a 30-minute standalone soak with no dropouts or resets. Verify the supported rollback on hardware, including boot and a clean audio check.

Native LCD and touch bring-up can be tested independently once the audio path is stable. The browser demo shows the intended controls.

A release guide can then name the supported G6 firmware versions, link the exact package and its checksum, and give tested steps for installation, model selection, first sound and rollback. The browser demo and computer render are available now. [Quick start](../README.md#try-it-in-three-steps)
