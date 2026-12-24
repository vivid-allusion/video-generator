"""Tests for markdown_parser module."""

from unittest.mock import patch

import pytest

from video_generator.processing.markdown_parser import (
    parse_markdown,
    read_markdown,
    validate_image_urls,
)


class TestParseMarkdown:
    def test_single_line_prompt(self):
        content = "A man walks on the beach.\n![start](https://example.com/frame.jpg)"
        prompt, urls, frames, duration, references = parse_markdown(content)
        assert prompt == "A man walks on the beach."
        assert urls == ["https://example.com/frame.jpg"]
        assert frames is None
        assert duration is None
        assert references == {}

    def test_first_non_empty_line(self):
        content = "\n\nHello world\n![img](https://x.com/a.jpg)"
        prompt, _, _, _, _ = parse_markdown(content)
        assert prompt == "Hello world"

    def test_leading_media_embed_is_ignored_bookmark(self):
        content = "![generated](../05.OUTPUT/prev.mp4)\nA real prompt"
        prompt, urls, _, _, _ = parse_markdown(content)
        assert prompt == "A real prompt"
        assert urls == []

    def test_remote_leading_embed_is_ignored_bookmark(self):
        content = (
            "![start](https://x.com/a.jpg)\nA real prompt\n![ref](https://x.com/ref.jpg)"
        )
        prompt, urls, _, _, _ = parse_markdown(content)
        assert prompt == "A real prompt"
        assert urls == ["https://x.com/ref.jpg"]

    def test_empty_content_raises(self):
        with pytest.raises(ValueError, match="No prompt"):
            parse_markdown("")

    def test_whitespace_only_raises(self):
        with pytest.raises(ValueError):
            parse_markdown("   \n   \n")

    def test_multiple_urls(self):
        content = "Prompt\n![a](https://example.com/1.jpg)\n![b](https://example.com/2.jpg)"
        _, urls, _, _, _ = parse_markdown(content)
        assert urls == ["https://example.com/1.jpg", "https://example.com/2.jpg"]

    def test_frames_extracted(self):
        content = "Prompt\n![a](https://example.com/1.jpg)\nframes: 96"
        _, _, frames, _, _ = parse_markdown(content)
        assert frames == 96

    def test_frames_case_insensitive(self):
        content = "Prompt\nFRAMES: 60"
        _, _, frames, _, _ = parse_markdown(content)
        assert frames == 60

    def test_format_warning_for_missing_bang(self):
        warnings: list[str] = []
        content = "Prompt\n[alt](https://example.com/1.jpg)"
        _, urls, _, _, _ = parse_markdown(content, warn=warnings.append)
        assert urls == []
        assert any("missing '!'" in w for w in warnings)

    def test_duration_integer(self):
        content = "Prompt\nduration: 5"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == 5

    def test_duration_token_verbatim(self):
        content = "Prompt\nduration: auto"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == "auto"

    def test_duration_negative_one_is_int(self):
        content = "Prompt\nduration: -1"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == -1

    def test_duration_and_frames_both_parsed(self):
        content = "Prompt\nframes: 96\nduration: auto"
        _, _, frames, duration, _ = parse_markdown(content)
        assert frames == 96
        assert duration == "auto"

    def test_duration_case_insensitive(self):
        content = "Prompt\nDURATION: 8"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == 8

    def test_named_slot_routed_when_declared(self):
        content = "Prompt\n![reference_images](https://example.com/1.jpg)"
        _, urls, _, _, references = parse_markdown(
            content, declared_slots=["reference_images"]
        )
        assert urls == []
        assert references == {"reference_images": ["https://example.com/1.jpg"]}

    def test_empty_alt_stays_primary_with_schema(self):
        content = "Prompt\n![](https://example.com/1.jpg)"
        _, urls, _, _, references = parse_markdown(
            content, declared_slots=["reference_images"]
        )
        assert urls == ["https://example.com/1.jpg"]
        assert references == {}

    def test_unknown_alt_rejected_naming_alt_and_slots(self):
        content = "Prompt\n![foo](https://example.com/1.jpg)"
        with pytest.raises(ValueError, match="'foo'.*reference_images"):
            parse_markdown(content, declared_slots=["reference_images"])

    def test_media_kind_alt_defaults_to_primary_silently(self):
        content = "Prompt\n![video](https://example.com/1.jpg)"
        warnings: list[str] = []
        _, urls, _, _, references = parse_markdown(
            content,
            warn=warnings.append,
            declared_slots=["reference_image_uri", "alpha_uri"],
            primary_slot="source_uri",
        )
        assert urls == ["https://example.com/1.jpg"]
        assert references == {}
        assert warnings == []

    def test_primary_slot_name_alt_routes_to_primary(self):
        content = "Prompt\n![image](https://example.com/1.jpg)"
        _, urls, _, _, references = parse_markdown(
            content, declared_slots=["audio"], primary_slot="image"
        )
        assert urls == ["https://example.com/1.jpg"]
        assert references == {}

    def test_custom_primary_slot_name_alt_routes_to_primary(self):
        content = "Prompt\n![start_image](https://example.com/1.jpg)"
        _, urls, _, _, references = parse_markdown(
            content, declared_slots=["end_image"], primary_slot="start_image"
        )
        assert urls == ["https://example.com/1.jpg"]
        assert references == {}

    def test_primary_slot_name_not_stolen_from_declared(self):
        content = "Prompt\n![audio](https://example.com/1.jpg)"
        _, urls, _, _, references = parse_markdown(
            content, declared_slots=["audio"], primary_slot="image"
        )
        assert urls == []
        assert references == {"audio": ["https://example.com/1.jpg"]}

    def test_named_alt_falls_back_to_primary_without_schema(self):
        content = "Prompt\n![reference_images](https://example.com/1.jpg)"
        _, urls, _, _, references = parse_markdown(content)
        assert urls == ["https://example.com/1.jpg"]
        assert references == {}

    def test_multi_url_same_slot_appends(self):
        content = (
            "Prompt\n![reference_images](https://example.com/1.jpg)\n"
            "![reference_images](https://example.com/2.jpg)"
        )
        _, _, _, _, references = parse_markdown(content, declared_slots=["reference_images"])
        assert references == {
            "reference_images": [
                "https://example.com/1.jpg",
                "https://example.com/2.jpg",
            ]
        }


    def test_html_comment_line_ignored(self):
        content = (
            "Prompt\n"
            "<!-- ![audio](https://example.com/dead.wav) -->\n"
            "![image](https://example.com/live.jpg)"
        )
        _, urls, _, _, references = parse_markdown(
            content, declared_slots=["audio"], primary_slot="image"
        )
        assert urls == ["https://example.com/live.jpg"]
        assert references == {}

    def test_html_comment_block_ignored(self):
        content = (
            "Prompt\n"
            "<!--\n"
            "![audio](https://example.com/dead.wav)\n"
            "Duration: 99\n"
            "-->\n"
            "Duration: 7"
        )
        _, _, _, duration, references = parse_markdown(
            content, declared_slots=["audio"], primary_slot="image"
        )
        assert duration == 7
        assert references == {}

    def test_inline_html_comment_stripped(self):
        content = "A man walks <!-- this part is hidden --> on the beach."
        prompt, _, _, _, _ = parse_markdown(content)
        assert prompt == "A man walks  on the beach."

    def test_unclosed_html_comment_ignores_to_eof(self):
        content = "Prompt\n<!-- ![audio](https://example.com/a.wav)\n"
        warnings: list[str] = []
        _, _, _, _, references = parse_markdown(
            content, warn=warnings.append, declared_slots=["audio"]
        )
        assert references == {}
        assert any("Unclosed HTML comment" in w for w in warnings)

    def test_commented_out_whole_markdown_raises(self):
        content = "<!--\nPrompt\n![image](https://example.com/a.jpg)\n-->"
        with pytest.raises(ValueError, match="No prompt"):
            parse_markdown(content)


class TestFencedPromptShape:
    """The ```prompt fence: every line to the closing ```, newlines kept."""

    def test_fenced_single_line_prompt(self):
        content = "```prompt\nA man walks on the beach.\n```\n![img](https://example.com/frame.jpg)"
        prompt, urls, frames, duration, references = parse_markdown(content)
        assert prompt == "A man walks on the beach."
        assert urls == ["https://example.com/frame.jpg"]
        assert frames is None
        assert duration is None
        assert references == {}

    def test_fenced_multi_line_prompt_keeps_newlines(self):
        content = "```prompt\nLine one.\nLine two.\n```\n"
        prompt, *_ = parse_markdown(content)
        assert prompt == "Line one.\nLine two."

    def test_fenced_prompt_after_shape1_render_bookmark(self):
        content = (
            "![260407-abc-1](../../02_RW_GEN_IMG/run/260407-abc-1.png)\n"
            "\n"
            "```prompt\n"
            "A man walks on the beach.\n"
            "```\n"
            "![img](https://example.com/frame.jpg)"
        )
        prompt, urls, _, _, _ = parse_markdown(content)
        assert prompt == "A man walks on the beach."
        assert urls == ["https://example.com/frame.jpg"]

    def test_fenced_prompt_content_is_opaque(self):
        content = (
            "```prompt\n"
            "[not a link](https://example.com/x.jpg)\n"
            "duration: 99\n"
            "![ref](https://example.com/ref.jpg)\n"
            "```\n"
            "duration: 4\n"
        )
        warnings: list[str] = []
        prompt, urls, frames, duration, references = parse_markdown(
            content, warn=warnings.append, declared_slots=["reference_images"]
        )
        assert prompt == (
            "[not a link](https://example.com/x.jpg)\n"
            "duration: 99\n"
            "![ref](https://example.com/ref.jpg)"
        )
        assert urls == []
        assert frames is None
        assert duration == 4
        assert references == {}
        assert warnings == []

    def test_fenced_prompt_with_ref_line_after(self):
        content = "```prompt\nA man walks.\n```\n![ref](https://example.com/ref.jpg)\n"
        prompt, urls, _, _, references = parse_markdown(
            content, declared_slots=["reference_images"]
        )
        assert prompt == "A man walks."
        assert urls == []
        assert references == {"reference_images": ["https://example.com/ref.jpg"]}

    def test_fenced_prompt_with_legacy_duration_line(self):
        content = "```prompt\nA man.\n```\nduration: 6\n"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == 6

    def test_unclosed_prompt_fence_takes_rest_and_warns(self):
        content = "```prompt\nA man walks.\n![img](https://example.com/frame.jpg)\n"
        warnings: list[str] = []
        prompt, urls, _, _, _ = parse_markdown(content, warn=warnings.append)
        assert prompt == "A man walks.\n![img](https://example.com/frame.jpg)"
        assert urls == []
        assert any("unclosed" in w for w in warnings)

    def test_empty_prompt_fence_raises(self):
        with pytest.raises(ValueError, match="No prompt"):
            parse_markdown("```prompt\n```\n")


class TestFencedDurationShape:
    """The ```duration fence: first non-empty line inside, same coercion."""

    def test_fenced_duration_integer(self):
        content = "Prompt\n```duration\n8\n```\n"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == 8

    def test_fenced_duration_token_verbatim(self):
        content = "Prompt\n```duration\nauto\n```\n"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == "auto"

    def test_fenced_duration_negative_one_is_int(self):
        content = "Prompt\n```duration\n-1\n```\n"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == -1

    def test_fenced_duration_first_non_empty_line_wins(self):
        content = "Prompt\n```duration\n\n7\n9\n```\n"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == 7

    def test_fenced_duration_after_fenced_prompt(self):
        content = "```prompt\nA man.\n```\n```duration\n12\n```\n![img](https://example.com/f.jpg)"
        prompt, urls, _, duration, _ = parse_markdown(content)
        assert prompt == "A man."
        assert duration == 12
        assert urls == ["https://example.com/f.jpg"]

    def test_fenced_duration_content_is_opaque(self):
        content = "Prompt\n```duration\n6\n[alt](https://example.com/x.jpg)\n```\n"
        warnings: list[str] = []
        _, urls, _, duration, _ = parse_markdown(content, warn=warnings.append)
        assert duration == 6
        assert urls == []
        assert warnings == []

    def test_legacy_duration_line_wins_when_first(self):
        content = "Prompt\nduration: 3\n```duration\n9\n```\n"
        _, _, _, duration, _ = parse_markdown(content)
        assert duration == 3

    def test_unclosed_duration_fence_reads_first_line_and_warns(self):
        content = "Prompt\n```duration\n4\n"
        warnings: list[str] = []
        _, _, _, duration, _ = parse_markdown(content, warn=warnings.append)
        assert duration == 4
        assert any("unclosed" in w for w in warnings)


class TestImgRefAliases:
    """`img` → primary (silent); `ref` → the declared reference-image slot; mixing is rejected."""

    def test_img_alt_routes_to_primary_without_warning(self):
        content = "Prompt\n![img](https://example.com/frame.jpg)"
        warnings: list[str] = []
        _, urls, _, _, references = parse_markdown(
            content, warn=warnings.append, declared_slots=["reference_images"]
        )
        assert urls == ["https://example.com/frame.jpg"]
        assert references == {}
        assert warnings == []

    def test_ref_alt_routes_to_reference_images_slot(self):
        content = "Prompt\n![ref](https://example.com/ref.jpg)"
        _, urls, _, _, references = parse_markdown(content, declared_slots=["reference_images"])
        assert urls == []
        assert references == {"reference_images": ["https://example.com/ref.jpg"]}

    def test_ref_alt_routes_to_reference_image_urls_slot(self):
        content = "Prompt\n![ref](https://example.com/ref.jpg)"
        _, urls, _, _, references = parse_markdown(
            content, declared_slots=["reference_image_urls"]
        )
        assert urls == []
        assert references == {"reference_image_urls": ["https://example.com/ref.jpg"]}

    @pytest.mark.parametrize("alt", ["ref", "reference_images", "reference_image_urls"])
    def test_reference_alts_route_to_oxen_input_images(self, alt):
        content = f"Prompt\n![{alt}](https://example.com/ref.jpg)"
        _, urls, _, _, references = parse_markdown(
            content, declared_slots=["input_images", "input_videos"]
        )
        assert urls == []
        assert references == {"input_images": ["https://example.com/ref.jpg"]}

    def test_img_and_ref_mix_rejected_for_reference_image_urls(self):
        content = (
            "Prompt\n![img](https://example.com/frame.jpg)\n![ref](https://example.com/ref.jpg)\n"
        )
        with pytest.raises(ValueError, match="reference-image"):
            parse_markdown(content, declared_slots=["reference_image_urls"])

    def test_ref_alt_rejected_when_slot_undeclared(self):
        content = "Prompt\n![ref](https://example.com/ref.jpg)"
        with pytest.raises(ValueError, match="'ref'.*audio"):
            parse_markdown(content, declared_slots=["audio"])

    @pytest.mark.parametrize("alt", ["ref", "reference_images", "reference_image_urls"])
    @pytest.mark.parametrize("slot", ["reference_images", "reference_image_urls"])
    def test_all_reference_alts_reach_the_declared_slot(self, alt, slot):
        content = f"Prompt\n![{alt}](https://e.com/1.jpg)\n![{alt}](https://e.com/2.jpg)"
        _, urls, _, _, references = parse_markdown(content, declared_slots=[slot])
        assert urls == []
        assert references == {slot: ["https://e.com/1.jpg", "https://e.com/2.jpg"]}

    def test_start_frame_beside_h3_reference_rejected(self):
        content = "Prompt\n![](https://e.com/1.jpg)\n![reference_images](https://e.com/2.jpg)"
        with pytest.raises(ValueError, match="reference-image"):
            parse_markdown(
                content, declared_slots=["reference_image_urls"], primary_slot="first_frame_image"
            )

    def test_two_primary_pictures_rejected_naming_input(self):
        content = "Prompt\n![](https://e.com/1.jpg)\n![](https://e.com/2.jpg)"
        with pytest.raises(ValueError, match="first_frame_image"):
            parse_markdown(
                content, declared_slots=["last_frame_image"], primary_slot="first_frame_image"
            )

    def test_img_and_ref_mix_rejected(self):
        content = (
            "Prompt\n![img](https://example.com/frame.jpg)\n![ref](https://example.com/ref.jpg)\n"
        )
        with pytest.raises(ValueError, match="reference-image"):
            parse_markdown(content, declared_slots=["reference_images"])

    def test_mix_rejection_also_for_slot_name_and_primary_alias(self):
        content = (
            "Prompt\n"
            "![image](https://example.com/frame.jpg)\n"
            "![reference_images](https://example.com/ref.jpg)"
        )
        with pytest.raises(ValueError, match="reference-image"):
            parse_markdown(content, declared_slots=["reference_images"])

    def test_read_markdown_fenced_shapes(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text(
            "```prompt\nA man walks.\n```\n```duration\n9\n```\n![img](https://example.com/f.jpg)\n"
        )
        markdown_files = read_markdown(tmp_path, dry_run=True)
        assert len(markdown_files) == 1
        assert markdown_files[0]["prompt"] == "A man walks."
        assert markdown_files[0]["duration"] == 9
        assert markdown_files[0]["reference_urls"] == ["https://example.com/f.jpg"]

    def test_read_markdown_rejects_img_ref_mix(self, tmp_path):
        (tmp_path / "mix.md").write_text(
            "Prompt\n![img](https://example.com/frame.jpg)\n![ref](https://example.com/ref.jpg)\n"
        )
        (tmp_path / "ok.md").write_text("Good prompt\n")
        markdown_files = read_markdown(tmp_path, dry_run=True, declared_slots=["reference_images"])
        assert [m["path"].name for m in markdown_files] == ["ok.md"]


class TestStudioMarksBlock:
    """A front matter block at the top is skipped whole; the old bottom place is refused."""

    _BLOCK = (
        "---\n"
        "studio:\n"
        "  marks:\n"
        "    rating: 3\n"
        "    colors: [green, red]\n"
        '    emoji: ["\U0001f600", "\U0001f4a9"]\n'
        "---\n"
    )

    def test_block_skipped_matches_blockless_file(self):
        base = "A detective in a dim office\n![](https://example.com/a.jpg)\n"
        warnings: list[str] = []
        with_block = parse_markdown(self._BLOCK + base, warn=warnings.append)
        without_block = parse_markdown(base)
        assert with_block == without_block
        assert warnings == []

    def test_block_is_never_a_url_or_prompt(self):
        content = self._BLOCK + "Prompt\n"
        prompt, urls, frames, duration, references = parse_markdown(content)
        assert prompt == "Prompt"
        assert urls == []
        assert frames is None
        assert duration is None
        assert references == {}

    def test_extra_and_unknown_children_skipped(self):
        content = (
            "---\n"
            "studio:\n"
            "  marks:\n"
            "    rating: 5\n"
            "  timecode: 00:00:12\n"
            "  future_key: [a, b, c]\n"
            "---\n"
            "Prompt\n"
        )
        warnings: list[str] = []
        prompt, urls, _, _, _ = parse_markdown(content, warn=warnings.append)
        assert prompt == "Prompt"
        assert urls == []
        assert warnings == []

    def test_malformed_yaml_inside_block_skipped_without_crash(self):
        content = (
            "---\n"
            "studio:\n"
            "  marks:\n"
            "    rating: 3\n"
            "   colors: [unclosed\n"
            "  : : :\n"
            "---\n"
            "Prompt\n"
        )
        warnings: list[str] = []
        prompt, urls, _, _, _ = parse_markdown(content, warn=warnings.append)
        assert prompt == "Prompt"
        assert urls == []
        assert warnings == []

    def test_duration_and_frames_around_block_unchanged(self):
        content = self._BLOCK + "Prompt\nframes: 96\nduration: auto\n"
        _, _, frames, duration, _ = parse_markdown(content)
        assert frames == 96
        assert duration == "auto"

    def test_non_studio_trailing_fence_keeps_today_behaviour(self):
        content = (
            "Prompt\n"
            "---\n"
            "other_namespace:\n"
            "  ref: ![a](https://example.com/a.jpg)\n"
            "---\n"
        )
        _, urls, _, _, references = parse_markdown(content)
        assert urls == ["https://example.com/a.jpg"]
        assert references == {}

    def test_any_keys_front_matter_skipped(self):
        content = "---\nPrompt Summary: An owl turns.\n---\nAn owl turns its head.\n"
        assert parse_markdown(content)[0] == "An owl turns its head."

    def test_trailing_studio_block_refused(self):
        with pytest.raises(ValueError, match="top"):
            parse_markdown("Prompt\n\n" + self._BLOCK)

    def test_block_without_prompt_raises(self):
        with pytest.raises(ValueError, match="No prompt"):
            parse_markdown(self._BLOCK)

    def test_inline_studio_root_key_skipped(self):
        content = "---\nstudio: {marks: {rating: 1}}\n---\nPrompt\n"
        prompt, urls, _, _, _ = parse_markdown(content)
        assert prompt == "Prompt"
        assert urls == []

    def test_read_markdown_strips_block(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text(
            "---\n"
            "studio:\n"
            "  marks:\n"
            "    rating: 2\n"
            "---\n"
            "Prompt\n"
            "duration: 7\n"
            "![](https://example.com/frame.jpg)\n"
        )
        markdown_files = read_markdown(tmp_path, dry_run=True)
        assert len(markdown_files) == 1
        assert markdown_files[0]["duration"] == 7
        assert markdown_files[0]["reference_urls"] == ["https://example.com/frame.jpg"]


class TestValidateImageUrls:
    def test_split_valid_invalid(self):
        class FakeResp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with patch("video_generator.processing.markdown_parser.urllib.request.urlopen") as mock_open:
            mock_open.side_effect = [FakeResp(), ValueError("down")]
            valid, invalid = validate_image_urls(["https://a.com/1.jpg", "https://b.com/2.jpg"])
            assert valid == ["https://a.com/1.jpg"]
            assert invalid == ["https://b.com/2.jpg"]


class TestReadMarkdown:
    def test_empty_dir_returns_empty_list(self, tmp_path):
        markdown_files = read_markdown(tmp_path)
        assert markdown_files == []

    def test_dry_run_skips_head_validation(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text("Prompt\n![a](https://example.com/frame.jpg)\n")
        with patch("video_generator.processing.markdown_parser.validate_image_urls") as mock_validate:
            markdown_files = read_markdown(tmp_path, dry_run=True)
            mock_validate.assert_not_called()
        assert len(markdown_files) == 1
        assert markdown_files[0]["reference_urls"] == ["https://example.com/frame.jpg"]

    def test_nested_markdown_files_found(self, tmp_path):
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "b.md").write_text("Nested prompt\n")
        markdown_files = read_markdown(tmp_path, dry_run=True)
        assert len(markdown_files) == 1
        assert markdown_files[0]["path"].name == "b.md"

    def test_parse_failure_rejects_markdown(self, tmp_path):
        (tmp_path / "bad.md").write_text("![only](https://example.com/a.jpg)\n")
        (tmp_path / "good.md").write_text("Good prompt\n")
        markdown_files = read_markdown(tmp_path, dry_run=True)
        assert len(markdown_files) == 1
        assert markdown_files[0]["prompt"] == "Good prompt"

    def test_all_rejected_returns_empty(self, tmp_path):
        (tmp_path / "bad.md").write_text("![only](https://example.com/a.jpg)\n")
        assert read_markdown(tmp_path, dry_run=True) == []

    def test_unreachable_primary_url_rejects_markdown(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text("Prompt\n![](https://example.com/frame.jpg)\n")
        with patch(
            "video_generator.processing.markdown_parser.validate_image_urls",
            return_value=([], ["https://example.com/frame.jpg"]),
        ):
            markdown_files = read_markdown(tmp_path, dry_run=False)
        assert markdown_files == []

    def test_unreachable_named_slot_url_rejects_markdown(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text(
            "Prompt\n"
            "![](https://example.com/frame.jpg)\n"
            "![audio](https://example.com/dead.wav)\n"
        )
        with patch(
            "video_generator.processing.markdown_parser.validate_image_urls",
            return_value=(["https://example.com/frame.jpg"], ["https://example.com/dead.wav"]),
        ):
            markdown_files = read_markdown(tmp_path, dry_run=False, declared_slots=["audio"])
        assert markdown_files == []

    def test_reachable_media_keeps_markdown(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text(
            "Prompt\n"
            "![](https://example.com/frame.jpg)\n"
            "![audio](https://example.com/music.wav)\n"
        )
        with patch(
            "video_generator.processing.markdown_parser.validate_image_urls",
            return_value=(
                ["https://example.com/frame.jpg", "https://example.com/music.wav"],
                [],
            ),
        ):
            markdown_files = read_markdown(tmp_path, dry_run=False, declared_slots=["audio"])
        assert len(markdown_files) == 1
        assert markdown_files[0]["reference_urls"] == ["https://example.com/frame.jpg"]
        assert markdown_files[0]["references"] == {"audio": ["https://example.com/music.wav"]}

    def test_declared_slots_passed_to_parser(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text("Prompt\n![reference_images](https://example.com/frame.jpg)\n")
        markdown_files = read_markdown(tmp_path, dry_run=True, declared_slots=["reference_images"])
        assert markdown_files[0]["reference_urls"] == []
        assert markdown_files[0]["references"] == {
            "reference_images": ["https://example.com/frame.jpg"]
        }

    def test_primary_slot_passed_to_parser(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text("Prompt\n![start_image](https://example.com/frame.jpg)\n")
        markdown_files = read_markdown(
            tmp_path, dry_run=True, declared_slots=["end_image"], primary_slot="start_image"
        )
        assert markdown_files[0]["reference_urls"] == ["https://example.com/frame.jpg"]
        assert markdown_files[0]["references"] == {}

    def test_duration_and_references_in_markdown(self, tmp_path):
        markdown = tmp_path / "b.md"
        markdown.write_text("Prompt\nduration: auto\n![](https://example.com/frame.jpg)\n")
        markdown_files = read_markdown(tmp_path, dry_run=True)
        assert markdown_files[0]["duration"] == "auto"
        assert markdown_files[0]["reference_urls"] == ["https://example.com/frame.jpg"]


def test_empty_prompt_refused_by_default_and_naming_file(tmp_path):
    (tmp_path / "S09_empty.md").write_text("\n")
    from loguru import logger

    messages: list[str] = []
    sink = logger.add(messages.append, level="ERROR")
    try:
        assert read_markdown(tmp_path) == []
    finally:
        logger.remove(sink)
    assert any("S09_empty.md" in m for m in messages)


def test_empty_prompt_admitted_when_allowed(tmp_path):
    (tmp_path / "S01_empty.md").write_text("\n")
    result = read_markdown(tmp_path, allow_empty_prompt=True)
    assert [m["prompt"] for m in result] == [""]


def test_rejected_file_gets_card_and_fixed_file_loses_it(tmp_path):
    from PIL import Image

    from video_generator.processing.markdown_parser import read_markdown

    md = tmp_path / "shot.md"
    md.write_text("A prompt.\n\n![nope](https://x.test/a.jpg)\n")
    assert read_markdown(tmp_path, dry_run=True, declared_slots=["last"]) == []
    card = tmp_path / "shot_REJECTED.png"
    assert Image.open(card).size == (1280, 720)
    assert read_markdown(tmp_path, dry_run=True, declared_slots=["last"]) == []
    assert [p.name for p in tmp_path.glob("*.png")] == ["shot_REJECTED.png"]
    md.write_text("A prompt.\n")
    assert len(read_markdown(tmp_path, dry_run=True)) == 1
    assert not card.exists()


_TWO = "A prompt\n![](http://a/1.jpg)\n![last_frame](http://a/2.jpg)\n"


@pytest.mark.parametrize(
    "slot",
    ["last_frame_image", "end_image_url", "tail_image_url", "last_image_url", "last_frame", "end_image"],
)
def test_last_frame_alt_routes_to_the_rows_own_slot(slot):
    _, urls, _, _, refs = parse_markdown(_TWO, declared_slots=[slot], primary_slot="image")
    assert urls == ["http://a/1.jpg"]
    assert refs == {slot: ["http://a/2.jpg"]}


def test_two_plain_pictures_say_how_to_give_a_last_frame():
    content = "A prompt\n![](http://a/1.jpg)\n![](http://a/2.jpg)\n"
    with pytest.raises(ValueError, match=r"!\[last_frame\]"):
        parse_markdown(content, declared_slots=["end_image"], primary_slot="image")


def test_no_last_frame_row_refuses_two_pictures_and_last_frame_line():
    content = "A prompt\n![](http://a/1.jpg)\n![](http://a/2.jpg)\n"
    with pytest.raises(ValueError, match="no last frame") as e:
        parse_markdown(content, declared_slots=["reference_images"], primary_slot="image")
    assert "declared slot" not in str(e.value)
    with pytest.raises(ValueError, match="no last frame"):
        parse_markdown(_TWO, declared_slots=["reference_images"], primary_slot="image")


def test_about_files_are_left_out_untouched(tmp_path):
    from video_generator.processing.markdown_parser import read_markdown

    (tmp_path / "sub").mkdir()
    notes = [tmp_path / "@ANA_ABOUT.md", tmp_path / "sub" / "Shot_About_v2.md"]
    for n in notes:
        n.write_text("![nope](https://x.test/a.jpg)\n")
    (tmp_path / "shot.md").write_text("A prompt.\n")
    result = read_markdown(tmp_path, dry_run=True, declared_slots=["last"])
    assert [m["path"].name for m in result] == ["shot.md"]
    assert not list(tmp_path.rglob("*.png"))
    assert all(n.read_text().startswith("![nope]") for n in notes)


_P = "https://x.test/{}.jpg"


@pytest.mark.parametrize(
    "primary, slots",
    [
        ("image_urls", ["video_urls", "audio_urls"]),
        ("reference_image_urls", ["reference_video_urls", "reference_audio_urls", "target_audio_url"]),
    ],
)
@pytest.mark.parametrize("alt", ["", "ref", "primary"])
def test_list_main_input_takes_every_picture_in_order(primary, slots, alt):
    alt = primary if alt == "primary" else alt
    md = "A prompt.\n" + "".join(f"![{alt}]({_P.format(n)})\n" for n in "abc")
    md += "![video_urls](https://x.test/c.mp4)\n".replace("video_urls", slots[0])
    _, urls, _, _, refs = parse_markdown(md, declared_slots=slots, primary_slot=primary)
    assert urls == [_P.format(n) for n in "abc"]
    assert refs == {slots[0]: ["https://x.test/c.mp4"]}


def test_one_link_main_input_still_refuses_two_pictures():
    md = f"A prompt.\n![]({_P.format('a')})\n![]({_P.format('b')})\n"
    with pytest.raises(ValueError, match="pictures found"):
        parse_markdown(md, declared_slots=["end_image_url"], primary_slot="image_url")
