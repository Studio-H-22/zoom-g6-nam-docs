#include "rate_converter.h"
#include <math.h>
#include <string.h>
int g6_rate_init(G6RateConverter *s,unsigned up,unsigned down,const float *table) {
    if(!s || !table || !((up==160 && down==147)||(up==147 && down==160))) return -1;
    memset(s,0,sizeof(*s));s->up=up;s->down=down;s->coefficients=table;return 0;
}
int g6_rate_push(G6RateConverter *s,float input,float output[2]) {
    unsigned count=0;
    if(!s || !s->coefficients || !output || !isfinite(input)) return -1;
    s->history[s->write]=input;
    while(s->pending==0) {
        float value=0;
#ifdef G6_MIRRORED_RATE_TABLES
        unsigned row=s->phase,p,first_limit=0,second_limit=s->write+1;
        int k=0,step=1;
        if(row>s->up/2) {
            row=s->up-row;
            /* Mirror taps 0..78. Tap 79 lies outside the window and is zero. */
            k=G6_RATE_TAPS-2;
            step=-1;
            first_limit=(s->write+1==G6_RATE_TAPS);
            second_limit++;
        }
        const float *coeff=s->coefficients+row*G6_RATE_TAPS;
        for(p=s->write+1;p>first_limit;p--) {
            value+=coeff[k]*s->history[p-1];
            k+=step;
        }
        for(p=G6_RATE_TAPS;p>second_limit;p--) {
            value+=coeff[k]*s->history[p-1];
            k+=step;
        }
#else
        const float *coeff=s->coefficients+s->phase*G6_RATE_TAPS;
        unsigned p,k=0;
        for(p=s->write+1;p>0;p--)value+=coeff[k++]*s->history[p-1];
        for(p=G6_RATE_TAPS;p>s->write+1;p--)value+=coeff[k++]*s->history[p-1];
#endif
        output[count++]=value;
        /* With either supported ratio, phase + down is always below 3*up. */
        unsigned phase=s->phase+s->down;
        if(phase>=s->up) {
            phase-=s->up;
            s->pending=1;
            if(phase>=s->up) {
                phase-=s->up;
                s->pending=2;
            }
        }
        s->phase=phase;
    }
    s->pending--;
    s->write++;if(s->write==G6_RATE_TAPS)s->write=0;
    return (int)count;
}
