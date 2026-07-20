from __future__ import annotations

import unittest

import cv2
import numpy as np

from src.app import WeChatMomentsAutoLikeApp
from src.state import AppState
from src.vision import Match


class AppStateDeduplicationTests(unittest.TestCase):
    def test_same_page_uses_position_instead_of_similar_fingerprint(self) -> None:
        state = AppState()
        state.mark_processed((500, 100), fingerprint="0" * 1024)

        self.assertIsNone(
            state.find_processed(
                (500, 400),
                fingerprint="0" * 1024,
                fingerprint_page_lookback=2,
            )
        )
        match = state.find_processed(
            (504, 108),
            fingerprint="1" * 1024,
            fingerprint_page_lookback=2,
        )
        self.assertIsNotNone(match)
        self.assertEqual("same_page_position", match.reason)

    def test_recent_page_fingerprint_removes_real_scroll_overlap(self) -> None:
        state = AppState()
        fingerprint = "01" * 512
        state.mark_processed((500, 700), fingerprint=fingerprint)
        state.mark_scroll(fingerprint_page_lookback=2)

        match = state.find_processed(
            (500, 250),
            fingerprint=fingerprint,
            fingerprint_distance=24,
            fingerprint_page_lookback=2,
        )
        self.assertIsNotNone(match)
        self.assertEqual("recent_page_fingerprint", match.reason)
        self.assertEqual(0, match.fingerprint_distance)

    def test_old_fingerprint_cannot_hide_a_new_moment(self) -> None:
        state = AppState()
        fingerprint = "10" * 512
        state.mark_processed((500, 600), fingerprint=fingerprint)

        for _ in range(3):
            state.mark_scroll(fingerprint_page_lookback=2)

        self.assertEqual([], state.processed_buttons)
        self.assertIsNone(
            state.find_processed(
                (500, 300),
                fingerprint=fingerprint,
                fingerprint_distance=24,
                fingerprint_page_lookback=2,
            )
        )

    def test_fingerprint_distance_threshold_is_respected(self) -> None:
        state = AppState()
        state.mark_processed((500, 700), fingerprint="0" * 1024)
        state.mark_scroll(fingerprint_page_lookback=2)

        within_threshold = "1" * 24 + "0" * 1000
        outside_threshold = "1" * 25 + "0" * 999
        self.assertIsNotNone(
            state.find_processed(
                (500, 250),
                fingerprint=within_threshold,
                fingerprint_distance=24,
                fingerprint_page_lookback=2,
            )
        )
        self.assertIsNone(
            state.find_processed(
                (500, 250),
                fingerprint=outside_threshold,
                fingerprint_distance=24,
                fingerprint_page_lookback=2,
            )
        )


class MomentFingerprintTests(unittest.TestCase):
    @staticmethod
    def _moment_image(center_y: int, variant: int = 0) -> tuple[np.ndarray, Match]:
        image = np.full((780, 548, 3), 245, dtype=np.uint8)
        for index in range(8):
            y = center_y - 160 + index * 18
            width = 180 + ((index + variant) % 4) * 35
            cv2.rectangle(image, (70, y), (70 + width, y + 6), (30, 30, 30), -1)
        if variant:
            cv2.circle(image, (390, center_y - 95), 22, (60, 60, 60), -1)
        match = Match(x=490, y=center_y - 10, width=20, height=20, score=1.0)
        return image, match

    def test_fingerprint_is_stable_when_same_moment_moves_vertically(self) -> None:
        first_image, first_match = self._moment_image(300)
        second_image, second_match = self._moment_image(560)

        first = WeChatMomentsAutoLikeApp._make_moment_fingerprint(
            object(), first_image, first_match
        )
        second = WeChatMomentsAutoLikeApp._make_moment_fingerprint(
            object(), second_image, second_match
        )

        self.assertEqual(first, second)

    def test_fingerprint_distinguishes_similar_layouts(self) -> None:
        first_image, first_match = self._moment_image(400, variant=0)
        second_image, second_match = self._moment_image(400, variant=1)

        first = WeChatMomentsAutoLikeApp._make_moment_fingerprint(
            object(), first_image, first_match
        )
        second = WeChatMomentsAutoLikeApp._make_moment_fingerprint(
            object(), second_image, second_match
        )

        distance = AppState._hamming_distance(first, second)
        self.assertGreater(distance, 24)

    def test_low_information_crop_is_not_used_for_cross_page_deduplication(self) -> None:
        image = np.full((780, 548, 3), 245, dtype=np.uint8)
        match = Match(x=490, y=390, width=20, height=20, score=1.0)

        fingerprint = WeChatMomentsAutoLikeApp._make_moment_fingerprint(
            object(), image, match
        )

        self.assertEqual("", fingerprint)


if __name__ == "__main__":
    unittest.main()
