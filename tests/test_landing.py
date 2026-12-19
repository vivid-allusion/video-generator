"""The text-only edit that marks a prompt file as generated."""

import pytest

from video_generator.processing.landing import _generated_text


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (
            "---\nversion: 3\ngenerated: false\n---\nprompt\n",
            "---\nversion: 3\ngenerated: true\n---\nprompt\n",
        ),
        (
            "---\r\nversion: 2\r\nstudio:\r\n---\r\nprompt\r\n",
            "---\r\nversion: 2\r\ngenerated: true\r\nstudio:\r\n---\r\nprompt\r\n",
        ),
        ("prompt\n", "---\ngenerated: true\n---\n\nprompt\n"),
    ],
)
def test_generated_text(before: str, after: str) -> None:
    assert _generated_text(before) == after
    assert _generated_text(after) == after
