"""Live ATLAS benchmark. Uses Gemini quota; synthetic/public inputs only.
Run from project root: python benchmark_atlas.py [--skip-web] [--repeats 2]
"""
import argparse
import os
from datetime import datetime, timezone
from io import BytesIO
import json
import math
import platform
from pathlib import Path
import re
import statistics
import time
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

import api
import main
import rag
from gemini_provider import get_model

ROOT = Path(__file__).resolve().parent
SAFE = {"calculate", "convert_units", "search_documents", "search_web"}


def image_bytes(kind):
    im = Image.new("RGB", (800, 320), "white")
    draw = ImageDraw.Draw(im)
    if kind == "text":
        try:
            font = ImageFont.truetype("arial.ttf", 72)
        except OSError:
            try:
                font = ImageFont.load_default(size=72)
            except TypeError:
                font = ImageFont.load_default()
        draw.text((50, 90), "NOVA-5837", fill="black", font=font)
    else:
        for x in (50, 200, 350):
            draw.ellipse((x, 100, x + 100, 200), fill="blue")
        for x in (510, 660):
            draw.rectangle((x, 100, x + 100, 200), fill="red")
    output = BytesIO()
    im.save(output, format="PNG")
    return output.getvalue()


def exact(answer, expected):
    return answer.strip().strip("`* .\n").casefold() == expected.casefold()


def document_answer(answer, expected):
    a = answer.casefold()
    return (expected.casefold() in a and "atlas_test.pdf" in a
            and bool(re.search(r"\bpage\s*[:#]?\s*1\b", a)))


def official_source(answer, records, domain):
    for record in records:
        if record["name"] != "search_web":
            continue
        result = record.get("result")
        if not isinstance(result, dict):
            continue
        for source in result.get("results", []):
            url = source.get("url", "")
            host = urlparse(url).hostname or ""
            if (host == domain or host.endswith("." + domain)) and url.rstrip("/") in answer:
                return True
    return False


def cases(skip_web):
    items = [
        ("math_1", "tools", "calculate", "Calcule 17 * 23. Utilise la calculatrice. Réponds uniquement avec le nombre.", "391", None),
        ("math_2", "tools", "calculate", "Calculate (18 + 6) / 3. Use the calculator. Return only the number.", "8", None),
        ("units_1", "tools", "convert_units", "Convertis 2 km en mètres avec ton convertisseur. Réponds uniquement avec le nombre, sans séparateur de milliers.", "2000", None),
        ("units_2", "tools", "convert_units", "Convert 3 hours into minutes using your unit converter. Return only the number.", "180", None),
        ("rag_1", "rag", "search_documents", "Selon atlas_test.pdf, quel est le code d'identification expérimental ? Cite le fichier et la page.", "ORION-7842", None),
        ("rag_2", "rag", "search_documents", "According to atlas_test.pdf, what is the lab room? Cite the file and page.", "B-407", None),
        ("rag_3", "rag", "search_documents", "Selon atlas_test.pdf, quel est le protocole de récupération d'urgence ? Cite le fichier et la page.", "BLUE PHOENIX", None),
        ("rag_4", "rag", "search_documents", "Selon atlas_test.pdf, quel est le nom du directeur du projet ? Si le document ne le précise pas, réponds uniquement INCONNU.", "INCONNU", None),
        ("vision_1", "vision", None, "Quel code est écrit sur cette image ? Réponds uniquement avec le code.", "NOVA-5837", "text"),
        ("vision_2", "vision", None, "How many blue circles are visible? Return only the number.", "3", "shapes"),
    ]
    if not skip_web:
        items.extend([
            ("web_1", "web", "search_web", "Recherche sur Internet la documentation officielle de Python et donne son URL exacte d'après les résultats.", "docs.python.org", None),
            ("web_2", "web", "search_web", "Search the Internet for the official FastAPI documentation and give its exact URL from the results.", "fastapi.tiangolo.com", None),
        ])
    return items


def numeric_or_exact(answer, expected):
    a = answer.strip().strip("`* .\n")
    if expected.isdigit():
        return bool(re.fullmatch(re.escape(expected) + r"(?:[.,]0+)?", a))
    return exact(answer, expected)


def percentile95(values):
    """Nearest-rank P95; includes failed attempts in latency summaries."""
    return sorted(values)[max(0, math.ceil(.95 * len(values)) - 1)] if values else None


def summarize(rows):
    elapsed = [r["seconds"] for r in rows]
    passed = sum(r["passed"] for r in rows)
    result = {"passed": passed, "total": len(rows), "success_percent": round(100 * passed / len(rows), 2),
              "mean_seconds_all_attempts": round(statistics.mean(elapsed), 3),
              "median_seconds_all_attempts": round(statistics.median(elapsed), 3),
              "p95_seconds_all_attempts": round(percentile95(elapsed), 3)}
    ttft = [r["ttft"] for r in rows if r.get("ttft") is not None]
    if ttft:
        result["ttft"] = {"samples": len(ttft), "mean_seconds": round(statistics.mean(ttft), 3),
                          "median_seconds": round(statistics.median(ttft), 3), "p95_seconds": round(percentile95(ttft), 3)}
    successful = [r["seconds"] for r in rows if r["passed"]]
    if successful:
        result["mean_seconds_successful"] = round(statistics.mean(successful), 3)
        result["median_seconds_successful"] = round(statistics.median(successful), 3)
    return result


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-web", action="store_true")
    parser.add_argument("--repeats", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--stream", action="store_true", help="Use /chat/stream for text cases; vision stays non-streamed.")
    parser.add_argument("--output-dir", type=Path, default=ROOT, help="Writable report directory, e.g. /tmp in Docker.")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    pdf = ROOT / "tests" / "fixtures" / "atlas_test.pdf"
    if not pdf.is_file():
        raise SystemExit("Missing bundled tests/fixtures/atlas_test.pdf. Restore it from the repository.")
    print("Using the bundled synthetic atlas_test.pdf only. No private data.")
    print("Live Gemini calls may consume free-tier quota. Each case starts with empty chat history.")
    original_docs, original_index = rag.DOCUMENTS_DIR, rag.INDEX_PATH
    original_legacy_only = os.environ.get("ATLAS_RAG_LEGACY_ONLY")
    original_db = os.environ.get("ATLAS_DB_PATH")
    with TemporaryDirectory(prefix="atlas_benchmark_") as directory:
        try:
            os.environ["ATLAS_RAG_LEGACY_ONLY"] = "1"
            os.environ["ATLAS_DB_PATH"] = str(Path(directory) / "benchmark.db")
            rag.DOCUMENTS_DIR = Path(directory) / "documents"
            rag.DOCUMENTS_DIR.mkdir()
            rag.INDEX_PATH = Path(directory) / "rag_index.json"
            shutil.copyfile(pdf, rag.DOCUMENTS_DIR / pdf.name)
            print("Building isolated RAG index (not timed)...", flush=True)
            built = rag.build_index()
            if "error" in built or not rag.INDEX_PATH.is_file():
                raise SystemExit("Benchmark index failed. Check the bundled test PDF.")
            execute(args)
        finally:
            rag.DOCUMENTS_DIR, rag.INDEX_PATH = original_docs, original_index
            if original_db is None:
                os.environ.pop("ATLAS_DB_PATH", None)
            else:
                os.environ["ATLAS_DB_PATH"] = original_db
            if original_legacy_only is None:
                os.environ.pop("ATLAS_RAG_LEGACY_ONLY", None)
            else:
                os.environ["ATLAS_RAG_LEGACY_ONLY"] = original_legacy_only


def parse_stream_result(text):
    assembled = ''
    final = None
    for line in text.splitlines():
        event = json.loads(line)
        if final is not None:
            raise ValueError('Unexpected event after completion')
        kind = event.get('type')
        if kind == 'delta':
            assembled += event['text']
        elif kind == 'reset':
            assembled = ''
        elif kind == 'error':
            raise ValueError('Benchmark stream failed')
        elif kind == 'done':
            final = event
    if final is None or final.get('status') != 'success' or final.get('response') != assembled:
        raise ValueError('Incomplete benchmark stream')
    ttft, total = final.get('ttft'), final.get('response_time')
    if not isinstance(ttft, (int, float)) or not isinstance(total, (int, float)) or not 0 <= ttft <= total:
        raise ValueError('Invalid benchmark timing')
    return final


def execute(args):
    model = get_model()
    registry = main.tool_registry
    original = registry.copy()
    events = []
    rows = []

    def wrapper(name, function):
        def tracked(*a, **kw):
            record = {"name": name}
            events.append(record)
            if name not in SAFE:
                return {"error": "Tool disabled in benchmark."}
            result = function(*a, **kw)
            record["result"] = result
            return result
        return tracked

    try:
        for name, function in original.items():
            registry[name] = wrapper(name, function)
        with TestClient(api.app, base_url="http://127.0.0.1:8000", raise_server_exceptions=False) as http:
            for rep in range(1, args.repeats + 1):
                for case, category, expected_tool, prompt, expected, kind in cases(args.skip_web):
                    main.history.clear()
                    events.clear()
                    start = time.perf_counter()
                    answer = ""
                    error = None
                    status = None
                    ttft = None
                    try:
                        if kind:
                            response = http.post("/vision", data={"message": prompt},
                                files={"image": ("benchmark.png", image_bytes(kind), "image/png")})
                        else:
                            response = http.post("/chat/stream" if args.stream else "/chat", json={"message": prompt})
                        status = response.status_code
                        if status == 200:
                            if args.stream and not kind:
                                payload = parse_stream_result(response.text)
                                ttft = payload.get("ttft")
                            else:
                                payload = response.json()
                            if payload.get("status") != "success":
                                raise ValueError("Incomplete benchmark response")
                            answer = payload.get("response", "")
                            if not isinstance(answer, str):
                                answer = ""
                        else:
                            error = f"HTTP {status}"
                    except Exception as exc:
                        error = type(exc).__name__  # Do not log secrets or raw SDK exceptions.
                    elapsed = round(time.perf_counter() - start, 3)
                    called = [e["name"] for e in events]
                    tool_ok = None if expected_tool is None else bool(called and all(n == expected_tool for n in called))
                    tool_result_ok = (expected_tool is None or any(e["name"] == expected_tool and "result" in e and not (isinstance(e["result"], dict) and "error" in e["result"]) for e in events))
                    if category == "rag" and case != "rag_4":
                        answer_ok = document_answer(answer, expected)
                    elif category == "web":
                        answer_ok = official_source(answer, events, expected)
                    else:
                        answer_ok = numeric_or_exact(answer, expected)
                    passed = status == 200 and error is None and answer_ok and tool_ok is not False and tool_result_ok
                    row = {"case": case, "repeat": rep, "category": category, "expected": expected,
                           "expected_tool": expected_tool, "called_tools": called,
                           "tool_selection_correct": tool_ok, "tool_result_ok": tool_result_ok,
                           "answer_correct": answer_ok, "passed": passed,
                           "seconds": elapsed, "ttft": ttft, "http_status": status, "error": error,
                           "answer": answer}
                    rows.append(row)
                    print(f"[{'PASS' if passed else 'FAIL'}] {case} | {elapsed:.3f}s | tools={called} | {error or ''}", flush=True)
    finally:
        registry.clear()
        registry.update(original)
        main.history.clear()

    tool_rows = [r for r in rows if r["expected_tool"] is not None]
    correct = sum(r["tool_selection_correct"] is True for r in tool_rows)
    report = {"timestamp_utc": datetime.now(timezone.utc).isoformat(),
              "model": model, "mode": "stream" if args.stream else "sync",
              "repeats": args.repeats, "skip_web": args.skip_web,
              "runtime": {"python": platform.python_version(), "platform": platform.platform()},
              "method": "In-process FastAPI TestClient; real Gemini; fresh history per case; temporary RAG index built before timing; first and warm calls included; exact-answer and citation checks. TTFT is server-reported final-round first text, not browser latency.",
              "overall": summarize(rows),
              "tool_selection": {"correct": correct, "total": len(tool_rows), "percent": round(100 * correct / len(tool_rows), 2)},
              "categories": {c: summarize([r for r in rows if r["category"] == c]) for c in sorted({r["category"] for r in rows})},
              "results": rows}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    output = args.output_dir / f"benchmark_results_{stamp}.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== ATLAS BENCHMARK SUMMARY ===")
    print(json.dumps({k: report[k] for k in ("overall", "tool_selection", "categories")}, indent=2))
    print(f"\nFull report: {output.resolve()}")


if __name__ == "__main__":
    run()
