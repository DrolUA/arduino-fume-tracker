#include "../FumeTracker/Diagnostics.h"
#include <assert.h>
#include <stdio.h>

void window(Diagnostics &d, uint32_t &t, int base=200, int amplitude=1,
            bool ready=true, bool working=false, bool fan=false) {
  for (int i=0;i<3000;i++) {
    t+=100;
    bool due=d.add(t,base+(i%2)*amplitude,ready,working,fan,200);
    assert(due==(i==2999));
  }
}
int main() {
  Diagnostics d; uint32_t t=0;
  window(d,t); assert(d.evaluated && !d.flags && !d.fault);
  window(d,t,200,0); assert(d.flags&Diagnostics::FLAT); assert(!d.fault);
  window(d,t,200,0); assert(!d.fault);
  window(d,t,200,0); assert(d.fault);
  window(d,t); assert(d.fault);
  window(d,t); assert(!d.fault);
  d.reset(t);
  for(int i=0;i<3;i++) window(d,t,100,300,true,true,true);
  assert(!(d.flags&Diagnostics::NOISY) && !d.fault); // Active soldering is not electrical noise.
  d.reset(t);
  for(int i=0;i<3;i++) window(d,t,100,300);
  assert((d.flags&Diagnostics::NOISY) && d.fault);
  d.reset(t);
  window(d,t,200,1); window(d,t,260,1);
  assert((d.flags&Diagnostics::DRIFT) && !d.fault);
  d.reset(t);
  window(d,t,350,1,true,false,true); window(d,t,350,1,true,false,true);
  assert((d.flags&Diagnostics::NO_RESPONSE) && !d.fault);
  window(d,t,300,1,true,false,true); assert(!(d.flags&Diagnostics::NO_RESPONSE));
  d.reset(t);
  window(d,t,200,0,false); assert(!d.evaluated && !d.flags && !d.fault);
  window(d,t,200,0); assert(!d.fault); // Warmup must not advance error streaks.
  d.reset(t);
  for(int i=0;i<3000;i++) { t+=100; d.add(t,200,i!=100,false,false,200); }
  assert(!d.evaluated); // Mixed valid/invalid interval is skipped.
  d.reset(t); t+=300000;
  assert(d.add(t,200,true,false,false,200)); assert(!d.evaluated); // Too few samples.
  t=0xffff0000UL; d.reset(t); window(d,t); assert(d.evaluated && !d.flags);
  d.reset(t); assert(!d.fault && !d.havePrevious && !d.result.count);
  puts("Diagnostics tests passed (including rollover, context and recovery)");
}
