#ifndef FUME_DIAGNOSTICS_H
#define FUME_DIAGNOSTICS_H
#include <stdint.h>

// Heuristics in ADC units, not a hardware self-test or air safety measurement.
struct DiagnosticWindow {
  uint32_t sum=0;
  uint16_t count=0, minimum=1023, maximum=0, previous=0, jumps=0;
  bool eligible=true, idle=true, fanAll=true;
  void add(uint16_t value, bool ready, bool working, bool fan) {
    if (count && (value>previous ? value-previous : previous-value)>=100) ++jumps;
    previous=value; sum+=value; ++count;
    if (value<minimum) minimum=value;
    if (value>maximum) maximum=value;
    eligible=eligible && ready; idle=idle && !working; fanAll=fanAll && fan;
  }
  uint16_t mean() const { return count ? sum/count : 0; }
};

struct Diagnostics {
  enum { FLAT=1, NOISY=2, DRIFT=4, NO_RESPONSE=8 };
  DiagnosticWindow current, previous, result;
  uint32_t started=0;
  uint8_t flags=0, flatStreak=0, noiseStreak=0, healthyStreak=0;
  bool havePrevious=false, evaluated=false, fault=false;
  static uint32_t interval() { return 300000UL; }
  void reset(uint32_t now) { *this=Diagnostics(); started=now; }
  // Call at the 100 ms sensor sampling cadence. Unsigned subtraction survives millis rollover.
  bool add(uint32_t now, uint16_t raw, bool ready, bool working, bool fan, uint16_t baseline) {
    current.add(raw,ready,working,fan);
    if (uint32_t(now-started)<interval()) return false;
    result=current; current=DiagnosticWindow(); started=now; flags=0;
    evaluated=result.eligible && result.count>=2400;
    if (!evaluated) {
      havePrevious=false; flatStreak=noiseStreak=healthyStreak=0;
      return true; // Preserve a fault until a clean calibration or two healthy windows.
    }
    if (result.maximum==result.minimum) flags|=FLAT;
    if (result.idle && result.jumps>=30 && result.maximum-result.minimum>=200) flags|=NOISY;
    if (havePrevious && previous.idle && result.idle) {
      int32_t delta=int32_t(result.mean())-previous.mean();
      if (delta>=40 || delta<=-40) flags|=DRIFT;
      if (previous.fanAll && result.fanAll && previous.mean()>baseline+40 &&
          result.mean()>baseline+40 && int32_t(result.mean())>=int32_t(previous.mean())-10)
        flags|=NO_RESPONSE;
    }
    flatStreak=(flags&FLAT) ? (flatStreak<3 ? flatStreak+1 : 3) : 0;
    noiseStreak=(flags&NOISY) ? (noiseStreak<3 ? noiseStreak+1 : 3) : 0;
    if (flatStreak>=3 || noiseStreak>=3) fault=true;
    healthyStreak=flags ? 0 : (healthyStreak<2 ? healthyStreak+1 : 2);
    if (healthyStreak>=2) fault=false;
    previous=result; havePrevious=true;
    return true;
  }
};
#endif
