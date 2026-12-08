# Zoom G6 NAM A2 Lite

**AI-generated, vibe-coded research prototype.** AI helped generate the code and documentation. The project owner operated the pedal during testing.

This project aims to run Neural Amp Modeler (NAM) A2 Lite on the Zoom G6 DSP. The model runs on a computer. The full model produced audible glitches on the physical pedal, so **there is no installable pedal release**. This independent project is unaffiliated with Zoom.

## Try it in three steps

1. Open the [touchscreen demo](https://zoom-g6-nam-engineering.gigglymole16.chatgpt.site/demo/index.html) in your browser. You can try it without a pedal or an account. To run it offline, download the repository with **Code → Download ZIP**, extract it, and open `demo/index.html`.
2. Select **NAM**, then **Model → A2 Lite reference**. Toggle **Bypass** or choose **Dry control** from the preset menu. The demo shows the controls and produces no audio.
3. For an audio example, download the [dry stereo fixture](G6ST6701.WAV) and the [computer-rendered NAM output](host-nam-reference.wav). Play the two files at a comfortable volume. The second file uses the fixture’s left channel for both outputs.

To run your own compatible model on a computer, follow the [DSP build and render steps](dsp/README.md#reproduce-the-host-render).

## Learn how it was built and tested

- [Engineering guide](docs/engineering.md) covers the hardware, DSP signal path, test controls, failures, recovery evidence and release criteria.
- [Physical measurements](evidence/README.md) includes the data from eight USB captures and explains what to check in it.
- [C DSP source and tests](dsp/README.md) covers the portable implementation and host regressions.

On one G6, the switchable dry and sample-rate conversion tests produced clean captures. Full NAM on 67.6 produced 2,268 large sample jumps per channel. Bypass and removal still left discontinuities during that power cycle. [Results by build](docs/engineering.md#what-happened-on-the-pedal)
