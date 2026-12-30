#!/usr/bin/env python3
"""Калькулятор с клавишами старой печатной машинки (GTK4 + Python)."""
import math
import os
import random
import struct
import wave
from decimal import Decimal, getcontext

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

APP_ID = "io.github.romanov.TypewriterCalc"
getcontext().prec = 28
SYMS = {"+": "+", "-": "−", "*": "×", "/": "÷"}


# --------------------------------------------------------------------------
#  Логика калькулятора
# --------------------------------------------------------------------------
def fmt(d: Decimal) -> str:
    d = round(d, 10)
    if d == 0:
        return "0"
    s = format(d.normalize(), "f")
    if len(s.replace("-", "").replace(".", "")) > 13:
        s = f"{float(d):.8g}"
    return s


class Calc:
    MAX_DIGITS = 12

    def __init__(self):
        self.clear()

    def clear(self):
        self.acc = None
        self.op = None
        self.cur = "0"
        self.fresh = True
        self.error = None
        self.expr = ""

    def _val(self) -> Decimal:
        return Decimal(self.cur)

    def _reset_if_error(self):
        if self.error:
            self.clear()

    def digit(self, d):
        self._reset_if_error()
        if self.fresh:
            self.cur, self.fresh = d, False
        elif self.cur == "0":
            self.cur = d
        elif len(self.cur.replace("-", "").replace(".", "")) < self.MAX_DIGITS:
            self.cur += d

    def dot(self):
        self._reset_if_error()
        if self.fresh:
            self.cur, self.fresh = "0.", False
        elif "." not in self.cur:
            self.cur += "."

    def backspace(self):
        if self.error or self.fresh:
            return
        self.cur = self.cur[:-1]
        if self.cur in ("", "-"):
            self.cur = "0"

    def negate(self):
        if self.error or self.cur == "0":
            return
        self.cur = self.cur[1:] if self.cur.startswith("-") else "-" + self.cur

    def _compute(self):
        a, b = self.acc, self._val()
        try:
            if self.op == "+":
                r = a + b
            elif self.op == "-":
                r = a - b
            elif self.op == "*":
                r = a * b
            else:
                if b == 0:
                    raise ZeroDivisionError
                r = a / b
        except ZeroDivisionError:
            self.error = "Деление на 0"
            self.acc = self.op = None
            self.expr = ""
            return False
        self.acc = r
        self.cur = fmt(r)
        return True

    def operator(self, op):
        if self.error:
            return
        if self.op and not self.fresh:
            if not self._compute():
                return
        elif self.op is None:
            self.acc = self._val()
        self.op = op
        self.fresh = True
        self.expr = f"{fmt(self.acc)} {SYMS[op]}"

    def equals(self):
        if self.error or self.op is None:
            return
        left = f"{fmt(self.acc)} {SYMS[self.op]} {self.cur} ="
        if self._compute():
            self.expr = left
        self.op = None
        self.acc = None
        self.fresh = True

    def percent(self):
        if self.error:
            return
        v = self._val()
        if self.op and self.acc is not None:
            v = self.acc * v / 100 if self.op in ("+", "-") else v / 100
            self.cur = fmt(v)
            self.fresh = False
        else:
            self.cur = fmt(v / 100)
            self.fresh = True


# --------------------------------------------------------------------------
#  Звуки печатной машинки (синтезируются при первом запуске)
# --------------------------------------------------------------------------
RATE = 44100


def _hit(buf, start, rnd, gain=1.0, pitch=1.0):
    s = int(start * RATE)
    prev = 0.0
    for i in range(int(0.07 * RATE)):
        j = s + i
        if j >= len(buf):
            break
        t = i / RATE
        w = rnd.uniform(-1, 1)
        hp = w - prev  # грубый high-pass: «щелчок» металла
        prev = w
        buf[j] += gain * (
            hp * math.exp(-t / 0.004) * 0.9
            + math.sin(2 * math.pi * 180 * pitch * t) * math.exp(-t / 0.018) * 0.8
            + math.sin(2 * math.pi * 1150 * pitch * t) * math.exp(-t / 0.006) * 0.35
        )


def _bell(buf, start, gain=0.5):
    s = int(start * RATE)
    for i in range(len(buf) - s):
        t = i / RATE
        buf[s + i] += gain * (
            math.sin(2 * math.pi * 2400 * t)
            + 0.5 * math.sin(2 * math.pi * 3610 * t)
        ) * math.exp(-t / 0.22)


def _write(path, buf):
    peak = max(1e-9, max(abs(x) for x in buf))
    k = 0.85 * 32767 / peak
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(x * k)) for x in buf))


def _make_key(path, seed):
    rnd = random.Random(seed)
    buf = [0.0] * int(RATE * 0.25)
    _hit(buf, 0.0, rnd, 0.8, 1.0 + rnd.uniform(-0.1, 0.1))      # клавиша до упора
    _hit(buf, 0.022, rnd, 1.2, 0.8 + rnd.uniform(-0.1, 0.1))    # удар литеры о валик
    _hit(buf, 0.095, rnd, 0.25, 1.3)                            # возврат рычага
    _write(path, buf)


def _make_equals(path):
    rnd = random.Random(99)
    buf = [0.0] * int(RATE * 0.9)
    _hit(buf, 0.0, rnd, 1.0, 0.9)
    _hit(buf, 0.025, rnd, 1.3, 0.7)
    _bell(buf, 0.06)  # звонок конца строки
    _write(path, buf)


def _make_clear(path):
    rnd = random.Random(7)
    buf = [0.0] * int(RATE * 0.35)
    _hit(buf, 0.0, rnd, 1.0, 0.7)
    for k in range(7):  # трещотка каретки
        _hit(buf, 0.07 + k * 0.03, rnd, 0.35, 1.5)
    _write(path, buf)


class Sounds:
    POOL = 3

    def __init__(self):
        d = os.path.join(GLib.get_user_cache_dir(), "typewriter-calc", "sounds-v1")
        os.makedirs(d, exist_ok=True)
        files = {f"key{i}": os.path.join(d, f"key{i}.wav") for i in range(3)}
        files["equals"] = os.path.join(d, "equals.wav")
        files["clear"] = os.path.join(d, "clear.wav")
        for name, path in files.items():
            if os.path.exists(path):
                continue
            if name.startswith("key"):
                _make_key(path, int(name[3:]) + 1)
            elif name == "equals":
                _make_equals(path)
            else:
                _make_clear(path)
        self.players = {}
        self.idx = {}
        for name, path in files.items():
            self.players[name] = [Gtk.MediaFile.new_for_filename(path) for _ in range(self.POOL)]
            self.idx[name] = 0

    def play(self, kind="key"):
        name = random.choice(["key0", "key1", "key2"]) if kind == "key" else kind
        pool = self.players[name]
        p = pool[self.idx[name] % len(pool)]
        self.idx[name] += 1
        try:
            p.seek(0)
            p.play()
        except Exception:
            pass


# --------------------------------------------------------------------------
#  Оформление
# --------------------------------------------------------------------------
CSS = b"""
window.tw { background-image: linear-gradient(160deg, #4a3320, #1d130b); }
.plate {
  background-image: linear-gradient(#2e2e2c, #1a1a19);
  border: 3px solid #8a6d36; border-radius: 18px; padding: 22px;
  box-shadow: 0 8px 24px rgba(0,0,0,.6);
}
.lcd {
  background-image: linear-gradient(#cdd6b4, #b4be98);
  border: 6px solid #b08d4a; border-radius: 10px; padding: 8px 16px;
  box-shadow: inset 0 3px 10px rgba(0,0,0,.45);
}
.lcd-expr { color: rgba(30,40,20,.65); font-family: monospace; font-size: 16px; min-height: 22px; }
.lcd-main { color: #1d2614; font-family: monospace; font-weight: bold; font-size: 46px; }
.lcd-main.mid { font-size: 34px; }
.lcd-main.small { font-size: 24px; }

button.key {
  min-width: 82px; min-height: 82px; padding: 0;
  border-radius: 50%; border: 5px solid #c9a45c;
  background-image: radial-gradient(circle at 50% 35%, #55544f 0%, #222220 55%, #0c0c0b 100%);
  color: #f3e9cf; font-family: "Courier Prime", "Courier New", monospace;
  font-weight: bold; font-size: 28px; text-shadow: 0 1px 0 #000;
  box-shadow: 0 6px 0 #5a4421, 0 10px 14px rgba(0,0,0,.6);
}
button.key:hover { border-color: #dcb96f; }
button.key.op { color: #ffcf7a; }
button.key.fn { color: #d8cdb4; border-color: #9a9a96; box-shadow: 0 6px 0 #4a4a47, 0 10px 14px rgba(0,0,0,.6); }
button.key.eq { color: #ffd9d0; border-color: #c0503c; box-shadow: 0 6px 0 #5f2218, 0 10px 14px rgba(0,0,0,.6); }
button.key:active, button.key.flash {
  transform: translate(0, 5px);
  box-shadow: 0 1px 0 #5a4421, 0 3px 6px rgba(0,0,0,.6);
}
"""

LAYOUT = [
    [("C", "C", "fn"), ("⌫", "BS", "fn"), ("%", "%", "op"), ("÷", "/", "op")],
    [("7", "7", ""), ("8", "8", ""), ("9", "9", ""), ("×", "*", "op")],
    [("4", "4", ""), ("5", "5", ""), ("6", "6", ""), ("−", "-", "op")],
    [("1", "1", ""), ("2", "2", ""), ("3", "3", ""), ("+", "+", "op")],
    [("±", "NEG", "fn"), ("0", "0", ""), (".", ".", ""), ("=", "=", "eq")],
]

KEYNAMES = {
    "Return": "=", "KP_Enter": "=", "equal": "=",
    "BackSpace": "BS", "Escape": "C", "Delete": "C",
    "comma": ".", "KP_Decimal": ".",
    "KP_Add": "+", "KP_Subtract": "-", "KP_Multiply": "*", "KP_Divide": "/",
}


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Калькулятор «Пишущая машинка»")
        self.add_css_class("tw")
        self.set_resizable(False)
        self.calc = Calc()
        self.sounds = Sounds()
        self.buttons = {}

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
        outer.add_css_class("plate")
        outer.set_margin_top(24)
        outer.set_margin_bottom(24)
        outer.set_margin_start(24)
        outer.set_margin_end(24)
        self.set_child(outer)

        lcd = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        lcd.add_css_class("lcd")
        self.expr = Gtk.Label(xalign=1)
        self.expr.add_css_class("lcd-expr")
        self.main = Gtk.Label(xalign=1)
        self.main.add_css_class("lcd-main")
        lcd.append(self.expr)
        lcd.append(self.main)
        outer.append(lcd)

        grid = Gtk.Grid(row_spacing=18, column_spacing=16, halign=Gtk.Align.CENTER)
        grid.set_margin_bottom(8)
        for r, row in enumerate(LAYOUT):
            for c, (label, action, style) in enumerate(row):
                b = Gtk.Button(label=label)
                b.add_css_class("key")
                if style:
                    b.add_css_class(style)
                b.set_focusable(False)
                b.set_focus_on_click(False)
                g = Gtk.GestureClick()
                g.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
                g.connect("pressed", lambda *_a, a=action: self.sounds.play(self._kind(a)))
                b.add_controller(g)
                b.connect("clicked", lambda _b, a=action: self.press(a))
                grid.attach(b, c, r, 1, 1)
                self.buttons[action] = b
        outer.append(grid)

        kc = Gtk.EventControllerKey()
        kc.connect("key-pressed", self.on_key)
        self.add_controller(kc)

        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self.refresh()

    @staticmethod
    def _kind(action):
        return {"=": "equals", "C": "clear"}.get(action, "key")

    def press(self, action):
        c = self.calc
        if action.isdigit():
            c.digit(action)
        elif action == ".":
            c.dot()
        elif action in ("+", "-", "*", "/"):
            c.operator(action)
        elif action == "=":
            c.equals()
        elif action == "%":
            c.percent()
        elif action == "BS":
            c.backspace()
        elif action == "NEG":
            c.negate()
        elif action == "C":
            c.clear()
        self.refresh()

    def refresh(self):
        text = self.calc.error or self.calc.cur
        self.main.set_text(text)
        self.expr.set_text(self.calc.expr)
        for cls in ("mid", "small"):
            self.main.remove_css_class(cls)
        if len(text) > 15:
            self.main.add_css_class("small")
        elif len(text) > 10:
            self.main.add_css_class("mid")

    def on_key(self, _ctl, keyval, _code, state):
        if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK):
            return False
        name = Gdk.keyval_name(keyval)
        action = KEYNAMES.get(name)
        if action is None:
            u = Gdk.keyval_to_unicode(keyval)
            ch = chr(u) if u else ""
            if ch.isdigit() and ch.isascii():
                action = ch
            elif ch in ("+", "-", "*", "/", "%", "."):
                action = ch
            elif ch == ",":
                action = "."
        if action is None or action not in self.buttons:
            return False
        self.sounds.play(self._kind(action))
        btn = self.buttons[action]
        btn.add_css_class("flash")
        GLib.timeout_add(110, lambda: btn.remove_css_class("flash") or False)
        self.press(action)
        return True


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.props.active_window or Window(self)
        win.present()


if __name__ == "__main__":
    App().run(None)
