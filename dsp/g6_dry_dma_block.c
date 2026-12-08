#include "g6_dma_audio.h"

/* The caller supplies two separate DMA buffers that are no longer owned by
 * the DMA controller. Word indices must come from the verified board route.
 * Keep the electrical sample representation and mute the other outputs.
 */
int g6_dry_dma_block(const uint32_t *input, uint32_t *output, unsigned input_word,
                     unsigned left_word, unsigned right_word)
{
    if (!input || !output || input_word >= G6_DMA_RX_WORDS || left_word >= G6_DMA_TX_WORDS ||
        right_word >= G6_DMA_TX_WORDS || left_word == right_word)
        return 0;

    for (unsigned frame = 0; frame < G6_DMA_FRAMES; ++frame) {
        const uint32_t sample = input[frame * G6_DMA_RX_WORDS + input_word];
        uint32_t *const channels = &output[frame * G6_DMA_TX_WORDS];
        for (unsigned word = 0; word < G6_DMA_TX_WORDS; ++word)
            channels[word] = 0;
        channels[left_word] = sample;
        channels[right_word] = sample;
    }
    return 1;
}
