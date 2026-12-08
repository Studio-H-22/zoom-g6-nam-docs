#include "g6_model_file.h"

typedef struct {
    const G6ModelFileOps *ops;
    void *context;
    uint32_t handle,position,count,fetched;
    int opened,failed;
    unsigned char buffer[128];
} FileReader;

static int close_file(FileReader *f) {
    int status;
    if(!f->opened)return f->failed?-2:0;
    f->opened=0; /* Never retry a failed close with uncertain ownership. */
    status=f->ops->close(f->context,f->handle);
    if(status)f->failed=1;
    return f->failed?-2:0;
}

static int file_byte(void *context) {
    FileReader *f=(FileReader *)context;
    uint32_t request,actual=0;
    if(f->failed)return -2;
    if(!f->opened)return -1;
    if(f->position<f->count)return f->buffer[f->position++];
    /* One extra byte suffices to reject trailing data. Bound even a producer
     * that would otherwise continue returning data forever. */
    request=G6_PACKED_MODEL_BYTES+1u-f->fetched;
    if(!request) {f->failed=1;return -2;}
    if(request>sizeof(f->buffer))request=sizeof(f->buffer);
    if(f->ops->read(f->context,f->handle,f->buffer,request,&actual) || actual>request) {
        f->failed=1;return -2;
    }
    if(!actual) {
        /* packed_model commits only after its reader reports clean EOF.
         * Closing here makes close success part of that transaction. */
        return close_file(f)?-2:-1;
    }
    f->fetched+=actual;f->count=actual;f->position=1;
    return f->buffer[0];
}

int g6_packed_file_load(const G6ModelFileOps *ops,void *context,const char *name,
                        A2NamWorkspace *workspace,A2NamModel *output,size_t *offset) {
    FileReader input;
    int status,close_status;
    unsigned name_length;
    if(offset)*offset=0;
    if(!ops||!ops->open||!ops->read||!ops->close||!name||!*name||
       !workspace||!output)return -1;
    for(name_length=0;name_length<=G6_MODEL_RESOURCE_NAME_MAX && name[name_length];name_length++){}
    if(name_length>G6_MODEL_RESOURCE_NAME_MAX)return -1;
    input.ops=ops;input.context=context;input.handle=0;
    input.position=0;input.count=0;input.fetched=0;input.opened=0;input.failed=0;
    status=ops->open(context,&input.handle,name,0,0);
    if(status)return -2;
    input.opened=1;
    status=a2packed_load(file_byte,&input,workspace,output,offset);
    close_status=close_file(&input);
    return close_status?-2:status;
}
