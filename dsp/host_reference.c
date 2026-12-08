/* Render recorded mono input through the exact C chain in a host process. */
#include "g6_chain.h"
#include "packed_model.h"
#include "rate_table_init.h"
#include <stdlib.h>
#include <string.h>

typedef struct {
    A2LiteC engine;
    G6A2Chain chain;
    A2NamWorkspace workspace;
    A2NamModel model;
    float up[160 * G6_RATE_TAPS], down[147 * G6_RATE_TAPS];
} Reference;

int g6_render_reference(const char *packet, size_t bytes,
                        const float *input, float *output, size_t frames) {
    Reference *ref;
    size_t offset = 0;
    int status = 0;
    if (!packet || !input || !output || !frames) return -1;
    ref = malloc(sizeof(*ref));
    if (!ref) return -2;
    if (a2packed_load_memory(packet, bytes, &ref->workspace, &ref->model, NULL)) {
        status = -3;
    } else if (ref->model.sample_rate != 48000 ||
               g6_rate_table_generate(ref->up, 160 * G6_RATE_TAPS, 160, 147) ||
               g6_rate_table_generate(ref->down, 147 * G6_RATE_TAPS, 147, 160) ||
               g6_chain_prepare(&ref->chain, &ref->engine, sizeof(ref->engine),
                                ref->model.weights, G6_PACKED_WEIGHT_COUNT,
                                ref->model.sample_rate, ref->up, ref->down)) {
        status = -4;
    }
    while (!status && offset < frames) {
        float bus[32] = {0};
        size_t count = frames - offset;
        if (count > 16) count = 16;
        memcpy(bus, input + offset, count * sizeof(float));
        if (g6_chain_audio(&ref->chain, bus, 32)) {
            status = -5;
            break;
        }
        memcpy(output + offset, bus, count * sizeof(float));
        offset += count;
    }
    free(ref);
    return status;
}
