"""واجهة البرنامج. التشغيل: python main.py"""
import json
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from adb_control import list_devices, find_adb, ADBError
from bot import Bot, SimpleClicker

CONFIG = "config.json"
DEFAULTS = {
    "adb_path": "", "device": "", "model": "gemini-2.5-flash",
    "gemini_keys": [], "min_gold": 1000000, "min_elixir": 0, "min_dark": 0,
    "loot_rule": "all", "taps_per_troop": 8, "use_spells": True,
    "battle_max_seconds": 170, "poll_seconds": 4, "max_attacks": 0,
    "save_debug": False, "click_x": 500, "click_y": 500,
    "click_interval_ms": 200, "click_random_pct": 30, "click_count": 0,
}


def load_cfg():
    cfg = dict(DEFAULTS)
    if os.path.exists(CONFIG):
        try:
            cfg.update(json.load(open(CONFIG, encoding="utf-8")))
        except Exception:  # noqa
            pass
    if os.environ.get("GEMINI_API_KEYS"):
        cfg["gemini_keys"] = os.environ["GEMINI_API_KEYS"].split(",")
    return cfg


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Smart Clicker – نقر تلقائي ذكي")
        self.geometry("640x760")
        self.cfg = load_cfg()
        self.q = queue.Queue()
        self.worker = None
        self.runner = None
        self.vars = {}
        self._build()
        self.after(200, self._pump)

    def _row(self, parent, label, key, width=14):
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=2)
        ttk.Label(f, text=label, width=28, anchor="e").pack(side="right")
        v = tk.StringVar(value=str(self.cfg.get(key, "")))
        ttk.Entry(f, textvariable=v, width=width, justify="center").pack(side="right", padx=6)
        self.vars[key] = v

    def _build(self):
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        # --- تبويب البوت الذكي ---
        t1 = ttk.Frame(nb, padding=8)
        nb.add(t1, text="البوت الذكي")
        ttk.Label(t1, text="مفاتيح Gemini (مفتاح في كل سطر – كلما زادت زادت السرعة):").pack(anchor="e")
        self.keys_box = tk.Text(t1, height=4, width=70)
        self.keys_box.pack(fill="x")
        self.keys_box.insert("1.0", "\n".join(self.cfg.get("gemini_keys", [])))
        self._row(t1, "موديل Gemini", "model", 22)
        self._row(t1, "أقل ذهب مطلوب (0 = تجاهل)", "min_gold")
        self._row(t1, "أقل إكسير مطلوب", "min_elixir")
        self._row(t1, "أقل إكسير أسود مطلوب", "min_dark")
        f = ttk.Frame(t1)
        f.pack(fill="x", pady=2)
        ttk.Label(f, text="شرط الغنائم", width=28, anchor="e").pack(side="right")
        self.vars["loot_rule"] = tk.StringVar(value=self.cfg["loot_rule"])
        ttk.Combobox(f, textvariable=self.vars["loot_rule"], values=["all", "any"],
                     width=12, state="readonly").pack(side="right", padx=6)
        ttk.Label(f, text="all = كلها | any = أي واحد").pack(side="right")
        self._row(t1, "نقرات لكل نوع قوات", "taps_per_troop")
        self._row(t1, "أقصى مدة معركة (ثانية)", "battle_max_seconds")
        self._row(t1, "فاصل فحص الشاشة (ثانية)", "poll_seconds")
        self._row(t1, "أقصى عدد هجمات (0 = بلا حد)", "max_attacks")
        self.spells = tk.BooleanVar(value=self.cfg["use_spells"])
        ttk.Checkbutton(t1, text="استخدام التعويذات", variable=self.spells).pack(anchor="e")
        self.debug = tk.BooleanVar(value=self.cfg["save_debug"])
        ttk.Checkbutton(t1, text="حفظ لقطات الشاشة للتشخيص (مجلد debug)", variable=self.debug).pack(anchor="e")

        # --- تبويب النقر العادي ---
        t2 = ttk.Frame(nb, padding=8)
        nb.add(t2, text="نقر تلقائي عادي")
        self._row(t2, "إحداثي X (بكسل)", "click_x")
        self._row(t2, "إحداثي Y (بكسل)", "click_y")
        self._row(t2, "الفاصل بين النقرات (ms)", "click_interval_ms")
        self._row(t2, "عشوائية الفاصل %", "click_random_pct")
        self._row(t2, "عدد النقرات (0 = بلا حد)", "click_count")

        # --- الجهاز والتحكم ---
        bottom = ttk.Frame(self, padding=8)
        bottom.pack(fill="x")
        self._row(bottom, "مسار adb (اتركه فارغاً للتلقائي)", "adb_path", 30)
        f = ttk.Frame(bottom)
        f.pack(fill="x", pady=2)
        ttk.Button(f, text="تحديث الأجهزة", command=self.refresh_devices).pack(side="right", padx=4)
        self.vars["device"] = tk.StringVar(value=self.cfg["device"])
        self.dev_cb = ttk.Combobox(f, textvariable=self.vars["device"], width=28)
        self.dev_cb.pack(side="right")
        ttk.Label(f, text="الجهاز").pack(side="right", padx=6)

        b = ttk.Frame(bottom)
        b.pack(fill="x", pady=6)
        self.btn_bot = ttk.Button(b, text="▶ تشغيل البوت الذكي", command=lambda: self.start("bot"))
        self.btn_bot.pack(side="right", padx=4)
        self.btn_click = ttk.Button(b, text="▶ تشغيل النقر العادي", command=lambda: self.start("click"))
        self.btn_click.pack(side="right", padx=4)
        ttk.Button(b, text="■ إيقاف", command=self.stop).pack(side="right", padx=4)
        ttk.Button(b, text="حفظ الإعدادات", command=self.save).pack(side="left")

        self.log_box = tk.Text(self, height=12, state="disabled")
        self.log_box.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    # ---------- وظائف ----------
    def collect(self):
        c = dict(self.cfg)
        ints = ("min_gold", "min_elixir", "min_dark", "taps_per_troop", "battle_max_seconds",
                "max_attacks", "click_x", "click_y", "click_interval_ms",
                "click_random_pct", "click_count")
        for k, v in self.vars.items():
            val = v.get().strip()
            if k in ints:
                try:
                    val = int(val.replace(",", "").replace("_", ""))
                except ValueError:
                    raise ValueError(f"قيمة غير صحيحة في الحقل: {k}")
            elif k == "poll_seconds":
                val = float(val)
            c[k] = val
        c["gemini_keys"] = [l.strip() for l in self.keys_box.get("1.0", "end").splitlines() if l.strip()]
        c["use_spells"] = self.spells.get()
        c["save_debug"] = self.debug.get()
        return c

    def save(self):
        try:
            self.cfg = self.collect()
        except ValueError as e:
            return messagebox.showerror("خطأ", str(e))
        json.dump(self.cfg, open(CONFIG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        self.log("تم حفظ الإعدادات في config.json")

    def refresh_devices(self):
        try:
            devs = list_devices(find_adb(self.vars["adb_path"].get().strip()))
        except ADBError as e:
            return self.log(str(e))
        self.dev_cb["values"] = devs
        if devs and not self.vars["device"].get():
            self.vars["device"].set(devs[0])
        self.log(f"الأجهزة: {devs or 'لا يوجد – فعّل ADB في المحاكي'}")

    def start(self, mode):
        if self.worker and self.worker.is_alive():
            return self.log("البرنامج يعمل بالفعل.")
        try:
            self.cfg = self.collect()
        except ValueError as e:
            return messagebox.showerror("خطأ", str(e))
        if mode == "bot" and not self.cfg["gemini_keys"]:
            return messagebox.showwarning("تنبيه", "أضف مفتاح Gemini واحداً على الأقل.")
        self.cfg["adb_path"] = find_adb(self.cfg["adb_path"])
        self.runner = Bot(self.cfg, self.log) if mode == "bot" else SimpleClicker(self.cfg, self.log)
        self.worker = threading.Thread(target=self.runner.run, daemon=True)
        self.worker.start()

    def stop(self):
        if self.runner:
            self.runner.stop()

    def log(self, msg):
        self.q.put(msg)

    def _pump(self):
        while not self.q.empty():
            self.log_box.config(state="normal")
            self.log_box.insert("end", self.q.get() + "\n")
            self.log_box.see("end")
            self.log_box.config(state="disabled")
        self.after(200, self._pump)


if __name__ == "__main__":
    App().mainloop()
