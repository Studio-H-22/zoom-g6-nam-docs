# Portable NAM A2 Lite DSP prototype

Build and test the C99 prototype on a computer. It supports the 23-layer, three-channel A2 Lite topology described in the project README, parses models, checks packed weights with a CRC, and converts between 44.1 kHz and 48 kHz.

## Reproduce the host render

Install Python 3, NumPy, and a C99 compiler. Obtain `example_models/A2.nam` from the linked revision of NeuralAmpModelerCore. Use a mono 44.1 kHz PCM WAV as the dry input. The output is a mono IEEE float WAV with the same frame count. [Pinned upstream repository](https://github.com/sdatkinson/NeuralAmpModelerCore/tree/0b3d3c97b0859a3a8c92a8628c4dd89a25eb5842)

Run from this directory. The shared-library command targets Linux. With MinGW on Windows replace `cc` with `gcc`, remove `-fPIC`, and use a `.dll` suffix.

```sh
cc -std=c99 -O3 -ffp-contract=off -fPIC -shared host_reference.c g6_chain.c \
  a2_lite_c.c packed_model.c rate_converter.c rate_table_init.c -lm -o g6_reference.so
python render_reference.py ./g6_reference.so /path/to/A2.nam dry.wav reference.wav
```

## Run the C chain regression

```sh
python export_model.py /path/to/A2.nam model.c
python generate_rate_tables.py rate_tables.c
cc -std=c99 -O2 -ffp-contract=off test_chain.c g6_chain.c a2_lite_c.c \
  rate_converter.c model.c rate_tables.c -lm -o test_chain
./test_chain
```

The regression compares block output with a separate per-sample conversion path. It checks buffer guards, output frame count, invalid inputs and preservation of the active state after rejected configuration. Additional tests cover loaders, converter coefficients and PCM block adapters. The Python tools list their arguments with `--help`. [Third-party attribution](THIRD_PARTY_LICENSE.txt)
