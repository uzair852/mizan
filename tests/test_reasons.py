"""Every problem reason the worker can pick has a label in each worker language and in the owner report."""
from delivery.bot import REASONS, TEXT
from reports.owner_ar import AR, EN


def test_low_pressure_is_a_reason():
    assert "pressure" in REASONS


def test_every_reason_has_worker_labels():
    for lang, t in TEXT.items():
        for r in REASONS:
            assert r in t, f"missing '{r}' button label for {lang}"


def test_every_reason_has_report_labels():
    for t in (AR, EN):
        for r in REASONS:
            assert r in t["reason"], f"missing '{r}' in the owner report"
