"""No private artifacts, network or training needed."""

import pytest

from backend.app.services.context_graph import zone_reference


def test_reference_identity():
    row = {"label_row": 5}
    name = "Job Zone Five: Extensive Preparation Needed"
    ref = zone_reference(row, {"name": name})
    assert ref["training"] and ref["experience"] and ref["education"]
    with pytest.raises(ValueError):
        zone_reference(row, {"name": "Wrong group"})
