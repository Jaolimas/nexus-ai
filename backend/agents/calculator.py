"""Aritmética exata e sem `eval`."""

import ast
from collections.abc import Callable
from decimal import Context, Decimal, DecimalException, localcontext

_OPERATORS: dict[type[ast.operator], Callable[[Decimal, Decimal], Decimal]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Mod: lambda a, b: a % b,
}


def calculate(expression: str) -> Decimal:
    if len(expression) > 300:
        raise ValueError("a expressão é longa demais")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        with localcontext(Context(prec=28)):
            return +_evaluate(tree.body, expression.strip())
    except (SyntaxError, DecimalException, RecursionError, MemoryError) as error:
        raise ValueError("a expressão é inválida ou não tem resultado") from error


def _evaluate(node: ast.expr, source: str) -> Decimal:
    match node:
        case ast.Constant(value=int() | float()) if not isinstance(node.value, bool):
            # Lê o texto original: 0.1 deve ser exatamente 0.1.
            return Decimal(ast.get_source_segment(source, node) or str(node.value))
        case ast.UnaryOp(op=ast.USub()):
            return -_evaluate(node.operand, source)
        case ast.BinOp(op=ast.Pow()):
            exponent = _evaluate(node.right, source)
            if abs(exponent) > 1000:
                raise ValueError("o expoente é grande demais")
            return _evaluate(node.left, source) ** exponent
        case ast.BinOp() if type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](
                _evaluate(node.left, source), _evaluate(node.right, source)
            )
        case _:
            raise ValueError("use apenas números, parênteses e + - * / % **")
