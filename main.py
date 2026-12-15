import argparse
import sys

from career_engine import DB_PATH
from intelligence_engine import run_daily_intelligence, run_weekly_intelligence


def run(daily_report=False, weekly_report=False, path=DB_PATH):
    results = {}
    failures = []
    try:
        results["intelligence"] = run_daily_intelligence(path)
        failures.extend(results["intelligence"].get("issues", []))
    except Exception as error:
        message = f"AI intelligence engine failed: {error}"
        print(message)
        failures.append(message)

    if daily_report or weekly_report:
        try:
            results["weekly"] = run_weekly_intelligence(path)
        except Exception as error:
            message = f"Weekly AI intelligence report failed: {error}"
            print(message)
            failures.append(message)

    print(f"AI intelligence bot run finished: {len(failures)} issue(s)")
    return {"results": results, "issues": failures}


CRITICAL_MARKERS = (
    "engine failed",
    "processing failed",
    "notification failed",
    "report failed",
)


def exit_status(result):
    """Fail when the intelligence engine or a critical delivery fails."""
    results = result["results"]
    if "intelligence" not in results:
        return 1
    intelligence = results["intelligence"]
    if intelligence.get("news", {}).get("sources_checked", 0) == 0 and intelligence.get("issues"):
        return 1
    for issue in result["issues"]:
        lowered = issue.lower()
        if any(marker in lowered for marker in CRITICAL_MARKERS):
            return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the AI Intelligence bot.")
    parser.add_argument(
        "--daily-report",
        action="store_true",
        help="Request daily intelligence delivery.",
    )
    parser.add_argument(
        "--weekly-report",
        action="store_true",
        help="Request Sunday weekly intelligence synthesis.",
    )
    arguments = parser.parse_args(argv)
    result = run(
        daily_report=arguments.daily_report,
        weekly_report=arguments.weekly_report,
        path=DB_PATH,
    )
    return exit_status(result)


if __name__ == "__main__":
    sys.exit(main())
