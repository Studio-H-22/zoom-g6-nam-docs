/* Scalar C99 adaptation of the A2 architecture documented/implemented in
 * NeuralAmpModelerCore/NAM/wavenet/a2_fast.cpp.
 * Copyright (c) 2023 Steven Atkinson. MIT; see THIRD_PARTY_LICENSE.txt.
 * This implementation uses per-sample ring buffers and caller-owned memory.
 */
#include "a2_lite_c.h"
#include <math.h>
#include <string.h>
static const int kernels[23]={6,6,6,6,6,6,6,6,6,6,6,6,6,6,15,15,6,6,6,6,6,6,6};
static const int dilations[23]={1,3,7,17,41,101,239,1,3,7,17,41,101,239,1,13,1,3,7,17,41,101,239};

int a2c_init(A2LiteC *s,const float *w,size_t count) {
    int i,base=0,offset=3;
    if (!s || !w || count!=1871) return -1;
    for (i=0;i<1871;i++) if (!isfinite(w[i])) return -2;
    for (i=0;i<23;i++) {
        base+=((kernels[i]-1)*dilations[i]+1)*3;
        offset+=kernels[i]*9+18;
    }
    if (base!=6354*3 || offset+50!=1871) return -3;
    memset(s,0,sizeof(*s));
    s->weights=w;
    base=0;offset=3;
    for (i=0;i<23;i++) {
        s->base[i]=base;
        s->weight_offset[i]=offset;
        base+=((kernels[i]-1)*dilations[i]+1)*3;
        offset+=kernels[i]*9+18;
    }
    s->ready=1;
    return 0;
}

int a2c_process(A2LiteC *s,const float *input,float *output,size_t frames) {
    size_t f;
    if (!s || !s->ready || !input || !output || frames<1 || frames>64) return -1;
    for (f=0;f<frames;f++) if (!isfinite(input[f])) return -2;
    for (f=0;f<frames;f++) {
        const float x=input[f];
        float lin[3],sum[3]={0,0,0};
        int l,c,k;
        for(c=0;c<3;c++) lin[c]=s->weights[c]*x;
        for(l=0;l<23;l++) {
            const int K=kernels[l],D=dilations[l],len=(K-1)*D+1;
            const int p=s->pos[l];
            float *hist=s->history+s->base[l];
            const float *cw=s->weights+s->weight_offset[l];
            const float *bias=cw+9*K;
            const float *mix=bias+3;
            const float *lw=mix+3;
            const float *lb=lw+9;
            const float *weights[9];
            for(c=0;c<9;c++) weights[c]=cw+c*K;
            float z[3]={bias[0],bias[1],bias[2]};
            for(c=0;c<3;c++) hist[p*3+c]=lin[c];
            int read=p-(K-1)*D;
            if(read<0) read+=len;
            for(k=0;k<K;k++) {
                const float *tap=hist+read*3;
                const float a=tap[0],b=tap[1],d=tap[2];
                /* Keep each original accumulator's order for exact replay. */
                z[0]+=weights[0][k]*a;
                z[0]+=weights[1][k]*b;
                z[0]+=weights[2][k]*d;
                z[1]+=weights[3][k]*a;
                z[1]+=weights[4][k]*b;
                z[1]+=weights[5][k]*d;
                z[2]+=weights[6][k]*a;
                z[2]+=weights[7][k]*b;
                z[2]+=weights[8][k]*d;
                read+=D;
                if(read>=len) read-=len;
            }
            for(c=0;c<3;c++) {
                z[c]+=mix[c]*x;
                if(z[c]<0) z[c]*=0.01f;
                sum[c]+=z[c];
            }
            for(c=0;c<3;c++)
                lin[c]+=lb[c]+lw[c*3]*z[0]+lw[c*3+1]*z[1]+lw[c*3+2]*z[2];
            s->pos[l]=(p+1==len)?0:p+1;
        }
        {
            const float *hw=s->weights+1821;
            float y=hw[48];
            for(c=0;c<3;c++) s->head_history[s->head_pos*3+c]=sum[c];
            for(k=0;k<16;k++) {
                int read=s->head_pos-(15-k);
                if(read<0) read+=16;
                for(c=0;c<3;c++) y+=hw[c*16+k]*s->head_history[read*3+c];
            }
            output[f]=y*hw[49];
            if(!isfinite(output[f])) {
                memset(output,0,frames*sizeof(float)); s->ready=0; return -3;
            }
            s->head_pos=(s->head_pos+1)&15;
        }
    }
    return 0;
}
