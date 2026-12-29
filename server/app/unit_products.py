"""Verify a labeled count times a unit rate without erasing arbitrary prose."""

import re

# Both operand labels and the result unit must agree. Keep the original
# learner-facing sentence unchanged; numeric validation sees the equation.
_PRODUCT = re.compile(
    r"(?<![\w.,%:/+*×−-])(?P<count>\d{1,9}) (?P<paid>paid )?(?P<items>[a-z]{3,26})"
    r" +(?:×|\*|times) +(?P<rate>\d{1,9}(?:\.\d{1,4})?) (?P<currency>credits?|dollars?|euros?|points?)"
    r" per (?P<unit>[a-z]{2,24})(?: *= *|,? (?:which )?equals )"
    r"(?P<total>\d{1,16}(?:\.\d{1,4})?) (?P<result>credits?|dollars?|euros?|points?)"
    r"(?=$|[。.,;)!]| +(?:in total|of revenue|in revenue)\b)"
)


def unit_products(text: str, facts: list[str]) -> str:
    """Normalize only exact, same-scope products backed by explicit counts and rates."""
    def replace(m: re.Match) -> str:
        if (m['result'].rstrip('s') != m['currency'].rstrip('s')
                or m['items'] not in {m['unit'], m['unit']+'s', m['unit']+'es'}
                or m.string[:m.start()].rstrip().endswith(tuple('+-−*/×÷^'))
                or re.search(r"\b(?:unless|not|hypothetical|if|assum\w*|mistake|wrong|suppose)\b", text)):
            return m[0]
        rate = re.escape(m['rate'] + " " + m['currency'] + " per " + m['unit'])
        count = re.escape(m['count'] + " " + m['items'])
        affected = [s for s in facts if re.search(r"(?<![\w.−-])" + count + r"\b", s)]
        rates = [s for s in facts if re.search(r"(?<![\w.−-])" + rate + r"\b", s)]
        if len(affected) != 1 or len(rates) != 1:
            return m[0]
        if re.search(r"\b(?:not|unpaid|if|unless|estimate\w*|about|approximately|at most|at least|up to|except|formerly)\b",
                     affected[0] + " " + rates[0]):
            return m[0]
        if m["paid"] and not re.search(count + r" (?:were |are )?paid\b", affected[0]):
            return m[0]
        return f"|{m['count']} * {m['rate']} = {m['total']}|"
    return _PRODUCT.sub(replace, text)
