"""Arabic support: keyword translation for the offline planner."""
import re

# Longer phrases come first so they are replaced before their single words.
PHRASES = [
    ("المتحكمات الدقيقة", "microcontrollers"), ("المتحكمات الدقيقه", "microcontrollers"),
    ("المتحكم الدقيق", "microcontroller"), ("متحكم دقيق", "microcontroller"),
    ("الأنظمة المدمجة", "embedded systems"), ("الانظمة المدمجة", "embedded systems"), ("نظام مدمج", "embedded system"),
    ("زمن الاستجابة", "response time"), ("وقت الاستجابة", "response time"),
    ("استهلاك الطاقة", "power consumption"), ("استهلاك الطاقه", "power consumption"),
    ("معدلات الفشل", "failure rates"), ("معدل الفشل", "failure rate"), ("الأعطال", "failures"), ("اعطال", "failures"),
    ("درجات الحرارة", "temperature"), ("درجة الحرارة", "temperature"), ("الحرارة", "temperature"),
    ("أجهزة إنترنت الأشياء", "iot devices"), ("اجهزة انترنت الاشياء", "iot devices"), ("إنترنت الأشياء", "iot"),
    ("معدات المختبر", "laboratory equipment"), ("أجهزة المختبر", "laboratory equipment"), ("المعدات", "equipment"),
    ("صيانة", "maintenance"), ("الصيانة", "maintenance"),
    ("الحساسات", "sensors"), ("المستشعرات", "sensors"), ("حساس", "sensor"), ("مستشعر", "sensor"),
    ("الأجهزة", "devices"), ("الاجهزة", "devices"),
    ("رسم بياني", "graph"), ("ارسم", "graph"), ("مخطط", "chart"),
    ("عمر البطارية", "battery life"), ("بطارية", "battery"), ("يدوم اطول", "lasts longest"), ("يعيش اكثر", "lasts longest"),
    ("القيم الشاذة", "anomalies"), ("شاذة", "anomalies"), ("غير طبيعية", "unusual"),
    ("متوسط", "average"), ("المتوسط", "average"), ("أعلى", "highest"), ("اعلى", "highest"), ("أكثر", "most"),
    ("أقل", "lowest"), ("اقل", "lowest"), ("قارن", "compare"), ("حلل", "analyze"), ("تحليل", "analyze"),
    ("أداء", "performance"), ("اداء", "performance"), ("الأداء", "performance"),
    ("لكل", "each"), ("حسب", "by"), ("فقط", "only"), ("الطاقة", "energy"),
]


def is_arabic(text):
    return bool(re.search(r"[؀-ۿ]", text))


def to_english(text):
    for arabic, english in sorted(PHRASES, key=lambda p: -len(p[0])):
        text = text.replace(arabic, f" {english} ")
    return " ".join(re.sub(r"[؀-ۿ،؟]+", " ", text).split())
