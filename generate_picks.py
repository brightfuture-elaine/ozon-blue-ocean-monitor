#!/usr/bin/env python3
"""从当天 dashboard/data.json 自动生成选品日报，避免「选品日报 / 货源匹配」Tab 停留在旧日期。"""

import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

PROJECT_ROOT = Path(__file__).parent
DATA_FILE = PROJECT_ROOT / "dashboard" / "data.json"
OUTPUT_FILES = [
    PROJECT_ROOT / "dashboard" / "daily-picks.json",
    PROJECT_ROOT / "daily-picks" / "latest-picks.json",
]
# 汇率：官方中间价 100 CNY ≈ 12488 RUB，即 1 RUB ≈ 0.0801 CNY
# 旧值 0.075 偏低约 7%，会把所有人民币金额算小
RUB_TO_CNY = 0.0801
LOGISTICS_CNY_PER_KG = 45
LOGISTICS_HANDLING_CNY = 6

PRICE_BENCHMARKS = {
    # 品类名为「智能」款，价格按智能/Wi-Fi 喂食器取，不再套用普通自动款 800–1500₽
    "宠物智能-猫喂食器": (2800, 4500, "https://applet.10100.com/article/127251631", "智能/Wi-Fi猫喂食器热销2800–4500₽，均价约3200₽"),
    "宠物智能-小型犬喂食器": (2800, 4500, "https://applet.10100.com/article/127251631", "智能/Wi-Fi宠物喂食器热销2800–4500₽，均价约3200₽"),
    "宠物智能-猫饮水机": (600, 1200, "https://m.10100.com/encyclopedia/explain/68092342", "Ozon：宠物用品600–1200₽动销率最高"),
    "宠物玩具-互动类": (600, 1200, "https://m.10100.com/encyclopedia/explain/68092342", "Ozon：宠物用品600–1200₽动销率最高"),
    "厨房工具-调料瓶/罐": (299, 599, "https://www.10100.com/encyclopedia/6/75554096", "Ozon Seller Analytics：玻璃调味瓶299–599₽转化率1.8倍"),
    "厨房工具-食物温度计": (800, 1500, "https://www.10100.com/encyclopedia/5/68075851", "Ozon选品指南：平台销量集中800–3000₽"),
    "家居智能-自动皂液器": (1200, 2500, "https://www.indexbox.io/store/russia-kw-soap-dispenser-840-market-analysis-forecast-size-trends-and-insights", "IndexBox：中国产自动皂液器1200–2500₽"),
    "车载配件-无线充电手机支架": (599, 899, "https://www.10100.com/encyclopedia/explain/66498875", "Ozon本土店TOP10手机支架客单价599–899₽"),
    "车载冬季-加热毯": (3500, 5000, "https://applet.10100.com/article/127251631", "10100：智能APP电热毯售价3500–5000₽"),
    "智能穿戴-健身手环": (1200, 2000, "https://m.10100.com/encyclopedia/explain/68092342", "Ozon 3C客单价中位数1850₽"),
}

# 俄文关键词 -> 1688 中文搜索词。用更精准的中文词，而不是简单 split("-")[-1]
# （否则会出现「互动类」「迷你套装」「加热毯」这种搜不出东西的词）
CN_KEYWORDS = {
    "умная кормушка для кошек": "智能自动喂食器 猫",
    "автоматическая кормушка для кошек": "智能自动喂食器 猫",
    "умная кормушка для маленьких собак": "智能自动喂食器 小型犬",
    "автокормушка для собак малых пород": "智能自动喂食器 小型犬",
    "поилка для кошек автоматическая": "猫咪饮水机 自动",
    "игрушка для кошек интерактивная": "猫玩具 互动",
    "держатель для туалета кошки": "猫砂盆 支架",
    "щетка для удаления шерсти": "宠物除毛刷",
    "органайзер для холодильника": "冰箱收纳盒",
    "контейнеры для специй": "调料瓶 调料罐",
    "полка складная для ванной": "浴室折叠置物架",
    "сушилка для посуды компактная": "迷你沥水架",
    "термометр для мяса электронный": "食物温度计 电子",
    "многофункциональная терка для овощей": "多功能切菜器",
    "дозатор для мыла автоматический": "自动皂液器",
    "держатель для телефона в авто с зарядкой": "车载手机支架 无线充电",
    "автоодеяло с подогревом": "车载加热毯",
    "ароматизатор для авто деревянный": "木质车载香薰",
    "органайзер для багажника авто": "汽车后备箱收纳箱",
    "чехол на руль ледяной": "冰丝方向盘套",
    "умный браслет фитнес": "智能手环 健身",
    "часы детские с GPS трекером": "儿童GPS手表",
    "кольцо умное для здоровья": "智能健康戒指",
    "садовые ножницы": "修枝剪 园艺剪刀",
    "набор инструментов для сада мини": "迷你园艺工具套装",
    "светильник для растений LED": "LED植物生长灯",
    "фонарь солнечный для сада": "太阳能庭院灯",
    "гамак портативный": "便携吊床",
    "магнитные блоки для детей": "儿童磁力片",
    "набор для каллиграфии": "书法套装",
    "набор научных экспериментов для детей": "儿童科学实验套装",
    "конструктор деревянный": "木质积木",
    "репеллент от комаров портативный": "驱蚊手环 便携驱蚊器",
    "веер USB портативный": "USB小风扇 便携",
    "солнцезащитная шапка рыбака": "防晒渔夫帽",
    "портативный обогреватель для рук": "暖手宝 便携",
    "перчатки с подогревом USB": "USB加热手套",
    "свеча ароматическая в подарке": "香薰蜡烛礼盒",
    "гирлянда новогодняя LED": "LED新年灯串",
    "чехол для телефона": "手机壳",
    "зимняя одежда для собак": "狗冬装",
    "наушники беспроводные": "无线耳机",
}

PURCHASE_COST_BENCHMARKS = {
    "宠物智能-猫喂食器": (105, 180, "https://applet.10100.com/article/127251631", "智能/Wi-Fi喂食器采购约105–180元（高端带摄像头款180元）"),
    "宠物智能-小型犬喂食器": (105, 180, "https://applet.10100.com/article/127251631", "智能/Wi-Fi喂食器采购约105–180元（高端带摄像头款180元）"),
    "宠物智能-猫饮水机": (40, 60, "https://applet.10100.com/article/127251631", "宠物小家电成本区间估算"),
    "宠物玩具-互动类": (10, 20, "https://applet.10100.com/article/127251631", "宠物护理小物成本10–20元"),
    "厨房工具-调料瓶/罐": (10, 20, "https://www.10100.com/encyclopedia/6/75554096", "玻璃调味瓶套装成本估算"),
    "厨房工具-食物温度计": (15, 30, "https://www.10100.com/encyclopedia/5/68075851", "电子小件成本估算"),
    "家居智能-自动皂液器": (20, 40, "https://yiwugo.com/product/detail/987151241.html", "ABS感应皂液器成本估算"),
    "车载配件-无线充电手机支架": (15, 15, "https://mp.weixin.qq.com/s?__biz=MzYzMjAwMTc5OQ==&mid=2247484085&idx=4", "车载手机支架采购约15元"),
    "车载冬季-加热毯": (40, 60, "https://applet.10100.com/article/127251631", "智能电热毯成本40–60元"),
    "智能穿戴-健身手环": (40, 80, "https://m.10100.com/encyclopedia/explain/68092342", "智能手环成本估算"),
}


def ozon_url(keyword_ru):
    return f"https://www.ozon.ru/search/?text={quote(keyword_ru, safe='')}&sorting=rating"


def g1688_url(keyword_cn):
    """1688 搜索页用 GBK 编码；UTF-8 会被当成乱码"""
    encoded = quote(keyword_cn, encoding="gbk", safe="")
    return (f"https://s.1688.com/selloffer/offer_search.htm?keywords={encoded}"
            "&n=y&netType=1%2C11&sortType=va_rmdank_desc")


def pdd_url(keyword_cn):
    """拼多多搜索页用 UTF-8 编码"""
    encoded = quote(keyword_cn, encoding="utf-8", safe="")
    return f"https://mobile.yangkeduo.com/search_result.html?search_key={encoded}"


def sourcing_keyword(item):
    """按俄文关键词映射到精准中文搜索词，映射不到再退回中文品类名"""
    kw_ru = item.get("keyword_ru", "")
    if kw_ru in CN_KEYWORDS:
        return CN_KEYWORDS[kw_ru]
    # 兜底：用中文品类名去掉「（红海对照）」等括号备注
    category = item.get("category", "")
    return category.split("-")[-1].split("（")[0].strip()


def cny(value):
    return int(round(float(value) * RUB_TO_CNY))


def commission_rate(text):
    parts = [p.strip() for p in str(text).replace("%", "").replace("—", "-").split("-") if p.strip()]
    values = []
    for part in parts:
        try:
            values.append(float(part))
        except ValueError:
            continue
    return sum(values) / len(values) / 100 if values else 0.10


def logistics_cost_cny(logistics_type):
    text = str(logistics_type)
    weight = 0.3 if "轻小件" in text else (1.0 if "中等" in text else 1.5)
    return round(weight * LOGISTICS_CNY_PER_KG + LOGISTICS_HANDLING_CNY, 1)


def season_info(now):
    month = now.month
    if month in (12, 1, 2):
        return "冬季旺季", "春季换季"
    if month in (3, 4, 5):
        return "春季", "夏季"
    if month in (6, 7, 8):
        return "夏季", "秋季换季"
    return "秋季", "冬季旺季"


def build_picks(data, now):
    ranking = data.get("ranking", [])
    summary = data.get("summary", {})
    current_season, next_season = season_info(now)

    output = {
        "date": now.strftime("%Y-%m-%d"),
        "updated": now.isoformat(timespec="seconds"),
        "data_source": "建议价取公开Ozon热销价格带中位数(汇率1₽≈0.0801元)；成本含采购中值、头程物流(45元/kg+6元)、平台佣金中值，均为估算",
        "market_context": {
            "ozon_overview": (
                f"监控 {summary.get('total_categories', len(ranking))} 个品类，"
                f"均分 {summary.get('avg_score', 0)}，"
                f"强烈推荐 {summary.get('strong_recommend', 0)} 个"
            ),
            "current_season": current_season,
            "next_season": f"下一步：{next_season}备货",
        },
        "market_trends": [
            {
                "topic": "今日蓝海榜（自动生成）",
                "source": f"dashboard/data.json · {now.strftime('%Y-%m-%d')}",
                "url": "",
                "data_points": [
                    {"item": r["category"], "growth": f"{r['total_score']} 分"}
                    for r in ranking[:5]
                ],
                "insight": (
                    f"按 7 维评分排序，{summary.get('strong_recommend', 0)} 个品类达到强烈推荐线；"
                    f"评分仅代表公开数据推理，决策前请复核实际竞争情况。"
                ),
            }
        ],
        "picks": [],
        "red_ocean_warning": [],
        "action_items": [],
        "upcoming_alerts": [
            {"date": f"{now.month}月", "event": "当月重点品类：监控评分变化与评论增速"},
            {"date": "下月", "event": f"{next_season}窗口：提前 4-6 周确认货源与认证"},
        ],
    }

    for idx, item in enumerate(ranking, start=1):
        score = item.get("total_score", 0)
        metrics = item.get("metrics", {})
        intel = item.get("market_intel", {})
        dims = item.get("dimensions", {})
        tags = item.get("tags", [])
        keyword_ru = item.get("keyword_ru", "")

        detail_bits = []
        for key in ("avg_reviews_detail", "seller_count_detail", "ozon_self_detail", "price_concentration_detail"):
            if dims.get(key):
                detail_bits.append(dims[key])
        reasoning = (
            f"蓝海评分 {score} 分；" + "；".join(detail_bits[:3])
            + f"；价格集中度 {metrics.get('price_concentration', 0)}；"
            + f"低评分占比 {metrics.get('low_rating_ratio', 0) * 100:.0f}%。"
        )

        bench = PRICE_BENCHMARKS.get(item.get("category", ""))
        if bench:
            rub_low, rub_high, bench_url, bench_note = bench
            price_min = cny(rub_low)
            price_max = cny(rub_high)
            avg_price = (rub_low + rub_high) / 2
            hot_range = f"{rub_low}–{rub_high}₽"
            price_basis = "公开热销价格带"
            price_note = bench_note
            price_source_url = bench_url
        else:
            rub_low = metrics.get("price_min", 200)
            rub_high = metrics.get("price_max", 1200)
            price_min = cny(rub_low)
            price_max = cny(rub_high)
            avg_price = metrics.get("avg_price", 500)
            hot_range = "未覆盖"
            price_basis = "品类模板估算"
            price_note = "无公开热销价格带数据，使用品类模板"
            price_source_url = ""
        if score >= 10:
            priority = "S 级 · 优先验证"
        elif score >= 8:
            priority = "A 级 · 值得跟进"
        elif score >= 7:
            priority = "B 级 · 小批量测试"
        else:
            priority = "C 级 · 观察"

        sale_cny = cny(avg_price)
        source_kw = sourcing_keyword(item)
        source_url = g1688_url(source_kw)
        backup_url = pdd_url(source_kw)
        cost_bench = PURCHASE_COST_BENCHMARKS.get(item.get("category", ""))
        if cost_bench:
            purchase_cost = round((cost_bench[0] + cost_bench[1]) / 2, 1)
            purchase_basis = cost_bench[3]
            purchase_source = cost_bench[2]
        else:
            purchase_cost = None
            purchase_basis = "无公开成本数据，需自行填写采购价"
            purchase_source = ""

        logistics = logistics_cost_cny(intel.get("logistics_type", "轻小件"))
        commission = round(sale_cny * commission_rate(intel.get("commission", "10-12%")), 1)
        net_profit = None if purchase_cost is None else round(sale_cny - purchase_cost - logistics - commission, 1)
        net_margin = None if net_profit is None else (round(net_profit / sale_cny * 100, 1) if sale_cny else 0.0)

        if net_profit is None:
            profit = "待填采购价"
        elif net_profit <= 0:
            profit = f"亏损（估算 {net_profit} 元）"
        elif net_margin >= 30:
            profit = f"高（净利 {net_margin}%）"
        elif net_margin >= 15:
            profit = f"中（净利 {net_margin}%）"
        else:
            profit = f"低（净利 {net_margin}%）"

        reasoning += (
            f"；定价依据：{price_note}。"
            f"扣除采购/物流/佣金后估算净利 {net_profit} 元（{net_margin}%）。"
        )

        pick = {
            "rank": idx,
            "category": item.get("category", ""),
            "sub_category": " · ".join(tags[:4]),
            "keyword_ru": keyword_ru,
            "priority": priority,
            "reasoning": reasoning,
            "ozon_search_url": ozon_url(keyword_ru) if keyword_ru else "#",
            "market_data": {
                "sales_growth": intel.get("sales_growth", "稳定增长"),
                "season": intel.get("season", current_season),
                "competition_level": intel.get("competition_level", "mid"),
                "commission": intel.get("commission", "10-12%"),
                "logistics_type": intel.get("logistics_type", "轻小件"),
            },
            "sourcing": {
                "platform": "1688",
                "hot_price_range_rub": hot_range,
                "price_basis": price_basis,
                "price_source_url": price_source_url,
                "search_keyword": source_kw,
                "search_url": source_url,
                "price_range_cny": f"¥{price_min}–{price_max}",
                "suggested_ozon_price": f"{int(avg_price)}₽",
                "suggested_ozon_price_cny": f"¥{cny(avg_price)}",
                "purchase_cost_cny": purchase_cost,
                "purchase_cost_basis": purchase_basis,
                "purchase_cost_source": purchase_source,
                "logistics_cost_cny": logistics,
                "commission_cny": commission,
                "net_profit_cny": net_profit,
                "net_margin": net_margin,
                "profit_estimate": profit,
                "suppliers_count": "需实地调研",
                "quality_tips": "优先轻小件；核对 EAC / 安全认证；控制头程重量后再决定备货量。",
                "backup_platform": "拼多多",
                "backup_search_url": backup_url,
            },
        }
        output["picks"].append(pick)

        if score < 5:
            output["red_ocean_warning"].append({
                "category": item.get("category", ""),
                "keyword_ru": keyword_ru,
                "reason": f"蓝海评分仅 {score} 分，竞争或自营占比偏高",
                "verdict": "不推荐入场",
            })

        if idx <= 5 and score >= 7:
            output["action_items"].append({
                "priority": "high" if idx <= 3 else "mid",
                "action": f"验证「{item.get('category', '')}」：查 Ozon 前 20 名评论与价格带",
                "detail": f"参考采购价 ¥{price_min}–{price_max}，建议售价 {int(avg_price)}₽",
            })

    output["picks"] = output["picks"][:10]
    return output


def main():
    if not DATA_FILE.exists():
        raise SystemExit(f"未找到 {DATA_FILE}，请先运行 run.py")

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    if "ranking" not in data:
        raise SystemExit("dashboard/data.json 缺少 ranking 字段，请先运行 analyzer.py")

    result = build_picks(data, datetime.now())
    for path in OUTPUT_FILES:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"选品数据已生成: {path}")
    print(f"  日期: {result['date']}  推荐: {len(result['picks'])}  红海警告: {len(result['red_ocean_warning'])}")


if __name__ == "__main__":
    main()
