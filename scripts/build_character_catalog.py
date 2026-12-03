"""Build the shared, allowlisted wardrobe manifest. No raster assets are generated here."""

import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
groups = {}
atlases = {
    key: {"url": f"/wardrobe/{key}.png", "columns": columns, "rows": rows}
    for key, columns, rows in [
        ("bodies", 2, 1),
        ("hair-m", 4, 4),
        ("hair-f", 4, 4),
        ("eyes", 4, 3),
        ("eyes-m", 3, 2),
        ("expressions", 4, 4),
        ("tops", 4, 4),
        ("bottoms", 4, 3),
        ("shoes", 4, 2),
        ("equipment", 2, 2),
        ("accessories", 4, 6),
    ]
}


def add(group, atlas, names, rect, offset=0, prefix=None, trim=True, **extra):
    output = groups.setdefault(group, [])
    for index, nameset in enumerate(names):
        ru, en, kz = nameset.split("|")
        output.append(
            {
                "id": f"{prefix or group}-{index:02}",
                "name": {"ru": ru, "en": en, "kz": kz},
                "atlas": atlas,
                "index": offset + index,
                "rect": rect,
                "trim": trim,
                **extra,
            }
        )


add("body", "bodies", ["Тип A|Type A|A түрі", "Тип B|Type B|B түрі"], [26, 6, 76, 150])
groups["body"][0]["id"] = "masculine"
groups["body"][1]["id"] = "feminine"
add(
    "hair",
    "hair-m",
    [
        "Curtain bangs|Curtain bangs|Curtain bangs",
        "Middle part|Middle part|Middle part",
        "Buzz cut|Buzz cut|Buzz cut",
        "Текстурный кроп|Textured crop|Текстуралы кроп",
        "Боковая чёлка|Side-swept fringe|Қиғаш кекіл",
        "Короткие кудри|Short curls|Қысқа бұйра",
        "Афро|Afro|Афро",
        "Андеркат|Undercut|Андеркат",
        "Помпадур|Pompadour|Помпадур",
        "Маллет|Mullet|Маллет",
        "Шегги|Shag|Шегги",
        "Короткие локи|Short locs|Қысқа локтар",
        "Самурайский пучок|Samurai bun|Самурай түйіні",
        "Волнистый bro flow|Wavy bro flow|Толқынды bro flow",
        "Длинные прямые|Long straight|Ұзын тік шаш",
        "Аниме-шипы|Anime spikes|Аниме шаш",
    ],
    [8, 0, 112, 96],
    prefix="hair-m",
    trim=False,
    recommended="masculine",
)
add(
    "hair",
    "hair-f",
    [
        "Длинный middle part|Long center part|Ұзын middle part",
        "Длинные волны|Long waves|Ұзын толқындар",
        "Каре|Blunt bob|Каре",
        "Асимметричное каре|Angled bob|Асимметриялық каре",
        "Каре с чёлкой-шторкой|Curtain bob|Кекілді каре",
        "Пикси|Pixie|Пикси",
        "Высокий хвост|High ponytail|Биік құйрық",
        "Низкий хвост|Low ponytail|Төмен құйрық",
        "Два хвостика|Pigtails|Қос құйрық",
        "Коса-корона|Braided crown|Өрілген тәж",
        "Длинная коса|Long braid|Ұзын бұрым",
        "Два пучка|Space buns|Қос түйін",
        "Кудри до плеч|Shoulder curls|Иыққа дейінгі бұйра",
        "Афро-пучок|Afro puff|Афро түйін",
        "Вулфкат|Wolf cut|Вулфкат",
        "Химэ|Hime layers|Химэ",
    ],
    [8, 0, 112, 96],
    prefix="hair-f",
    trim=False,
    recommended="feminine",
)
add(
    "eyes",
    "eyes",
    [
        "Округлые|Round|Дөңгелек",
        "Миндальные|Almond|Бадам тәрізді",
        "Уверенный взгляд|Confident|Сенімді",
        "Приподнятые уголки|Upturned|Жоғары бұрышты",
        "Мягкие уголки|Downturned|Жұмсақ",
        "Монолид|Monolid|Монолид",
        "Нависшее веко|Hooded|Қабақты",
        "Длинные ресницы|Long lashes|Ұзын кірпікті",
        "Сонный взгляд|Sleepy|Ұйқылы",
        "Острый взгляд|Focused|Зейінді",
        "Улыбка глазами|Crescents|Күлімдеген",
        "Кукольные|Doll eyes|Қуыршақ көздер",
    ],
    [41, 48, 46, 17],
    dye="iris",
)
add(
    "eyes",
    "eyes-m",
    [
        "Естественные без ресниц|Natural, no lashes|Табиғи, кірпіксіз",
        "Узкие без ресниц|Narrow, no lashes|Жіңішке, кірпіксіз",
        "Мягкие без ресниц|Soft, no lashes|Жұмсақ, кірпіксіз",
        "Сосредоточенные без ресниц|Focused, no lashes|Зейінді, кірпіксіз",
        "Спокойные без ресниц|Relaxed, no lashes|Байсалды, кірпіксіз",
        "Улыбающиеся без ресниц|Smiling, no lashes|Күлімдеген, кірпіксіз",
    ],
    [43, 50, 42, 13],
    prefix="eyes-m",
    dye="iris",
    recommended="masculine",
)
add(
    "brows",
    "expressions",
    [
        "Прямые|Straight|Тік",
        "Мягкая дуга|Soft arch|Жұмсақ доға",
        "Густые|Bushy|Қалың",
        "Тонкая дуга|Thin arch|Жіңішке доға",
        "Угловатые|Angled|Бұрышты",
        "Короткие|Rounded|Қысқа",
        "Обеспокоенные|Worried|Алаңдаулы",
        "Любопытные|Curious|Қызыққан",
    ],
    [40, 40, 48, 7],
)
add(
    "mouth",
    "expressions",
    [
        "Спокойствие|Neutral|Байсалды",
        "Улыбка|Smile|Жымию",
        "Восторг|Delighted|Қуаныш",
        "Надутые губы|Pout|Томпақ ерін",
        "Удивление|Surprise|Таңдану",
        "Усмешка|Smirk|Күлкі",
        "Широкая улыбка|Grin|Кең күлкі",
        "Кошачья улыбка|Cat smile|Мысық күлкісі",
    ],
    [55, 68, 18, 9],
    offset=8,
)
add(
    "top",
    "tops",
    [
        "Базовая футболка|Crew T-shirt|Негізгі футболка",
        "Футболка в полоску|Striped tee|Жолақты футболка",
        "Рубашка с карманом|Pocket shirt|Қалталы жейде",
        "Рубашка Oxford|Oxford shirt|Oxford жейдесі",
        "Худи|Hoodie|Худи",
        "Худи на молнии|Zip hoodie|Сыдырмалы худи",
        "Вязаный свитер|Cable-knit sweater|Тоқылған жемпір",
        "Водолазка|Turtleneck|Водолазка",
        "Пиджак|Blazer|Пиджак",
        "Бомбер|Bomber jacket|Бомбер",
        "Джинсовая куртка|Denim jacket|Джинс күртеше",
        "Кожаная куртка|Leather jacket|Былғары күртеше",
        "Рубашка с галстуком|Shirt and tie|Галстукті жейде",
        "Матроска|Sailor blouse|Матроска",
        "Платье|A-line dress|Көйлек",
        "Мантия|Hooded robe|Мантия",
    ],
    [31, 82, 66, 46],
)
groups["top"][14].update(rect=[28, 82, 72, 72], kind="dress")
groups["top"][15].update(rect=[28, 80, 72, 75], kind="dress")
add(
    "bottom",
    "bottoms",
    [
        "Skinny jeans|Skinny jeans|Skinny jeans",
        "Baggy jeans|Baggy jeans|Baggy jeans",
        "Прямые джинсы|Straight jeans|Тік джинс",
        "Карго|Cargo pants|Карго",
        "Чиносы|Chinos|Чинос",
        "Классические брюки|Suit trousers|Классикалық шалбар",
        "Шорты|Shorts|Шорты",
        "Плиссированная юбка|Pleated skirt|Қатпарлы белдемше",
        "Юбка миди|Midi skirt|Миди белдемше",
        "Леггинсы|Leggings|Леггинс",
        "Джоггеры|Joggers|Джоггер",
        "Клёш|Flared jeans|Кең балақты джинс",
    ],
    [43, 120, 42, 28],
)
groups["bottom"][6]["rect"] = [41, 120, 46, 18]
for n in [7, 8]:
    groups["bottom"][n].update(kind="skirt", rect=[36, 120, 56, 26 if n == 7 else 34])
add(
    "shoes",
    "shoes",
    [
        "Кеды|Low-top sneakers|Кеды",
        "Высокие кеды|High-tops|Биік кеды",
        "Кроссовки|Running shoes|Кроссовка",
        "Берцы|Combat boots|Әскери етік",
        "Ботинки|Ankle boots|Қонышты аяқкиім",
        "Оксфорды|Oxford shoes|Оксфорд",
        "Лоферы|Loafers|Лофер",
        "Мэри Джейн|Mary Janes|Мэри Джейн",
    ],
    [39, 143, 50, 14],
)
add(
    "glasses",
    "accessories",
    [
        "Круглые очки|Round glasses|Дөңгелек көзілдірік",
        "Квадратные очки|Square glasses|Төртбұрышты көзілдірік",
        "Кошачьи очки|Cat-eye frames|Мысық көзілдірік",
        "Солнцезащитные|Sunglasses|Күннен қорғайтын",
        "Монокль|Monocle|Монокль",
        "Авиаторы|Aviators|Авиатор",
        "Сердечки|Heart frames|Жүрек пішінді",
        "Тонкая оправа|Thin rims|Жіңішке жақтау",
    ],
    [35, 46, 58, 23],
)
add(
    "hat",
    "accessories",
    [
        "Бини|Beanie|Бини",
        "Бейсболка|Baseball cap|Бейсболка",
        "Берет|Beret|Берет",
        "Шляпа мага|Wizard hat|Сиқыршы қалпағы",
        "Панама|Bucket hat|Панама",
        "Корона|Crown|Тәж",
        "Широкополая шляпа|Wide-brim hat|Кең жиекті қалпақ",
        "Кепка назад|Backwards cap|Кері кепка",
    ],
    [22, 1, 84, 42],
    offset=8,
)
groups["hat"][3]["rect"] = [18, 0, 92, 60]
groups["hat"][5]["rect"] = [36, 0, 56, 32]
groups["hat"][6]["rect"] = [10, 1, 108, 42]
add(
    "accessory",
    "accessories",
    [
        "Кулон|Pendant|Алқа",
        "Шарф|Scarf|Мойынорағыш",
        "Бабочка|Bowtie|Көбелек галстук",
        "Галстук|Necktie|Галстук",
        "Наушники|Headphones|Құлаққап",
        "Серьги|Earrings|Сырға",
        "Цветочная заколка|Flower clip|Гүл қыстырғыш",
        "Сумка через плечо|Satchel|Иық сөмке",
    ],
    [52, 83, 24, 25],
    offset=16,
)
for n, rect in {
    1: [33, 78, 62, 40],
    2: [52, 82, 24, 13],
    3: [55, 82, 18, 42],
    4: [23, 15, 82, 65],
    5: [24, 54, 80, 21],
    6: [85, 23, 21, 21],
    7: [31, 83, 66, 65],
}.items():
    groups["accessory"][n]["rect"] = rect
# Registration is measured against each painted face opening, not the cell size.
# (left temple, right temple, eye line, crown), in percent of the original cell.
hair_landmarks = [
    (31, 71, 65, 15), (32, 67, 60, 15), (28, 71, 55, 20),
    (29, 72, 60, 12), (33, 71, 65, 10), (28, 72, 55, 10),
    (31, 67, 55, 6), (33, 73, 65, 10), (29, 72, 55, 12),
    (30, 70, 55, 9), (31, 68, 65, 11), (30, 71, 65, 10),
    (38, 65, 60, 3), (32, 70, 60, 9), (33, 64, 60, 8),
    (31, 70, 65, 7),
    (38, 65, 45, 6), (38, 65, 45, 5), (34, 67, 50, 12),
    (37, 69, 55, 9), (35, 68, 55, 9), (32, 69, 55, 9),
    (22, 56, 55, 3), (29, 59, 55, 9), (36, 65, 60, 10),
    (35, 68, 50, 6), (30, 61, 50, 3), (35, 67, 60, 5),
    (35, 67, 55, 9), (35, 66, 55, 2), (33, 64, 55, 8),
    (36, 64, 45, 2),
]
for index, (part, landmarks) in enumerate(zip(groups["hair"], hair_landmarks)):
    crown_y = {6: 6, 8: 8, 12: 3, 15: 7, 22: 3, 24: 8, 27: 3, 29: 3}.get(index, 12)
    part.update(rect=[0, 0, 128, 128], hairFit=[*landmarks, crown_y])
    part["scalpFit"] = index in [*range(14), 15, 21, 30]

for index, part in enumerate(groups["top"]):
    part["sleeves"] = "short" if index in (0, 1, 2, 14) else "long"
    part["handY"] = 139 if index == 15 else 125
    part["neckline"] = [55, 78, 18, 24]
for index in (4, 5, 6, 15):
    groups["top"][index]["neckline"] = [48, 78, 32, 27]
for index in (4, 5):
    groups["top"][index]["neckCutout"] = [
        [0.39, 0], [0.61, 0], [0.58, 0.17], [0.5, 0.24], [0.42, 0.17],
    ]

# Keep small expressions small; an open mouth is taller than a closed smile.
for part, rect in zip(groups["mouth"], [
    [59, 67, 10, 3], [58, 66, 12, 5], [57, 65, 14, 7],
    [60, 66, 8, 4], [61, 65, 6, 7], [59, 66, 11, 4],
    [57, 65, 14, 6], [58, 66, 12, 4],
]):
    part["rect"] = rect

for index, rect in enumerate([
    [25, -2, 78, 40], [26, 0, 76, 39], [25, 0, 78, 38],
    [20, 0, 88, 42], [24, 1, 80, 38], [36, 6, 56, 29],
    [14, 0, 100, 40], [27, -1, 74, 40],
]):
    # Berets rest on the hair; unlike caps they do not compress the whole crown.
    groups["hat"][index].update(rect=rect, hairline=0 if index in (2, 5) else 32)

# The band and ear cups have separate anchors. Scaling the whole headset to
# the skull puts its thick cups over the eyes, because the source gap is narrow.
groups["accessory"][4].update(rect=[26, 14, 76, 63], pieces=[
    {"source": [0, 0, 1, 0.44], "rect": [28, 14, 72, 31]},
    {"source": [0, 0.44, 0.4, 0.56], "rect": [27, 47, 14, 29]},
    {"source": [0.6, 0.44, 0.4, 0.56], "rect": [87, 47, 14, 29]},
])
groups["accessory"][5].update(rect=[38, 59, 52, 16], pieces=[
    {"source": [0, 0, 0.5, 1], "rect": [38, 59, 6, 16]},
    {"source": [0.5, 0, 0.5, 1], "rect": [84, 59, 6, 16]},
])
groups["accessory"][6]["rect"] = [87, 31, 14, 18]
groups["accessory"][7].update(rect=[27, 82, 60, 54], pieces=[
    {"source": [0, 0, 1, 0.45], "rect": [36, 82, 49, 34],
     "clip": [[0.72, 0], [1, 0], [0.35, 1], [0.06, 1]]},
    {"source": [0, 0.43, 1, 0.57], "rect": [27, 111, 27, 25]},
])
groups["glasses"][4]["rect"] = [43, 49, 19, 25]
for part in groups["bottom"]:
    if part["index"] not in (6, 7, 8):
        # Full-length trousers reach the shoe anchor; no exposed ankles/knees.
        part["rect"] = [40, 118, 48, 34]
        part["kind"] = "trousers"
groups["bottom"][11]["rect"] = [37, 118, 54, 35]

default = {
    "version": 1,
    "body": "masculine",
    "hair": "hair-m-03",
    "eyes": "eyes-m-00",
    "brows": "brows-00",
    "mouth": "mouth-01",
    "top": "top-00",
    "bottom": "bottom-02",
    "shoes": "shoes-00",
    "glasses": None,
    "hat": None,
    "accessory": None,
    "colors": {
        "skin": "#EAC3A5",
        "hair": "#4B3732",
        "eyes": "#648F80",
        "top": "#AEBB9B",
        "bottom": "#53667B",
        "shoes": "#E4DFD4",
        "glasses": "#393B3B",
        "hat": "#8A7799",
        "accessory": "#C4A361",
        "accent": "#E4CB99",
    },
}


def ids(group, indices):
    return [groups[group][i]["id"] for i in indices]


recommendations = {
    "masculine": {
        "hair": [f"hair-m-{i:02}" for i in [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15]],
        "eyes": [f"eyes-m-{i:02}" for i in range(6)],
        "brows": ids("brows", [0, 2, 4, 5, 7]),
        "top": ids("top", range(13)),
        "bottom": ids("bottom", [0, 1, 2, 3, 4, 5, 6, 10]),
        "shoes": ids("shoes", range(7)),
        "glasses": ids("glasses", [0, 1, 3, 4, 5, 7]),
        "accessory": ids("accessory", [0, 1, 2, 3, 4, 7]),
    },
    "feminine": {
        "hair": [f"hair-f-{i:02}" for i in range(16)],
        "eyes": [f"eyes-{i:02}" for i in range(12)],
    },
}
presets = {
    "masculine": {
        key: default[key]
        for key in ["body", "hair", "eyes", "brows", "mouth", "top", "bottom", "shoes"]
    },
    "feminine": {
        "body": "feminine",
        "hair": "hair-f-04",
        "eyes": "eyes-00",
        "brows": "brows-01",
        "mouth": "mouth-01",
        "top": "top-04",
        "bottom": "bottom-00",
        "shoes": "shoes-00",
    },
}
catalog = {
    "version": 1,
    "frameWidth": 128,
    "frameHeight": 160,
    "frameCount": 10,
    "atlases": atlases,
    "groups": groups,
    "default": default,
    "recommendations": recommendations,
    "presets": presets,
}
destination = root / "backend/app/data/wardrobe.json"
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(
    json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(
    f"Wardrobe: {sum(map(len, groups.values()))} unique parts, {len(groups['hair'])} hairstyles, {len(groups['eyes'])} eye models"
)
