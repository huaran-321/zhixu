"""计算器工具：安全 AST 求值，杜绝 eval 注入。"""

from __future__ import annotations

import ast
import math
import operator

from app.agent.tools.base import ToolContext, ToolError, ToolResult
from app.agent.tools.registry import register

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}

def _safe_factorial(value: float) -> int:
    if not float(value).is_integer() or value < 0 or value > 1000:
        raise ValueError("阶乘参数必须是 0-1000 之间的整数")
    return math.factorial(int(value))


def _safe_pow(base: float, exponent: float) -> float:
    if abs(exponent) > MAX_EXPONENT:
        raise ValueError("指数过大，已拒绝计算")
    return pow(base, exponent)


_FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "log": math.log,
    "log10": math.log10,
    "ln": math.log,
    "exp": math.exp,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "factorial": _safe_factorial,
    "gcd": math.gcd,
    "min": min,
    "max": max,
    "pow": _safe_pow,
}

_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}

MAX_EXPONENT = 1000


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError("只支持数字常量")
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval(node.left)
        right = _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ValueError("指数过大，已拒绝计算")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        func = _FUNCS.get(node.func.id)
        if func is None:
            raise ValueError(f"不支持的函数：{node.func.id}")
        if node.keywords:
            raise ValueError("不支持关键字参数")
        return func(*[_eval(arg) for arg in node.args])
    raise ValueError("表达式包含不支持的操作")


def safe_eval(expression: str) -> float:
    expression = (expression or "").strip()
    if not expression:
        raise ValueError("表达式为空")
    if len(expression) > 200:
        raise ValueError("表达式过长")
    # 兼容常用写法：^ 视为幂、×/÷ 替换
    expression = expression.replace("×", "*").replace("÷", "/").replace("^", "**")
    tree = ast.parse(expression, mode="eval")
    return _eval(tree)


@register(
    "calculator",
    "精确计算数学表达式，支持 + - * / ** %、sqrt/log/sin/cos、pi/e 等。"
    "凡涉及数值计算（比如算复习天数、正确率、公式求值）都应调用它，不要心算。",
    {"expression": "数学表达式，例如 (3+4)*2 或 sqrt(2)*10"},
)
async def calculator(ctx: ToolContext, expression: str = "") -> ToolResult:
    try:
        value = safe_eval(expression)
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError) as exc:
        raise ToolError(
            f"无法计算该表达式：{exc}",
            hint="请检查括号与运算符，只支持数学表达式",
        ) from exc

    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        value = int(value)
    elif isinstance(value, float):
        value = round(value, 8)

    return ToolResult(
        ok=True,
        data={
            "summary": f"{expression} = {value}",
            "expression": expression,
            "result": value,
        },
    )
