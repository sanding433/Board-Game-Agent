"""Static Brass: Birmingham board, tiles, and the 4-player deck."""

from __future__ import annotations

INDUSTRIES = ("coal", "iron", "brewery", "cotton", "manufactured_goods", "pottery")
SELLABLE = ("cotton", "manufactured_goods", "pottery")
RESOURCE = ("coal", "iron", "brewery")

# level, count, canal, rail, cost, coal, iron, beer, vp, income spaces, link vp, can develop, cubes
_RAW = {
    "brewery": [
        (1, 2, True, False, 5, 0, 1, None, 4, 4, 2, True, 1),
        (2, 2, True, True, 7, 0, 1, None, 5, 5, 2, True, 1),
        (3, 2, True, True, 9, 0, 1, None, 7, 5, 2, True, 1),
        (4, 1, False, True, 9, 0, 1, None, 10, 5, 2, True, 2),
    ],
    "coal": [
        (1, 1, True, False, 5, 0, 0, None, 1, 4, 2, True, 2),
        (2, 2, True, True, 7, 0, 0, None, 2, 7, 1, True, 3),
        (3, 2, True, True, 8, 0, 1, None, 3, 6, 1, True, 4),
        (4, 2, True, True, 10, 0, 1, None, 4, 5, 1, True, 5),
    ],
    "cotton": [
        (1, 3, True, False, 12, 0, 0, 1, 5, 5, 1, True, 0),
        (2, 2, True, True, 14, 1, 0, 1, 5, 4, 2, True, 0),
        (3, 3, True, True, 16, 1, 1, 1, 9, 3, 1, True, 0),
        (4, 3, True, True, 18, 1, 1, 1, 12, 2, 1, True, 0),
    ],
    "iron": [
        (1, 1, True, False, 5, 1, 0, None, 3, 3, 1, True, 4),
        (2, 1, True, True, 7, 1, 0, None, 5, 3, 1, True, 4),
        (3, 1, True, True, 9, 1, 0, None, 7, 2, 1, True, 5),
        (4, 1, True, True, 12, 1, 0, None, 9, 1, 1, True, 6),
    ],
    "manufactured_goods": [
        (1, 1, True, False, 8, 1, 0, 1, 3, 5, 2, True, 0),
        (2, 2, True, True, 10, 0, 1, 1, 5, 1, 1, True, 0),
        (3, 1, True, True, 12, 2, 0, 0, 4, 4, 0, True, 0),
        (4, 1, True, True, 8, 0, 1, 1, 3, 6, 1, True, 0),
        (5, 2, True, True, 16, 1, 0, 2, 8, 2, 2, True, 0),
        (6, 1, True, True, 20, 0, 0, 1, 7, 6, 1, True, 0),
        (7, 1, True, True, 16, 1, 1, 0, 9, 4, 0, True, 0),
        (8, 2, True, True, 20, 0, 2, 1, 11, 1, 1, True, 0),
    ],
    "pottery": [
        (1, 1, True, True, 17, 0, 1, 1, 10, 5, 1, False, 0),
        (2, 1, True, True, 0, 1, 0, 1, 1, 1, 1, True, 0),
        (3, 1, True, True, 22, 2, 0, 2, 11, 5, 1, False, 0),
        (4, 1, True, True, 0, 1, 0, 1, 1, 1, 1, True, 0),
        (5, 1, False, True, 24, 2, 0, 2, 20, 5, 1, True, 0),
    ],
}


def tile_spec(industry: str, level: int) -> dict:
    for row in _RAW[industry]:
        if row[0] == level:
            return {
                "industry": industry,
                "level": row[0],
                "canal": row[2],
                "rail": row[3],
                "cost": row[4],
                "coal": row[5],
                "iron": row[6],
                "beer": row[7],
                "vp": row[8],
                "income": row[9],
                "link": row[10],
                "develop": row[11],
                "cubes": row[12],
            }
    raise KeyError((industry, level))


def fresh_mat() -> dict[str, list[dict]]:
    mat: dict[str, list[dict]] = {}
    for industry, rows in _RAW.items():
        mat[industry] = [tile_spec(industry, row[0]) for row in rows for _ in range(row[1])]
    return mat


# industry icons on each slot, index 0 is slot /0
SLOTS: dict[str, list[tuple[str, ...]]] = {
    "贝柏": [("cotton", "manufactured_goods"), ("coal",), ("pottery",)],
    "德比": [("cotton", "brewery"), ("cotton", "manufactured_goods"), ("iron",)],
    "利克": [("cotton", "manufactured_goods"), ("cotton", "coal")],
    "斯托克": [("cotton", "manufactured_goods"), ("pottery", "iron"), ("manufactured_goods",)],
    "斯东": [("cotton", "brewery"), ("manufactured_goods", "coal")],
    "伍拓希特尔": [("manufactured_goods", "brewery"), ("cotton", "brewery")],
    "史丹佛": [("manufactured_goods", "brewery"), ("pottery",)],
    "特伦河畔伯顿": [("manufactured_goods", "coal"), ("brewery",)],
    "坎诺克": [("manufactured_goods", "coal"), ("coal",)],
    "谭沃思": [("cotton", "coal"), ("cotton", "coal")],
    "沃尔索尔": [("iron", "manufactured_goods"), ("manufactured_goods", "brewery")],
    "伍尔弗汉普顿": [("manufactured_goods",), ("manufactured_goods", "coal")],
    "柯尔布鲁德尔": [("iron", "brewery"), ("iron",), ("coal",)],
    "达德利": [("coal",), ("iron",)],
    "基德明斯特": [("cotton", "coal"), ("cotton",)],
    "伍斯特": [("cotton",), ("cotton",)],
    "伯明翰": [("cotton", "manufactured_goods"), ("manufactured_goods",), ("iron",), ("manufactured_goods",)],
    "考文垂": [("pottery",), ("manufactured_goods", "coal"), ("iron", "manufactured_goods")],
    "纳尼顿": [("manufactured_goods", "brewery"), ("cotton", "coal")],
    "雷迪奇": [("manufactured_goods", "coal"), ("iron",)],
    "坎诺克农场": [("brewery",)],
    "基德明斯特农场": [("brewery",)],
}

CITIES = tuple(name for name in SLOTS if not name.endswith("农场"))
FARMS = ("坎诺克农场", "基德明斯特农场")

# (a, b, canal, rail, farm touched by this one link)
_LINKS = [
    ("贝柏", "德比", True, True, None),
    ("贝柏", "利克", False, True, None),
    ("伯明翰", "考文垂", True, True, None),
    ("伯明翰", "达德利", True, True, None),
    ("伯明翰", "纳尼顿", False, True, None),
    ("伯明翰", "牛津", True, True, None),
    ("伯明翰", "雷迪奇", False, True, None),
    ("伯明翰", "谭沃思", True, True, None),
    ("伯明翰", "沃尔索尔", True, True, None),
    ("伯明翰", "伍斯特", True, True, None),
    ("特伦河畔伯顿", "坎诺克", False, True, None),
    ("特伦河畔伯顿", "德比", True, True, None),
    ("特伦河畔伯顿", "斯东", True, True, None),
    ("特伦河畔伯顿", "谭沃思", True, True, None),
    ("特伦河畔伯顿", "沃尔索尔", True, False, None),
    ("坎诺克", "史丹佛", True, True, None),
    ("坎诺克", "坎诺克农场", True, True, None),
    ("坎诺克", "沃尔索尔", True, True, None),
    ("坎诺克", "伍尔弗汉普顿", True, True, None),
    ("柯尔布鲁德尔", "基德明斯特", True, True, None),
    ("柯尔布鲁德尔", "舒兹伯利", True, True, None),
    ("柯尔布鲁德尔", "伍尔弗汉普顿", True, True, None),
    ("考文垂", "纳尼顿", False, True, None),
    ("德比", "诺丁汉", True, True, None),
    ("德比", "伍拓希特尔", False, True, None),
    ("达德利", "基德明斯特", True, True, None),
    ("达德利", "伍尔弗汉普顿", True, True, None),
    ("格洛斯特", "雷迪奇", True, True, None),
    ("格洛斯特", "伍斯特", True, True, None),
    ("基德明斯特", "伍斯特", True, True, "基德明斯特农场"),
    ("利克", "斯托克", True, True, None),
    ("纳尼顿", "谭沃思", True, True, None),
    ("雷迪奇", "牛津", True, True, None),
    ("史丹佛", "斯东", True, True, None),
    ("斯托克", "斯东", True, True, None),
    ("斯托克", "沃灵顿", True, True, None),
    ("斯东", "伍拓希特尔", False, True, None),
    ("谭沃思", "沃尔索尔", False, True, None),
    ("沃尔索尔", "伍尔弗汉普顿", True, True, None),
]

MERCHANT_CITIES = {
    "舒兹伯利": {"spaces": 1, "bonus": "vp", "amount": 4},
    "格洛斯特": {"spaces": 2, "bonus": "develop", "amount": 1},
    "牛津": {"spaces": 2, "bonus": "income", "amount": 2},
    "沃灵顿": {"spaces": 2, "bonus": "money", "amount": 5},
    "诺丁汉": {"spaces": 2, "bonus": "vp", "amount": 3},
}

MERCHANT_TILES_4P = [
    "blank",
    "blank",
    "blank",
    "any",
    "cotton",
    "cotton",
    "manufactured_goods",
    "manufactured_goods",
    "pottery",
]

LOCATION_CARDS_4P = {
    "贝柏": 2,
    "德比": 3,
    "利克": 2,
    "斯托克": 3,
    "斯东": 2,
    "伍拓希特尔": 2,
    "史丹佛": 2,
    "特伦河畔伯顿": 2,
    "坎诺克": 2,
    "谭沃思": 1,
    "沃尔索尔": 1,
    "柯尔布鲁德尔": 3,
    "达德利": 2,
    "基德明斯特": 2,
    "伍尔弗汉普顿": 2,
    "伍斯特": 2,
    "伯明翰": 3,
    "考文垂": 3,
    "纳尼顿": 1,
    "雷迪奇": 1,
}

INDUSTRY_CARDS_4P = {
    "industry:iron": 4,
    "industry:coal": 3,
    "industry:pottery": 3,
    "industry:brewery": 5,
    "industry:cotton/manufactured_goods": 8,
}

COAL_PRICES = [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7]
IRON_PRICES = [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
COAL_EMPTY = 8
IRON_EMPTY = 6

LINK_LIMIT = 14
CANAL_COST = 3
RAIL_COST = 5
RAIL_DOUBLE_COST = 15
HAND_SIZE = 8
START_MONEY = 17
START_INCOME_SPACE = 10
LOAN_MONEY = 30
WILD_COUNT = 4


def link_id(era: str, a: str, b: str) -> str:
    left, right = sorted((a, b))
    return f"{era}:{left}--{right}"


def slot_id(location: str, index: int) -> str:
    return f"{location}/{index}"


def merchant_id(city: str, index: int) -> str:
    return f"{city}/{index}"


LINKS: dict[str, dict] = {}
for a, b, canal, rail, farm in _LINKS:
    if canal:
        LINKS[link_id("canal", a, b)] = {"a": a, "b": b, "era": "canal", "farm": farm}
    if rail:
        LINKS[link_id("rail", a, b)] = {"a": a, "b": b, "era": "rail", "farm": farm}


def endpoints(link: str) -> tuple[str, str]:
    return LINKS[link]["a"], LINKS[link]["b"]


def income_place(space: int) -> tuple[int, int, int]:
    """Income level, 1-based cell inside that level, and how many cells the level has."""
    level = income_level(space)
    if level <= 0:
        return level, 1, 1
    if level >= 30:
        return level, space - 96, 3
    previous = income_space_for_level(level - 1)
    width = income_space_for_level(level) - previous
    return level, space - previous, width


def income_level(space: int) -> int:
    if space <= 10:
        return space - 10
    if space <= 30:
        return -(-(space - 10) // 2)
    if space <= 60:
        return 10 + -(-(space - 30) // 3)
    if space <= 96:
        return 20 + -(-(space - 60) // 4)
    return 30


def income_space_for_level(level: int) -> int:
    """Highest space inside an income level. Used when a loan drops the marker."""
    if level <= 0:
        return level + 10
    if level <= 10:
        return 10 + 2 * level
    if level <= 20:
        return 30 + 3 * (level - 10)
    if level <= 29:
        return 60 + 4 * (level - 20)
    return 99


def deck_4p() -> list[str]:
    cards: list[str] = []
    for city, count in LOCATION_CARDS_4P.items():
        cards.extend(f"location:{city}" for _ in range(count))
    for card, count in INDUSTRY_CARDS_4P.items():
        cards.extend(card for _ in range(count))
    return cards
