#include "g6_dma_audio.h"
#include <string.h>

static float unpack_pcm(uint32_t word)
{
    const int32_t sample = word <= INT32_MAX ? (int32_t)word : -1 - (int32_t)(UINT32_MAX - word);
    return (float)sample * (1.0f / 2147483648.0f);
}

static uint32_t pack_pcm(float sample)
{
    if (sample >= 1.0f)
        return INT32_MAX;
    if (sample <= -1.0f)
        return 0x80000000u;
    return (uint32_t)(int32_t)(sample * 2147483648.0f);
}

int g6_wet_dma_block(G6A2Chain *chain, const uint32_t *input, uint32_t *output,
                     unsigned input_word, unsigned left_word, unsigned right_word)
{
    float bus[G6_DMA_FRAMES * 2];
    if (!input || !output || input_word >= G6_DMA_RX_WORDS || left_word >= G6_DMA_TX_WORDS ||
        right_word >= G6_DMA_TX_WORDS || left_word == right_word)
        return 0;

    for (unsigned frame = 0; frame < G6_DMA_FRAMES; ++frame)
        bus[frame] = unpack_pcm(input[frame * G6_DMA_RX_WORDS + input_word]);

    const int result = g6_chain_audio(chain, bus, G6_DMA_FRAMES * 2);
    memset(output, 0, G6_DMA_FRAMES * G6_DMA_TX_WORDS * sizeof(*output));
    if (result)
        return -1;

    for (unsigned frame = 0; frame < G6_DMA_FRAMES; ++frame) {
        uint32_t *const channels = &output[frame * G6_DMA_TX_WORDS];
        const uint32_t sample = pack_pcm(bus[frame]);
        channels[left_word] = sample;
        channels[right_word] = sample;
    }
    return 1;
}
