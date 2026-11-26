"""
ForgeAI – Tool registry.

Each tool is a self-describing callable: name, description, JSON-schema
parameters, and a plain Python function.  The registry makes it trivial
for the agent generator to cherry-pick only the tools a given agent
actually needs.
"""

from __future__ import annotations

import ast
import math
import operator
from dataclasses import dataclass, field
from datetime import date, timezone, datetime
from typing import Any, Callable, Optional

import httpx
import pandas as pd


# ── Tool descriptor ───────────────────────────────────────

@dataclass
class Tool:
    """A single registered tool."""
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]


# ── Tool implementations ─────────────────────────────────

def csv_lookup(file_path: str, column: str, value: str) -> list[dict[str, Any]]:
    """Look up rows in a CSV file where *column* equals *value*.

    Parameters
    ----------
    file_path : str
        Path to the CSV file on disk.
    column : str
        Column name to search.
    value : str
        Value to match (case-insensitive string comparison).

    Returns
    -------
    list[dict]
        Matching rows, each as a dictionary of column→value.
    """
    try:
        df = pd.read_csv(file_path)
    except FileNotFoundError:
        return [{"error": f"File not found: {file_path}"}]
    except Exception as exc:
        return [{"error": f"Failed to read CSV: {exc}"}]

    if column not in df.columns:
        return [{"error": f"Column '{column}' not found. Available: {list(df.columns)}"}]

    # Case-insensitive match for string columns
    col_series = df[column]
    if col_series.dtype == object:
        mask = col_series.str.lower().str.strip() == str(value).lower().strip()
    else:
        try:
            mask = col_series == type(col_series.iloc[0])(value)
        except (ValueError, TypeError, IndexError):
            mask = col_series.astype(str) == str(value)

    matches = df[mask]
    return matches.to_dict(orient="records")


# ── Safe math evaluator ──────────────────────────────────

_SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SAFE_FUNCTIONS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "pi": math.pi,
    "e": math.e,
    "ceil": math.ceil,
    "floor": math.floor,
}


def _safe_eval_node(node: ast.AST) -> Any:
    """Recursively evaluate an AST node using only safe operations."""
    if isinstance(node, ast.Expression):
        return _safe_eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float, complex)):
            return node.value
        raise ValueError(f"Unsupported constant type: {type(node.value)}")
    if isinstance(node, ast.BinOp):
        op_fn = _SAFE_OPERATORS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        left = _safe_eval_node(node.left)
        right = _safe_eval_node(node.right)
        return op_fn(left, right)
    if isinstance(node, ast.UnaryOp):
        op_fn = _SAFE_OPERATORS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_safe_eval_node(node.operand))
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCTIONS:
            fn = _SAFE_FUNCTIONS[node.func.id]
            args = [_safe_eval_node(a) for a in node.args]
            if callable(fn):
                return fn(*args)
            return fn  # constants like pi, e
        raise ValueError(f"Unsupported function: {ast.dump(node.func)}")
    if isinstance(node, ast.Name):
        if node.id in _SAFE_FUNCTIONS:
            val = _SAFE_FUNCTIONS[node.id]
            if not callable(val):
                return val  # pi, e
        raise ValueError(f"Unsupported name: {node.id}")
    raise ValueError(f"Unsupported AST node: {type(node).__name__}")


def calculate(expression: str) -> str:
    """Safely evaluate a mathematical expression.

    Uses AST parsing — never ``eval()`` — so arbitrary code cannot run.

    Parameters
    ----------
    expression : str
        A mathematical expression, e.g. ``"2 + 3 * sqrt(16)"``.

    Returns
    -------
    str
        The numeric result as a string, or an error message.
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _safe_eval_node(tree)
        return str(result)
    except (ValueError, TypeError, SyntaxError, ZeroDivisionError) as exc:
        return f"Error: {exc}"


def fetch_weather(latitude: float, longitude: float) -> dict[str, Any]:
    """Fetch current weather from the Open-Meteo free API.

    Parameters
    ----------
    latitude : float
        Location latitude.
    longitude : float
        Location longitude.

    Returns
    -------
    dict
        Weather data including temperature, wind speed, and weather code.
    """
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current_weather": "true",
    }
    try:
        resp = httpx.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        current = data.get("current_weather", {})
        return {
            "temperature_celsius": current.get("temperature"),
            "wind_speed_kmh": current.get("windspeed"),
            "wind_direction_deg": current.get("winddirection"),
            "weather_code": current.get("weathercode"),
            "is_day": current.get("is_day"),
            "observation_time": current.get("time"),
        }
    except httpx.HTTPError as exc:
        return {"error": f"Weather API request failed: {exc}"}
    except Exception as exc:
        return {"error": f"Unexpected error fetching weather: {exc}"}


def current_date() -> str:
    """Return today's date as an ISO-8601 string (YYYY-MM-DD).

    Returns
    -------
    str
        e.g. ``"2025-01-15"``
    """
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# ── Registry ─────────────────────────────────────────────

TOOL_REGISTRY: dict[str, Tool] = {
    "csv_lookup": Tool(
        name="csv_lookup",
        description=(
            "Look up rows in a CSV file where a given column matches a value. "
            "Returns matching rows as a list of dictionaries."
        ),
        parameters={
            "file_path": {"type": "string", "description": "Path to the CSV file"},
            "column": {"type": "string", "description": "Column name to search"},
            "value": {"type": "string", "description": "Value to match"},
        },
        fn=csv_lookup,
    ),
    "calculate": Tool(
        name="calculate",
        description=(
            "Safely evaluate a mathematical expression and return the numeric result. "
            "Supports arithmetic, exponentiation, and common math functions (sqrt, log, sin, etc.)."
        ),
        parameters={
            "expression": {
                "type": "string",
                "description": "Mathematical expression to evaluate (e.g. '2 + 3 * 4')",
            },
        },
        fn=calculate,
    ),
    "fetch_weather": Tool(
        name="fetch_weather",
        description=(
            "Fetch current weather data for a geographic location using the "
            "Open-Meteo free API. Returns temperature, wind speed, and conditions."
        ),
        parameters={
            "latitude": {"type": "number", "description": "Latitude of the location"},
            "longitude": {"type": "number", "description": "Longitude of the location"},
        },
        fn=fetch_weather,
    ),
    "current_date": Tool(
        name="current_date",
        description="Return today's date as an ISO-8601 string (YYYY-MM-DD).",
        parameters={},
        fn=current_date,
    ),
}


def get_tool(name: str) -> Optional[Tool]:
    """Retrieve a tool by name, or ``None`` if not registered."""
    return TOOL_REGISTRY.get(name)


def get_all_tools() -> list[Tool]:
    """Return every registered tool."""
    return list(TOOL_REGISTRY.values())


def get_tools_by_names(names: list[str]) -> list[Tool]:
    """Return only the tools whose names appear in *names*.

    Unknown names are silently skipped.
    """
    return [TOOL_REGISTRY[n] for n in names if n in TOOL_REGISTRY]
