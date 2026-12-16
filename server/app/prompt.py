"""Prompt composition for the pretrained vision-language model.

Facts are written as plain sentences, one per line. A small reader model such
as FlanT5-base answers reliably only when each number sits next to the words
that name it; compact key:value blocks get mismatched.
"""

from .meta import TileMeta

PREAMBLE = "Answer using only these facts."

# Human names for segment_class codes (LAS classification + growth forms),
# so the reader can answer "what is this object?" in words, not codes.
CLASS_LABELS = {
    1: "unclassified", 2: "ground", 3: "low vegetation", 4: "medium vegetation",
    5: "vegetation", 6: "building", 7: "low point", 9: "water",
    64: "forb", 65: "woody debris", 66: "grass hummock", 67: "shrub", 68: "mallee",
}

# Deterministic question router: promotes the fact block that matches the
# question noun. Lightweight keyword tables, no model call, no fuzzy matching.
_QUESTION_TOPICS = (
    ("building", ("building", "buildings", "house", "houses", "home", "homes",
                  "structure", "structures")),
    ("canopy", ("canopy", "tree", "trees", "vegetation", "segment", "segments",
                "height", "tallest", "ground", "elevation")),
)


def _question_topic(question: str) -> str | None:
    text = question.lower()
    for topic, words in _QUESTION_TOPICS:
        if any(w == text.strip("?.! ") for w in words) or topic in text:
            return topic
    if any(w in text for w in _QUESTION_TOPICS[0][1]):
        return "building"
    return None


def _building_lines(meta: TileMeta) -> list[str]:
    if meta.building_point_count == 0:
        return ["Buildings: 0 objects (connected building regions of at least "
                "25 square metres), 0 points."]
    return [
        f"Buildings: {meta.building_object_count} objects (connected building regions "
        f"of at least 25 square metres), {meta.building_point_count} points.",
        f"Average building height above ground: {meta.building_height_mean:.1f} metres.",
        f"Maximum building height above ground: {meta.building_height_max:.1f} metres.",
    ]


def _tile_lines(meta: TileMeta, question: str = "") -> list[str]:
    width, height = meta.extent_m
    lines = [
        f"Tile size: {width:.1f}x{height:.1f} metres.",
        f"Points: {meta.point_count}.",
        f"SAM mask segments: {meta.segment_count} fragments, not objects.",
        f"Vegetation canopy patches: {meta.vegetation_patch_count} connected regions "
        f"of at least 25 square metres.",
        f"Ground elevation minimum: {meta.dtm_min:.1f} metres.",
        f"Ground elevation median: {meta.dtm_median:.1f} metres.",
        f"Ground elevation maximum: {meta.dtm_max:.1f} metres.",
        f"Canopy height above ground median: {meta.chm_median:.1f} metres.",
        f"Canopy height above ground maximum: {meta.chm_max:.1f} metres.",
        f"Highest surface elevation: {meta.dsm_max:.1f} metres.",
    ]
    if meta.class_counts:
        classes = ", ".join(f"class {k} has {v} points"
                            for k, v in sorted(meta.class_counts.items()))
        lines.append(f"Segment classes: {classes}.")
    if meta.building_point_count:
        lines.extend(_building_lines(meta))
    if _question_topic(question) == "building":
        buildings = _building_lines(meta)
        lines = [*buildings, *[line for line in lines if line not in buildings]]
    if meta.segments:
        tall = max(meta.segments, key=lambda s: s.chm_max)
        lines.append(
            f"Tallest segment: id {tall.segment_id}, canopy height above ground maximum "
            f"{tall.chm_max:.1f} metres, {tall.n_points} points, "
            f"intensity median {tall.intensity_median:.1f}."
        )
    return lines


def _segment_line(seg) -> str:
    r, g, b = seg.rgb_mean
    label = CLASS_LABELS.get(seg.segment_class)
    class_part = (f"class {seg.segment_class} ({label})" if label
                  else f"class {seg.segment_class}")
    return (
        f"Segment {seg.segment_id}: {class_part}, {seg.n_points} points, "
        f"canopy height above ground median {seg.chm_median:.1f} metres, "
        f"canopy height above ground maximum {seg.chm_max:.1f} metres, "
        f"intensity median {seg.intensity_median:.1f}, mean RGB {r}/{g}/{b}."
    )


def build_prompt(meta: TileMeta, question: str, max_chars: int = 1800,
                 max_segments: int = 12, segment_id: int | None = None) -> str:
    """Fact sentences plus question, trimmed to fit the model's input budget.

    With segment_id (clicked object), only that segment's facts are sent.
    """
    if segment_id is not None:
        seg = next((s for s in meta.segments if s.segment_id == segment_id), None)
        if seg is not None:
            head = "\n".join([PREAMBLE,
                              "Selected segment only. Answer about this segment.",
                              _segment_line(seg)])
            tail = "Question: \nAnswer:"
            if len(head) + len(tail) + 1 > max_chars:
                raise ValueError(f"max_chars={max_chars} cannot hold the segment block")
            room = max_chars - len(head) - len(tail) - 1
            return f"{head}\nQuestion: {' '.join(question.split())[:room]}\nAnswer:"
    head = "\n".join([PREAMBLE, *_tile_lines(meta, question)])
    tail = "Question: \nAnswer:"
    if len(head) + len(tail) > max_chars:
        raise ValueError(f"max_chars={max_chars} cannot hold the tile block")

    lines = [_segment_line(seg) for seg in meta.segments[:max_segments]]
    question = " ".join(question.split())
    budget = max_chars - len(head) - len(tail) - 1

    while lines:
        block = "\n".join(lines)
        if len(block) + len(question) <= budget:
            break
        lines.pop()
    else:
        block = ""

    room = max(budget - (len(block) + 1 if block else 0), 0)
    question = question[:room]

    parts = [head]
    if block:
        parts.append(block)
    parts.append(f"Question: {question}\nAnswer:")
    return "\n".join(parts)
