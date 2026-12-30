"""Run generated analysis in Monty's isolated Python subset; expose no host tools."""

import ast
import math

from pydantic import BaseModel, Field
from pydantic_monty import Monty, MontyError


class Program(BaseModel):
    code: str = Field(min_length=1, max_length=1500)
    rows: list[tuple[str, float]] = Field(min_length=1, max_length=1000)


class Execution(BaseModel):
    stdout: str = ""
    stderr: str = ""
    scalar: float | None = None
    pairs: list[tuple[str, float]] = Field(default_factory=list)


def execute(program: Program, mode: str) -> Execution:
    result = Execution()
    try:
        # Monty is the isolation boundary. Additionally keep programs small,
        # without imports, unbounded loops, I/O, attribute access or recursion.
        tree = ast.parse(program.code)
        for node in ast.walk(tree):
            if isinstance(
                node,
                (
                    ast.Import,
                    ast.ImportFrom,
                    ast.Attribute,
                    ast.While,
                    ast.FunctionDef,
                    ast.ClassDef,
                    ast.Pow,
                ),
            ):
                raise ValueError(
                    "Only bounded Python data transformations are supported."
                )
            if isinstance(node, ast.Call) and (
                not isinstance(node.func, ast.Name)
                or node.func.id
                not in {
                    "print",
                    "sorted",
                    "list",
                    "tuple",
                    "zip",
                    "sum",
                    "len",
                    "min",
                    "max",
                    "abs",
                    "enumerate",
                    "round",
                }
            ):
                raise ValueError("Unsupported function.")
        if not tree.body or not isinstance(tree.body[-1], ast.Expr):
            raise ValueError("End with a list expression.")

        def output(stream, text):
            value = getattr(result, stream) + text
            if len(value) > 4096:
                raise ValueError("Output limit exceeded.")
            setattr(result, stream, value)

        with (
            Monty(request_timeout=4) as pool,
            pool.checkout(
                limits={
                    "max_feed_duration_secs": 1.0,
                    "max_memory": 8_000_000,
                    "max_recursion_depth": 32,
                    "max_suspensions": 256,
                }
            ) as session,
        ):
            pairs = session.feed_run(
                program.code, inputs={"rows": program.rows}, print_callback=output
            )
        if mode == "difference":
            if (
                len(program.rows) != 2
                or type(pairs) not in (float, int)
                or not math.isclose(
                    pairs, abs(program.rows[0][1] - program.rows[1][1]), abs_tol=1e-9
                )
            ):
                raise ValueError(
                    "Expected the absolute difference of the second fields."
                )
            result.scalar = round(pairs, 8)
            return result
        if not isinstance(pairs, list) or len(pairs) != len(program.rows):
            raise ValueError("Return one (label, value) pair per input row.")
        expected = (
            sorted(program.rows, key=lambda r: r[1], reverse=True)
            if mode == "descending"
            else program.rows
        )
        for row, original in zip(pairs, expected):
            if (
                not isinstance(row, (tuple, list))
                or len(row) != 2
                or row[0] != original[0]
                or type(row[1]) not in (int, float)
                or not math.isfinite(row[1])
                or row[1] != original[1]
            ):
                raise ValueError(
                    "Labels, order or values disagree with the source records."
                )
        result.pairs = [tuple(r) for r in pairs]
    except (
        SyntaxError,
        ValueError,
        RuntimeError,
        MontyError,
        TypeError,
        OverflowError,
        OSError,
    ) as exc:
        result.stderr += f"{type(exc).__name__}: {str(exc)[:350]}"
    return result
