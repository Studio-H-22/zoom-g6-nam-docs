#include "g6_dma_audio.h"
#include "rate_table_init.h"
#include <assert.h>
#include <stdio.h>

extern const float g6_a2_model_weights[1871];
extern const unsigned g6_a2_model_rate;
static A2LiteC engines[2];
static G6A2Chain chains[2];
static float up[G6_RATE_TABLE_FLOATS(160)], down[G6_RATE_TABLE_FLOATS(147)];

int main(void)
{
    uint32_t rx[G6_DMA_FRAMES * G6_DMA_RX_WORDS];
    uint32_t tx[G6_DMA_FRAMES * G6_DMA_TX_WORDS];
    uint32_t random = 1;
    unsigned nonzero = 0;
    assert(g6_a2_model_rate == 48000);
    assert(g6_rate_table_generate(up, G6_RATE_TABLE_FLOATS(160), 160, 147) == 0);
    assert(g6_rate_table_generate(down, G6_RATE_TABLE_FLOATS(147), 147, 160) == 0);
    for (unsigned i = 0; i < 2; ++i)
        assert(g6_chain_prepare(&chains[i], &engines[i], sizeof(engines[i]),
                                g6_a2_model_weights, 1871, 48000, up, down) == 0);

    for (unsigned block = 0; block < 4096; ++block) {
        float reference[G6_DMA_FRAMES * 2] = {0};
        const unsigned input_word = block % G6_DMA_RX_WORDS;
        for (unsigned frame = 0; frame < G6_DMA_FRAMES; ++frame) {
            random = 1664525u * random + 1013904223u;
            const int32_t sample = ((int32_t)(random >> 16) - 32768) * 8192;
            reference[frame] = (float)sample / 2147483648.0f;
            for (unsigned word = 0; word < G6_DMA_RX_WORDS; ++word)
                rx[frame * G6_DMA_RX_WORDS + word] = word == input_word ? (uint32_t)sample : UINT32_MAX;
        }
        assert(g6_chain_audio(&chains[0], reference, G6_DMA_FRAMES * 2) == 0);
        assert(g6_wet_dma_block(&chains[1], rx, tx, input_word, 2, 9) == 1);
        for (unsigned frame = 0; frame < G6_DMA_FRAMES; ++frame) {
            const double sample = (double)reference[frame] * 2147483648.0;
            const int32_t pcm = sample > INT32_MAX ? INT32_MAX :
                                sample < INT32_MIN ? INT32_MIN : (int32_t)sample;
            nonzero += pcm != 0;
            for (unsigned word = 0; word < G6_DMA_TX_WORDS; ++word)
                assert(tx[frame * G6_DMA_TX_WORDS + word] == (word == 2 || word == 9 ? (uint32_t)pcm : 0));
        }
    }
    assert(nonzero && chains[0].model_count == chains[1].model_count);
    tx[0] = 99;
    assert(g6_wet_dma_block(&chains[1], rx, tx, 0, 3, 3) == 0 && tx[0] == 99);
    assert(g6_wet_dma_block(NULL, rx, tx, 0, 2, 9) == -1);
    for (unsigned i = 0; i < G6_DMA_FRAMES * G6_DMA_TX_WORDS; ++i)
        assert(tx[i] == 0);
    assert(g6_dry_dma_block(rx, tx, 2, 2, 9) == 1);
    for (unsigned frame = 0; frame < G6_DMA_FRAMES; ++frame)
        for (unsigned word = 0; word < G6_DMA_TX_WORDS; ++word)
            assert(tx[frame * G6_DMA_TX_WORDS + word] == (word == 2 || word == 9 ?
                   rx[frame * G6_DMA_RX_WORDS + 2] : 0));
    printf("PASS 4096 blocks, %u nonzero frames, %llu model frames, exact PCM matches, route rejection and mute\n",
           nonzero, chains[1].model_count);
    return 0;
}
