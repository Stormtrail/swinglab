"""Tests for AnnotationStore (pure Python, no Qt)."""

from wbb_golf.camera.annotations import Annotation, AnnotationStore, DrawTool


def _make_line(color="#ff0000"):
    return Annotation(
        tool=DrawTool.LINE,
        color=color,
        width=2.0,
        points=[(0.1, 0.2), (0.5, 0.6)],
    )


def _make_circle():
    return Annotation(
        tool=DrawTool.CIRCLE,
        color="#00cc66",
        width=3.0,
        points=[(0.5, 0.5), (0.7, 0.5)],
    )


class TestAnnotationStore:
    def test_add_and_list(self):
        store = AnnotationStore()
        a = _make_line()
        store.add(a)
        assert len(store.annotations) == 1
        assert store.annotations[0] is a

    def test_add_multiple(self):
        store = AnnotationStore()
        store.add(_make_line())
        store.add(_make_circle())
        assert len(store.annotations) == 2

    def test_undo_removes_last(self):
        store = AnnotationStore()
        a = _make_line("#ff0000")
        b = _make_line("#00ff00")
        store.add(a)
        store.add(b)
        removed = store.undo()
        assert removed is b
        assert len(store.annotations) == 1
        assert store.annotations[0] is a

    def test_undo_empty_returns_none(self):
        store = AnnotationStore()
        assert store.undo() is None

    def test_clear_removes_all(self):
        store = AnnotationStore()
        store.add(_make_line())
        store.add(_make_circle())
        store.clear()
        assert len(store.annotations) == 0

    def test_annotations_returns_copy(self):
        store = AnnotationStore()
        store.add(_make_line())
        copy = store.annotations
        copy.append(_make_circle())
        assert len(store.annotations) == 1  # original unchanged

    def test_draw_tool_values(self):
        assert DrawTool.LINE.value == "line"
        assert DrawTool.CIRCLE.value == "circle"
        assert DrawTool.FREEHAND.value == "freehand"

    def test_annotation_defaults(self):
        a = Annotation(tool=DrawTool.FREEHAND, color="#fff", width=1.0)
        assert a.points == []
