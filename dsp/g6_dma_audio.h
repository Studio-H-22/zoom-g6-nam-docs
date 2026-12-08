#ifndef G6_DMA_AUDIO_H
#define G6_DMA_AUDIO_H

#include "g6_chain.h"
#include <stdint.h>

enum { G6_DMA_FRAMES = 16, G6_DMA_RX_WORDS = 12, G6_DMA_TX_WORDS = 14 };

/* Buffers must be separate and owned by the caller for the whole block.
 * Route indices must be established on the board before use. */
int g6_dry_dma_block(const uint32_t *input, uint32_t *output, unsigned input_word,
                     unsigned left_word, unsigned right_word);

/* Candidate signed, MSB-aligned PCM32 profile for a 44.1 kHz DMA stream.
 * Returns 1 for a processed block, 0 for an invalid route with no writes,
 * or -1 if the chain failed and the output block was silenced. */
int g6_wet_dma_block(G6A2Chain *chain, const uint32_t *input, uint32_t *output,
                     unsigned input_word, unsigned left_word, unsigned right_word);

typedef struct {
    uint32_t pending_before, rx_destination, rx_ab_count, rx_link;
    uint32_t tx_source, tx_ab_count, tx_link;
    uint32_t missed_events, controller_errors, rx_status, tx_status;
    uint32_t rx_destination_after, tx_source_after, pending_after;
} G6DmaObservation;

int g6_dma_observe(const volatile uint32_t *edma, const volatile uint32_t *mcasp,
                   G6DmaObservation *record);

#endif
