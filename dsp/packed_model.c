#include "packed_model.h"
#include <stdint.h>
#include <string.h>
#include <math.h>

typedef char float_must_be_four_bytes[(sizeof(float)==4)?1:-1];
static uint32_t crc_byte(uint32_t crc,unsigned value) {
    unsigned bit;
    crc^=value;
    for(bit=0;bit<8;bit++)crc=(crc>>1)^(0xedb88320u & (0u-(crc&1u)));
    return crc;
}
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static unsigned half(const unsigned char *p) {return p[0]|((unsigned)p[1]<<8);}

uint32_t a2packed_weights_crc32(const float weights[G6_PACKED_WEIGHT_COUNT]) {
    uint32_t crc=UINT32_MAX;
    unsigned i,shift;
    for(i=0;i<G6_PACKED_WEIGHT_COUNT;i++) {
        uint32_t bits;
        memcpy(&bits,&weights[i],sizeof(bits));
        for(shift=0;shift<32;shift+=8)crc=crc_byte(crc,(bits>>shift)&0xffu);
    }
    return crc^UINT32_MAX;
}

int a2packed_load(A2NamRead reader,void *context,A2NamWorkspace *workspace,
                  A2NamModel *output,size_t *error_offset) {
    unsigned char header[G6_PACKED_HEADER_BYTES],raw[4];
    unsigned i,j;uint32_t crc=UINT32_MAX,rate;size_t offset=0;int ch;
    if(error_offset)*error_offset=0;
    if(!reader||!workspace||!output)return -1;
    /* Reject overlapping objects before touching the workspace. */
    if((uintptr_t)workspace<=(uintptr_t)output) {
        if((uintptr_t)output-(uintptr_t)workspace<sizeof(*workspace))return -1;
    } else if((uintptr_t)workspace-(uintptr_t)output<sizeof(*output))return -1;
    for(i=0;i<sizeof(header);i++) {
        ch=reader(context);
        if(ch<0||ch>255)goto io_error;
        header[i]=(unsigned char)ch;offset++;
        if(i<28)crc=crc_byte(crc,(unsigned)ch);
    }
    if(memcmp(header,"G6A2LIT\0",8)||half(header+8)!=1||half(header+10)!=32||
       word(header+16)!=1871||word(header+20)!=7484||
       word(header+28)!=(crc^UINT32_MAX))goto unsupported;
    rate=word(header+12);
    if(rate!=44100&&rate!=48000)goto unsupported;
    crc=UINT32_MAX;
    for(i=0;i<G6_PACKED_WEIGHT_COUNT;i++) {
        uint32_t bits;
        for(j=0;j<4;j++) {
            ch=reader(context);
            if(ch<0||ch>255)goto io_error;
            raw[j]=(unsigned char)ch;offset++;crc=crc_byte(crc,(unsigned)ch);
        }
        bits=word(raw);
        if((bits&0x7f800000u)==0x7f800000u)goto unsupported;
        memcpy(&workspace->staged.weights[i],&bits,4);
    }
    if(word(header+24)!=(crc^UINT32_MAX))goto unsupported;
    ch=reader(context);
    if(ch!=-1) {
        if(ch< -1||ch>255)goto io_error;
        goto unsupported;
    }
    workspace->staged.sample_rate=rate;
    memcpy(output,&workspace->staged,sizeof(*output));
    return 0;
io_error:
    if(error_offset)*error_offset=offset;
    return -2;
unsupported:
    if(error_offset)*error_offset=offset;
    return -3;
}

typedef struct {const unsigned char *data;size_t length,position;} Memory;
static int memory_read(void *context) {
    Memory *m=(Memory *)context;
    return m->position<m->length?m->data[m->position++]:-1;
}
int a2packed_load_memory(const char *data,size_t length,A2NamWorkspace *workspace,
                         A2NamModel *output,size_t *error_offset) {
    Memory input;
    if(!data) {if(error_offset)*error_offset=0;return -1;}
    if(length>G6_PACKED_MODEL_BYTES) {if(error_offset)*error_offset=0;return -3;}
    input.data=(const unsigned char *)data;input.length=length;input.position=0;
    return a2packed_load(memory_read,&input,workspace,output,error_offset);
}
