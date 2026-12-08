#ifndef G6_MODEL_FILE_H
#define G6_MODEL_FILE_H
#include <stdint.h>
#include "packed_model.h"

/* Control-side adapter contract for the observed G6 open/read/close ABI.
 * The context argument is ours: a future, audited platform wrapper must pass
 * the remaining arguments to the original API, with its DP/cache/IPC context.
 * No stock addresses are bound here. Call only with audio stopped, exclusive
 * ownership of the shared resource reader, and private loader workspace.
 * Functions return zero on success. Read reports 0 bytes for EOF, may return
 * a short read, and must never write beyond requested bytes. Open uses mode
 * and flags zero (read only). Successful open must eventually be closed.
 */
typedef struct {
    int (*open)(void *,uint32_t *,const char *,uint32_t,uint32_t);
    int (*read)(void *,uint32_t,void *,uint32_t,uint32_t *);
    int (*close)(void *,uint32_t);
} G6ModelFileOps;
enum { G6_MODEL_RESOURCE_NAME_MAX=12 };

/* Bounded 128-byte buffered input; no allocation, seek, write or DSP execution.
 * Destination changes only after validation, exact EOF AND successful close.
 * -1 arguments, -2 file/read/close error, -3 unsupported/corrupt packet.
 * Offsets count bytes consumed by the parser, not prefetched file bytes.
 * Name is a stock resource filename of 1..12 bytes, not a host path. Keep any
 * host/SD source path in the platform context and map it to this short name.
 * On a close error the platform must resolve resource ownership before retry.
 */
int g6_packed_file_load(const G6ModelFileOps *,void *,const char *,
                        A2NamWorkspace *,A2NamModel *,size_t *);
#endif
