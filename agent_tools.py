"""Callable tools and their argument schemas for ATLAS."""

from tools import (
    get_datetime,
    get_cpu_usage,
    get_memory_usage,
    get_battery_status,
    open_application
)

from memory import (
    save_memory,
    recall_memory,
    create_note,
    list_notes
)

from productivity import (
    calculate,
    convert_units,
    create_reminder,
    list_reminders
)

from rag import search_documents

from web_search import search_web

tool_registry = {
    "get_datetime": get_datetime,
    "get_cpu_usage": get_cpu_usage,
    "get_memory_usage": get_memory_usage,
    "get_battery_status": get_battery_status,
    "open_application": open_application,
    "save_memory": save_memory,
    "recall_memory": recall_memory,
    "create_note": create_note,
    "list_notes": list_notes,
    "calculate": calculate,
    "convert_units": convert_units,
    "create_reminder": create_reminder,
    "list_reminders": list_reminders,
    "search_documents": search_documents,
    "search_web": search_web,
}

tool_parameters = {
    "open_application": {
        "name": {
            "type": "string",
            "enum": [
                "notepad",
                "calculator",
                "paint"
            ]
        }
    },
    "save_memory": {
        "key": {
            "type": "string"
        },
        "value": {
            "type": "string"
        }
    },
    "create_note": {
        "content": {
            "type": "string"
        }
    },
    "calculate": {
        "expression": {
            "type": "string"
        }
    },
    "convert_units": {
        "value": {
            "type": "number"
        },
        "from_unit": {
            "type": "string",
            "enum": [
                "m",
                "km",
                "cm",
                "mi",
                "ft",
                "in",
                "kg",
                "g",
                "lb",
                "oz",
                "s",
                "min",
                "h",
                "c",
                "f",
                "k"
            ]
        },
        "to_unit": {
            "type": "string",
            "enum": [
                "m",
                "km",
                "cm",
                "mi",
                "ft",
                "in",
                "kg",
                "g",
                "lb",
                "oz",
                "s",
                "min",
                "h",
                "c",
                "f",
                "k"
            ]
        }
    },
    "create_reminder": {
        "content": {
            "type": "string"
        },
        "minutes_from_now": {
            "type": "integer"
        }
    },
    "search_documents": {
        "query": {
            "type": "string"
        }
    },
    "search_web": {
        "query": {
            "type": "string"
        }
    }
}
