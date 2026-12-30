"""Identify Filtered Stream rules that select the same posts."""

from __future__ import annotations

from functools import lru_cache
import re


TwitterFilteredRuleKey = tuple[str, str | tuple]
_TOKEN_PATTERN = re.compile(r'\s+|-\(|[()]|(?:[^\s()"]+|"(?:\\.|[^"\\])*")+|.', re.DOTALL)
_IMPLIED_BY_PREFIX = {
    "#": "has:hashtags",
    "$": "has:cashtags",
    "@": "has:mentions",
    "url:": "has:links",
    "to:": "is:reply",
    "in_reply_to_tweet_id:": "is:reply",
    "retweets_of:": "is:retweet",
    "retweets_of_tweet_id:": "is:retweet",
}
_IMPLIED_BY_TERM = {"has:images": "has:media", "has:video_link": "has:media"}
_MAX_DECISION_NODES = 4096
_MAX_DECISION_OPERATIONS = _MAX_DECISION_NODES * 4


class _DecisionLimitReached(Exception):
    pass


def _combine(operator: str, operands: list[TwitterFilteredRuleKey]) -> TwitterFilteredRuleKey:
    children = {
        child
        for operand in operands
        for child in (operand[1] if operand[0] == operator else (operand,))
    }
    if len(children) == 1:
        return next(iter(children))
    return operator, tuple(sorted(children))


class _RuleParser:
    def __init__(self, expression: str) -> None:
        tokens = (match.group() for match in _TOKEN_PATTERN.finditer(expression))
        self.tokens = iter(token for token in tokens if not token.isspace())
        self.current = next(self.tokens, None)

    def _advance(self) -> str | None:
        token = self.current
        self.current = next(self.tokens, None)
        return token

    def parse(self) -> TwitterFilteredRuleKey:
        rule = self._parse_or()
        if self.current is not None:
            raise ValueError
        return rule

    def _parse_or(self) -> TwitterFilteredRuleKey:
        operands = [self._parse_and()]
        while self.current == "OR":
            self._advance()
            operands.append(self._parse_and())
        return _combine("or", operands)

    def _parse_and(self) -> TwitterFilteredRuleKey:
        operands = [self._parse_term()]
        while self.current not in (None, ")", "OR"):
            operands.append(self._parse_term())
        return _combine("and", operands)

    def _parse_term(self) -> TwitterFilteredRuleKey:
        token = self._advance()
        if token == "-(":
            return self._parse_excluded_group()
        if token == "(":
            child = self._parse_or()
            if self._advance() != ")":
                raise ValueError
            return child
        if token in (None, ")", "OR", '"', "-"):
            raise ValueError
        if token.startswith("-"):
            return "not", ("term", token[1:].lower())
        return "term", token.lower()

    def _parse_excluded_group(self) -> TwitterFilteredRuleKey:
        # X does not specify Boolean evaluation for negated groups.
        depth = 1
        tokens = []
        while depth:
            token = self._advance()
            if token is None or token == '"':
                raise ValueError
            if token in ("(", "-("):
                depth += 1
            elif token == ")":
                depth -= 1
            tokens.append(token)
        return "excluded_group", tuple(tokens)


class _RuleDecisions:
    """Reduced, ordered Boolean decisions over the predicates in an X rule."""

    def __init__(self) -> None:
        self.nodes = [None, None]
        self.ids = {}
        self.results = {}

    def _node(self, term: tuple, when_false: int, when_true: int) -> int:
        if when_false == when_true:
            return when_true
        node = term, when_false, when_true
        node_id = self.ids.get(node)
        if node_id is None:
            if len(self.nodes) >= _MAX_DECISION_NODES:
                raise _DecisionLimitReached
            node_id = len(self.nodes)
            self.nodes.append(node)
            self.ids[node] = node_id
        return node_id

    def _apply(self, operator: str, left: int, right: int) -> int:
        if left == right:
            return left
        if left > right:
            left, right = right, left
        if left < 2:
            if (operator == "and" and left == 0) or (operator == "or" and left == 1):
                return left
            return right
        key = operator, left, right
        if key not in self.results:
            if len(self.results) >= _MAX_DECISION_OPERATIONS:
                raise _DecisionLimitReached
            left_term, left_false, left_true = self.nodes[left]
            right_term, right_false, right_true = self.nodes[right]
            term = min(left_term, right_term)
            if left_term != term:
                left_false = left_true = left
            if right_term != term:
                right_false = right_true = right
            when_false = self._apply(operator, left_false, right_false)
            when_true = self._apply(operator, left_true, right_true)
            self.results[key] = self._node(term, when_false, when_true)
        return self.results[key]

    def build(self, rule: TwitterFilteredRuleKey, negated: bool = False) -> int:
        operator, value = rule
        if operator == "not":
            return self.build(value, not negated)
        if operator in ("and", "or"):
            if negated:
                operator = "or" if operator == "and" else "and"
            result = int(operator == "and")
            for child in reversed(value):
                result = self._apply(operator, result, self.build(child, negated))
            return result
        result = self._node(rule, int(negated), int(not negated))
        if operator != "term":
            return result
        implied = _IMPLIED_BY_TERM.get(value) or next(
            (term for prefix, term in _IMPLIED_BY_PREFIX.items() if value.startswith(prefix)),
            None,
        )
        if not implied:
            return result
        implied_node = self._node(("term", implied), int(negated), int(not negated))
        return self._apply("or" if negated else "and", result, implied_node)

    def key(self, root: int) -> TwitterFilteredRuleKey:
        indices = {0: 0, 1: 1}
        reachable = []

        def visit(node_id: int) -> int:
            if node_id not in indices:
                term, when_false, when_true = self.nodes[node_id]
                children = visit(when_false), visit(when_true)
                indices[node_id] = len(reachable) + 2
                reachable.append((term, *children))
            return indices[node_id]

        root_index = visit(root)
        return "decisions", (root_index, tuple(reachable))


@lru_cache(maxsize=512)
def twitter_filtered_rule_key(expression: str) -> TwitterFilteredRuleKey:
    """Compare Boolean combinations and the operator dependencies defined by X."""
    try:
        rule = _RuleParser(expression).parse()
    except (ValueError, RecursionError):
        return "literal_rule", expression
    decisions = _RuleDecisions()
    try:
        return decisions.key(decisions.build(rule))
    except (_DecisionLimitReached, RecursionError):
        return "structure", rule
