#include "nam_loader.h"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <float.h>
typedef struct { const char *path; char kind; double number; const char *string; } Schema;
#include "nam_schema.inc"
typedef struct {
    A2NamRead read; void *context; A2NamWorkspace *w;
    size_t offset; int ch,error; char path[512];
} Parser;
enum { VERSION=1, ARCH=2, CONFIG=4, WEIGHTS=8, RATE=16 };
#define REQUIRED (VERSION|ARCH|CONFIG|WEIGHTS)
static int fail(Parser *p,int error) { if(!p->error)p->error=error; return 0; }
static void next(Parser *p) {
    if(p->error)return;
    p->ch=p->read(p->context);
    if(p->ch < -1 || p->ch>255) { fail(p,2);return; }
    if(p->ch>=0 && ++p->offset>16u*1024u*1024u)fail(p,2);
}
static void space(Parser *p) {
    while(!p->error && (p->ch==' '||p->ch=='\t'||p->ch=='\n'||p->ch=='\r'))next(p);
}
static int hex(int c) {
    if(c>='0'&&c<='9')return c-'0';
    if(c>='a'&&c<='f')return c-'a'+10;
    if(c>='A'&&c<='F')return c-'A'+10;
    return -1;
}
static int unicode(Parser *p,unsigned *cp) {
    unsigned i,v=0;
    for(i=0;i<4;i++) {
        int h=hex(p->ch);if(h<0)return fail(p,2);
        v=v*16+(unsigned)h;next(p);
    }
    *cp=v;return !p->error;
}
static void byte(char *out,size_t cap,size_t *len,unsigned c) {
    if(*len+1<cap)out[*len]=(char)c;
    (*len)++;
}
/* Decode strings, validate UTF-8 and surrogate pairs, retaining a bounded prefix.
 * Long metadata values are accepted; long keys/semantic values are rejected. */
static int string(Parser *p,char *out,size_t cap,int *truncated) {
    size_t len=0;
    if(p->ch!='"')return fail(p,2);
    next(p);
    while(!p->error && p->ch!='"') {
        unsigned cp,minimum=0,extra=0;
        if(p->ch<32)return fail(p,2);
        cp=(unsigned)p->ch;next(p);
        if(cp=='\\') {
            int c=p->ch;next(p);
            if(c=='"'||c=='\\'||c=='/')cp=(unsigned)c;
            else if(c=='b')cp=8; else if(c=='f')cp=12;
            else if(c=='n')cp=10; else if(c=='r')cp=13; else if(c=='t')cp=9;
            else if(c=='u') {
                if(!unicode(p,&cp))return 0;
                if(cp>=0xd800&&cp<=0xdbff) {
                    unsigned low;
                    if(p->ch!='\\')return fail(p,2);
                    next(p);
                    if(p->ch!='u')return fail(p,2);
                    next(p);
                    if(!unicode(p,&low)||low<0xdc00||low>0xdfff)return fail(p,2);
                    cp=0x10000+((cp-0xd800)<<10)+(low-0xdc00);
                } else if(cp>=0xdc00&&cp<=0xdfff)return fail(p,2);
            } else return fail(p,2);
        } else if(cp>=128) {
            if(cp>=0xc2&&cp<=0xdf){extra=1;minimum=0x80;cp&=31;}
            else if(cp>=0xe0&&cp<=0xef){extra=2;minimum=0x800;cp&=15;}
            else if(cp>=0xf0&&cp<=0xf4){extra=3;minimum=0x10000;cp&=7;}
            else return fail(p,2);
            while(extra--) {
                if(p->ch<0x80||p->ch>0xbf)return fail(p,2);
                cp=(cp<<6)|((unsigned)p->ch&63);next(p);
            }
            if(cp<minimum||cp>0x10ffff||(cp>=0xd800&&cp<=0xdfff))return fail(p,2);
        }
        /* NUL is legal JSON but cannot be represented in our path/value API. */
        if(cp==0)return fail(p,2);
        if(cp<0x80)byte(out,cap,&len,cp);
        else if(cp<0x800) {byte(out,cap,&len,0xc0|(cp>>6));byte(out,cap,&len,0x80|(cp&63));}
        else if(cp<0x10000) {byte(out,cap,&len,0xe0|(cp>>12));byte(out,cap,&len,0x80|((cp>>6)&63));byte(out,cap,&len,0x80|(cp&63));}
        else {byte(out,cap,&len,0xf0|(cp>>18));byte(out,cap,&len,0x80|((cp>>12)&63));byte(out,cap,&len,0x80|((cp>>6)&63));byte(out,cap,&len,0x80|(cp&63));}
    }
    if(p->error)return 0;
    next(p);out[len<cap?len:cap-1]=0;*truncated=(len>=cap);return 1;
}
static int mark(Parser *p,unsigned model,unsigned flag) {
    if(p->w->flags[model]&flag)return fail(p,3);
    p->w->flags[model]|=flag;return 1;
}
static int shape(Parser *p,const char *path,char kind,double n,const char *s) {
    unsigned i;
    for(i=0;i<sizeof(schema)/sizeof(schema[0]);i++)if(!strcmp(schema[i].path,path)) {
        if(p->w->seen[i] || schema[i].kind!=kind)return fail(p,3);
        if((kind=='N'||kind=='B') && n!=schema[i].number)return fail(p,3);
        if(kind=='S' && (!s||strcmp(s,schema[i].string)))return fail(p,3);
        p->w->seen[i]=1;p->w->config_nodes++;return 1;
    }
    return fail(p,3);
}
static int model_field(Parser *p,unsigned model,const char *path,char kind,double n,const char *s) {
    A2NamWorkspace *w=p->w;
    if(!strcmp(path,"/version"))return kind=='S'&&s&&!strcmp(s,"0.7.0")?mark(p,model,VERSION):fail(p,3);
    if(!strcmp(path,"/architecture")) {
        unsigned a=kind=='S'&&s?(!strcmp(s,"WaveNet")?1:!strcmp(s,"SlimmableContainer")?2:0):0;
        if(!a || (model&&a!=1))return fail(p,3);
        if(!mark(p,model,ARCH))return 0;
        if(!model)w->architecture=a;
    } else if(!strcmp(path,"/sample_rate")) {
        if(kind!='N'||(n!=44100&&n!=48000)||!mark(p,model,RATE))return fail(p,3);
        w->rates[model]=(unsigned)n;
    } else if(!strcmp(path,"/weights")) {
        if(kind!='A')return fail(p,3);
        return mark(p,model,WEIGHTS);
    } else if(!strncmp(path,"/weights/",9)) {
        float value;
        if(kind!='N'||!isfinite(n)||n>FLT_MAX||n<-FLT_MAX||w->counts[model]>=1871)return fail(p,3);
        value=(float)n;
        w->staged.weights[w->counts[model]++]=value;
    } else if(!strcmp(path,"/config")) {
        if(kind!='O'||!mark(p,model,CONFIG))return fail(p,3);
        if(model)return shape(p,"",kind,n,s);
    } else if(!strncmp(path,"/config/",8)) {
        if(!model) {
            if(w->config_kind&2)return fail(p,3);
            w->config_kind|=1;
            if(!w->seen[0] && !shape(p,"",'O',0,0))return 0;
        }
        return shape(p,path+7,kind,n,s);
    }
    return 1;
}
static int event(Parser *p,char kind,double n,const char *s) {
    const char *path=p->path;A2NamWorkspace *w=p->w;
    const char *prefix="/config/submodels";
    size_t len=strlen(prefix);
    if(!*path)return kind=='O'?1:fail(p,3);
    if(!strncmp(path,prefix,len) && (!path[len]||path[len]=='/')) {
        const char *q=path+len;unsigned index=0,bit;
        if(!*q) {
            if(kind!='A'||w->container||w->config_kind&1)return fail(p,3);
            w->container=1;w->config_kind|=2;return 1;
        }
        q++;
        if(*q<'0'||*q>'9')return fail(p,3);
        while(*q>='0'&&*q<='9') {index=index*10+(unsigned)(*q++-'0');if(index>=16)return fail(p,3);}
        bit=1u<<index;
        if(!*q) {
            if(kind!='O'||index!=w->submodels)return fail(p,3);
            w->submodels++;return 1;
        }
        if(!strcmp(q,"/max_value")) {
            if(kind!='N'||!isfinite(n)||(w->bound_seen&bit))return fail(p,3);
            w->bounds[index]=n;w->bound_seen|=bit;return 1;
        }
        if(!strcmp(q,"/model")) {
            if(kind!='O'||w->models_seen&bit)return fail(p,3);
            w->models_seen|=bit;return 1;
        }
        if(index==0 && !strncmp(q,"/model/",7))return model_field(p,1,q+6,kind,n,s);
        return 1;
    }
    return model_field(p,0,path,kind,n,s);
}
static int path_key(Parser *p,const char *key) {
    size_t len=strlen(p->path);
    if(len+1>=sizeof(p->path))return fail(p,2);
    p->path[len++]='/';
    while(*key) {
        unsigned char c=(unsigned char)*key++;
        if(len+3>=sizeof(p->path))return fail(p,2);
        if(c=='~'||c=='/') {p->path[len++]='~';p->path[len++]=c=='~'?'0':'1';}
        else p->path[len++]=(char)c;
    }
    p->path[len]=0;return 1;
}
static int value(Parser *p,unsigned depth) {
    char text[96];size_t base;int truncated;
    if(depth>16)return fail(p,2);
    space(p);if(p->error)return 0;
    if(p->ch=='{'||p->ch=='[') {
        int object=p->ch=='{',end=object?'}':']';unsigned index=0;
        if(!event(p,object?'O':'A',0,0))return 0;
        next(p);space(p);
        if(p->ch==end){next(p);return !p->error;}
        for(;;) {
            base=strlen(p->path);
            if(object) {
                if(!string(p,text,sizeof(text),&truncated)||truncated)return fail(p,2);
                space(p);if(p->ch!=':')return fail(p,2);next(p);
            } else {
                char reversed[12];unsigned k=0,x=index++;
                do {reversed[k++]=(char)('0'+x%10);x/=10;}while(x);
                {unsigned j;for(j=0;j<k;j++)text[j]=reversed[k-1-j];text[k]=0;}
            }
            if(!path_key(p,text)||!value(p,depth+1))return 0;
            p->path[base]=0;space(p);
            if(p->ch==end){next(p);return !p->error;}
            if(p->ch!=',')return fail(p,2);
            next(p);space(p);
        }
    }
    if(p->ch=='"') {
        if(!string(p,text,sizeof(text),&truncated))return 0;
        return event(p,'S',0,truncated?0:text);
    }
    if(p->ch=='t'||p->ch=='f'||p->ch=='n') {
        const char *literal=p->ch=='t'?"true":p->ch=='f'?"false":"null";
        char kind=p->ch=='n'?'Z':'B';double n=p->ch=='t'?1:0;
        while(*literal) {if(p->ch!=*literal++)return fail(p,2);next(p);}
        return event(p,kind,n,0);
    }
    /* JSON number grammar, independent of strtod's extensions. */
    {
        unsigned i=0;char *end;double n;
#define TAKE() do {if(i+1>=sizeof(text))return fail(p,2);text[i++]=(char)p->ch;next(p);}while(0)
        if(p->ch=='-')TAKE();
        if(p->ch=='0') {TAKE();if(p->ch>='0'&&p->ch<='9')return fail(p,2);}
        else if(p->ch>='1'&&p->ch<='9') {do {TAKE();}while(p->ch>='0'&&p->ch<='9');}
        else return fail(p,2);
        if(p->ch=='.') {TAKE();if(p->ch<'0'||p->ch>'9')return fail(p,2);do {TAKE();}while(p->ch>='0'&&p->ch<='9');}
        if(p->ch=='e'||p->ch=='E') {TAKE();if(p->ch=='+'||p->ch=='-')TAKE();if(p->ch<'0'||p->ch>'9')return fail(p,2);do {TAKE();}while(p->ch>='0'&&p->ch<='9');}
#undef TAKE
        text[i]=0;n=strtod(text,&end);if(*end||!isfinite(n))return fail(p,2);
        return event(p,'N',n,0);
    }
}
int a2nam_load(A2NamRead read,void *context,A2NamWorkspace *w,A2NamModel *out,size_t *error_offset) {
    Parser p;unsigned selected,i;
    uintptr_t a=(uintptr_t)w,b=(uintptr_t)out;
    if(error_offset)*error_offset=0;
    if(!read||!w||!out||(b>=a?b-a<sizeof(*w):a-b<sizeof(*out)))return -1;
    memset(w,0,sizeof(*w));memset(&p,0,sizeof(p));p.read=read;p.context=context;p.w=w;
    next(&p);
    if(!value(&p,0))goto failed;
    space(&p);if(p.ch!=-1||p.error){fail(&p,2);goto failed;}
    selected=w->architecture==2;
    if((w->flags[0]&REQUIRED)!=REQUIRED || w->config_nodes!=sizeof(schema)/sizeof(schema[0]))goto unsupported;
    if(selected) {
        unsigned mask=(1u<<w->submodels)-1;
        if(!w->container||w->config_kind!=2||!w->submodels||w->bound_seen!=mask||w->models_seen!=mask||w->counts[0])goto unsupported;
        if((w->flags[1]&REQUIRED)!=REQUIRED)goto unsupported;
        for(i=1;i<w->submodels;i++)if(w->bounds[i]<=w->bounds[i-1])goto unsupported;
        if(w->rates[0]&&w->rates[1]&&w->rates[0]!=w->rates[1])goto unsupported;
    } else if(w->architecture!=1||w->container||w->config_kind!=1)goto unsupported;
    if(w->counts[selected]!=1871)goto unsupported;
    w->staged.sample_rate=w->rates[selected]?w->rates[selected]:w->rates[0];
    if(!w->staged.sample_rate)goto unsupported;
    memcpy(out,&w->staged,sizeof(*out));return 0;
unsupported:
    fail(&p,3);
failed:
    if(error_offset)*error_offset=p.offset;
    return -(p.error?p.error:3);
}
typedef struct { const unsigned char *data;size_t length,pos; } Memory;
static int memory_read(void *context) {
    Memory *m=(Memory *)context;
    return m->pos<m->length?m->data[m->pos++]:-1;
}
int a2nam_load_memory(const char *data,size_t length,A2NamWorkspace *w,A2NamModel *out,size_t *offset) {
    Memory m;
    if(offset)*offset=0;
    if(!data||length>16u*1024u*1024u)return -1;
    m.data=(const unsigned char *)data;m.length=length;m.pos=0;
    return a2nam_load(memory_read,&m,w,out,offset);
}
