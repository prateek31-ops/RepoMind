import pytest

from repomind.repositories import github_locator


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/org/repo",
        "git@github.com:org/repo",
        "file:///foo",
        "https://github.com@evil.test/o/r",
        "https://github.com.evil.test/org/repo",
        "https://github.com/../secret",
        "https://github.com/org/..",
        "https://github.com/org/a%2Fb",
        "https://github.com/org/repo?token=x",
        "https://github.com/org/repo#fork",
        "https://github.com/org/repo/tree/main",
        "https://github.com/org\\repo",
        "https://github.com:443/o/r",
        "https://github.com/org/.git",
        "https://github.com/org/r\n",
    ],
)
def test_invalid_github_source(url: str) -> None:
    with pytest.raises(ValueError):
        github_locator(url)


def test_normalize() -> None:
    assert (
        github_locator("https://GitHub.com/Some-org/My.repo.GIT/") == "some-org/my.repo"
    )
