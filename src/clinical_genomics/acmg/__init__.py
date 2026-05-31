"""ACMG/AMP transparent criteria evaluation."""

__all__ = ["evaluate_acmg"]


def __getattr__(name: str):
    if name == "evaluate_acmg":
        from clinical_genomics.acmg.evaluator import evaluate_acmg

        return evaluate_acmg
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
