#ifndef G6_LIVE_AUDIO_H
#define G6_LIVE_AUDIO_H

#include "g6_dma_audio.h"

enum { G6_LIVE_WARMUP_BLOCKS = 400, G6_LIVE_FADE_FRAMES = 128 };

typedef enum {
    G6_LIVE_INVALID = 0,
    G6_LIVE_DRY,
    G6_LIVE_WARMING,
    G6_LIVE_TRANSITION,
    G6_LIVE_WET,
    G6_LIVE_MUTED_FAULT
} G6LiveResult;

typedef struct {
    G6A2Chain *chain;
    unsigned input_word, left_word, right_word;
    unsigned warmup_remaining, wet_frames, faulted;
} G6LiveAudio;

/* Configure outside the audio callback, with freshly prepared chain state.
 * A null chain runs dry only. Route indices require physical verification.
 */
int g6_live_audio_init(G6LiveAudio *audio, G6A2Chain *chain,
                       unsigned input_word, unsigned left_word, unsigned right_word);

/* A single audio-context call per complete, separately owned DMA block.
 * The loaded model runs during bypass to keep its history current.
 * wet is sampled once per block. Reinitialization requires exclusive access.
 */
G6LiveResult g6_live_audio_block(G6LiveAudio *audio, const uint32_t *input,
                                uint32_t *output, int wet);

#endif
