"""Relative price strength using positive-value formulas, return differences and consecutive or cumulative evaluation."""

import ast
import operator
import re
from decimal import Decimal, InvalidOperation, localcontext

from main_app.frontend_i18n import frontend_i18n


PREFIX = "strategy.strategy_alert.relative_strength."
SYMBOL_PATTERN = re.compile(r"\[([A-Z0-9]+)\]")
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}


def failure(key, **params):
    return ValueError(frontend_i18n(PREFIX + key, params))


def positive_integer(value):
    parsed = Decimal(str(value))
    if not parsed.is_finite() or parsed <= 0 or parsed != parsed.to_integral_value():
        raise failure("invalid_settings")
    return int(parsed)


class PriceFormula:
    def __init__(self, text, group):
        self.group = group
        self.text = str(text).strip().upper()
        self.symbols = list(dict.fromkeys(SYMBOL_PATTERN.findall(self.text)))
        if not self.symbols or not re.fullmatch(r"[A-Z0-9+\-*/^()[\].\s]+", self.text):
            raise failure("invalid_formula", group=group)
        names = {symbol: f"price_{index}" for index, symbol in enumerate(self.symbols)}
        expression = SYMBOL_PATTERN.sub(lambda match: names[match[1]], self.text).replace("^", "**")
        try:
            self.tree = ast.parse(expression, mode="eval").body
        except (SyntaxError, RecursionError) as exc:
            raise failure("invalid_formula", group=group) from exc
        if len(list(ast.walk(self.tree))) > 256:
            raise failure("invalid_formula", group=group)
        self.names = {name: symbol for symbol, name in names.items()}
        self._validate(self.tree)

    def _validate(self, node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return
        if isinstance(node, ast.Name) and node.id in self.names:
            return
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            self._validate(node.operand)
            return
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            self._validate(node.left)
            self._validate(node.right)
            return
        raise failure("invalid_formula", group=self.group)

    def evaluate(self, prices):
        def visit(node):
            if isinstance(node, ast.Constant):
                return Decimal(str(node.value))
            if isinstance(node, ast.Name):
                return Decimal(str(prices[self.names[node.id]]))
            if isinstance(node, ast.UnaryOp):
                value = visit(node.operand)
                return -value if isinstance(node.op, ast.USub) else value
            return OPERATORS[type(node.op)](visit(node.left), visit(node.right))

        try:
            value = visit(self.tree)
            if not value.is_finite() or not 0 < float(value) < float("inf"):
                raise ArithmeticError("Non-positive or non-finite formula result")
            return value
        except (ArithmeticError, ValueError, TypeError, OverflowError) as exc:
            raise failure("invalid_formula_value", group=self.group) from exc


class RelativeStrength:
    def __init__(self, params):
        try:
            self.formulas = [PriceFormula(params["formulaA"], "A"), PriceFormula(params["formulaB"], "B")]
            self.required = positive_integer(params["requiredCount"])
            self.threshold = Decimal(positive_integer(params["strengthThreshold"]))
            self.mode = params["comparisonMode"]
            self.direction = params["strengthDirection"]
            self.delay = Decimal(str(params["queryDelayMs"])) / 1000
            self.cooldown = Decimal(str(params["triggerFreq"]))
            if self.mode not in {"CONTINUOUS", "CUMULATIVE"} or self.direction not in {"OUTPERFORM", "UNDERPERFORM"}:
                raise failure("invalid_settings")
            if not self.delay.is_finite() or self.delay <= 0 or not self.cooldown.is_finite() or self.cooldown < 0:
                raise failure("invalid_settings")
        except (KeyError, InvalidOperation, TypeError) as exc:
            raise failure("invalid_settings") from exc
        self.symbols = list(dict.fromkeys(symbol for formula in self.formulas for symbol in formula.symbols))
        self.baseline = None
        self.matched = 0
        self.round_number = 1

    def observe(self, prices):
        values = tuple(formula.evaluate(prices) for formula in self.formulas)
        stats = {
            "price_a": float(values[0]), "price_b": float(values[1]),
            "round_number": self.round_number,
        }
        if self.baseline is None:
            self.baseline = values
            stats.update(base_a=float(values[0]), base_b=float(values[1]), return_a=0, return_b=0, current=0, matched_count=0)
            return False, stats
        with localcontext() as context:
            context.prec = 128
            returns = tuple((value / base - 1) * 100 for value, base in zip(values, self.baseline))
            difference = returns[0] - returns[1]
            # For positive baselines, cross-multiply to avoid missing exact thresholds because of repeating decimals.
            margin = (values[0] * self.baseline[1] - values[1] * self.baseline[0]) * 100
            boundary = self.threshold * self.baseline[0] * self.baseline[1]
            qualifies = margin >= boundary if self.direction == "OUTPERFORM" else margin <= -boundary
        if any(not float("-inf") < float(value) < float("inf") for value in (*returns, difference)):
            raise failure("invalid_result")
        if qualifies:
            self.matched += 1
        elif self.mode == "CONTINUOUS":
            self.matched = 0
        stats.update(
            base_a=float(self.baseline[0]), base_b=float(self.baseline[1]),
            return_a=float(returns[0]), return_b=float(returns[1]),
            current=float(difference), matched_count=self.matched, qualifies=qualifies,
        )
        reached = self.matched >= self.required
        if reached:
            self.baseline = values
            self.matched = 0
            self.round_number += 1
        return reached, stats
