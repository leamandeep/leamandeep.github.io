from dataclasses import replace

from app.answer import format_answer
from app.chat import trim_to_token_budget
from app.meta import SegmentStats, TileMeta
from app.prompt import build_prompt


def _meta(segments=(), segment_count=None):
    return TileMeta(extent_m=(30.0, 30.0), point_count=492149,
                    dtm_min=63.1, dtm_median=64.5, dtm_max=70.0,
                    dsm_max=90.4, chm_max=25.9, chm_median=6.2,
                    segment_count=len(segments) if segment_count is None else segment_count,
                    class_counts={67: 40, 68: 34}, segments=segments)


def _seg(i, n=100):
    return SegmentStats(segment_id=i, segment_class=68, n_points=n,
                        height_median=12.0, height_max=15.0, chm_median=7.5, chm_max=10.5,
                        intensity_median=200.0, rgb_mean=(120, 90, 60))


def test_prompt_contains_segment_facts():
    prompt = build_prompt(_meta((_seg(1),)), "How many segments are there?")
    assert "Tile size: 30.0x30.0 metres." in prompt
    assert "SAM mask segments: 1 fragments, not objects." in prompt
    assert "Ground elevation median: 64.5 metres." in prompt
    assert "Canopy height above ground maximum: 25.9 metres." in prompt
    assert "Segment 1: class 68" in prompt
    assert prompt.endswith("Question: How many segments are there?\nAnswer:")


def test_prompt_contains_no_segments():
    prompt = build_prompt(_meta(segments=(), segment_count=0), "Any trees?")
    assert "SAM mask segments: 0 fragments, not objects." in prompt
    assert "Segment 1:" not in prompt
    assert "Any trees?" in prompt


def test_prompt_truncates_segments_to_budget():
    segments = tuple(_seg(i) for i in range(1, 41))
    prompt = build_prompt(_meta(segments, segment_count=40), "q", max_chars=900)
    assert len(prompt) <= 900
    assert "Segment 1:" in prompt
    assert "Segment 40:" not in prompt


def test_prompt_names_the_tallest_segment():
    tall = SegmentStats(segment_id=9, segment_class=67, n_points=5,
                        height_median=20.0, height_max=40.0, chm_median=9.0,
                        chm_max=29.0, intensity_median=42.0, rgb_mean=(1, 2, 3))
    prompt = build_prompt(_meta((_seg(1), tall)), "Which segment is tallest?")
    assert "Tallest segment: id 9" in prompt
    assert "intensity median 42.0" in prompt


def test_prompt_never_drops_metadata_then_truncates_question():
    question = "why " * 2000
    prompt = build_prompt(_meta((_seg(1),)), question, max_chars=800)
    assert len(prompt) <= 800
    assert "Ground elevation median: 64.5 metres." in prompt
    assert prompt.endswith("Answer:")


def test_building_questions_get_building_facts_first():
    meta = replace(_meta((_seg(1),)), building_segment_count=5,
                   building_object_count=3, vegetation_patch_count=7,
                   building_point_count=1200, building_height_mean=8.4,
                   building_height_max=11.2)
    for question in ("How many buildings are there?", "How many houses?",
                     "Tallest building height?"):
        prompt = build_prompt(meta, question)
        assert prompt.index("Buildings: 3 objects") < prompt.index("SAM mask segments")
        assert "Average building height above ground: 8.4 metres." in prompt


def test_selected_segment_prompt_has_only_that_segment():
    prompt = build_prompt(_meta((_seg(1), _seg(2))), "What is this object?",
                          segment_id=2)
    assert "Selected segment only" in prompt
    assert "Segment 2: class 68 (mallee)" in prompt
    assert "Segment 1:" not in prompt
    assert "Tile size:" not in prompt
    assert prompt.endswith("Question: What is this object?\nAnswer:")


def test_unknown_segment_validated_by_route_not_prompt():
    # build_prompt alone falls back silently to the tile block; the route is
    # responsible for rejecting unknown segment ids with 422.
    prompt = build_prompt(_meta((_seg(1),)), "q", segment_id=99)
    assert "Tile size: 30.0x30.0 metres." in prompt


def test_format_answer():
    assert format_answer("") == "No answer was produced."
    assert format_answer("2 segments.") == "2 segments."
    assert format_answer("25.9 metres") == "The answer is 25.9 metres."


def test_trim_to_token_budget_keeps_question_tail():
    counter = lambda text: len(text.split())
    text = "line one\nline two\nline three\nQuestion: what?\nAnswer:"
    trimmed = trim_to_token_budget(text, counter, 8)
    assert len(trimmed.split()) <= 8
    assert trimmed.endswith("Question: what?\nAnswer:")
    assert "line one" in trimmed
