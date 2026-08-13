from __future__ import annotations

from techshorts.services.media import caption_cues_from_words


def test_word_timestamps_become_readable_caption_cues() -> None:
    cues = caption_cues_from_words(
        [
            ("The", 0.10, 0.28),
            ("first", 0.29, 0.51),
            ("website", 0.52, 0.90),
            ("explained", 0.92, 1.31),
            ("itself.", 1.32, 1.72),
            ("Tim", 1.82, 2.02),
            ("published", 2.03, 2.45),
            ("it", 2.46, 2.58),
            ("at", 2.60, 2.72),
            ("CERN.", 2.73, 3.10),
        ]
    )

    assert cues == [
        {"text": "The first website explained itself.", "start": 0.1, "end": 1.72},
        {"text": "Tim published it at CERN.", "start": 1.82, "end": 3.1},
    ]


def test_invalid_timestamp_words_are_dropped() -> None:
    assert caption_cues_from_words([("", 0, 1), ("broken", 2, 1)]) == []
