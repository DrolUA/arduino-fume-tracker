"""Read-only MQ-135 / relay monitor. Python 3.10+, tkinter, pyserial."""
import csv
import math
import re
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from tkinter import ttk, filedialog, messagebox

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None


def parse_line(line):
    """Accept full firmware CSV and previous standalone sketch telemetry."""
    if ',' in line:
        p = next(csv.reader([line]))
        if len(p) not in (13, 20):
            return None
        try:
            int(p[0])
            raw, filtered, baseline = map(int, p[3:6])
            if p[8] not in ('0', '1'):
                return None
            sample = dict(raw=raw, filtered=filtered, relay=int(p[8]), remaining=None,
                          on=baseline+80 if p[6]=='1' else None,
                          off=baseline+40 if p[6]=='1' else None)
        except ValueError:
            return None
    else:
        m = re.search(r'\bMQ135\s*[:=]\s*(\d+)\b', line, re.I)
        if not m:
            if not line.strip().isdigit():
                return None
            raw = int(line.strip())
        else:
            raw = int(m[1])
        sample = dict(raw=raw, filtered=None, relay=None, remaining=None, on=None, off=None)
        relay = re.search(r'\bRelay\s*[:=]\s*(ON|OFF|1000|1|0)\b', line, re.I)
        if relay:
            sample['relay'] = int(relay[1].upper() in ('ON', '1', '1000'))
        for key, pattern in [('remaining', r'\bOff_in_ms\s*[:=]\s*(\d+)'),
                             ('on', r'\bOn\s*[:=]\s*(\d+)'),
                             ('off', r'\bOff\s*[:=]\s*(\d+)')]:
            match = re.search(pattern, line, re.I)
            if match:
                sample[key] = int(match[1])
    if not 0 <= sample['raw'] <= 1023:
        return None
    return sample


class Monitor:
    def __init__(self, root):
        self.root = root
        root.title('Fume Tracker | MQ-135 & Relay')
        root.geometry('1050x700')
        root.minsize(760, 520)
        root.configure(bg='#101827')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background='#101827')
        style.configure('TLabel', background='#101827', foreground='#dce6f5')
        style.configure('Card.TLabel', font=('Segoe UI', 18, 'bold'))
        self.port = tk.StringVar()
        self.baud = tk.StringVar(value='9600')
        self.status = tk.StringVar(value='Disconnected. Close Arduino Serial Monitor / Plotter before connecting.')
        self.value = tk.StringVar(value='Sensor: --')
        self.relay = tk.StringVar(value='Relay: Unknown')
        self.timer = tk.StringVar(value='Off delay: --')
        self.conn = None
        self.buffer = bytearray()
        self.points = deque(maxlen=3600)
        self.latest = None
        self.last_sample = 0
        self.connected_at = 0
        self.demo = False
        self.log_file = None
        self.writer = None
        self.log_count = 0
        bar = ttk.Frame(root, padding=16)
        bar.pack(fill='x')
        ttk.Label(bar, text='Serial port').pack(side='left')
        self.ports = ttk.Combobox(bar, textvariable=self.port, width=14, state='readonly')
        self.ports.pack(side='left', padx=8)
        ttk.Button(bar, text='Refresh', command=self.refresh).pack(side='left')
        ttk.Combobox(bar, textvariable=self.baud, values=('9600','115200'), width=9,
                     state='readonly').pack(side='left', padx=8)
        self.connect_btn = ttk.Button(bar, text='Connect', command=self.toggle_connection)
        self.connect_btn.pack(side='left')
        ttk.Button(bar, text='Demo', command=self.toggle_demo).pack(side='left', padx=8)
        cards = ttk.Frame(root, padding=16)
        cards.pack(fill='x')
        for variable in (self.value, self.relay, self.timer):
            ttk.Label(cards, textvariable=variable, style='Card.TLabel').pack(side='left', expand=True)
        ttk.Label(root, text='MQ-135 ADC (not ppm) | Purple: raw | Cyan: filtered (relay input) | Green: ON | Orange: OFF').pack()
        self.canvas = tk.Canvas(root, bg='#152137', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True, padx=16, pady=12)
        self.canvas.bind('<Configure>', lambda event: self.draw())
        actions = ttk.Frame(root, padding=12)
        actions.pack(fill='x')
        ttk.Button(actions, text='Export visible history', command=self.export).pack(side='left')
        self.record_btn = ttk.Button(actions, text='Start CSV recording', command=self.record)
        self.record_btn.pack(side='left', padx=8)
        ttk.Button(actions, text='Clear chart', command=self.clear).pack(side='left')
        ttk.Label(root, textvariable=self.status, wraplength=980).pack(fill='x', padx=16, pady=8)
        ttk.Label(root, text='Read-only monitor. Relay state is the Arduino command, not proof of fan rotation.').pack(pady=(0,12))
        self.refresh()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(100, self.poll)

    def refresh(self):
        ports = [p.device for p in list_ports.comports()] if serial else []
        self.ports['values'] = ports
        if self.port.get() not in ports:
            self.port.set(ports[0] if ports else '')

    def disconnect(self):
        if self.conn:
            self.conn.close()
        self.conn = None
        self.buffer.clear()
        self.connect_btn.configure(text='Connect')
        self.relay.set('Relay: Unknown')
        self.timer.set('Off delay: --')

    def toggle_connection(self):
        if self.conn:
            self.disconnect()
            self.status.set('Disconnected. Arduino continues autonomous control.')
            return
        if serial is None:
            messagebox.showerror('Missing dependency', 'Install pyserial: python -m pip install pyserial')
            return
        if not self.port.get():
            messagebox.showinfo('Select port', 'Connect the Arduino USB cable, then click Refresh.')
            return
        try:
            self.conn = serial.Serial(self.port.get(), int(self.baud.get()), timeout=0)
        except (serial.SerialException, OSError) as error:
            messagebox.showerror('Connection failed', str(error))
            return
        self.demo = False
        self.clear()
        self.connected_at = time.monotonic()
        self.connect_btn.configure(text='Disconnect')
        self.status.set('Connected. Opening USB serial may reset the Uno. Waiting for telemetry...')

    def toggle_demo(self):
        self.disconnect()
        self.demo = not self.demo
        self.clear()
        self.status.set('DEMO: simulated sensor and relay, no hardware control.' if self.demo else 'Disconnected.')

    def clear(self):
        self.points.clear()
        self.latest = None
        self.last_sample = 0
        self.value.set('Sensor: --')
        self.relay.set('Relay: Unknown')
        self.timer.set('Off delay: --')
        self.draw()

    def accept(self, sample):
        self.last_sample = time.monotonic()
        self.latest = sample
        row = dict(timestamp=datetime.now().astimezone().isoformat(timespec='milliseconds'),
                   source='demo' if self.demo else self.port.get(), **sample)
        self.points.append((self.last_sample, row))
        self.value.set(f"Sensor: {sample['raw']}")
        self.relay.set('Relay: ' + {None:'Unknown', 0:'OFF', 1:'ON'}[sample['relay']])
        remaining = sample['remaining']
        self.timer.set('Off delay: --' if remaining is None else f'Off delay: {remaining/1000:.1f}s')
        if self.writer:
            try:
                self.writer.writerow(row)
                self.log_file.flush()
                self.log_count += 1
            except OSError as error:
                self.stop_recording()
                messagebox.showerror('Recording stopped', str(error))

    def poll(self):
        try:
            if self.demo:
                raw = int(570 + 140*math.sin(time.monotonic()/6))
                self.accept(dict(raw=raw, filtered=None, relay=int(raw>=650), remaining=None, on=650, off=600))
            elif self.conn:
                self.buffer.extend(self.conn.read(min(self.conn.in_waiting, 4096)))
                for _ in range(100):
                    end = self.buffer.find(b'\n')
                    if end < 0:
                        break
                    data = bytes(self.buffer[:end])
                    del self.buffer[:end+1]
                    try:
                        sample = parse_line(data.decode('ascii').strip())
                    except (UnicodeDecodeError, ValueError, csv.Error):
                        sample = None
                    if sample:
                        self.accept(sample)
                if len(self.buffer)>8192:
                    self.buffer.clear()
                age = time.monotonic()-(self.last_sample or self.connected_at)
                if age > 15:
                    self.relay.set('Relay: Unknown (stale)')
                    self.timer.set('Off delay: --')
                    self.status.set('No valid telemetry for 15s. Check baud rate and sketch. Last chart values are historical.')
                elif self.last_sample:
                    self.status.set(f'Connected to {self.port.get()} at {self.baud.get()} baud | Last sample {age:.1f}s ago | Recorded {self.log_count} rows')
        except (OSError, serial.SerialException if serial else OSError) as error:
            self.disconnect()
            self.status.set(f'USB disconnected: {error}. Reconnect and click Connect.')
        self.draw()
        self.root.after(200, self.poll)

    def draw_series(self, key, color, x_for, y_for, now):
        """Draw contiguous samples without filling missing telemetry."""
        coords = []

        def flush():
            if len(coords) >= 4:
                self.canvas.create_line(*coords, fill=color, width=2)
            elif coords:
                x, y = coords
                self.canvas.create_oval(x-3, y-3, x+3, y+3, fill=color, outline='')
            coords.clear()

        for stamp, row in self.points:
            if now-stamp > 300:
                continue
            value = row[key]
            if value is None:
                flush()
            else:
                coords.extend((x_for(stamp), y_for(value)))
        flush()

    def draw(self):
        c = self.canvas
        c.delete('all')
        w,h = c.winfo_width(), c.winfo_height()
        if w<100 or h<100:
            return
        left,right,top,bottom = 55,w-20,25,h-35
        y = lambda value: bottom-(bottom-top)*value/1023
        for value in (0,200,400,600,800,1023):
            c.create_line(left,y(value),right,y(value),fill='#2a3850')
            c.create_text(left-8,y(value),text=str(value),fill='#a5b4ca',anchor='e')
        now = time.monotonic()
        for sec in (300,240,180,120,60,0):
            x=right-(right-left)*sec/300
            c.create_text(x,bottom+18,text=f'-{sec}s' if sec else 'now',fill='#a5b4ca')
        if self.latest:
            for key,color in (('on','#64d69a'),('off','#ffb86b')):
                value=self.latest[key]
                if value is not None and 0<=value<=1023:
                    c.create_line(left,y(value),right,y(value),fill=color,dash=(5,5))
        def x_for(stamp):
            return right-(right-left)*(now-stamp)/300

        self.draw_series('raw', '#ab92de', x_for, y, now)
        self.draw_series('filtered', '#40d9e6', x_for, y, now)
        if self.demo:
            c.create_text(right-10,top,text='DEMO',fill='#ffb86b',anchor='ne',font=('Segoe UI',16,'bold'))

    fields = ('timestamp','source','raw','filtered','relay','remaining','on','off')

    def export(self):
        path=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV','*.csv')])
        if not path:
            return
        try:
            with open(path,'w',newline='',encoding='utf-8') as f:
                writer=csv.DictWriter(f,fieldnames=self.fields)
                writer.writeheader()
                writer.writerows(row for _,row in self.points)
        except OSError as error:
            messagebox.showerror('Export failed',str(error))

    def record(self):
        if self.log_file:
            self.stop_recording()
            return
        path=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV','*.csv')])
        if not path:
            return
        try:
            self.log_file=open(path,'w',newline='',encoding='utf-8')
            self.writer=csv.DictWriter(self.log_file,fieldnames=self.fields)
            self.writer.writeheader()
            self.log_file.flush()
        except OSError as error:
            self.stop_recording()
            messagebox.showerror('Recording failed',str(error))
            return
        self.log_count=0
        self.record_btn.configure(text='Stop CSV recording')

    def stop_recording(self):
        if self.log_file:
            self.log_file.close()
        self.log_file=self.writer=None
        self.record_btn.configure(text='Start CSV recording')

    def close(self):
        self.disconnect()
        self.stop_recording()
        self.root.destroy()


if __name__=='__main__':
    root=tk.Tk()
    Monitor(root)
    root.mainloop()
