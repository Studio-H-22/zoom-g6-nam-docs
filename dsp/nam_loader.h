#ifndef G6_NAM_LOADER_H
#define G6_NAM_LOADER_H
#include <stddef.h>
/* Loading is a control-thread operation, never an audio callback operation.
 * Reader: one byte 0..255, -1 EOF, -2 I/O failure. No allocation or file API.
 * Workspace must be private and disjoint from destination and active weights.
 * Destination is modified only on successful completion. Keep old weights
 * alive until the audio thread has stopped using them. Numeric locale: C. */
typedef int (*A2NamRead)(void *context);
typedef struct { float weights[1871]; unsigned sample_rate; } A2NamModel;
typedef struct {
    A2NamModel staged;
    unsigned char seen[512];
    unsigned flags[2],counts[2],rates[2],config_nodes;
    double bounds[16];
    unsigned bound_seen,models_seen,submodels;
    unsigned architecture,container,config_kind;
} A2NamWorkspace;
/* Returns 0 success, -1 bad arguments, -2 JSON/I/O/size/depth limit,
 * -3 unsupported or inconsistent model. Output unchanged on failure. */
int a2nam_load(A2NamRead,void *,A2NamWorkspace *,A2NamModel *,size_t *error_offset);
int a2nam_load_memory(const char *,size_t,A2NamWorkspace *,A2NamModel *,size_t *);
#endif
