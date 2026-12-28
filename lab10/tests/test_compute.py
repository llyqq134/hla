import unittest

from shared.compute import count_duplicates


def baseline(numbers):
    """Count equal pairs (i, j) with i < j using the O(n²) baseline."""
    count = 0
    for i in range(len(numbers)):
        for j in range(i + 1, len(numbers)):
            if numbers[i] == numbers[j]:
                count += 1
    return count


class ComputeTest(unittest.TestCase):
    def test_equal_pairs(self):
        for numbers in ([], [1], [1, 2, 3], [7, 7, 7], [-1, 0, -1, 0, -1]):
            with self.subTest(numbers=numbers):
                self.assertEqual(count_duplicates(numbers), baseline(numbers))

    def test_api_inputs(self):
        for size in (101, 1000, 5000, 10000):
            with self.subTest(size=size):
                numbers = [i % 100 for i in range(size)]
                expected = baseline(numbers)
                actual = count_duplicates(numbers)
                self.assertEqual(actual, expected)
                print(f"size={size}, baseline={expected}, optimized={actual}")
