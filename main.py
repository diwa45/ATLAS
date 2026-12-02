"""ATLAS agent orchestration and command-line entry point."""

import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_MODEL")

if not api_key or not model:
    raise ValueError("Missing Gemini configuration.")

client = genai.Client(
    api_key=api_key,
    http_options=types.HttpOptions(
        timeout=60000,
        retry_options=types.HttpRetryOptions(attempts=2)
    )
)

from agent_prompts import system_prompt
from agent_tools import tool_registry, tool_parameters

declarations = []

for name, function in tool_registry.items():
    properties = tool_parameters.get(name, {})

    schema = {
        "type": "object",
        "properties": properties
    }

    if properties:
        schema["required"] = list(properties.keys())

    declarations.append(
        types.FunctionDeclaration(
            name=name,
            description=function.__doc__,
            parameters_json_schema=schema
        )
    )

config = types.GenerateContentConfig(
    system_instruction=system_prompt,
    tools=[types.Tool(function_declarations=declarations)],
    automatic_function_calling=(
        types.AutomaticFunctionCallingConfig(disable=True)
    )
)

history = []


def run_agent(user_input):
    messages = history.copy()
    rag_turn = False

    messages.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_input)]
        )
    )

    for step in range(5):

        response = client.models.generate_content(
            model=model,
            contents=messages,
            config=config
        )

        if not response.candidates:
            return "No response received from the model."

        content = response.candidates[0].content

        if content is None:
            return "No content received from the model."

        messages.append(content)

        calls = response.function_calls

        if not calls:
            if not rag_turn:
                history[:] = messages
            return response.text or "No text response."

        if rag_turn:
            return "Additional tool calls blocked after retrieval."
        
        if any(c.name in ("search_documents", "search_web") for c in calls):
            rag_turn = True
        tool_responses = []

        for call in calls:
            name = call.name
            arguments = dict(call.args or {})

            print(f"\n[TOOL CALL] {name}({arguments})")

            function = tool_registry.get(name)

            if rag_turn and name not in ("search_documents", "search_web"):
                function = None

            if function is None:
                result = {"error": "Unauthorized tool."}
            else:
                try:
                    result = function(**arguments)
                except Exception as error:
                    result = {"error": str(error)}

            print(f"[TOOL RESULT] {result}")

            part = types.Part.from_function_response(
                name=name,
                response=result
            )

            if call.id:
                part.function_response.id = call.id

            tool_responses.append(part)

        messages.append(
            types.Content(
                role="user",
                parts=tool_responses
            )
        )

    return "Agent execution limit reached."


if __name__ == "__main__":
    print("=" * 50)
    print("ATLAS - AUTONOMOUS AI AGENT")
    print("System online.")
    print("Persistent memory enabled.")
    print(f"Available tools: {len(tool_registry)}")
    print("Type 'exit' to shut down ATLAS.")
    print("=" * 50)

    while True:
        user_input = input("\nYou: ").strip()

        if user_input.lower() in ["exit", "quit"]:
            print("ATLAS: Shutting down. Goodbye.")
            break

        if not user_input:
            continue

        try:
            print("\nATLAS is thinking...", flush=True)

            start = time.perf_counter()
            answer = run_agent(user_input)
            elapsed = time.perf_counter() - start

            print(f"\nATLAS: {answer}")
            print(f"\n[RESPONSE TIME] {elapsed:.2f}s")

        except Exception as error:
            message = str(error).replace(api_key, "[REDACTED]")
            print(f"\nSystem error: {message}")