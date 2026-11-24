from app.pii import mask
from app.policies import policy_numbers


def test_policy_numbers_come_from_the_mask_map_in_order() -> None:
    masked = mask("policy AUT-1111-2222, old policy AUT-3333-4444, call 416-555-0142")
    assert policy_numbers(masked) == ["AUT-1111-2222", "AUT-3333-4444"]


def test_no_policy_number() -> None:
    assert policy_numbers(mask("my car was hit")) == []
