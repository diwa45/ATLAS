import time
from ddgs import DDGS


def search_web(query):
    """Searches the public Internet for information and returns sources."""

    if not isinstance(query, str):
        return {"error": "Invalid search query."}

    query = query.strip()

    if not query or len(query) > 500:
        return {"error": "Invalid query length."}

    start = time.perf_counter()

    try:
        results = DDGS(timeout=10).text(
            query,
            max_results=5,
            safesearch="moderate"
        )

        sources = []

        for result in results:
            url = result.get("href", "")

            if not url.startswith(("https://", "http://")):
                continue

            sources.append({
                "title": result.get("title", ""),
                "url": url,
                "description": result.get("body", "")[:1500]
            })

        if not sources:
            return {"error": "No search results found."}

        elapsed = time.perf_counter() - start

        return {
            "query": query,
            "total_results": len(sources),
            "results": sources,
            "search_time_seconds": round(elapsed, 3)
        }

    except Exception:
        return {
            "error": "Web search temporarily unavailable."
        }


if __name__ == "__main__":
    print(search_web("Python official documentation"))