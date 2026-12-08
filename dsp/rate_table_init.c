#include "rate_table_init.h"
#include "rate_converter.h"

#define PI 3.14159265358979323846264338327950288
/* Only used for bounded init-time arguments, abs(x)<128. Folding into
 * [-pi/2,pi/2] bounds the degree-17 Taylor remainder below 5e-14.
 * Double arithmetic avoids cancellation in the window and sinc tails.
 */
static double sine(double x) {
    double z,p;int turns=(int)(x/(2*PI));
    x-=turns*(2*PI);
    if(x>PI)x-=2*PI;
    if(x<-PI)x+=2*PI;
    if(x>PI/2)x=PI-x;
    if(x<-PI/2)x=-PI-x;
    z=x*x;
    p=1.0/355687428096000.0;
    p=-1.0/1307674368000.0+z*p;
    p=1.0/6227020800.0+z*p;
    p=-1.0/39916800.0+z*p;
    p=1.0/362880.0+z*p;
    p=-1.0/5040.0+z*p;
    p=1.0/120.0+z*p;
    p=-1.0/6.0+z*p;
    return x*(1+z*p);
}
int g6_rate_table_generate(float *out,size_t capacity,unsigned up,unsigned down) {
    unsigned phase,k;double cutoff,values[G6_RATE_TAPS];
    if(!out || !((up==160&&down==147)||(up==147&&down==160)) ||
       capacity<(size_t)G6_RATE_TABLE_FLOATS(up))return -1;
    cutoff=0.90*(up<down?(double)up/down:1.0);
    for(phase=0;phase<G6_RATE_TABLE_FLOATS(up)/G6_RATE_TAPS;phase++) {
        const double fraction=(double)phase/up;
        double norm=0;
        for(k=0;k<G6_RATE_TAPS;k++) {
            double t=k+fraction-(G6_RATE_TAPS-1)/2.0;
            double window,x,value;
            if(t<-(G6_RATE_TAPS-1)/2.0 || t>(G6_RATE_TAPS-1)/2.0)window=0;
            else window=0.42+0.5*sine(2*PI*t/(G6_RATE_TAPS-1)+PI/2)+
                        0.08*sine(4*PI*t/(G6_RATE_TAPS-1)+PI/2);
            x=cutoff*t;
            value=cutoff*(x==0?1:sine(PI*x)/(PI*x))*window;
            values[k]=value;norm+=value;
        }
        const double inverse_norm=1.0/norm;
        for(k=0;k<G6_RATE_TAPS;k++)out[phase*G6_RATE_TAPS+k]=(float)(values[k]*inverse_norm);
    }
    return 0;
}
