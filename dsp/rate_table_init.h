#ifndef G6_RATE_TABLE_INIT_H
#define G6_RATE_TABLE_INIT_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Init-time alternative to embedding the 98240-byte FIR tables.
 * Caller owns up*80 floats. Supports 160/147 and 147/160 only.
 * Never call while audio reads this table. No allocator or libm trig calls.
 * G6_RUNTIME_RATE_TABLES selects this path in the experimental adapter.
 */
int g6_rate_table_generate(float *out,size_t capacity,unsigned up,unsigned down);
#ifdef __cplusplus
}
#endif
#endif
