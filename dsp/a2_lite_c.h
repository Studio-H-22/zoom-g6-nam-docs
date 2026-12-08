#ifndef G6_A2_LITE_C_H
#define G6_A2_LITE_C_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Exact upstream 23-layer / 3-channel A2 Lite shape only.
 * Caller owns state and 1871 finite float weights for the state's lifetime.
 * No allocator, JSON, exceptions, C++ library, device I/O or model conversion.
 * Initialize and process on a single thread. Rate conversion is external.
 */
typedef struct {
    const float *weights;
    float history[6354 * 3];
    float head_history[16 * 3];
    int pos[23], base[23], weight_offset[23];
    int head_pos, ready;
} A2LiteC;
int a2c_init(A2LiteC *state, const float *weights, size_t count);
int a2c_process(A2LiteC *state, const float *input, float *output, size_t frames);
#ifdef __cplusplus
}
#endif
#endif
