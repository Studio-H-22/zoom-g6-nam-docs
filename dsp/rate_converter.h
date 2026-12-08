#ifndef G6_RATE_CONVERTER_H
#define G6_RATE_CONVERTER_H
#ifdef __cplusplus
extern "C" {
#endif
#define G6_RATE_TAPS 80
#ifdef G6_MIRRORED_RATE_TABLES
#define G6_RATE_TABLE_FLOATS(up) (((up)/2+1)*G6_RATE_TAPS)
#else
#define G6_RATE_TABLE_FLOATS(up) ((up)*G6_RATE_TAPS)
#endif
typedef struct {
    float history[G6_RATE_TAPS];
    const float *coefficients;
    unsigned up,down,phase,pending,write;
} G6RateConverter;
/* 160/147: 44100 -> 48000. 147/160: 48000 -> 44100.
 * Supply G6_RATE_TABLE_FLOATS(up) coefficients in this build's layout.
 * Mirrored builds are paired with their own runtime table generator.
 * Each push consumes exactly one input and produces 0..2 output samples.
 */
int g6_rate_init(G6RateConverter *,unsigned up,unsigned down,const float *coefficients);
int g6_rate_push(G6RateConverter *,float input,float output[2]);
#ifdef __cplusplus
}
#endif
#endif
