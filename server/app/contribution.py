"""Conservative worked examples for a single daily order contribution model."""

from __future__ import annotations

import re

from .validation import _supported_numbers

_AMOUNT = r"([1-9][0-9]{0,5}|[一二三四五六七八九])个?(积分|元|金币)"
_ORDER = r"每(?:一)?笔(?:已)?完成(?:的)?订单"
_RULES = {
    "price": re.compile(_ORDER + r"(?:收取|收入|获得)" + _AMOUNT),
    "cost": re.compile(_ORDER + r"(?:消耗|成本为)" + _AMOUNT + r"[，,。]取消(?:的)?订单(?:没有|无)收支"),
    "fixed": re.compile(r"当天(?:还)?需支付" + _AMOUNT + r"的固定费用"),
    "absent": re.compile(r"记录中?(?:没有给出|未提供|未给出)当天接单量(?:或|和)取消量"),
}


def _terms(points, *, citations=False):
    if not isinstance(points, list) or len(points) not in ((3, 4) if citations else (4,)):
        return None
    ids, sources, units, amounts = set(), set(), set(), {}
    for point in points:
        if not isinstance(point, dict) or any(
            not isinstance(point.get(k), str) or not point[k].strip()
            for k in (("source_name", "quote") if citations else ("pid", "source_name", "quote"))
        ):
            return None
        if not citations:
            ids.add(point["pid"].strip())
        sources.add(point["source_name"])
        quote = point["quote"]
        if len(quote) > 200:
            return None
        clean = quote.strip().removesuffix("。")
        for key, rule in _RULES.items():
            match = rule.fullmatch(clean)
            if not match:
                continue
            if key in amounts:
                return None
            if key != "absent":
                raw = match[1]
                value = int(raw) if raw.isascii() else "零一二三四五六七八九".index(raw)
                if value not in _supported_numbers(quote):
                    return None
                amounts[key] = value
                units.add(match[2])
            break
        else:
            return None
    if ((not citations and len(ids) != len(points)) or len(sources) != 1 or len(units) != 1 or len(amounts) != 3
            or len({p.get("material_id") for p in points}) > 1):
        return None
    return amounts["price"], amounts["cost"], amounts["fixed"], units.pop()


_INVERSE = re.compile(
    r"(?:净(?:贡献|收益|收入|利润)|单位贡献|边际贡献|每笔贡献)"
    r"(?:\s*[,，]?\s*(?:然后|接着|再|并)?(?:将其|用它|用这个数)?)\s*"
    r"(?:除以|÷|/)\s*(?:当天的?|总)?固定(?:费(?:用)?|成本|支出)"
    r"|\b(?:margin|contribution)(?: per (?:completed )?(?:unit|order))?\s*"
    r"(?:(?:[, ]*(?:then )?divid(?:e|ed|ing) (?:it )?)?by|[/÷])\s*(?:the )?(?:daily )?fixed (?:cost|fee)s?\b",
    re.I,
)
_CORRECTION = re.compile(
    r"切勿|不应|不要|别用|不可|不能|错误|避免|不是|并非|误以为|反例|不正确|不对|[?？]"
    r"|\b(?:not|never|avoid|incorrect|mistake|wrong|instead of)\b", re.I,
)


def reversed_contribution(text: str) -> bool:
    """Detect a reversed divisor for minimum volume, never an unrelated cost ratio."""
    for sentence in re.split(r"[。；;!\n.]", text):
        if _CORRECTION.search(sentence):
            continue
        if (re.search(r"收支|盈亏|保本|不亏|覆盖(?:全部|固定)?(?:费用|成本)|订单量|订单数|笔数|多少笔|几笔"
                      r"|\bbreak[ -]?even\b|cover (?:the )?(?:fixed )?costs?|how many orders", sentence, re.I)
                and _INVERSE.search(sentence)):
            return True
    return False


def worked_contribution(points: list[dict], english: bool) -> dict | None:
    """Compute a conditional threshold only. Observed volume is explicitly unknown."""
    terms = _terms(points)
    if not terms:
        return None
    price, cost, fixed, unit = terms
    net = price - cost
    if net <= 0:
        return None
    count, remainder = divmod(fixed, net)
    difference = f"{price} − {cost} = {net}"
    division = f"{fixed} ÷ {net} = {count}"
    if english:
        def amount(value):
            label = {"积分": "point", "元": "yuan", "金币": "gold coin"}[unit]
            return f"{value} {label}" + ("s" if value != 1 and unit != "元" else "")

        start = (f"Each completed order brings in {amount(price)} and costs {amount(cost)}. "
                 f"Cancelled orders have no income or cost.\n{difference}\n"
                 f"Each completed order contributes {amount(net)} toward the daily fixed cost.")
        rule = f"Divide the daily fixed cost of {amount(fixed)} by the contribution per completed order."
        result = (f"{rule} Round up to the next whole order. The division has a remainder, "
                  "so the minimum count that covers costs yields a surplus. Exact break-even is impossible."
                  if remainder else
                  f"{rule}\n{division}\nCompleting exactly {count} "
                  f"{'order' if count == 1 else 'orders'} would cover costs with no profit. "
                  "Fewer completions mean a loss. More mean a profit.")
        limit = ("The record gives neither orders received nor cancellations for the day. "
                 "The actual completion count and the day's profit or loss are unknown.")
        summary = ("Divide fixed cost by contribution per completed order and round up if needed. "
                   "Compare actual completions with this threshold before judging the day's result.")
    else:
        start = (f"每笔完成订单收取{price}{unit}、消耗{cost}{unit}。取消订单没有收支。\n{difference}\n"
                 f"每笔完成订单可贡献{net}{unit}，用于抵扣当天的固定费用。")
        rule = f"用当天的固定费用{fixed}{unit}除以每笔完成订单的净贡献。"
        result = (f"{rule}除不尽时，向上取整才是覆盖成本所需的最少完成笔数。"
                  "这里有余数，因此达到这个笔数就有盈余，无法做到收支恰好相等。"
                  if remainder else
                  f"{rule}\n{division}\n如果完成{count}笔订单，收支恰好相抵，没有利润。"
                  "完成笔数低于这个门槛就会亏损，高于这个门槛才有盈余。")
        limit = ("记录中没有给出当天的接单量和取消量，无法确定实际完成了多少笔订单，"
                 "也无法确定当天的实际盈亏。")
        summary = ("固定费用除以每笔完成订单的净贡献，若有余数就向上取整，得到覆盖成本的最低完成笔数。"
                   "判断实际盈亏还需要当天的完成量。")
    ids = [p["pid"] for p in points]
    return {"steps": [{"text": s, "point_ids": ids.copy()} for s in (start, result, limit)],
            "summary_md": summary}
