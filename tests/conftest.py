"""Fælles testopsætning."""

import pytest

import custom_components  # noqa: F401  (skal hentes herfra, før testmiljøets egen mappe)


@pytest.fixture(autouse=True)
def _custom(request):
    request.getfixturevalue("enable_custom_integrations")
    yield
