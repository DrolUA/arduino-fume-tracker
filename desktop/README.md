# Fume Tracker Desktop

English, read-only Python application for Arduino Uno MQ-135 and relay telemetry.

Install Python 3.10 or newer with Tcl/Tk, then run in this directory:

```powershell
python -m pip install -r requirements.txt
python monitor.py
```

Close Arduino Serial Monitor and Serial Plotter. Select the Arduino COM port,
select the baud rate used by Serial.begin(), and click Connect. Standalone
sketches from the chat use 9600; the repository FumeTracker firmware uses 115200.
Opening the connection can reset the Uno and restart its timers/warmup.

The application never sends control commands or flashes firmware. A0 sensor,
D7 relay and all automatic control remain managed by the existing sketch.
The full repository firmware currently uses a 60-second hold, not the standalone
sketch's 5-second hold; this application does not alter either behavior.

Supported input: `MQ135=490 | Relay=ON | Off_in_ms=3200`,
`MQ135:490 On:650 Off:600 Relay:0`, plain ADC numbers, and the full firmware's
13-column or 20-column CSV rows. Unknown fields remain unknown. Full firmware
CSV does not transmit a shutdown countdown; the app does not invent one.
Relay means commanded state, not confirmed fan rotation. ADC values are not ppm.

The five-minute graph shows raw ADC in purple and, when available, the filtered
ADC used by the full firmware's automatic relay logic in cyan. Standalone
telemetry without filtered values shows only the raw series.
Memory retains at most 3600 samples. Export saves
retained samples; Start CSV recording streams future samples to disk until stopped.
Timestamps come from the PC. Demo rows are explicitly labelled `demo` in exports.
No valid samples for 15 seconds marks relay state unknown. USB disconnect requires
manual reconnection; this avoids repeated serial opens resetting the Uno.

Demo works without Arduino or pyserial. UI test: `python test_monitor.py`.
