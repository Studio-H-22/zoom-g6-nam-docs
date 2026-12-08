#include "g6_live_audio.h"
#include "rate_table_init.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

extern const float g6_a2_model_weights[1871];
extern const unsigned g6_a2_model_rate;
static A2LiteC engines[2];
static G6A2Chain chains[2];
static float up[G6_RATE_TABLE_FLOATS(160)], down[G6_RATE_TABLE_FLOATS(147)];

int main(void)
{
    uint32_t rx[G6_DMA_FRAMES * G6_DMA_RX_WORDS] = {0};
    uint32_t tx[G6_DMA_FRAMES * G6_DMA_TX_WORDS], dry[sizeof(tx) / sizeof(tx[0])];
    uint32_t wet[sizeof(tx) / sizeof(tx[0])];
    G6LiveAudio audio;
    assert(g6_a2_model_rate == 48000);
    assert(!g6_rate_table_generate(up, G6_RATE_TABLE_FLOATS(160), 160, 147));
    assert(!g6_rate_table_generate(down, G6_RATE_TABLE_FLOATS(147), 147, 160));
    for (unsigned i = 0; i < 2; ++i)
        assert(!g6_chain_prepare(&chains[i], &engines[i], sizeof(engines[i]),
                                 g6_a2_model_weights, 1871, 48000, up, down));
    for (unsigned i = 0; i < G6_DMA_FRAMES; ++i)
        rx[i * G6_DMA_RX_WORDS + 1] = i & 1 ? 0xe1234567u : 0x21436587u;
    assert(g6_dry_dma_block(rx, dry, 1, 2, 9) == 1);
    assert(!g6_live_audio_init(&audio, &chains[0], 1, 2, 2));
    assert(g6_live_audio_init(&audio, NULL, 1, 2, 9));
    assert(g6_live_audio_block(&audio, rx, tx, 1) == G6_LIVE_DRY);
    assert(!memcmp(tx, dry, sizeof(tx)));
    assert(g6_live_audio_init(&audio, &chains[0], 1, 2, 9));
    unsigned mix = 0;
    unsigned mixed_samples = 0;
    for (unsigned block = 0; block < 4096; ++block) {
        int enable = block < 403 || (block >= 407 && block < 2080) || block >= 2100;
        G6LiveResult expected;
        unsigned target = enable ? G6_LIVE_FADE_FRAMES : 0;
        if (block < G6_LIVE_WARMUP_BLOCKS)
            expected = G6_LIVE_WARMING;
        else if (mix != target)
            expected = G6_LIVE_TRANSITION;
        else
            expected = enable ? G6_LIVE_WET : G6_LIVE_DRY;
        assert(g6_wet_dma_block(&chains[1], rx, wet, 1, 2, 9) == 1);
        assert(g6_live_audio_block(&audio, rx, tx, enable) == expected);
        if (expected == G6_LIVE_WET) {
            assert(!memcmp(tx, wet, sizeof(tx)));
        } else if (expected == G6_LIVE_TRANSITION) {
            for (unsigned frame = 0; frame < G6_DMA_FRAMES; ++frame) {
                if (mix < target)
                    ++mix;
                else if (mix > target)
                    --mix;
                const unsigned slot = frame * G6_DMA_TX_WORDS + 2;
                const int64_t expected_pcm =
                    ((int64_t)(int32_t)dry[slot] * (G6_LIVE_FADE_FRAMES - mix) +
                     (int64_t)(int32_t)wet[slot] * mix) / G6_LIVE_FADE_FRAMES;
                assert(tx[slot] == (uint32_t)expected_pcm && tx[slot + 7] == tx[slot]);
                for (unsigned channel = 0; channel < G6_DMA_TX_WORDS; ++channel)
                    if (channel != 2 && channel != 9)
                        assert(tx[frame * G6_DMA_TX_WORDS + channel] == 0);
                mixed_samples += tx[slot] != dry[slot] && tx[slot] != wet[slot];
            }
        } else {
            assert(!memcmp(tx, dry, sizeof(tx)));
        }
        assert(audio.wet_frames == mix);
    }
    assert(mixed_samples && chains[0].model_count == chains[1].model_count);
    chains[0].ready = 0;
    for (unsigned i = 0; i < 2; ++i) {
        assert(g6_live_audio_block(&audio, rx, tx, 1) == G6_LIVE_MUTED_FAULT);
        for (unsigned j = 0; j < sizeof(tx) / sizeof(tx[0]); ++j)
            assert(tx[j] == 0);
    }
    assert(g6_live_audio_block(&audio, rx, tx, 0) == G6_LIVE_DRY);
    assert(!memcmp(tx, dry, sizeof(tx)));
    puts("PASS 4096 blocks, exact dry/wet PCM, warmup, reversible crossfade and mute on fault");
    return 0;
}
