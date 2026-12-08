import argparse
from pathlib import Path

from .detector import compare_plans
from .models import load_plan
from .visualization import render_comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare two floor-plan revisions.")
    parser.add_argument("preliminary")
    parser.add_argument("detailed")
    parser.add_argument("--output", default="output/comparison.png")
    parser.add_argument("--report", help="Optional path for the JSON discrepancy report")
    args = parser.parse_args()
    before, after = load_plan(args.preliminary), load_plan(args.detailed)
    print(render_comparison(before, after, args.output))
    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(compare_plans(before, after).model_dump_json(indent=2) + '\n', encoding='utf-8')
        print(path)


if __name__ == "__main__":
    main()
