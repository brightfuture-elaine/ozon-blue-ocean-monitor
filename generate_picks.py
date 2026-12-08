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
RUB_TO_CNY = 0.075
LOGISTICS_CNY_PER_KG = 45
LOGISTICS_HANDLING_CNY = 6


def ozon_url(keyword_ru):
    return f"https://www.ozon.ru/search/?text={quote(keyword_ru, safe='')}&sorting=rating"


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
        "data_source": "每日监控数据自动生成；成本含采购中值、头程物流(45元/kg+6元)、平台佣金中值，均为估算",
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

        price_min = cny(metrics.get("price_min", 200))
        price_max = cny(metrics.get("price_max", 1200))
        avg_price = metrics.get("avg_price", 500)
        if score >= 10:
            priority = "S 级 · 优先验证"
        elif score >= 8:
            priority = "A 级 · 值得跟进"
        elif score >= 7:
            priority = "B 级 · 小批量测试"
        else:
            priority = "C 级 · 观察"

        sale_cny = cny(avg_price)
        purchase_cost = round((price_min + price_max) / 2, 1)
        logistics = logistics_cost_cny(intel.get("logistics_type", "轻小件"))
        commission = round(sale_cny * commission_rate(intel.get("commission", "10-12%")), 1)
        net_profit = round(sale_cny - purchase_cost - logistics - commission, 1)
        net_margin = round(net_profit / sale_cny * 100, 1) if sale_cny else 0.0

        if net_profit <= 0:
            profit = f"亏损（估算 {net_profit} 元）"
        elif net_margin >= 30:
            profit = f"高（净利 {net_margin}%）"
        elif net_margin >= 15:
            profit = f"中（净利 {net_margin}%）"
        else:
            profit = f"低（净利 {net_margin}%）"

        reasoning += f"；扣除采购/物流/佣金后估算净利 {net_profit} 元（{net_margin}%）。"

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
                "search_keyword": item.get("category", "").split("-")[-1],
                "search_url": "",
                "price_range_cny": f"¥{price_min}–{price_max}",
                "suggested_ozon_price": f"{int(avg_price)}₽",
                "suggested_ozon_price_cny": f"¥{cny(avg_price)}",
                "purchase_cost_cny": purchase_cost,
                "logistics_cost_cny": logistics,
                "commission_cny": commission,
                "net_profit_cny": net_profit,
                "net_margin": net_margin,
                "profit_estimate": profit,
                "suppliers_count": "需实地调研",
                "quality_tips": "优先轻小件；核对 EAC / 安全认证；控制头程重量后再决定备货量。",
                "backup_platform": "拼多多",
                "backup_search_url": "",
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
