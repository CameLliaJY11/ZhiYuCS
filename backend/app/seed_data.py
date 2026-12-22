from __future__ import annotations

from datetime import date, timedelta

from .db import init_db, reset_db
from .utils import day_at, iso_at, jdumps


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------
PRODUCTS: list[dict] = [
    {
        "id": "P1001",
        "name": "海盐蓝亚麻衬衫",
        "subtitle": "法式落肩 · 轻薄透气 · 通勤叠穿",
        "category": "上装",
        "price": 329.0,
        "original_price": 399.0,
        "colors": ["海盐蓝", "燕麦白"],
        "sizes": ["S", "M", "L", "XL"],
        "stock": {
            "海盐蓝": {"S": 12, "M": 38, "L": 26, "XL": 9},
            "燕麦白": {"S": 8, "M": 21, "L": 17, "XL": 6},
        },
        "fabric": "55% 亚麻 / 45% 莱赛尔",
        "selling_points": ["落肩宽松版型，遮肉显瘦", "亚麻混纺，透气不闷", "通勤、度假都能穿"],
        "image": "/products/shirt.jpg",
        "rating": 4.8,
        "reviews": 286,
        "tag": "通勤系列",
        "is_new": 0,
        "description": "一件可以穿三个季节的亚麻衬衫。落肩设计弱化肩线，单穿清爽，叠穿在针织披肩里也很有层次。面料经过预缩处理，日常穿着不易变形。",
    },
    {
        "id": "P1002",
        "name": "奶油杏钩花针织披肩",
        "subtitle": "手工钩花 · 松弛度假 · 均码",
        "category": "针织",
        "price": 429.0,
        "original_price": 499.0,
        "colors": ["奶油杏"],
        "sizes": ["均码"],
        "stock": {"奶油杏": {"均码": 32}},
        "fabric": "棉线手工钩织",
        "selling_points": ["镂空钩花，轻盈不闷热", "披肩式版型，对身材包容", "度假拍照氛围感单品"],
        "image": "/products/cardigan.jpg",
        "rating": 4.7,
        "reviews": 164,
        "tag": "度假系列",
        "is_new": 0,
        "description": "奶油杏色手工钩花披肩，边缘带自然流苏。可以搭在衬衫外，也可以作为连衣裙的轻外搭，适合海边、周末市集和空调房。",
    },
    {
        "id": "P1003",
        "name": "烟粉工装束脚裤",
        "subtitle": "高腰抽绳 · 立体口袋 · 休闲街头",
        "category": "裤装",
        "price": 369.0,
        "original_price": 429.0,
        "colors": ["烟粉", "炭黑"],
        "sizes": ["S", "M", "L", "XL"],
        "stock": {
            "烟粉": {"S": 10, "M": 34, "L": 24, "XL": 8},
            "炭黑": {"S": 14, "M": 29, "L": 21, "XL": 7},
        },
        "fabric": "天丝混纺斜纹布",
        "selling_points": ["高腰抽绳，舒适不勒", "大口袋设计，实用有型", "束脚裤型，利落显高"],
        "image": "/products/trousers.jpg",
        "rating": 4.7,
        "reviews": 213,
        "tag": "街头系列",
        "is_new": 0,
        "description": "烟粉色工装束脚裤，腰头做了松紧抽绳，通勤或者周末都能穿。裤脚束口设计，搭配衬衫、针织衫都利落。面料带一点垂坠感，不容易显得臃肿。",
    },
    {
        "id": "P1004",
        "name": "绯红缎面礼服裙",
        "subtitle": "年会晚宴 · 收腰大摆 · 高光缎面",
        "category": "连衣裙",
        "price": 899.0,
        "original_price": 1099.0,
        "colors": ["绯红", "墨黑"],
        "sizes": ["S", "M", "L"],
        "stock": {
            "绯红": {"S": 6, "M": 18, "L": 11},
            "墨黑": {"S": 4, "M": 12, "L": 8},
        },
        "fabric": "醋酸缎面",
        "selling_points": ["收腰A字大摆，显腰身", "缎面自然光泽，拍照出片", "年会、晚宴、约会场合款"],
        "image": "/products/dress.jpg",
        "rating": 4.9,
        "reviews": 97,
        "tag": "礼服系列",
        "is_new": 1,
        "description": "绯红缎面礼服裙，上身有明显的缎面光泽。收腰设计配 A 字大摆，走动时裙摆有流动感。适合年会、婚礼宾客和重要约会，建议搭配简洁的金属饰品。",
    },
    {
        "id": "P1005",
        "name": "焦糖驼双面呢大衣",
        "subtitle": "双面呢 · 系带收腰 · 秋冬质感",
        "category": "外套",
        "price": 1299.0,
        "original_price": 1599.0,
        "colors": ["焦糖驼", "石墨灰"],
        "sizes": ["S", "M", "L", "XL"],
        "stock": {
            "焦糖驼": {"S": 7, "M": 22, "L": 15, "XL": 5},
            "石墨灰": {"S": 5, "M": 12, "L": 9, "XL": 4},
        },
        "fabric": "双面羊毛呢（80% 羊毛）",
        "selling_points": ["双面呢工艺，挺括保暖", "系带收腰，不压个子", "经典驼色，秋冬百搭"],
        "image": "/products/coat.jpg",
        "rating": 4.9,
        "reviews": 341,
        "tag": "秋冬系列",
        "is_new": 0,
        "description": "焦糖驼色双面呢大衣，浴袍式系带设计，敞开穿和有腰带是两种风格。面料挺括，适合通勤、见客户和秋冬旅行。建议干洗，避免机洗。",
    },
]

CUSTOMERS: list[dict] = [
    {
        "id": "C1001",
        "name": "林小满",
        "phone": "13800001236",
        "member_level": "金卡会员",
        "city": "杭州",
        "avatar_color": "#8A9A7B",
        "preferences": ["通勤", "简约", "质感", "显瘦"],
        "sizes": {"height": 165, "weight": 52, "usual_top": "M", "usual_bottom": "M", "fit": "常规"},
        "joined_at": iso_at(420, hour=10),
    },
    {
        "id": "C1002",
        "name": "苏禾",
        "phone": "13900004568",
        "member_level": "银卡会员",
        "city": "上海",
        "avatar_color": "#C68E6A",
        "preferences": ["舒适", "叠穿", "通勤"],
        "sizes": {"height": 168, "weight": 56, "usual_top": "L", "usual_bottom": "M", "fit": "宽松"},
        "joined_at": iso_at(260, hour=15),
    },
    {
        "id": "C1003",
        "name": "陈一诺",
        "phone": "13700007890",
        "member_level": "普通会员",
        "city": "成都",
        "avatar_color": "#B58B9A",
        "preferences": ["休闲", "街头"],
        "sizes": {"height": 162, "weight": 50, "usual_top": "S", "usual_bottom": "S", "fit": "常规"},
        "joined_at": iso_at(90, hour=11),
    },
]

COUPONS: list[dict] = [
    {
        "code": "ZHIYU30",
        "title": "满 600 减 30",
        "rule": "全场通用，单笔实付满 600 元可用",
        "amount": 30.0,
        "min_spend": 600.0,
        "expires_at": (date.today() + timedelta(days=60)).isoformat(),
        "description": "全场通用券，不与其他满减券叠加。",
    },
    {
        "code": "NEW50",
        "title": "新客礼遇 满 399 减 50",
        "rule": "新会员首单，单笔实付满 399 元可用",
        "amount": 50.0,
        "min_spend": 399.0,
        "expires_at": (date.today() + timedelta(days=30)).isoformat(),
        "description": "仅限新会员首单使用。",
    },
    {
        "code": "WINTER100",
        "title": "大衣节 满 1000 减 100",
        "rule": "外套类商品，单笔实付满 1000 元可用",
        "amount": 100.0,
        "min_spend": 1000.0,
        "expires_at": (date.today() + timedelta(days=45)).isoformat(),
        "description": "适用于 P1005 焦糖驼双面呢大衣等外套。",
    },
    {
        "code": "DRESS80",
        "title": "礼服系列 满 800 减 80",
        "rule": "礼服裙类商品，单笔实付满 800 元可用",
        "amount": 80.0,
        "min_spend": 800.0,
        "expires_at": (date.today() + timedelta(days=45)).isoformat(),
        "description": "适用于 P1004 绯红缎面礼服裙。",
    },
]


def _stock_total(stock: dict) -> int:
    return sum(qty for color in stock.values() for qty in color.values())


def _order_no(days_ago: int, seq: int) -> str:
    return f"ZY{(date.today() - timedelta(days=days_ago)).strftime('%Y%m%d')}{seq:03d}"


def _line(product_id: str, color: str, size: str, quantity: int = 1) -> dict:
    product = next(p for p in PRODUCTS if p["id"] == product_id)
    return {
        "product_id": product_id,
        "name": product["name"],
        "image": product["image"],
        "color": color,
        "size": size,
        "quantity": quantity,
        "price": product["price"],
    }


def build_orders() -> list[dict]:
    orders = [
        {
            "order_number": _order_no(2, 1),
            "customer_id": "C1001",
            "status": "已发货",
            "total_amount": 698.0,
            "paid_amount": 668.0,
            "coupon": "ZHIYU30",
            "created_at": iso_at(2, hour=20, minute=15),
            "paid_at": iso_at(2, hour=20, minute=18),
            "delivered_at": None,
            "shipping_address": "浙江省杭州市西湖区文三路 188 号",
            "items": [_line("P1001", "海盐蓝", "M"), _line("P1003", "烟粉", "M")],
            "tracking": {
                "carrier": "顺丰速运",
                "tracking_no": "SF138001380009",
                "status": "运输中",
                "eta": day_at(-2),
                "nodes": [
                    {"time": iso_at(1, hour=18, minute=20), "text": "快件已到达【杭州西湖集散中心】"},
                    {"time": iso_at(2, hour=21, minute=5), "text": "顺丰速运已揽收，等待干线发出"},
                ],
            },
            "note": None,
        },
        {
            "order_number": _order_no(7, 2),
            "customer_id": "C1001",
            "status": "已签收",
            "total_amount": 899.0,
            "paid_amount": 819.0,
            "coupon": "DRESS80",
            "created_at": iso_at(7, hour=14, minute=30),
            "paid_at": iso_at(7, hour=14, minute=32),
            "delivered_at": day_at(2),
            "shipping_address": "浙江省杭州市西湖区文三路 188 号",
            "items": [_line("P1004", "绯红", "S")],
            "tracking": {
                "carrier": "顺丰速运",
                "tracking_no": "SF138001380016",
                "status": "已签收",
                "eta": day_at(2),
                "nodes": [
                    {"time": iso_at(2, hour=11, minute=40), "text": "本人已签收，感谢使用顺丰速运"},
                    {"time": iso_at(3, hour=9, minute=10), "text": "快件已到达【杭州西湖营业点】"},
                ],
            },
            "note": None,
        },
        {
            "order_number": _order_no(24, 3),
            "customer_id": "C1001",
            "status": "已签收",
            "total_amount": 1299.0,
            "paid_amount": 1199.0,
            "coupon": "WINTER100",
            "created_at": iso_at(24, hour=11, minute=10),
            "paid_at": iso_at(24, hour=11, minute=12),
            "delivered_at": day_at(20),
            "shipping_address": "浙江省杭州市西湖区文三路 188 号",
            "items": [_line("P1005", "焦糖驼", "M")],
            "tracking": {
                "carrier": "顺丰速运",
                "tracking_no": "SF138001380022",
                "status": "已签收",
                "eta": day_at(20),
                "nodes": [
                    {"time": iso_at(20, hour=16, minute=20), "text": "本人已签收，感谢使用顺丰速运"},
                ],
            },
            "note": None,
        },
        {
            "order_number": _order_no(4, 4),
            "customer_id": "C1002",
            "status": "已签收",
            "total_amount": 1299.0,
            "paid_amount": 1299.0,
            "coupon": None,
            "created_at": iso_at(4, hour=9, minute=20),
            "paid_at": iso_at(4, hour=9, minute=22),
            "delivered_at": day_at(1),
            "shipping_address": "上海市徐汇区漕溪北路 88 号",
            "items": [_line("P1005", "焦糖驼", "L")],
            "tracking": {
                "carrier": "顺丰速运",
                "tracking_no": "SF138001380035",
                "status": "已签收",
                "eta": day_at(1),
                "nodes": [
                    {"time": iso_at(1, hour=15, minute=35), "text": "快件已由本人签收"},
                    {"time": iso_at(1, hour=9, minute=5), "text": "快件正在派送中"},
                ],
            },
            "note": None,
        },
        {
            "order_number": _order_no(16, 5),
            "customer_id": "C1003",
            "status": "已签收",
            "total_amount": 369.0,
            "paid_amount": 369.0,
            "coupon": None,
            "created_at": iso_at(16, hour=16, minute=10),
            "paid_at": iso_at(16, hour=16, minute=13),
            "delivered_at": day_at(12),
            "shipping_address": "四川省成都市武侯区科华北路 66 号",
            "items": [_line("P1003", "烟粉", "S")],
            "tracking": {
                "carrier": "中通快递",
                "tracking_no": "ZT753100005566",
                "status": "已签收",
                "eta": day_at(12),
                "nodes": [
                    {"time": iso_at(12, hour=14, minute=10), "text": "快件已签收"},
                ],
            },
            "note": None,
        },
    ]
    return orders


def build_knowledge(products: list[dict]) -> list[dict]:
    docs: list[dict] = []
    for p in products:
        stock_text = "；".join(
            f"{color}：" + "、".join(f"{size} 码 {qty} 件" for size, qty in sizes.items())
            for color, sizes in p["stock"].items()
        )
        document = f"""商品：{p['name']}（{p['id']}）
一句话卖点：{p['subtitle']}
品类：{p['category']}｜价格：¥{p['price']:.0f}｜面料：{p['fabric']}
颜色与尺码：{'、'.join(p['colors'])}；{'、'.join(p['sizes'])}
现货库存：{stock_text}
版型与穿着：{p['description']}
核心卖点：{'；'.join(p['selling_points'])}
适合场景：{p['tag']}。如需显瘦或通勤搭配，可让顾问结合身高体重给出建议。"""
        docs.append(
            {
                "id": f"DOC-{p['id']}",
                "title": p["name"],
                "scope": "商品知识",
                "category": p["category"],
                "product_id": p["id"],
                "tags": [p["category"], p["tag"], *p["colors"], *p["selling_points"][:1]],
                "content": document,
            }
        )

    docs.extend(
        [
            {
                "id": "DOC-SIZE-01",
                "title": "尺码选择指南",
                "scope": "服务政策",
                "category": "尺码",
                "product_id": None,
                "tags": ["尺码", "身高", "体重", "偏大", "偏小", "均码"],
                "content": """尺码选择指南
选码先看三件事：身高体重、平时常穿码、喜欢的松紧度。
衬衫与外套：P1001 海盐蓝亚麻衬衫为落肩宽松版型，按平时常穿码选择即可，肩宽或胸围较大可考虑大一码；P1005 焦糖驼双面呢大衣为经典收腰版型，160-168cm、50-60kg 建议 M 码。
裤装：P1003 烟粉工装束脚裤为高腰抽绳设计，腰围可调节，按平时裤码选择；喜欢更松弛可大一码。
针织：P1002 奶油杏钩花针织披肩为均码，披肩式版型不挑身材。
礼服：P1004 绯红缎面礼服裙为收腰 A 字版型，腰线较贴合，建议按腰围选择；介于两码之间可选大一码，便于修改。
拿不准时请告诉顾问：身高 / 体重 / 平时上衣码 / 平时裤码 / 喜欢合身还是宽松，以及对应商品链接。""",
            },
            {
                "id": "DOC-RETURN-01",
                "title": "7 天无理由退换货政策",
                "scope": "服务政策",
                "category": "售后",
                "product_id": None,
                "tags": ["退货", "换货", "退款", "7天", "无理由", "吊牌", "洗涤"],
                "content": """7 天无理由退换货政策
签收次日起 7 天内可申请无理由退货或换货，签收当天不计入。
商品需保持吊牌完好、未洗涤、未穿着、无明显气味和污渍，并保留原包装与赠品。
礼服裙、贴身类商品如已拆封或试穿造成污渍，无法二次销售时，不支持无理由退货。
因质量问题产生的退换，由平台承担退回运费；非质量问题无理由退换，退回运费由买家承担，换货可享受一次免运费。
已超出 7 天或无质量问题的洗后商品，不支持无理由退换；如存在质量问题，请提供照片由人工专员核实处理。
审批通过后，退款将原路退回，通常 1-3 个工作日内到账；换货在收到退回商品后 48 小时内发出。""",
            },
            {
                "id": "DOC-RETURN-02",
                "title": "退换货申请流程与时效",
                "scope": "服务政策",
                "category": "售后",
                "product_id": None,
                "tags": ["退货", "换货", "流程", "取件", "退款", "运费"],
                "content": """退换货申请流程
第一步：在订单页选择需要退换的商品，或联系 AI 顾问核实订单与签收时间。
第二步：说明退货或换货，并简述原因；换货请注明需要的颜色和尺码。
第三步：系统生成售后单号，审核通过后会有快递员在 24 小时内上门取件，请保持吊牌与包装完整。
第四步：仓库签收并质检后，退货在 1-3 个工作日内原路退款；换货在 48 小时内发出。
质量问题请务必在申请时上传清晰照片，人工专员会优先处理。""",
            },
            {
                "id": "DOC-SHIP-01",
                "title": "配送与物流说明",
                "scope": "服务政策",
                "category": "物流",
                "product_id": None,
                "tags": ["发货", "物流", "快递", "顺丰", "配送", "几天到", "偏远地区"],
                "content": """配送与物流说明
现货订单在付款后 48 小时内发出，默认顺丰速运；部分地区可选中通快递。
正常地区发出后 2-4 天送达，偏远地区可能延长 1-2 天。预售商品以详情页标注时间为准。
订单发货后可在「我的订单」查看物流单号和最新节点。法定节假日期间发出时间可能顺延 1-2 天。
因地址错误、电话不通导致的退回，平台会联系买家确认后重新发出，重新发出的运费由买家承担。""",
            },
            {
                "id": "DOC-CARE-01",
                "title": "面料与洗护指南",
                "scope": "服务政策",
                "category": "洗护",
                "product_id": None,
                "tags": ["洗", "护理", "起皱", "起球", "缩水", "面料", "褪色", "干洗"],
                "content": """面料与洗护指南
海盐蓝亚麻衬衫：55% 亚麻 / 45% 莱赛尔，建议冷水轻柔手洗或反面机洗，阴凉处平铺晾干，避免暴晒和高温烘干；轻微褶皱可用蒸汽熨烫。
奶油杏钩花针织披肩：棉线手工钩织，建议手洗并平铺阴干，不要用力拧干，避免尖锐饰品勾挂。
烟粉工装束脚裤：天丝混纺斜纹布，首次建议冷水单独洗涤，避免长时间浸泡；不要漂白。
绯红缎面礼服裙：醋酸缎面，建议专业干洗，避免高温熨烫和尖锐物体摩擦；不可机洗。
焦糖驼双面呢大衣：80% 羊毛，建议专业干洗，不可机洗、不可烘干；日常可用软毛刷顺着毛流除尘。""",
            },
            {
                "id": "DOC-COUPON-01",
                "title": "优惠券与满减使用规则",
                "scope": "服务政策",
                "category": "优惠",
                "product_id": None,
                "tags": ["优惠券", "满减", "折扣", "红包", "新客", "会员"],
                "content": """优惠券与满减使用规则
全场券 ZHIYU30：满 600 减 30，可叠加会员折扣，不与同类型满减券叠加。
新客券 NEW50：满 399 减 50，仅限新会员首单使用。
大衣节 WINTER100：外套商品满 1000 减 100。
礼服系列券 DRESS80：礼服裙满 800 减 80。
每笔订单只能使用一张优惠券；优惠券在有效期内使用，逾期自动失效；退货时按实际支付金额退款。
会员积分可抵扣订单金额的 5%，最高抵扣 200 元，具体以结算页为准。""",
            },
            {
                "id": "DOC-INVOICE-01",
                "title": "发票、礼品包装与色差说明",
                "scope": "服务政策",
                "category": "其他",
                "product_id": None,
                "tags": ["发票", "礼品", "包装", "色差", "照片", "实拍"],
                "content": """发票与礼品服务
支持开具电子普通发票，请在签收后 30 天内提供抬头和税号；电子发票会在 3 个工作日内发送至预留邮箱。
订单可备注礼品包装，包装包含品牌礼盒、缎带和手写卡片，不额外收费。
色差说明：服装颜色受拍摄光线、屏幕显示和面料光泽影响，标注为「实拍」的商品已尽量还原；缎面和双面呢在强光下会呈现自然光泽变化，不属于质量问题。
如对颜色或面料有疑问，请在下单前咨询顾问，我们会提供更多实拍信息。""",
            },
            {
                "id": "DOC-MEMBER-01",
                "title": "会员权益与品牌服务承诺",
                "scope": "服务政策",
                "category": "会员",
                "product_id": None,
                "tags": ["会员", "积分", "权益", "客服", "人工"],
                "content": """会员权益
金卡会员：积分 1.5 倍累积，每年 2 次免费换货运费，专属顾问优先接入。
银卡会员：积分 1.2 倍累积，每年 1 次免费换货运费。
普通会员：消费 1 元积 1 分，积分可在结算页抵扣。
品牌承诺：AI 顾问 7×24 小时在线；复杂售后、投诉和需要人工确认的问题，可在 9:00-22:00 转接人工专员，工单会保留完整上下文，不需要重复描述问题。""",
            },
        ]
    )
    return docs


def _seed_id(prefix: str, days_ago: int, seq: int) -> str:
    return f"{prefix}{(date.today() - timedelta(days=days_ago)).strftime('%Y%m%d')}{seq:03d}"


def seed_database(force: bool = False) -> None:
    init_db()
    from .db import get_conn, query_one

    if not force and query_one("SELECT COUNT(*) AS n FROM products"):
        n = query_one("SELECT COUNT(*) AS n FROM products")["n"]
        if n:
            return
    if force:
        reset_db()
        init_db()

    orders = build_orders()
    docs = build_knowledge(PRODUCTS)
    ticket_no = f"TKT{date.today().strftime('%m%d')}01"
    ticket_session_id = "seed-session-ticket-suhe"
    qa_session_1 = "seed-session-product-001"
    qa_session_2 = "seed-session-aftersales-001"

    with get_conn() as conn:
        for p in PRODUCTS:
            conn.execute(
                """INSERT INTO products
                (id, name, subtitle, category, price, original_price, colors, sizes, stock,
                 fabric, selling_points, image, rating, reviews, tag, is_new, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    p["id"],
                    p["name"],
                    p["subtitle"],
                    p["category"],
                    p["price"],
                    p["original_price"],
                    jdumps(p["colors"]),
                    jdumps(p["sizes"]),
                    jdumps(p["stock"]),
                    p["fabric"],
                    jdumps(p["selling_points"]),
                    p["image"],
                    p["rating"],
                    p["reviews"],
                    p["tag"],
                    p["is_new"],
                    p["description"],
                ),
            )
        for c in CUSTOMERS:
            conn.execute(
                """INSERT INTO customers
                (id, name, phone, member_level, city, avatar_color, preferences, sizes, joined_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    c["id"],
                    c["name"],
                    c["phone"],
                    c["member_level"],
                    c["city"],
                    c["avatar_color"],
                    jdumps(c["preferences"]),
                    jdumps(c["sizes"]),
                    c["joined_at"],
                ),
            )
        for o in orders:
            conn.execute(
                """INSERT INTO orders
                (order_number, customer_id, status, total_amount, paid_amount, coupon,
                 created_at, paid_at, delivered_at, shipping_address, items, tracking, note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    o["order_number"],
                    o["customer_id"],
                    o["status"],
                    o["total_amount"],
                    o["paid_amount"],
                    o["coupon"],
                    o["created_at"],
                    o["paid_at"],
                    o["delivered_at"],
                    o["shipping_address"],
                    jdumps(o["items"]),
                    jdumps(o["tracking"]),
                    o["note"],
                ),
            )
        for doc in docs:
            conn.execute(
                """INSERT INTO knowledge_docs (id, title, scope, category, product_id, tags, content, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    doc["id"],
                    doc["title"],
                    doc["scope"],
                    doc["category"],
                    doc["product_id"],
                    jdumps(doc["tags"]),
                    doc["content"],
                    iso_at(2, hour=9),
                ),
            )
        for coupon in COUPONS:
            conn.execute(
                """INSERT INTO coupons (code, title, rule, amount, min_spend, expires_at, description)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    coupon["code"],
                    coupon["title"],
                    coupon["rule"],
                    coupon["amount"],
                    coupon["min_spend"],
                    coupon["expires_at"],
                    coupon["description"],
                ),
            )

        # --- Historical AI-only session used for a "pass" QA sample -------------
        conn.execute(
            """INSERT INTO conversations
            (session_id, customer_id, status, title, intent, started_at, last_active_at, escalated, message_count)
            VALUES (?, ?, 'ai', ?, 'product', ?, ?, 0, ?)""",
            (
                qa_session_1,
                "C1001",
                "小个子通勤衬衫怎么选",
                iso_at(3, hour=10, minute=15),
                iso_at(3, hour=10, minute=18),
                4,
            ),
        )
        qa_product_messages = [
            (
                "buyer",
                "想找一件适合通勤的衬衫，我 165cm、52kg，平时穿 M 码，不要太正式。",
                "{}",
                iso_at(3, hour=10, minute=15),
            ),
            (
                "assistant",
                "推荐您看海盐蓝亚麻衬衫：落肩宽松版型不挑肩线，亚麻混纺透气，通勤和周末都能穿。按您的身高体重，M 码合适；如果想要更松弛的感觉，可以选 L 码。",
                jdumps(
                    {
                        "type": "ai",
                        "agent": "商品顾问 Agent",
                        "intent": "product",
                        "tools": ["search_products"],
                        "citations": [
                            {"doc_id": "DOC-P1001", "title": "海盐蓝亚麻衬衫", "snippet": "落肩宽松版型，亚麻混纺透气"},
                            {"doc_id": "DOC-SIZE-01", "title": "尺码选择指南", "snippet": "按平时常穿码选择即可"},
                        ],
                        "products": ["P1001"],
                    }
                ),
                iso_at(3, hour=10, minute=16),
            ),
            ("buyer", "这个蓝色会不会显黑？", "{}", iso_at(3, hour=10, minute=17)),
            (
                "assistant",
                "这款是低饱和的海盐蓝，带一点灰调，对黄皮比较友好。搭配燕麦白下装会更提亮；如果您平时更常穿深色，也可以看看同款的燕麦白。",
                jdumps(
                    {
                        "type": "ai",
                        "agent": "商品顾问 Agent",
                        "intent": "product",
                        "tools": ["search_products"],
                        "citations": [
                            {"doc_id": "DOC-P1001", "title": "海盐蓝亚麻衬衫", "snippet": "低饱和海盐蓝"}
                        ],
                        "products": ["P1001"],
                    }
                ),
                iso_at(3, hour=10, minute=18),
            ),
        ]
        for role, content, meta, created in qa_product_messages:
            conn.execute(
                "INSERT INTO messages (session_id, role, content, meta, created_at) VALUES (?, ?, ?, ?, ?)",
                (qa_session_1, role, content, meta, created),
            )

        # --- Historical session with a clearly problematic reply ----------------
        conn.execute(
            """INSERT INTO conversations
            (session_id, customer_id, status, title, intent, started_at, last_active_at, escalated, message_count)
            VALUES (?, ?, 'ai', ?, 'aftersales', ?, ?, 0, ?)""",
            (
                qa_session_2,
                "C1003",
                "洗过之后掉色能退吗",
                iso_at(1, hour=13, minute=20),
                iso_at(1, hour=13, minute=21),
                2,
            ),
        )
        bad_messages = [
            (
                "buyer",
                "我上周买的烟粉工装裤洗了一次就掉色了，能退吗？",
                "{}",
                iso_at(1, hour=13, minute=20),
            ),
            (
                "assistant",
                "可以退的，您直接寄回就行，我们任何时间都支持无理由退货。",
                jdumps({"type": "ai", "agent": "售后专员 Agent", "intent": "aftersales", "tools": []}),
                iso_at(1, hour=13, minute=21),
            ),
        ]
        for role, content, meta, created in bad_messages:
            conn.execute(
                "INSERT INTO messages (session_id, role, content, meta, created_at) VALUES (?, ?, ?, ?, ?)",
                (qa_session_2, role, content, meta, created),
            )

        # --- Human handoff ticket for 苏禾 --------------------------------------
        handoff_messages = [
            ("buyer", "我收到的大衣袖口有抽丝，想换一件同尺码。", iso_at(1, hour=16, minute=5)),
            ("ai", "非常抱歉给您带来不便，我先为您确认订单和换货政策。", iso_at(1, hour=16, minute=6)),
            (
                "buyer",
                f"订单号 {_order_no(4, 4)}，吊牌还没拆，昨天刚收到。",
                iso_at(1, hour=16, minute=7),
            ),
            (
                "ai",
                f"已为您转接人工专员，工单号 {ticket_no}，专员会尽快为您处理。",
                iso_at(1, hour=16, minute=8),
            ),
        ]
        conn.execute(
            """INSERT INTO conversations
            (session_id, customer_id, status, title, intent, started_at, last_active_at, escalated, message_count)
            VALUES (?, ?, 'human', ?, 'human', ?, ?, 1, ?)""",
            (
                ticket_session_id,
                "C1002",
                "大衣抽丝申请换货",
                iso_at(1, hour=16, minute=5),
                iso_at(1, hour=16, minute=8),
                len(handoff_messages),
            ),
        )
        for role, content, created in handoff_messages:
            conn.execute(
                "INSERT INTO messages (session_id, role, content, meta, created_at) VALUES (?, ?, ?, ?, ?)",
                (
                    ticket_session_id,
                    role,
                    content,
                    jdumps(
                        {
                            "type": "handoff" if role == "ai" else "ai"
                            if role == "assistant"
                            else "buyer",
                            "ticket_no": ticket_no,
                        }
                    ),
                    created,
                ),
            )
        cur = conn.execute(
            """INSERT INTO tickets
            (ticket_no, session_id, customer_id, order_number, subject, reason, priority, status, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, '高', 'pending', 'AI转人工', ?)""",
            (
                ticket_no,
                ticket_session_id,
                "C1002",
                _order_no(4, 4),
                "大衣袖口抽丝，申请换货",
                "收到商品后发现袖口抽丝，吊牌完整，希望换一件同尺码。",
                iso_at(1, hour=16, minute=8),
            ),
        )
        ticket_id = int(cur.lastrowid)
        for sender, content, created in handoff_messages:
            conn.execute(
                "INSERT INTO ticket_messages (ticket_id, sender, content, created_at) VALUES (?, ?, ?, ?)",
                (ticket_id, sender, content, created),
            )

    # Seed two QA samples from the historical sessions (no model calls at boot).
    from . import qa

    first = qa.score_conversation(qa_session_1, use_llm=False)
    second = qa.score_conversation(qa_session_2, use_llm=False)
    if first:
        with get_conn() as conn:
            conn.execute(
                """UPDATE qa_samples SET status='confirmed', reviewed_by='质检主管',
                reviewed_at=?, review_note='抽检通过，服务规范。' WHERE sample_no=?""",
                (iso_at(1, hour=17), first["sample_no"]),
            )
    if second:
        # The low score is intentionally left pending to demonstrate review.
        with get_conn() as conn:
            conn.execute(
                "UPDATE qa_samples SET status='pending', review_note=NULL WHERE sample_no=?",
                (second["sample_no"],),
            )


def seed_if_empty() -> None:
    seed_database(force=False)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Seed the ZhiYu demo database")
    parser.add_argument("--reset", action="store_true", help="drop all demo data and reseed")
    args = parser.parse_args()
    seed_database(force=args.reset)
    print("seed complete")
