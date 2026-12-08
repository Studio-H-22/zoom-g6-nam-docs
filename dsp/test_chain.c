#include "g6_chain.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#ifdef CHAIN_IMPORT_NAM
#include "nam_loader.h"
#include <string.h>
static A2NamWorkspace loader_workspace;
static A2NamModel loaded_model;
static int file_read(void *file) {
    FILE *f=(FILE *)file;int c=fgetc(f);
    return c==EOF?(ferror(f)?-2:-1):c;
}
#endif
extern const float g6_a2_model_weights[1871];
extern const float g6_rate_160_147[12800],g6_rate_147_160[11760];
static A2LiteC engine,reference_engine;
static G6A2Chain chain;
static G6RateConverter up,down;
/* Duration is configurable; always round to a G6 block boundary. */
#ifndef CHAIN_SECONDS
#define CHAIN_SECONDS 2
#endif
#define N (((44100*CHAIN_SECONDS+15)/16)*16)
#define MODEL_N ((N*160+146)/147+8)
static float input[N],model_input[MODEL_N],model_output[MODEL_N],reference_output[N+8];
static float rejected_weights[1871];
int main(int argc,char **argv) {
    int i,j,nm=0,no=0;unsigned rng=7;float pair[2],bus[34],error=0,energy=0;
    const float *weights=g6_a2_model_weights;
#ifdef CHAIN_IMPORT_NAM
    {
        FILE *file;size_t offset;
        assert(argc==2);
        file=fopen(argv[1],"rb");assert(file);
        assert(a2nam_load(file_read,file,&loader_workspace,&loaded_model,&offset)==0);
        assert(fclose(file)==0 && loaded_model.sample_rate==48000);
        assert(memcmp(loaded_model.weights,g6_a2_model_weights,sizeof(loaded_model.weights))==0);
        weights=loaded_model.weights;
    }
#else
    (void)argc;(void)argv;
#endif
    for(i=0;i<N;i++){rng=rng*1664525u+1013904223u;input[i]=(float)((int)(rng>>8)-8388608)/67108864.f;}
    assert(g6_rate_init(&up,160,147,g6_rate_160_147)==0);
    assert(g6_rate_init(&down,147,160,g6_rate_147_160)==0);
    for(i=0;i<N;i++){int n=g6_rate_push(&up,input[i],pair);assert(n>=0);for(j=0;j<n;j++)model_input[nm++]=pair[j];}
    assert(a2c_init(&reference_engine,weights,1871)==0);
    for(i=0;i<nm;i+=64){int n=nm-i<64?nm-i:64;assert(a2c_process(&reference_engine,model_input+i,model_output+i,n)==0);}
    for(i=0;i<nm;i++){int n=g6_rate_push(&down,model_output[i],pair);assert(n>=0);for(j=0;j<n;j++)reference_output[no++]=pair[j];}
    assert(no>=N && no<=N+1);
    assert(g6_chain_prepare(&chain,&engine,sizeof(engine),weights,1871,48000,g6_rate_160_147,g6_rate_147_160)==0);
    for(i=0;i<N;i+=16){
        if(i==16384) {
            for(j=0;j<1871;j++)rejected_weights[j]=weights[j];
            rejected_weights[1870]=NAN;
            assert(g6_chain_prepare(&chain,&engine,sizeof(engine),weights,1871,
                                    32000,g6_rate_160_147,g6_rate_147_160)==-3);
            assert(g6_chain_prepare(&chain,&engine,sizeof(engine),weights,1871,
                                    48000,NULL,g6_rate_147_160)==-3);
            assert(g6_chain_prepare(&chain,&engine,sizeof(engine),rejected_weights,1871,
                                    48000,g6_rate_160_147,g6_rate_147_160)==-4);
            assert(chain.ready && engine.weights==weights && chain.input_count==(unsigned)i);
            puts("PASS active chain preserved after rejected rate, missing table and invalid weights");
        }
        bus[0]=99;bus[33]=99;
        for(j=0;j<16;j++){bus[j+1]=input[i+j];bus[j+17]=.7f;}
        assert(g6_chain_audio(&chain,bus+1,32)==0);
        assert(bus[0]==99 && bus[33]==99);
        for(j=0;j<16;j++){float e=fabsf(bus[j+1]-reference_output[i+j]);if(e>error)error=e;assert(bus[j+1]==bus[j+17]);energy+=bus[j+1]*bus[j+1];}
        assert(chain.count<=1);
    }
    assert(error==0 && energy>1e-8f);
    assert(chain.input_count==N && chain.output_count==N && chain.model_count==(unsigned)nm);
    assert(g6_chain_audio(&chain,bus,31)==-1);
    bus[0]=NAN;assert(g6_chain_audio(&chain,bus,32)==-3);
    for(i=0;i<32;i++)assert(bus[i]==0);
    assert(!chain.ready);
    printf("PASS full 44100->48000 NAM->44100 chain: %d bus samples, %d model samples, max_error=%g, energy=%g; stereo, guards, FIFO, NaN mute\n",N,nm,error,energy);
    return 0;
}
