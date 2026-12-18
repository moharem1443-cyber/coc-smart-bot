"""منطق البوت: يقرأ الشاشة بـ Gemini ثم يقرر وينقر."""
import json
import random
import time

from adb_control import Device, human_sleep
from gemini_client import GeminiPool, GeminiError

ANALYZE_PROMPT = """You are the vision module of a game automation tool for the mobile game Clash of Clans.
Look at the screenshot and return ONLY JSON. All coordinates are [x, y] normalized to 0-1000
(x = horizontal from left, y = vertical from top). Use null / [] for anything not visible.

{
 "screen": one of "home" (own village), "attack_menu" (menu with Find a Match / multiplayer button),
           "searching" (loading / clouds), "scout" (enemy base shown BEFORE any troop is deployed, with Next button),
           "battle" (battle in progress, troops already deployed or timer running),
           "battle_end" (stars/percentage summary with Return Home button),
           "rewards" (choose one of several reward cards), "popup" (dialog to dismiss), "other",
 "loot": {"gold": int, "elixir": int, "dark_elixir": int} -- the "Available loot" numbers on the left top, digits only; null if not shown,
 "buttons": {
   "attack": [x,y] (sword/Attack button on home screen),
   "find_match": [x,y] (Find a Match / Multiplayer attack button),
   "start_attack_confirm": [x,y] (confirm button of the attack popup if any),
   "next": [x,y] (Next button to skip this base),
   "end_battle": [x,y] (End Battle / Surrender button),
   "confirm": [x,y] (OK / Confirm button in a dialog),
   "return_home": [x,y],
   "close_popup": [x,y] (X or close/okay button of a popup)
 },
 "reward_cards": [[x,y], ...] -- centers of every selectable reward card,
 "troop_slots": [[x,y], ...] -- centers of troop icons in the bottom bar (NOT heroes, NOT spells),
 "hero_slots": [[x,y], ...],
 "spell_slots": [[x,y], ...],
 "deploy_points": [[x,y], ...] -- 6 to 10 points on the open GRASS just OUTSIDE the enemy walls, spread along ONE side/edge of the base, where troops can be safely dropped,
 "spell_points": [[x,y], ...] -- 2 to 4 points inside the base near the center-ish area where spells would help
}
"""


class Bot:
    def __init__(self, cfg, log=print):
        self.cfg = cfg
        self.log = log
        self.stop_flag = False
        self.dev = Device(cfg.get("device", ""), cfg.get("adb_path", "adb") or "adb")
        self.ai = GeminiPool(cfg.get("gemini_keys", []),
                             cfg.get("model", "gemini-2.5-flash"), log)
        self.attacks_done = 0
        self.skipped = 0
        self.deployed = False
        self.battle_started_at = 0
        self.unknown_count = 0

    # ---------- أدوات ----------
    def stop(self):
        self.stop_flag = True

    def _px(self, pt):
        return self.dev.to_px(pt[0], pt[1])

    def _tap(self, pt, label=""):
        x, y = self._px(pt)
        self.log(f"نقر {label} ({int(x)},{int(y)})")
        self.dev.tap(x, y)
        human_sleep(0.5, 1.0)

    def analyze(self):
        png, _ = self.dev.screenshot()
        if self.cfg.get("save_debug"):
            import os
            os.makedirs("debug", exist_ok=True)
            open(f"debug/{int(time.time())}.png", "wb").write(png)
        return self.ai.ask_json(png, ANALYZE_PROMPT)

    def loot_ok(self, loot):
        if not loot:
            return False
        c = self.cfg
        checks = []
        for key, mn in (("gold", c.get("min_gold", 0)),
                        ("elixir", c.get("min_elixir", 0)),
                        ("dark_elixir", c.get("min_dark", 0))):
            if mn and mn > 0:
                checks.append((loot.get(key) or 0) >= mn)
        if not checks:
            return True
        return all(checks) if c.get("loot_rule", "all") == "all" else any(checks)

    # ---------- الهجوم ----------
    def deploy(self, st):
        troops = st.get("troop_slots") or []
        points = st.get("deploy_points") or []
        if not troops or not points:
            self.log("لم يتم العثور على قوات أو نقاط نزول، سيعاد التحليل")
            return False
        self.log(f"بدء النزول: {len(troops)} نوع قوات")
        per = int(self.cfg.get("taps_per_troop", 8))
        for slot in troops:
            if self.stop_flag:
                return False
            self._tap(slot, "قوة")
            for _ in range(per):
                p = random.choice(points)
                x, y = self._px(p)
                self.dev.tap(x, y, jitter=14)
                time.sleep(random.uniform(0.08, 0.25))
        for slot in st.get("hero_slots") or []:
            self._tap(slot, "بطل")
            self._tap(random.choice(points), "نزول البطل")
        if self.cfg.get("use_spells", True):
            sp = st.get("spell_points") or []
            for slot in st.get("spell_slots") or []:
                if sp:
                    self._tap(slot, "تعويذة")
                    self._tap(random.choice(sp), "رمي التعويذة")
        return True

    # ---------- الحلقة الرئيسية ----------
    def run(self):
        self.log("تشغيل البوت … (اضغط إيقاف للتوقف)")
        max_attacks = int(self.cfg.get("max_attacks", 0))
        poll = float(self.cfg.get("poll_seconds", 4))
        while not self.stop_flag:
            if max_attacks and self.attacks_done >= max_attacks:
                self.log("تم الوصول لأقصى عدد هجمات.")
                break
            try:
                st = self.analyze()
            except GeminiError as e:
                self.log(f"Gemini: {e}")
                time.sleep(5)
                continue
            except Exception as e:  # noqa
                self.log(f"خطأ: {e}")
                time.sleep(5)
                continue

            screen = st.get("screen", "other")
            b = st.get("buttons") or {}
            self.log(f"الشاشة: {screen}")

            if screen == "home":
                self.deployed = False
                self.unknown_count = 0
                if b.get("attack"):
                    self._tap(b["attack"], "هجوم")
            elif screen == "attack_menu":
                if b.get("find_match"):
                    self._tap(b["find_match"], "ابحث عن مباراة")
                    if b.get("start_attack_confirm"):
                        self._tap(b["start_attack_confirm"], "تأكيد")
            elif screen == "searching":
                time.sleep(2)
            elif screen == "scout":
                loot = st.get("loot")
                self.log(f"الغنائم: {loot}")
                if self.loot_ok(loot):
                    self.log("الغنائم مناسبة ← هجوم")
                    if self.deploy(st):
                        self.deployed = True
                        self.battle_started_at = time.time()
                        self.attacks_done += 1
                        self.log(f"هجمات منفذة: {self.attacks_done}")
                elif b.get("next"):
                    self.skipped += 1
                    self.log(f"أقل من الحد المطلوب ← التالي (تخطي {self.skipped})")
                    self._tap(b["next"], "التالي")
                    human_sleep(2.0, 3.5)
            elif screen == "battle":
                if not self.deployed:
                    # معركة بدأت ولم ننزل قوات بعد
                    if self.deploy(st):
                        self.deployed = True
                        self.battle_started_at = time.time()
                        self.attacks_done += 1
                else:
                    limit = float(self.cfg.get("battle_max_seconds", 170))
                    if time.time() - self.battle_started_at > limit and b.get("end_battle"):
                        self._tap(b["end_battle"], "إنهاء المعركة")
                        if b.get("confirm"):
                            self._tap(b["confirm"], "تأكيد")
            elif screen == "battle_end":
                if b.get("return_home"):
                    self._tap(b["return_home"], "العودة للقرية")
            elif screen == "rewards":
                cards = st.get("reward_cards") or []
                if cards:
                    self._tap(random.choice(cards), "مكافأة عشوائية")
                    human_sleep(1.5, 2.5)
            elif screen == "popup":
                if b.get("close_popup"):
                    self._tap(b["close_popup"], "إغلاق نافذة")
                elif b.get("confirm"):
                    self._tap(b["confirm"], "موافق")
            else:
                self.unknown_count += 1
                if self.unknown_count >= 6:
                    self.log("شاشة غير معروفة لفترة طويلة، أرسل زر الرجوع")
                    self.dev._run("shell", "input", "keyevent", "4")
                    self.unknown_count = 0
            time.sleep(poll)
        self.log("تم إيقاف البوت.")


class SimpleClicker:
    """النقر التلقائي العادي مع عشوائية بشرية."""

    def __init__(self, cfg, log=print):
        self.cfg = cfg
        self.log = log
        self.stop_flag = False
        self.dev = Device(cfg.get("device", ""), cfg.get("adb_path", "adb") or "adb")

    def stop(self):
        self.stop_flag = True

    def run(self):
        x, y = int(self.cfg.get("click_x", 500)), int(self.cfg.get("click_y", 500))
        base = max(30, int(self.cfg.get("click_interval_ms", 200))) / 1000.0
        jit = float(self.cfg.get("click_random_pct", 30)) / 100.0
        limit = int(self.cfg.get("click_count", 0))
        n = 0
        self.log(f"نقر تلقائي على ({x},{y}) كل ~{int(base*1000)}ms")
        while not self.stop_flag and (not limit or n < limit):
            try:
                self.dev.tap(x, y, jitter=int(self.cfg.get("click_pos_jitter", 4)))
            except Exception as e:  # noqa
                self.log(f"خطأ: {e}")
                time.sleep(1)
                continue
            n += 1
            time.sleep(max(0.02, base * random.uniform(1 - jit, 1 + jit)))
        self.log(f"انتهى. عدد النقرات: {n}")
