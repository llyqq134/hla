from collections import Counter


def count_duplicates(numbers):
    """Count equal pairs (i, j) with i < j in expected O(n) time."""
    frequencies = Counter(numbers)
    return sum(k * (k - 1) // 2 for k in frequencies.values())
