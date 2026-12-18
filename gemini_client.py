"""عميل Gemini يدعم عدة مفاتيح بالتناوب (لتفادي حدود الاستخدام وزيادة السرعة)."""
import base64
import io
import json
import re
import threading
import time

import requests
from PIL import Image

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiError(Exception):
    pass


def _prepare(png_bytes, max_w=1280):
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    if img.width > max_w:
        img = img.resize((max_w, int(img.height * max_w / img.width)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


class GeminiPool:
    def __init__(self, keys, model="gemini-2.5-flash", log=print):
        self.keys = [k.strip() for k in keys if k.strip()]
        self.model = model
        self.log = log
        self.cool = {}
        self.i = 0
        self.lock = threading.Lock()

    def _next_key(self):
        with self.lock:
            now = time.time()
            for _ in range(len(self.keys)):
                k = self.keys[self.i % len(self.keys)]
                self.i += 1
                if self.cool.get(k, 0) <= now:
                    return k
        return None

    def ask_json(self, png_bytes, prompt):
        if not self.keys:
            raise GeminiError("لا توجد مفاتيح Gemini. أضف مفتاحاً واحداً على الأقل.")
        body = {
            "contents": [{"parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": "image/jpeg", "data": _prepare(png_bytes)}},
            ]}],
            "generationConfig": {"responseMimeType": "application/json",
                                 "temperature": 0.1},
        }
        url = URL.format(model=self.model)
        for _ in range(len(self.keys) * 3 + 2):
            key = self._next_key()
            if key is None:
                wait = max(1, min(self.cool.values()) - time.time())
                self.log(f"كل المفاتيح في فترة انتظار، انتظار {int(wait)}ث …")
                time.sleep(min(wait, 30))
                continue
            try:
                r = requests.post(url, json=body, timeout=60,
                                  headers={"x-goog-api-key": key,
                                           "Content-Type": "application/json"})
            except requests.RequestException as e:
                self.log(f"خطأ شبكة: {e}")
                time.sleep(2)
                continue
            tag = "…" + key[-4:]
            if r.status_code == 429:
                self.cool[key] = time.time() + 60
                self.log(f"المفتاح {tag} وصل الحد، التبديل للمفتاح التالي")
                continue
            if r.status_code in (400, 401, 403):
                self.cool[key] = time.time() + 3600
                self.log(f"المفتاح {tag} مرفوض: {r.text[:120]}")
                continue
            if r.status_code >= 500:
                time.sleep(2)
                continue
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
                return json.loads(text)
            except Exception as e:  # noqa
                self.log(f"رد غير مفهوم من Gemini: {e}")
                continue
        raise GeminiError("فشل الحصول على رد من Gemini")
