"""Бренд товара по названию папки в очереди (и описанию поставщика, если есть описание.txt).

Например «GUCCI 古奇单肩包 … 26.5x17x7» -> «Gucci», «LV OnTheGo 托特包 35x30» -> «Louis Vuitton».
"""
import re
from pathlib import Path

# каноническое название -> как его пишут поставщики (латиница и китайские названия)
BRANDS = [
    ("Louis Vuitton", ["louis vuitton", "louis vuutton", "louis vuiton", "lv", "路易威登", "驴牌"]),
    ("Gucci", ["gucci", "gucc", "古奇", "古驰", "酷奇"]),
    ("Dior", ["dior", "迪奥"]),
    ("Coach", ["coach", "蔻驰"]),
    ("Prada", ["prada", "普拉达"]),
    ("Hermes", ["hermès", "hermes", "爱马仕"]),
    ("Michael Kors", ["michael kors", "mk", "迈克高仕"]),
    ("Miu Miu", ["miu miu", "miumiu", "缪缪"]),
    ("Burberry", ["burberry", "巴宝莉", "博柏利"]),
    ("Chanel", ["chanel", "香奈儿"]),
    ("Balenciaga", ["balenciaga", "巴黎世家"]),
    ("Bottega Veneta", ["bottega veneta", "bottega", "bv", "葆蝶家"]),
    ("Fendi", ["fendi", "芬迪"]),
    ("Givenchy", ["givenchy", "纪梵希"]),
    ("Saint Laurent", ["saint laurent", "ysl", "圣罗兰"]),
    ("Valentino", ["valentino", "华伦天奴"]),
    ("Versace", ["versace", "范思哲"]),
    ("Loewe", ["loewe", "罗意威"]),
    ("Celine", ["celine", "céline", "赛琳"]),
    ("Goyard", ["goyard", "戈雅"]),
    ("Montblanc", ["montblanc", "mont blanc", "万宝龙"]),
    ("Tumi", ["tumi", "途明"]),
    ("Armani", ["armani", "阿玛尼"]),
    ("Hugo Boss", ["hugo boss", "boss"]),
    ("Calvin Klein", ["calvin klein", "ck"]),
    ("Tory Burch", ["tory burch", "汤丽柏琦"]),
    ("Longchamp", ["longchamp", "珑骧"]),
    ("Moncler", ["moncler", "蒙口"]),
    ("Canada Goose", ["canada goose", "加拿大鹅"]),
    ("The North Face", ["the north face", "north face", "北面"]),
    ("Philipp Plein", ["philipp plein"]),
    ("Dolce & Gabbana", ["dolce & gabbana", "dolce gabbana", "d&g", "杜嘉班纳"]),
    ("Alexander McQueen", ["alexander mcqueen", "mcqueen", "麦昆"]),
    ("Off-White", ["off-white", "off white"]),
    ("Supreme", ["supreme"]),
    # ювелирные бренды (бижутерия)
    ("Bvlgari", ["bvlgari", "bulgari", "宝格丽", "宝家", "serpenti", "b.zero1", "divas dream", "diva"]),
    ("Cartier", ["cartier", "卡地亚", "卡家", "juste un clou", "clash"]),
    ("Van Cleef & Arpels", ["van cleef & arpels", "van cleef", "vca", "梵克雅宝", "梵克", "梵家", "arpels", "alhambra", "四叶草", "五花", "luckyspring", "lucky spring", "flowerlace"]),
    ("Tiffany", ["tiffany", "蒂芙尼", "t家"]),
    ("Chaumet", ["chaumet", "尚美", "jeux de liens", "liens", "bee my love", "josephine", "蜂巢"]),
    ("Fred", ["fred", "斐登"]),
    ("Chopard", ["chopard", "萧邦", "肖邦", "happy hearts", "happy heart", "happy diamonds"]),
    ("De Beers", ["de beers", "戴比尔斯"]),
    ("Boucheron", ["boucheron", "宝诗龙"]),
    ("Messika", ["messika"]),
    ("Harry Winston", ["harry winston", "海瑞温斯顿", "hw"]),
    ("APM Monaco", ["apm monaco", "apm"]),
    ("Piaget", ["piaget", "伯爵"]),
    ("Qeelin", ["qeelin", "麒麟"]),
    ("Chrome Hearts", ["chrome hearts", "克罗心"]),
    ("Swarovski", ["swarovski", "swarovsk", "swa infinity", "dellium", "iconic swan", "constella"]),
    ("Vivienne Westwood", ["viviennewestwood", "vivienne westwood", "西太后"]),
]


def _is_cjk(s):
    return any("一" <= ch <= "鿿" for ch in s)


# Как китайские поставщики пишут бренд сокращённо: «Lv手机包», «LVPassy», «L卡包», «L 孔», «大F», «BBr», «小香»
SHORT = [
    ("Louis Vuitton", r"(?<![a-z])lv(?=[a-z]{2,})|(?<![a-z0-9])l\s?(?=[\u4e00-\u9fff])|l家"),
    ("Fendi", r"(?<![a-z0-9])f(?=[\u4e00-\u9fff《【])|大f(?![a-z])|f家"),
    ("Burberry", r"(?<![a-z])(?:bbr|bur)(?![a-z])|𝐁𝐁𝐫"),
    ("Chanel", r"小香|香家|双c|(?<![\u4e00-\u9fff])香\s?(?=\d)|(?<![a-z])cc(?![a-z])|(?<![a-z])chane(?![a-z])|(?<![a-z])ch(?![a-z])"),
    ("Gucci", r"(?<![a-z0-9])g(?=[\u4e00-\u9fff])|g家"),
    ("Dior", r"(?<![a-z0-9])d(?=[\u4e00-\u9fff])|d家|dio\*|d[!*]or|(?<![a-z])cd(?![a-z])|(?<![a-z0-9])d\s(?=2\d(?!\d))"),
    ("Prada", r"p家"),
    ("Hermes", r"h家|herm[e3][*!]|(?<![a-z])herme(?![a-z])|(?<![a-z])ic\s?h(?![a-z])|(?<![a-z])kelly(?![a-z])"),
]


def detect_brand(*texts):
    """Первый найденный бренд (по самому раннему упоминанию в тексте)."""
    for text in texts:
        if not text:
            continue
        low = str(text).lower()
        best = None
        for canon, pat in SHORT:
            m = re.search(pat, low)
            if m and (best is None or m.start() < best[0]):
                best = (m.start() + 0.5, canon)  # при равенстве полное название важнее сокращения
        for canon, aliases in BRANDS:
            for a in aliases:
                if _is_cjk(a):
                    i = low.find(a)
                else:
                    # латиница — только целым словом (чтобы «mk» не находилось внутри других слов)
                    m = re.search(r"(?<![a-z])" + re.escape(a) + r"(?![a-z])", low)
                    i = m.start() if m else -1
                if i >= 0 and (best is None or i < best[0]):
                    best = (i, canon)
        if best:
            return best[1]
    return ""


def brand_of_product(product):
    """Бренд по названию папки товара; если там нет — по описанию поставщика (описание.txt)."""
    if (product.get("brand") or "").strip():  # бренд поправили вручную в карточке товара
        return product["brand"].strip()
    name = product.get("name") or ""
    b = detect_brand(name)
    if b:
        return b
    try:
        f = Path(product.get("folder") or "") / "описание.txt"
        if f.exists():
            return detect_brand(f.read_text("utf-8", errors="ignore")[:600])
    except Exception:
        pass
    return ""
