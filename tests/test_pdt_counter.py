from unittest.mock import MagicMock
from apex.data.pdt_counter import get_pdt_count


def test_get_pdt_count_returns_int():
    repo = MagicMock()
    repo.get_pdt_count.return_value = 3
    result = get_pdt_count(repo, days=5)
    assert result == 3
    assert isinstance(result, int)


def test_get_pdt_count_uses_configured_days():
    repo = MagicMock()
    repo.get_pdt_count.return_value = 0
    get_pdt_count(repo, days=5)
    repo.get_pdt_count.assert_called_once_with(days=5)
