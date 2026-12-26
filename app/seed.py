"""嵐屋拉麵 Arashi Ramen 範例種子資料（冪等設計，可重複執行不重複新增）."""

from app.models import (
    db,
    DiningTable,
    MenuCategory,
    MenuItem,
    OptionGroup,
    OptionChoice,
)


def _add_option_group(item: MenuItem, name: str, select_type: str, is_required: bool, sort_order: int, choices: list[tuple]):
    """choices: [(name, extra_price_twd, is_default), ...]"""
    group = OptionGroup(
        item=item,
        name=name,
        select_type=select_type,
        is_required=is_required,
        sort_order=sort_order,
    )
    db.session.add(group)
    for idx, (choice_name, extra_price, is_default) in enumerate(choices):
        db.session.add(
            OptionChoice(
                group=group,
                name=choice_name,
                extra_price_twd=extra_price,
                is_default=is_default,
                sort_order=idx,
            )
        )


def _attach_ramen_options(item: MenuItem, include_richness: bool = True, include_spice: bool = False, include_yuzu: bool = False):
    order = 0
    if include_richness:
        _add_option_group(
            item,
            "湯頭濃淡",
            "single",
            True,
            order,
            [("清淡", 0, False), ("標準", 0, True), ("濃厚", 0, False)],
        )
        order += 1

    if include_spice:
        _add_option_group(
            item,
            "辣度選擇",
            "single",
            True,
            order,
            [("微辣", 0, True), ("中辣", 0, False), ("大辣", 0, False), ("鬼辛特製", 15, False)],
        )
        order += 1

    if include_yuzu:
        _add_option_group(
            item,
            "柚子皮",
            "single",
            True,
            order,
            [("標準", 0, True), ("多一點", 0, False), ("不加", 0, False)],
        )
        order += 1

    _add_option_group(
        item,
        "麵條硬度",
        "single",
        True,
        order,
        [("偏軟", 0, False), ("適中", 0, True), ("偏硬", 0, False), ("超硬", 0, False)],
    )
    order += 1

    _add_option_group(
        item,
        "配料客製（可複選）",
        "multi",
        False,
        order,
        [
            ("去蔥花", 0, False),
            ("加蒜泥（免費）", 0, False),
            ("加半熟溏心蛋", 35, False),
            ("加炙燒叉燒 2 片", 65, False),
            ("加海苔 3 片", 20, False),
            ("加荀乾", 30, False),
        ],
    )
    order += 1

    _add_option_group(
        item,
        "加麵（替玉）",
        "single",
        True,
        order,
        [("不加麵", 0, True), ("替玉一份（細麵）", 40, False)],
    )


def seed_database() -> None:
    """建立預設桌號與日式拉麵居酒屋菜單（若已存在則略過）."""
    if DiningTable.query.count() == 0:
        tables = [
            ("01", "2 人桌 01", "一般席"),
            ("02", "2 人桌 02", "一般席"),
            ("03", "4 人桌 03", "一般席"),
            ("04", "4 人桌 04", "一般席"),
            ("05", "4 人桌 05", "窗邊席"),
            ("06", "4 人桌 06", "窗邊席"),
            ("07", "6 人桌 07", "包廂席"),
            ("08", "6 人桌 08", "包廂席"),
            ("B1", "吧台 B1", "職人吧台"),
            ("B2", "吧台 B2", "職人吧台"),
            ("B3", "吧台 B3", "職人吧台"),
            ("B4", "吧台 B4", "職人吧台"),
        ]
        for idx, (code, label, zone) in enumerate(tables):
            db.session.add(DiningTable(code=code, label=label, zone=zone, sort_order=idx))

    if MenuCategory.query.count() > 0:
        db.session.commit()
        return

    # === 1. 招牌拉麵 ===
    cat_ramen = MenuCategory(name="招牌拉麵", subtitle="Signature Ramen", sort_order=1)
    db.session.add(cat_ramen)

    tonkotsu = MenuItem(
        category=cat_ramen,
        name="嵐屋濃厚豚骨拉麵",
        name_en="Arashi Rich Tonkotsu",
        description="熬煮 16 小時九州豚骨高湯，搭配厚切炙燒梅花叉燒、半顆溏心蛋與手工細直麵。",
        price_twd=260,
        illustration_key="ramen_tonkotsu",
        tags="招牌,必點",
        sort_order=1,
    )
    db.session.add(tonkotsu)
    _attach_ramen_options(tonkotsu)

    black_garlic = MenuItem(
        category=cat_ramen,
        name="黑蒜焦香麻油拉麵",
        name_en="Black Garlic Mayu Ramen",
        description="低溫慢炸蒜油融入醇厚豚骨湯底，香氣層次厚實，老饕首選。",
        price_twd=280,
        illustration_key="ramen_black",
        tags="人氣,濃郁",
        sort_order=2,
    )
    db.session.add(black_garlic)
    _attach_ramen_options(black_garlic)

    spicy_miso = MenuItem(
        category=cat_ramen,
        name="赤味噌辛口拉麵",
        name_en="Spicy Red Miso Ramen",
        description="北海道赤味噌與自製焙煎辣椒醬調和，搭配脆口豆芽與炙燒豚五花。",
        price_twd=290,
        illustration_key="ramen_spicy",
        tags="微辣,暖胃",
        sort_order=3,
    )
    db.session.add(spicy_miso)
    _attach_ramen_options(spicy_miso, include_richness=True, include_spice=True)

    yuzu_shio = MenuItem(
        category=cat_ramen,
        name="柚子鹽味雞清湯拉麵",
        name_en="Yuzu Shio Chicken Ramen",
        description="金黃澄澈老母雞清湯，佐高知縣新鮮柚子皮與舒肥雞胸，清爽回甘。",
        price_twd=250,
        illustration_key="ramen_yuzu",
        tags="清爽,低負擔",
        sort_order=4,
    )
    db.session.add(yuzu_shio)
    _attach_ramen_options(yuzu_shio, include_richness=False, include_yuzu=True)

    # === 2. 季節限定 ===
    cat_special = MenuCategory(name="季節限定", subtitle="Seasonal Tsukemen", sort_order=2)
    db.session.add(cat_special)

    tsukemen = MenuItem(
        category=cat_special,
        name="濃厚魚介豚骨沾麵",
        name_en="Rich Gyokai Tsukemen",
        description="冰鎮 Q 彈粗全麥麵條，沾裹柴魚與豚骨雙重熬煮的超濃厚沾汁。",
        price_twd=300,
        illustration_key="tsukemen",
        tags="限定,職人推薦",
        sort_order=1,
    )
    db.session.add(tsukemen)
    _add_option_group(
        tsukemen, "麵量選擇", "single", True, 0,
        [("並盛 200g", 0, True), ("大盛 300g", 30, False), ("特盛 400g", 50, False)],
    )
    _add_option_group(
        tsukemen, "麵條溫度", "single", True, 1,
        [("冷麵（最 Q 彈）", 0, True), ("熱麵（あつもり）", 0, False)],
    )
    _add_option_group(
        tsukemen, "加料配菜（可複選）", "multi", False, 2,
        [("加半熟溏心蛋", 35, False), ("加炙燒叉燒 2 片", 65, False), ("去蔥花", 0, False)],
    )

    # === 3. 居酒屋一品料理 ===
    cat_izakaya = MenuCategory(name="居酒屋一品", subtitle="Izakaya Small Plates", sort_order=3)
    db.session.add(cat_izakaya)

    karaage = MenuItem(
        category=cat_izakaya,
        name="秘製酥脆唐揚雞",
        name_en="Crispy Chicken Karaage",
        description="生薑與醬油醃漬一晚的溫體去骨雞腿，現炸外酥內嫩多汁（5 塊）。",
        price_twd=130,
        illustration_key="karaage",
        tags="下酒,人氣",
        sort_order=1,
    )
    db.session.add(karaage)
    _add_option_group(
        karaage, "沾醬選擇", "single", True, 0,
        [("日式美乃滋", 0, True), ("椒鹽檸檬", 0, False), ("和風柚子醋", 0, False)],
    )

    gyoza = MenuItem(
        category=cat_izakaya,
        name="脆皮冰花煎餃（6 顆）",
        name_en="Crispy Winged Gyoza",
        description="每日手包高麗菜鮮豬肉餡，底層金黃冰花香脆。",
        price_twd=110,
        illustration_key="gyoza",
        tags="現點現煎",
        sort_order=2,
    )
    db.session.add(gyoza)
    _add_option_group(
        gyoza, "辣油沾醬", "single", True, 0,
        [("附自製辣油", 0, True), ("不附辣油", 0, False)],
    )

    tamago = MenuItem(
        category=cat_izakaya,
        name="炙燒明太子玉子燒",
        name_en="Aburi Mentaiko Tamagoyaki",
        description="層層捲煎的柴魚高湯厚蛋燒，擠上博多明太子炙燒出焦香。",
        price_twd=140,
        illustration_key="tamago",
        tags="招牌小菜",
        sort_order=3,
    )
    db.session.add(tamago)

    edamame = MenuItem(
        category=cat_izakaya,
        name="塩味毛豆",
        name_en="Salted Edamame",
        description="冰涼爽口的開胃毛豆，適合等待拉麵時先行享用。",
        price_twd=65,
        illustration_key="edamame",
        tags="開胃",
        sort_order=4,
    )
    db.session.add(edamame)
    _add_option_group(
        edamame, "調味", "single", True, 0,
        [("經典海鹽", 0, True), ("現磨黑胡椒", 0, False)],
    )

    # === 4. 飯食 ===
    cat_rice = MenuCategory(name="炙燒飯食", subtitle="Rice Bowls", sort_order=4)
    db.session.add(cat_rice)

    chashu_don = MenuItem(
        category=cat_rice,
        name="明太子炙燒叉燒飯",
        name_en="Aburi Chashu Mentaiko Don",
        description="直火炙燒叉燒丁淋上特製醬汁與明太子醬，搭配越光米與滿版蔥花。",
        price_twd=95,
        illustration_key="donburi",
        tags="配麵必點",
        sort_order=1,
    )
    db.session.add(chashu_don)
    _add_option_group(
        chashu_don, "飯量", "single", True, 0,
        [("標準碗", 0, True), ("大碗", 20, False)],
    )
    _add_option_group(
        chashu_don, "蔥花", "single", True, 1,
        [("標準", 0, True), ("去蔥", 0, False)],
    )

    # === 5. 飲品與酒水 ===
    cat_drink = MenuCategory(name="飲品酒水", subtitle="Drinks & Sake", sort_order=5)
    db.session.add(cat_drink)

    yuzu_soda = MenuItem(
        category=cat_drink,
        name="沖繩海鹽柚子氣泡飲",
        name_en="Okinawa Salt Yuzu Soda",
        description="酸甜柚子汁結合微鹹海鹽與沁涼氣泡，解膩首選。",
        price_twd=85,
        illustration_key="drink_soda",
        tags="無酒精,解膩",
        sort_order=1,
    )
    db.session.add(yuzu_soda)
    _add_option_group(
        yuzu_soda, "冰塊", "single", True, 0,
        [("正常冰", 0, True), ("少冰", 0, False), ("去冰", 0, False)],
    )

    sencha = MenuItem(
        category=cat_drink,
        name="靜岡無糖煎茶",
        name_en="Shizuoka Sencha Green Tea",
        description="茶香回甘不澀口，搭配濃厚豚骨拉麵恰到好處。",
        price_twd=55,
        illustration_key="drink_tea",
        tags="無糖",
        sort_order=2,
    )
    db.session.add(sencha)
    _add_option_group(
        sencha, "溫度", "single", True, 0,
        [("冰飲", 0, True), ("熱飲", 0, False)],
    )

    beer = MenuItem(
        category=cat_drink,
        name="Orion 生啤酒（380ml）",
        name_en="Orion Draft Beer",
        description="冰杯現拉，綿密細緻的啤酒泡沫。飲酒請勿開車。",
        price_twd=150,
        illustration_key="drink_beer",
        tags="含酒精",
        sort_order=3,
    )
    db.session.add(beer)

    umeshu = MenuItem(
        category=cat_drink,
        name="梅乃宿柚子酒（杯）",
        name_en="Umenoyado Yuzushu",
        description="日本奈良直送，濃郁天然柚子果香。飲酒請勿開車。",
        price_twd=180,
        illustration_key="drink_sake",
        tags="含酒精,人氣",
        sort_order=4,
    )
    db.session.add(umeshu)
    _add_option_group(
        umeshu, "飲用方式", "single", True, 0,
        [("加冰塊（On the Rocks）", 0, True), ("兌氣泡水", 20, False), ("純飲", 0, False)],
    )

    db.session.commit()
