"""Short, balanced Korean vocabulary sets. Shuffle answers at presentation time."""
from __future__ import annotations

from random import Random

from .colors import COLOR_LIST
from .numbers import date_korean, money_korean, native_counter, native_korean, sino_korean, time_korean


def _row(ko, prompt, options, zh, tip, **visual):
    return dict(ko=ko, prompt=prompt, options=options, zh=zh, tip=tip, **visual)


def _numbers(mode, rng):
    if mode in ("native", "sino"):
        native = mode == "native"
        name = "고유어" if native else "한자어"
        read = native_korean if native else sino_korean
        n = rng.randint(1, 99) if native else rng.randint(11, 99999)
        pool = [n + delta for delta in (-10, -2, -1, 1, 2, 10)
                if 1 <= n + delta <= (99 if native else 100000)]
        options = [read(x) for x in [n] + rng.sample(pool, 3)]
        return _row("", f"{n:,} · {name} 수사로 읽으세요.", options,
                    f"{n:,} 的{'固有' if native else '汉字'}数词是 {read(n)}。",
                    "单独数数时用完整形式，如 하나、둘、셋、넷。" if native else
                    "汉字数词按万分组，中间的零不用读，如 10,005 读作 만오。")
    if mode == "time":
        h, m = rng.randint(1, 12), rng.randint(1, 59)
        other_h = rng.choice([v for v in range(1, 13) if v != h])
        other_m = rng.choice([v for v in range(1, 60) if v != m])
        options = [time_korean(hour, minute)
                   for hour in (h, other_h) for minute in (m, other_m)]
        return _row("시", f"다음 기차는 {h}:{m:02d}에 출발해요. 몇 시에 출발해요?", options,
                    f"下一班火车在 {h} 点 {m} 分出发。", "小时用固有数词的量词前形式，分钟用汉字数词。")
    if mode == "price":
        n = 100 * rng.randint(12, 999)
        offsets = [0] + rng.sample([-1000, -500, -100, 100, 500, 1000], 3)
        options = [money_korean(n + offset) for offset in offsets]
        return _row("원", f"영수증에 {n:,}원이라고 적혀 있어요. 얼마예요?", options,
                    f"收据上写着 {n:,} 韩元。", "金额用汉字数词。注意 백（百）、천（千）、만（万）的位置。")
    month, day = rng.randint(1, 12), rng.randint(1, 28)
    other_month = rng.choice([v for v in range(1, 13) if v != month])
    other_day = rng.choice([v for v in range(1, 29) if v != day])
    options = [date_korean(2000, m, d).split(" ", 1)[1]
               for m in (month, other_month) for d in (day, other_day)]
    return _row("월", f"예약 날짜는 {month}월 {day}일이에요. 언제예요?", options,
                f"预约日期是 {month} 月 {day} 日。", "日期用汉字数词，六月读 유월，十月读 시월。")


_COUNTERS = {
    "개": ("사과", "🍎", "苹果", "个"), "마리": ("고양이", "🐈", "猫", "只"),
    "명": ("학생", "🧑‍🎓", "学生", "名"), "권": ("책", "📕", "书", "本"),
    "장": ("사진", "🖼️", "照片", "张"), "병": ("맥주", "🍾", "啤酒", "瓶"),
    "잔": ("커피", "☕", "咖啡", "杯"), "대": ("자동차", "🚗", "汽车", "辆"),
    "그릇": ("국수", "🍜", "面条", "碗"), "켤레": ("양말", "🧦", "袜子", "双"),
}


def _counters(mode, rng):
    unit = rng.choice(list(_COUNTERS))
    noun, icon, zh, classifier = _COUNTERS[unit]
    visual = mode == "visual"
    n = rng.randint(1, 10) if visual else rng.choice([1, 2, 3, 4, 5, 11, 12, 14, 20, 21, 23])
    short = native_counter(n)
    translation = f"{n} {classifier}{zh}。"
    tip = f"{noun} 用量词 {unit}。"
    if short != native_korean(n):
        tip += f"量词前 {native_korean(n)} 变成 {short}。"
    if mode == "unit":
        # Avoid generic 개 and other plausible containers for a drink.
        others = [u for u in _COUNTERS if u not in (unit, "개", "잔", "병", "그릇")]
        return _row(unit, f"{noun} {short} ____", [unit] + rng.sample(others, 3), translation, tip)
    stop = min(11, n + 4) if visual else n + 4
    alt = rng.sample([x for x in range(max(1, n - 3), stop) if x != n], 3)
    options = [f"{native_counter(x)} {unit}" for x in [n] + alt]
    if visual:
        return _row(unit, f"{noun} 몇 {unit}예요?" if unit in ("개", "마리", "대", "켤레")
                    else f"{noun} 몇 {unit}이에요?", options, translation, tip,
                    objects={"icon": icon, "count": n})
    if native_korean(n) != short:
        options[-1] = f"{native_korean(n)} {unit}"
    return _row(unit, f"{noun} {n}{unit} · 어떻게 읽어요?", options, translation, tip)


_COLOR_ZH = {
    "빨간색": "红", "주황색": "橙", "노란색": "黄", "초록색": "绿", "파란색": "蓝",
    "보라색": "紫", "분홍색": "粉红", "갈색": "棕", "검은색": "黑", "흰색": "白", "회색": "灰",
}


def _colors(mode, rng):
    field = {"chip": "ko", "modifier": "modifier", "formal": "sino"}[mode]
    choices = rng.sample([c for c in COLOR_LIST if field in c and c["ko"] in _COLOR_ZH], 4)
    color = choices[0]
    name = color["ko"]
    zh = _COLOR_ZH[name] + "色"
    options = [c[field] for c in choices]
    if mode == "formal":
        return _row(name, f"{name}과 같은 뜻의 한자어는?", options,
                    f"{name} 和 {options[0]} 都可表示{zh}。", "标识和书面语中常见汉字词表示颜色。")
    if mode == "modifier":
        thing, noun = rng.choice([("모자", "帽子"), ("가방", "包"), ("우산", "雨伞"), ("셔츠", "衬衫")])
        return _row(name, f"이 색에 맞게 고르세요. ____ {thing} 주세요.", options,
                    f"请给我{zh}的{noun}。", f"修饰名词时，{color['adjective']} 变成 {options[0]}。",
                    swatch=color["hex"])
    return _row(name, "무슨 색이에요?", options, f"这是{zh}。", f"用颜色名词回答：{name}이에요。",
                swatch=color["hex"])


_BUILDERS = {
    "numbers": (_numbers, ["sino", "native", "price", "time", "date"]),
    "counters": (_counters, ["unit", "visual", "read"]),
    "colors": (_colors, ["chip", "modifier", "formal", "chip"]),
}


def generate(kind: str, count: int, rng: Random) -> list[dict]:
    """Rotate task types, delaying repeated prompts until the small pools run out."""
    if kind not in _BUILDERS or type(count) is not int or not 1 <= count <= 60:
        raise ValueError("Choose numbers, counters or colors and 1–60 questions.")
    build, modes = _BUILDERS[kind]
    rows, pending, seen = [], [], set()
    while len(rows) < count:
        if not pending:
            pending = rng.sample(modes, len(modes))
        mode = pending.pop()
        for _ in range(12):
            item = build(mode, rng)
            key = (item["prompt"], item["options"][0])
            if key not in seen:
                break
        seen.add(key)
        rows.append(item)
    return rows
