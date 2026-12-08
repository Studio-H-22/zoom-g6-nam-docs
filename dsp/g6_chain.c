#include "g6_chain.h"
#include <stdint.h>
#include <math.h>
#include <string.h>
int g6_chain_prepare(G6A2Chain *s,void *arena,size_t bytes,
                     const float *weights,size_t n,unsigned rate,
                     const float *up,const float *down) {
    if(!s)return -1;
    if(!arena || ((uintptr_t)arena&7) || bytes<sizeof(A2LiteC))return -2;
    if(rate!=44100 && rate!=48000)return -3;
    if(rate==48000 && (!up || !down))return -3;
    /* a2c_init leaves the active engine untouched on rejection. After it
     * succeeds there is nothing left to validate: the ratios are fixed
     * and the required table pointers were checked above. */
#ifdef G6_STARTUP_SRC_PROBE
    (void)weights;
    (void)n;
    if(rate!=48000)return -3;
#else
    if(a2c_init((A2LiteC *)arena,weights,n))return -4;
#endif
    memset(s,0,sizeof(*s));
    s->engine=(A2LiteC *)arena;
    s->converted=(rate==48000);
    if(s->converted) {
        s->up.up=160;
        s->up.down=147;
        s->up.coefficients=up;
        s->down.up=147;
        s->down.down=160;
        s->down.coefficients=down;
    }
    s->ready=1;
    return 0;
}
int g6_chain_audio(G6A2Chain *s,float *bus,size_t n) {
    float input[16],output[16];unsigned i;
    if(!bus || n!=32)return -1;
    if(!s || !s->ready) { memset(bus,0,32*sizeof(float));return -2; }
    for(i=0;i<16;i++) {
        if(!isfinite(bus[i]))goto failed;
        input[i]=bus[i];
    }
    if(!s->converted) {
        if(a2c_process(s->engine,input,output,16))goto failed;
        s->input_count+=16;s->model_count+=16;s->output_count+=16;
    } else {
        /* At most ceil(16 * 160 / 147) model frames per host block. Keep
         * each input's boundary so that FIFO output is consumed at the
         * same point as in the one-sample processing path. */
        enum { MODEL_BLOCK_MAX = (16 * 160 + 146) / 147 };
        float model_input[MODEL_BLOCK_MAX], modeled[MODEL_BLOCK_MAX];
        unsigned end[16], frames=0, next=0;
        for(i=0;i<16;i++) {
            float up[2];
            int produced=g6_rate_push(&s->up,input[i],up),j;
            if(produced<0 || (unsigned)produced>MODEL_BLOCK_MAX-frames)goto failed;
            for(j=0;j<produced;j++)model_input[frames++]=up[j];
            end[i]=frames;
        }
#ifdef G6_STARTUP_SRC_PROBE
        memcpy(modeled,model_input,frames*sizeof(*modeled));
#else
        if(a2c_process(s->engine,model_input,modeled,frames))goto failed;
#endif
        for(i=0;i<16;i++) {
            while(next<end[i]) {
                float down[2];
                int count=g6_rate_push(&s->down,modeled[next++],down),k;
                if(count<0)goto failed;
                s->model_count++;
                for(k=0;k<count;k++) {
                    if(s->count==4)goto failed;
                    s->fifo[(s->read+s->count)&3]=down[k];s->count++;
                }
            }
            if(!s->count)goto failed;
            output[i]=s->fifo[s->read];s->read=(s->read+1)&3;s->count--;
            s->input_count++;s->output_count++;
        }
    }
    for(i=0;i<16;i++)if(!isfinite(output[i]) || output[i]>8 || output[i]<-8)goto failed;
    for(i=0;i<16;i++)bus[i]=bus[i+16]=output[i];
    return 0;
failed:
    memset(bus,0,32*sizeof(float));s->ready=0;return -3;
}
