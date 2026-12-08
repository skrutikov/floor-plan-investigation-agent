import argparse

from .models import load_plan
from .visualization import render_comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare two floor-plan revisions visually.")
    parser.add_argument("preliminary")
    parser.add_argument("detailed")
    parser.add_argument("--output", default="output/comparison.png")
    args = parser.parse_args()
    print(render_comparison(load_plan(args.preliminary), load_plan(args.detailed), args.output))


if __name__ == "__main__":
    main()
