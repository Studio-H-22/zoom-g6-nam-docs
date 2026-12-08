#ifndef G6_A2_CHAIN_H
#define G6_A2_CHAIN_H
#include "a2_lite_c.h"
#include "rate_converter.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {
    A2LiteC *engine;
    G6RateConverter up,down;
    float fifo[4];
    unsigned read,count,converted,ready;
    unsigned long long input_count,model_count,output_count;
} G6A2Chain;
/* Control side only; caller must serialize against audio. Failure leaves
 * the chain and engine unchanged. */
int g6_chain_prepare(G6A2Chain *,void *arena,size_t arena_bytes,
                     const float *weights,size_t weight_count,unsigned model_rate,
                     const float *up_table,const float *down_table);
/* G6 bus: exactly 16 left floats then 16 right floats. Mono amp uses left. */
int g6_chain_audio(G6A2Chain *,float *planar_bus,size_t sample_count);
#ifdef __cplusplus
}
#endif
#endif
