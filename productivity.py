import ast
import math
import operator
import sqlite3
import time

from datetime import datetime
from contextlib import closing
from memory import DB_PATH


# ==========================
# SAFE CALCULATOR
# ==========================

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod
}


def evaluate_node(node):
    if isinstance(node, ast.Constant):
        if type(node.value) not in (int, float):
            raise ValueError("Invalid number.")

        result = node.value

    elif isinstance(node, ast.BinOp):
        operation = OPERATORS.get(type(node.op))

        if operation is None:
            raise ValueError("Unsupported operation.")

        left = evaluate_node(node.left)
        right = evaluate_node(node.right)

        if isinstance(node.op, ast.Pow) and abs(right) > 10:
            raise ValueError("Exponent too large.")

        result = operation(left, right)

    elif isinstance(node, ast.UnaryOp):
        value = evaluate_node(node.operand)

        if isinstance(node.op, ast.USub):
            result = -value
        elif isinstance(node.op, ast.UAdd):
            result = value
        else:
            raise ValueError("Invalid unary operation.")

    elif isinstance(node, ast.Call):
        if (
            isinstance(node.func, ast.Name)
            and node.func.id == "sqrt"
            and len(node.args) == 1
            and not node.keywords
        ):
            result = math.sqrt(evaluate_node(node.args[0]))
        else:
            raise ValueError("Unsupported function.")

    else:
        raise ValueError("Invalid expression.")

    if type(result) not in (int, float):
        raise ValueError("Invalid result.")

    if not math.isfinite(result) or abs(result) > 10**15:
        raise ValueError("Result exceeds allowed limits.")

    return result


def calculate(expression):
    """Evaluates a mathematical expression using arithmetic and sqrt."""
    try:
        if not isinstance(expression, str) or len(expression) > 200:
            raise ValueError("Invalid expression length.")

        expression = expression.strip().replace("^", "**")
        tree = ast.parse(expression, mode="eval")

        if sum(1 for _ in ast.walk(tree)) > 50:
            raise ValueError("Expression too complex.")

        result = evaluate_node(tree.body)

        return {
            "expression": expression,
            "result": result
        }

    except Exception as error:
        return {"error": str(error)}


# ==========================
# UNIT CONVERTER
# ==========================

UNIT_GROUPS = {
    "distance": {
        "m": 1,
        "km": 1000,
        "cm": 0.01,
        "mi": 1609.344,
        "ft": 0.3048,
        "in": 0.0254
    },
    "mass": {
        "kg": 1,
        "g": 0.001,
        "lb": 0.45359237,
        "oz": 0.028349523125
    },
    "time": {
        "s": 1,
        "min": 60,
        "h": 3600
    }
}


def convert_units(value, from_unit, to_unit):
    """Converts distance, mass, time or temperature units."""
    try:
        if type(value) not in (int, float):
            raise ValueError("Invalid numerical value.")

        if not math.isfinite(value):
            raise ValueError("Invalid numerical value.")

        source = from_unit.lower().strip()
        target = to_unit.lower().strip()

        temperatures = ["c", "f", "k"]

        if source in temperatures and target in temperatures:
            if source == "f":
                celsius = (value - 32) * 5 / 9
            elif source == "k":
                celsius = value - 273.15
            else:
                celsius = value

            if celsius < -273.15:
                raise ValueError("Temperature below absolute zero.")

            if target == "f":
                result = celsius * 9 / 5 + 32
            elif target == "k":
                result = celsius + 273.15
            else:
                result = celsius

        else:
            result = None

            for units in UNIT_GROUPS.values():
                if source in units and target in units:
                    result = value * units[source] / units[target]
                    break

            if result is None:
                raise ValueError("Incompatible or unsupported units.")

        if not math.isfinite(result):
            raise ValueError("Result exceeds allowed limits.")

        return {
            "value": value,
            "from_unit": source,
            "to_unit": target,
            "result": float(f"{result:.10g}")
        }

    except Exception as error:
        return {"error": str(error)}


# ==========================
# PERSISTENT REMINDERS
# ==========================

def initialize_reminders():
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                due_at REAL NOT NULL
            )
        """)


def create_reminder(content, minutes_from_now):
    """Saves a reminder due a specified number of minutes from now."""
    if not isinstance(content, str) or not content.strip():
        return {"error": "Invalid reminder."}

    if len(content) > 500:
        return {"error": "Reminder is too long."}

    if type(minutes_from_now) is not int:
        return {"error": "Minutes must be an integer."}

    if not 1 <= minutes_from_now <= 525600:
        return {"error": "Invalid reminder duration."}

    due_at = time.time() + minutes_from_now * 60

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        cursor = conn.execute("""
            INSERT INTO reminders (content, due_at)
            VALUES (?, ?)
        """, (content.strip(), due_at))

        reminder_id = cursor.lastrowid

    return {
        "status": "scheduled",
        "id": reminder_id,
        "content": content.strip(),
        "due_at": datetime.fromtimestamp(due_at).isoformat(
            timespec="seconds"
        )
    }


def list_reminders():
    """Returns saved reminders with their pending or due status."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        rows = conn.execute("""
            SELECT id, content, due_at
            FROM reminders
            ORDER BY due_at ASC
        """).fetchall()

    now = time.time()

    return {
        "reminders": [
            {
                "id": row[0],
                "content": row[1],
                "due_at": datetime.fromtimestamp(row[2]).isoformat(
                    timespec="seconds"
                ),
                "status": "due" if row[2] <= now else "pending"
            }
            for row in rows
        ]
    }


initialize_reminders()