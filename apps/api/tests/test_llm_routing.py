import pytest

from edututor_api.llm.routing import UnknownRoleError, model_for_role


def test_known_roles_resolve_to_models() -> None:
    for role in ("tutor", "classifier", "marker", "hard_case", "ingestion_batch"):
        model = model_for_role(role)
        assert isinstance(model, str)
        assert model, f"Empty model for role {role}"


def test_unknown_role_raises() -> None:
    with pytest.raises(UnknownRoleError):
        model_for_role("not_a_real_role")
