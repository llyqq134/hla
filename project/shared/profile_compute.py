import argparse
import cProfile
import pstats

from shared.compute import count_duplicates


def main():
    parser = argparse.ArgumentParser(description="Profile the /compute algorithm")
    parser.add_argument("--size", type=int, default=10000, help="Array size (1–10000)")
    args = parser.parse_args()
    if not 1 <= args.size <= 10000:
        parser.error("--size must be between 1 and 10000")

    numbers = [i % 100 for i in range(args.size)]
    profiler = cProfile.Profile()
    duplicates = profiler.runcall(count_duplicates, numbers)

    print(f"size={args.size}, duplicates={duplicates}")
    stats = pstats.Stats(profiler).strip_dirs()
    stats.sort_stats(pstats.SortKey.CUMULATIVE).print_stats()


if __name__ == "__main__":
    main()
