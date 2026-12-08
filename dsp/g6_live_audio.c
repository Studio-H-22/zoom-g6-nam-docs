#include "g6_live_audio.h"
#include <string.h>

int g6_live_audio_init(G6LiveAudio *audio, G6A2Chain *chain,
                       unsigned input_word, unsigned left_word, unsigned right_word)
{
    if (!audio || input_word >= G6_DMA_RX_WORDS || left_word >= G6_DMA_TX_WORDS ||
        right_word >= G6_DMA_TX_WORDS || left_word == right_word || (chain && !chain->ready))
        return 0;
    *audio = (G6LiveAudio){chain, input_word, left_word, right_word, G6_LIVE_WARMUP_BLOCKS, 0, 0};
    return 1;
}

static int64_t signed_pcm(uint32_t sample)
{
    return sample <= INT32_MAX ? (int64_t)sample : (int64_t)sample - INT64_C(4294967296);
}

static void crossfade(G6LiveAudio *audio, const uint32_t *input, uint32_t *output,
                      unsigned target)
{
    unsigned mix = audio->wet_frames;
    for (unsigned i = 0; i < G6_DMA_FRAMES; ++i) {
        if (mix < target)
            ++mix;
        else if (mix > target)
            --mix;
        const uint32_t dry = input[i * G6_DMA_RX_WORDS + audio->input_word];
        uint32_t *frame = output + i * G6_DMA_TX_WORDS;
        const int64_t mixed = signed_pcm(dry) * (G6_LIVE_FADE_FRAMES - mix) +
                              signed_pcm(frame[audio->left_word]) * mix;
        const uint32_t pcm = (uint32_t)(mixed / G6_LIVE_FADE_FRAMES);
        frame[audio->left_word] = pcm;
        frame[audio->right_word] = pcm;
    }
    audio->wet_frames = mix;
}

G6LiveResult g6_live_audio_block(G6LiveAudio *audio, const uint32_t *input,
                                uint32_t *output, int wet)
{
    if (!audio || !input || !output || input == output)
        return G6_LIVE_INVALID;

    if (!audio->chain || (audio->faulted && !wet)) {
        return g6_dry_dma_block(input, output, audio->input_word, audio->left_word,
                                audio->right_word) ? G6_LIVE_DRY : G6_LIVE_INVALID;
    }
    if (audio->faulted) {
        memset(output, 0, G6_DMA_FRAMES * G6_DMA_TX_WORDS * sizeof(*output));
        return G6_LIVE_MUTED_FAULT;
    }

    int processed = g6_wet_dma_block(audio->chain, input, output, audio->input_word,
                                     audio->left_word, audio->right_word);
    if (processed <= 0) {
        if (!processed)
            return G6_LIVE_INVALID;
        audio->faulted = 1;
        audio->wet_frames = 0;
        if (wet)
            return G6_LIVE_MUTED_FAULT;
        g6_dry_dma_block(input, output, audio->input_word, audio->left_word, audio->right_word);
        return G6_LIVE_DRY;
    }
    const int warming = audio->warmup_remaining != 0;
    if (warming)
        --audio->warmup_remaining;
    if (warming || (!wet && !audio->wet_frames)) {
        g6_dry_dma_block(input, output, audio->input_word, audio->left_word, audio->right_word);
        return wet ? G6_LIVE_WARMING : G6_LIVE_DRY;
    }
    unsigned target = wet ? G6_LIVE_FADE_FRAMES : 0;
    if (audio->wet_frames == target)
        return G6_LIVE_WET;
    crossfade(audio, input, output, target);
    return G6_LIVE_TRANSITION;
}
