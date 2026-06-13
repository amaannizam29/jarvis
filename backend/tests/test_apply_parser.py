from appagent.commands import parse_apply


def test_full_command():
    assert parse_apply("Apply to Bosch internship #3") == ("Bosch", 3)


def test_no_to_no_hash():
    assert parse_apply("apply Siemens 2") == ("Siemens", 2)


def test_default_index_one():
    assert parse_apply("apply to Continental internship") == ("Continental", 1)


def test_case_insensitive_company_kept():
    assert parse_apply("APPLY TO bmw #4") == ("bmw", 4)


def test_not_an_apply_command():
    assert parse_apply("hello there") is None
    assert parse_apply("what jobs do I have") is None
