# Zoom G6 and Neural Amp Modeler

**Independent engineering documentation · Research release 0.4 · 7 December 2026**

The goal is to run a Neural Amp Modeler (NAM) A2 Lite capture on the Zoom G6 DSP with live guitar input. On one physical G6, a switchable dry effect and a build that bypassed neural inference produced clean USB audio. The full **SYSTEM 67.6** NAM test produced discontinuities that persisted after removing the effect from the preset during the same power cycle. Standalone NAM audio and the root cause remain open.

This independent project has no affiliation with Zoom Corporation. It documents evidence for developers working on NAM and embedded audio.

The repository includes the portable C DSP, model tools, host regression tests, and measured USB audio summaries. The host prototype runs without a pedal. [Build and test the DSP prototype](dsp/README.md) · [Read the evidence notes](evidence/README.md)

## Start here

![Milestones for the host prototype, experimental SD update, controlled audio test and standalone NAM audio](milestones.svg)

| Area | Evidence | Result |
| --- | --- | --- |
| Reference device | Physical, one pedal | SYSTEM 2.00, stock catalog read, two matching 16 MiB flash reads. |
| Earlier custom build | Owner observation on the physical pedal | SD update completed, the pedal rebooted and G6NAM appeared in DRIVE. The effect icon appeared as bypass and the displayed load was 0%. The owner reported unusable audio. |
| Recovery | Physical USB audio and identity, owner observation, separate host simulation | The 67.5 → 67.4 rollback restored a booting system and clean active dry-effect audio on USB. An earlier rollback restored IR slot 120 according to the owner. |
| SYSTEM 67.4 and 67.5 | Physical USB audio and preset-state readback | Clean switchable dry effect and sample-rate-conversion test build. |
| SYSTEM 67.6 and NAM 67.06 | Physical USB audio and preset-state readback, separate host tests | Host reference tests passed. Physical audio failed with NAM active, bypassed, and removed from the preset during the same power cycle. |
| Audio validation | Desktop reference and synthetic fault tests | The desktop effect output matched the reference in the tested cases. The analyzer detected a 10 ms dropout, polarity reversal and clipping isolated to one channel. |
| Model transfer and native UI | Local software and browser simulation | The 7,516-byte model packer and selector are implemented and host-tested. The touchscreen interaction demo runs in a browser. Physical integration remains open. |

The 0% load shown on the pedal should be interpreted as an unmeasured placeholder. Effect visibility and changed sound establish that the updated pedal exposed a testable effect. The clean output, active model identity, precise fault cause and runtime cost still need separate evidence.

## Hardware identification

The markings below come from inspection of one photographed unit. Board revisions can differ. The photo-based reconstruction records visible placement and board names. Reconstructed geometry is illustrative and the photographs provide limited coverage of the opposite side and internal copper.

| Assembly | Visible marking |
| --- | --- |
| Main board | MAIN PCB · PCB-1259-01 |
| Panel | PANEL PCB · PCB-1260-01 |
| Footswitch board | FOOT SW PCB · PCB-1261-01 |
| Encoder board | ENCODER PCB · PCB-1262-01 |
| Right sub-panel | SUB PANEL R PCB · PCB-1265-01 |
| Expression pedal | PEDAL PCB · PCB-1266-01 |
| Analog board | ANALOG PCB · PCB-1267-01 |

The main board carries a TI **OMAPL138E / ZWT** with an ARM926EJ-S and a C674x DSP. The adjacent **EM68B16CWQK-25H** is an Etron DDR2 part with a catalog density of 512 Mbit (64 MiB). Physical operating clocks, live memory ownership and exposed debug pad mappings remain open. An isolated emulation of a factory display profile gives **480 × 272**, two bytes per pixel and a 32-byte framebuffer header. That means 261,152 bytes for one full scanout buffer. Full display initialization and touch input are separate hardware milestones. [TI OMAP-L138 data sheet](https://www.ti.com/lit/ds/symlink/omap-l138.pdf) · [Etron DDR2 catalog](https://etron.com/app-product/commercial-related-ddr2-sdram/)

## Audio design and model compatibility

The current port uses a three-channel, 23-layer A2 Lite WaveNet with 1,871 float32 weights. The host-tested path is **44.1 kHz → 48 kHz → A2 Lite → 44.1 kHz**. The prototype adapter processes the first channel and sends the modeled mono output to both sides. The dry component remains channel-specific. The full audio path, including conversion, must meet the device deadline.

The local compatibility check accepted one of nine upstream example files, the 48 kHz A2 reference. The other eight were rejected by the current version or topology checks. This small sample describes the prototype's supported shape and offers no estimate of compatibility across available NAM captures. The packer preserves the selected Lite model's rate and weights. A CRC detects accidental corruption. [Pinned NeuralAmpModelerCore](https://github.com/sdatkinson/NeuralAmpModelerCore/tree/0b3d3c97b0859a3a8c92a8628c4dd89a25eb5842) · [Upstream packed WaveNet format](https://github.com/sdatkinson/neural-amp-modeler/blob/main/docs/source/tutorials/packed-training.rst)

A future controller should verify the candidate in an inactive slot, commit between audio callbacks, warm up safely and read back the active model's rate and checksum. A failed activation should retain or restore the previous model or bypass. The existing inner selector and active-model query have host coverage. File transfer, activation and persistence on a physical G6 remain separate gates.

## Reproducing the audio test

1. Copy the six-second stereo PCM16 WAV to the SD card's `G6_Looper` folder. The G6's USB card reader mode can transfer it. Exit card reader mode before recording.
2. Set the looper to **PRE-EFFECTS** and repeat the file. Use a patch containing only the NAM block. Keep looper, USB recording and patch gains fixed. Capture separate 20-second recordings from the G6's USB recording endpoint with the NAM bypassed and enabled. The USB playback stream from the computer is mixed downstream of the effects.
3. Compare each full repeat and both channels against the input and the pinned desktop NAM output. Record gain, polarity, peak, samples at either PCM rail and the time of the largest 10 ms residual. Complete the dry test first. For the asymmetric fixture, the expected wet reference is generated from the left input for both outputs.
4. Reduce looper volume until the empty preset yields at least two complete loops without clipping. Repeat under the same settings with the NAM block present and bypassed, then enabled. Collect a separate timing record on the device before assigning any dropouts to DSP overrun. [Zoom G6 operation manual, looper volume](https://zoomcorp.com/documents/1952/E_G6_v2.pdf#page=37)

[Identical-channel test WAV](G6AB6701.WAV) · [Asymmetric stereo test WAV](G6ST6701.WAV) · [Pinned desktop reference WAV](host-nam-reference.wav)

Download the analyzer and its Windows capture module into the same folder. Use Python with NumPy installed, then run the following commands from the download directory. Start each recording with the effect already in the required state.

```text
python g6_usb_loop_test.py preflight
python g6_usb_loop_test.py record bypass.wav
python g6_usb_loop_test.py record enabled.wav
python g6_usb_loop_test.py compare G6ST6701.WAV host-nam-reference.wav bypass.wav enabled.wav
```

[Audio test script](tools/g6_usb_loop_test.py) · [Windows capture module](tools/capture_g6_usb_audio.py)

### Physical findings from 29 November 2026

These measurements come from one G6 with SYSTEM 67.1, the asymmetric fixture in PRE-EFFECTS, and an owner-operated patch selection. At the initial looper level, recordings reached the PCM rails even in an empty preset. At the reduced looper setting, the empty preset produced two un-clipped loops with 0.99982 correlation to the dry fixture. The NAM test at the same requested setting reached no rails but produced 2,396 adjacent-sample jumps greater than a quarter of full scale per channel. Its best correlation against the desktop NAM output generated from the measured control was about 0.049. The effect state was reported by the owner and was not read back independently.

Source inspection showed that the earlier callback still ran NAM and sample-rate conversion in bypass. The 67.3 candidate moved the dry path ahead of that work. Desktop checks passed 600 bypass blocks with inaccessible model memory. The later physical bypass test still showed discontinuities.

### Physical findings from 1 December 2026

These are USB recordings from one G6 using the asymmetric six-second fixture in PRE-EFFECTS mode. USB preset readback confirmed the recorded effect states. A large jump means an adjacent-sample change greater than 0.25 of full scale.

| Build and condition | Observed result |
| --- | --- |
| 67.3, empty and NAM bypass | The empty control was clean. NAM bypass produced 103 large jumps per channel. |
| 67.4, switchable dry effect | Across two complete cycles in each state, level was about 0.50000 active and 1.00000 in bypass, with zero large jumps or rail samples. The gain comparison used the 67.2 empty-preset reference. |
| 67.5, conversion test build | Active audio matched the desktop waveform at about 0.99982 correlation. With the left input as the reference for both outputs, gain was about 1.00026. Active and bypass captures were clean. The fixture cannot fully distinguish the conversion response from delayed dry mono audio. |
| 67.6, full NAM active | 2,268 large jumps per channel, with correlations of about 0.063 and 0.025 against the host reference over two repeats. No PCM rail samples. |
| 67.6, bypass and then empty preset | 72 and 79 large jumps per channel, respectively, on the same power cycle. The strongest envelope repeat was about 6.122 seconds in both captures. A clean boot with an empty preset was not measured. |

The envelope repeat is an audio observation. Physical DSP cycle counts remain unavailable, so the data cannot establish deadline overruns. Two local optimization experiments stayed offline. Reordering the weights preserved samples exactly but slowed the host median and left the main compiler-scheduled loop interval unchanged. Parallel accumulation produced small rounding differences and a worse target loop schedule. Compiler estimates and desktop timing are separate from physical audio measurements.

## Access, memory and recovery

Normal USB identity and catalog reads do not establish a live memory reader. Static inspection and bounded emulation suggest an ARM–DSP channel whose live allocation and ownership remain unmeasured. Keep address mapping, cache coherency and memory ownership as separate checks.

The physical 67.5 → 67.4 rollback on 1 December was followed by USB readback of SYSTEM 67.4 and a clean, active dry-effect capture at half level. A complete physical flash readback and recovery from an unbootable state remain open. On 4 December, a return-to-2.00 package was copied to an SD card and its checksum verified. Installation and audio after that return were not confirmed. The package uses the prior internal file snapshot, which can affect files or IRs added since that snapshot. Zoom lists SYSTEM 2.00 on its support page and documents the stock SD update separately. [Zoom G6 support](https://zoomcorp.com/en/gb/multi-effects/guitar-effects/g6/g6-support/) · [Factory update guide](https://zoomcorp.com/documents/1957/G6_Firmware_Update_Guide_E.pdf)

## Validation milestones

1. Establish a clean cold-start control and separate post-activation state from firmware-wide behavior. Keep the fixture, recording levels and USB preset readback consistent.
2. Measure at least 4,096 post-warm-up blocks on the G6. Record the actual DSP clock and sample rate, the worst complete block time and the workload. A 16-sample block at 44.1 kHz allows **362.81 µs**.
3. Test live guitar and standalone operation, measure analog round-trip latency, and check for dropouts or resets over at least 30 minutes of representative use.
4. Confirm model changes without a rebuild, active-model readback, interruption behavior and persistence. Verify the physical rollback end to end.
5. Validate display and touch separately. Measure audio timing with a static screen and during interaction before expanding the native interface.

## Touchscreen prototype

The 480 × 272 browser demo implements preset selection, the A2 Lite model slot, bypass and independent input and output level controls. The cabinet block marks planned work. This prototype uses local interface state. Hardware audio, controls and LCD remain separate integration milestones. The browser test covered the 480 × 272 view, touch targets, keyboard focus, preset and model selection and a narrower layout.

[Open the interactive demo](demo/index.html) · [View the screenshot](g6-nam-preview.png)

## Transferable lessons

- **Daisy Seed3 DIY** stores presets separately from firmware and reads their identities back through the companion app. It is a useful reference for the G6 model lifecycle. [Daisy project](https://github.com/tone-3000/t3k-diy-pedal)
- **Pico 2** measures fixed-shape A2 Lite and a two-core pipeline separately. The test reports the clock and latency cost of its configuration. [Pico 2 results](https://github.com/oyama/pico-neural-amp-modeler-demo/blob/main/RESULTS.md)
- **Blackstar ID:X Floor** links captures to presets. Its NAM mode disables pre-effects, an example of a routing constraint the UI should communicate. **Zoom NEURIG** publicly documents its own A2 Lite support, on a separate product. [Blackstar integration](https://www.tone3000.com/blog/blackstar-idx-floor-nam-a2) · [Zoom NEURIG](https://zoomcorp.com/en/gb/multi-effects/guitar-effects/neurig/)
- **HeadRush, G6 Control and Stomphacks** provide useful examples of per-instance state, live versus stored state, and product-specific recovery. [HeadRush technical notes](https://github.com/lolgab/mods-for-legacy-headrush/blob/cf70ea7efc38badb2782136cc74a760f00252e86/docs/TECHNICAL.md) · [G6 Control](https://github.com/emapasq/g6-control/tree/897a4770a352f63552f861a74a4c1cdc67e6693c) · [Stomphacks safety notes](https://github.com/thammer/stomphacks/blob/9d68e92f1ac8b42fff9509207c73fbcb9d525aa9/SAFETY.md)

## Reporting new evidence

Record the firmware and model hashes, tested board, settings, input, elapsed time, exact result and evidence type. Keep owner observations, instrument measurements, host tests and simulation distinct. Use [the public engineering documentation](https://zoom-g6-nam-engineering.gigglymole16.chatgpt.site/) as the canonical, linked copy.
