import re
from functools import lru_cache


_OPERATORS = re.compile(r"\\[+!()&|,，\\]|&&|\|\||[+!()]")


@lru_cache(maxsize=2048)
def parse_keyword_field(field, plus_is_and=True):
    tokens = []
    literal = ""
    start = 0
    for match in _OPERATORS.finditer(field):
        literal += field[start:match.start()]
        operator = match.group()
        if operator.startswith("\\"):
            literal += operator[1:]
        elif operator == "+" and not plus_is_and:
            literal += operator
        else:
            if literal.strip():
                tokens.append(("text", literal.strip()))
            literal = ""
            tokens.append(("&&" if operator == "+" else operator, None))
        start = match.end()
    literal += field[start:]
    if literal.strip():
        tokens.append(("text", literal.strip()))

    index = 0

    def read(kind):
        nonlocal index
        if index == len(tokens) or tokens[index][0] != kind:
            return False
        index += 1
        return True

    def operand(depth):
        if depth > 48:
            raise ValueError
        negate = False
        while read("!"):
            negate = not negate
        if read("("):
            node = group("||", depth + 1)
            if not read(")"):
                raise ValueError
        elif read("text"):
            node = tokens[index - 1]
        else:
            raise ValueError
        if not negate:
            return node
        return node[1] if node[0] == "!" else ("!", node)

    def group(kind, depth):
        def next_node():
            return group("&&", depth) if kind == "||" else operand(depth)

        children = [next_node()]
        while read(kind):
            children.append(next_node())
        return children[0] if len(children) == 1 else (kind, tuple(children))

    try:
        root = group("||", 0)
    except ValueError:
        return None
    return root if index == len(tokens) else None


def _matches(node, text):
    kind, value = node
    if kind == "text":
        return value.lower() in text
    if kind == "!":
        return not _matches(value, text)
    if kind == "&&":
        return all(_matches(child, text) for child in value)
    return any(_matches(child, text) for child in value)


def validate_keyword_fields(*lists, plus_is_and=True):
    if any(parse_keyword_field(field, plus_is_and) is None for fields in lists for field in fields):
        raise ValueError("social_monitor_keyword_rule_invalid")


def match_keyword_lists(text, whitelist, blacklist, *, plus_is_and=True):
    """返回是否通过、命中的白名单字段和命中的黑名单字段。"""
    text = str(text or "").lower()
    allow_exists = False
    allowed = []
    blocked = []
    for fields, positive in ((whitelist, True), (blacklist, False)):
        for field in fields:
            root = parse_keyword_field(field, plus_is_and)
            if root is None:
                return False, [], []
            negated = root[0] == "!"
            is_allow = positive != negated
            allow_exists = allow_exists or is_allow
            if _matches(root[1] if negated else root, text):
                (allowed if is_allow else blocked).append(field)
    return not blocked and (bool(allowed) or not allow_exists), allowed if not blocked else [], blocked


def positive_keyword_terms(field):
    def visit(node, positive):
        kind, value = node
        if kind == "text":
            return [value] if positive else []
        if kind == "!":
            return visit(value, not positive)
        return [term for child in value for term in visit(child, positive)]

    root = parse_keyword_field(field)
    return visit(root, root[0] != "!") if root else []
