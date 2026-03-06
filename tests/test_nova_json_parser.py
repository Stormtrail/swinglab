"""Tests for the Nova JSON stream parser (extract_json_objects)."""

import json

import pytest

from wbb_golf.launch_monitor.connection import extract_json_objects


class TestExtractJsonObjects:
    def test_single_complete_object(self):
        buf = '{"a": 1}\n'
        objects, remainder = extract_json_objects(buf)
        assert len(objects) == 1
        assert json.loads(objects[0]) == {"a": 1}
        assert remainder == ""

    def test_two_objects(self):
        buf = '{"a": 1}\n{"b": 2}\n'
        objects, remainder = extract_json_objects(buf)
        assert len(objects) == 2
        assert json.loads(objects[0]) == {"a": 1}
        assert json.loads(objects[1]) == {"b": 2}

    def test_partial_remainder(self):
        buf = '{"a": 1}\n{"b":'
        objects, remainder = extract_json_objects(buf)
        assert len(objects) == 1
        assert json.loads(objects[0]) == {"a": 1}
        assert '{"b":' in remainder

    def test_empty_buffer(self):
        objects, remainder = extract_json_objects("")
        assert objects == []
        assert remainder == ""

    def test_concatenated_no_newlines(self):
        buf = '{"a": 1}{"b": 2}'
        objects, remainder = extract_json_objects(buf)
        assert len(objects) == 2
        assert json.loads(objects[0]) == {"a": 1}
        assert json.loads(objects[1]) == {"b": 2}

    def test_garbage_prefix(self):
        buf = 'garbage{"a": 1}'
        objects, remainder = extract_json_objects(buf)
        assert len(objects) == 1
        assert json.loads(objects[0]) == {"a": 1}

    def test_oversized_garbage_cleared(self):
        buf = "x" * 9000
        objects, remainder = extract_json_objects(buf)
        assert objects == []
        assert remainder == ""

    def test_small_garbage_preserved(self):
        buf = "xyz"
        objects, remainder = extract_json_objects(buf)
        assert objects == []
        # Small garbage without brace is kept since it's under 8192
        assert remainder == "xyz"

    def test_blank_lines_ignored(self):
        buf = '\n\n{"a": 1}\n\n'
        objects, remainder = extract_json_objects(buf)
        assert len(objects) == 1

    def test_whitespace_around_objects(self):
        buf = '  {"a": 1}  \n  {"b": 2}  \n'
        objects, remainder = extract_json_objects(buf)
        assert len(objects) == 2
