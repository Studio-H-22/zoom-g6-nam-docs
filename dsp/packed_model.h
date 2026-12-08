#ifndef G6_PACKED_MODEL_H
#define G6_PACKED_MODEL_H
#include <stdint.h>
#include "nam_loader.h"

/* Original lossless PC-to-device data representation, not firmware.
 * Header (little endian, 32 bytes): magic "G6A2LIT\0", uint16 version=1,
 * uint16 header_bytes=32, uint32 sample_rate, weight_count=1871,
 * payload_bytes=7484, payload_crc32, header_crc32 (covers first 28 bytes).
 * Payload: 1871 IEEE754 float32 weights in original NAM order. Both CRCs
 * use standard reflected CRC32/ISO-HDLC (the Python zlib convention).
 * Host validates exact supported topology before packing. Target validates
 * identity, bounds, finite floats and both CRCs; never treats data as code.
 * Control-side only; workspace and output must be private and disjoint.
 * Output unchanged on every error. Same reader/error convention as nam_loader.
 */
enum { G6_PACKED_HEADER_BYTES=32, G6_PACKED_WEIGHT_COUNT=1871,
       G6_PACKED_PAYLOAD_BYTES=7484, G6_PACKED_MODEL_BYTES=7516 };
int a2packed_load(A2NamRead,void *,A2NamWorkspace *,A2NamModel *,size_t *);
int a2packed_load_memory(const char *,size_t,A2NamWorkspace *,A2NamModel *,size_t *);
uint32_t a2packed_weights_crc32(const float weights[G6_PACKED_WEIGHT_COUNT]);
#endif
