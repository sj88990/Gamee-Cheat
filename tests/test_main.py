"""
Test suite for main.py.

Coverage areas
--------------
1. get_checksum  — pure MD5 helper, no I/O
2. game_link     — regex URL parser, no I/O
3. check_is_digit — input validator, no I/O
4. get_token     — HTTP POST; mocked with unittest.mock
5. game_id       — HTTP POST; mocked with unittest.mock
6. send_score    — HTTP POST; mocked with unittest.mock

PySimpleGUI is stubbed out in conftest.py so importing main does not
open a window or block on the event loop.
"""
import hashlib
import json
from unittest.mock import MagicMock, patch

import pytest

import main


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_response(status_code: int, body: dict) -> MagicMock:
    """Return a mock requests.Response with the given status code and JSON body."""
    mock_resp = MagicMock()
    mock_resp.status_code = status_code
    mock_resp.json.return_value = body
    return mock_resp


# ---------------------------------------------------------------------------
# get_checksum
# ---------------------------------------------------------------------------

class TestGetChecksum:
    """get_checksum is a pure function — no mocking needed."""

    def test_returns_32_char_hex_string(self):
        result = main.get_checksum("100", "30", "/game-bot/tetris")
        assert isinstance(result, str)
        assert len(result) == 32
        assert all(c in "0123456789abcdef" for c in result)

    def test_deterministic_same_inputs(self):
        r1 = main.get_checksum("100", "30", "/game-bot/tetris")
        r2 = main.get_checksum("100", "30", "/game-bot/tetris")
        assert r1 == r2

    def test_different_scores_produce_different_checksums(self):
        r1 = main.get_checksum("100", "30", "/game-bot/tetris")
        r2 = main.get_checksum("200", "30", "/game-bot/tetris")
        assert r1 != r2

    def test_different_times_produce_different_checksums(self):
        r1 = main.get_checksum("100", "30", "/game-bot/tetris")
        r2 = main.get_checksum("100", "99", "/game-bot/tetris")
        assert r1 != r2

    def test_different_urls_produce_different_checksums(self):
        r1 = main.get_checksum("100", "30", "/game-bot/tetris")
        r2 = main.get_checksum("100", "30", "/game-bot/bubbles")
        assert r1 != r2

    def test_matches_expected_md5(self):
        score, play_time, url = "500", "60", "/game-bot/snake"
        game_state_data = ""
        secret = "crmjbjm3lczhlgnek9uaxz2l9svlfjw14npauhen"
        raw = f"{score}:{play_time}:{url}:{game_state_data}:{secret}"
        expected = hashlib.md5(raw.encode()).hexdigest()
        assert main.get_checksum(score, play_time, url) == expected

    def test_zero_score_and_time(self):
        result = main.get_checksum("0", "0", "/game-bot/tetris")
        assert len(result) == 32


# ---------------------------------------------------------------------------
# game_link
# ---------------------------------------------------------------------------

class TestGameLink:
    """game_link extracts '/game-bot/<code>' from a URL using a regex."""

    def test_standard_url(self):
        assert main.game_link("https://prizes.gamee.com/game-bot/tetris") == "/game-bot/tetris"

    def test_returns_prefixed_path(self):
        result = main.game_link("https://prizes.gamee.com/game-bot/bubbles")
        assert result.startswith("/game-bot/")

    def test_hyphenated_game_code(self):
        url = "https://prizes.gamee.com/game-bot/bubble-shooter-2"
        assert main.game_link(url) == "/game-bot/bubble-shooter-2"

    def test_game_code_with_underscore(self):
        url = "https://prizes.gamee.com/game-bot/my_game"
        assert main.game_link(url) == "/game-bot/my_game"

    def test_game_code_with_digits(self):
        url = "https://prizes.gamee.com/game-bot/game123"
        assert main.game_link(url) == "/game-bot/game123"

    def test_url_with_query_string(self):
        url = "https://prizes.gamee.com/game-bot/tetris?ref=tg&id=1"
        assert main.game_link(url) == "/game-bot/tetris"

    def test_url_without_game_bot_returns_false(self):
        assert main.game_link("https://example.com/some/other/path") is False

    def test_empty_string_returns_false(self):
        assert main.game_link("") is False

    def test_partial_match_in_path_segment(self):
        # 'not-game-bot/foo' should NOT match '/game-bot/...'
        assert main.game_link("https://example.com/not-game-bot/foo") is False


# ---------------------------------------------------------------------------
# check_is_digit
# ---------------------------------------------------------------------------

class TestCheckIsDigit:
    """check_is_digit validates that a string (after stripping) is all digits."""

    def test_positive_integer_string(self):
        assert main.check_is_digit("123") is True

    def test_single_zero(self):
        assert main.check_is_digit("0") is True

    def test_strips_surrounding_whitespace(self):
        assert main.check_is_digit(" 42 ") is True

    def test_empty_string_returns_false(self):
        assert main.check_is_digit("") is False

    def test_only_whitespace_returns_false(self):
        assert main.check_is_digit("   ") is False

    def test_alphabetic_string_returns_false(self):
        assert main.check_is_digit("abc") is False

    def test_float_string_returns_false(self):
        assert main.check_is_digit("3.14") is False

    def test_negative_number_returns_false(self):
        assert main.check_is_digit("-5") is False

    def test_alphanumeric_returns_false(self):
        assert main.check_is_digit("12abc") is False

    def test_scientific_notation_returns_false(self):
        assert main.check_is_digit("1e5") is False


# ---------------------------------------------------------------------------
# get_token
# ---------------------------------------------------------------------------

class TestGetToken:
    """get_token authenticates with the Gamee API and returns an auth token."""

    @patch("main.requests.post")
    def test_success_returns_token(self, mock_post):
        mock_post.return_value = _make_response(200, {
            "result": {"tokens": {"authenticate": "abc-token-xyz"}}
        })
        assert main.get_token("/game-bot/tetris") == "abc-token-xyz"

    @patch("main.requests.post")
    def test_non_200_returns_false(self, mock_post):
        mock_post.return_value = _make_response(401, {})
        assert main.get_token("/game-bot/tetris") is False

    @patch("main.requests.post")
    def test_server_error_returns_false(self, mock_post):
        mock_post.return_value = _make_response(500, {})
        assert main.get_token("/game-bot/tetris") is False

    @patch("main.requests.post")
    def test_network_exception_returns_false(self, mock_post):
        mock_post.side_effect = ConnectionError("unreachable")
        assert main.get_token("/game-bot/tetris") is False

    @patch("main.requests.post")
    def test_timeout_exception_returns_false(self, mock_post):
        mock_post.side_effect = Exception("timeout")
        assert main.get_token("/game-bot/tetris") is False

    @patch("main.requests.post")
    def test_request_body_contains_game_url(self, mock_post):
        mock_post.return_value = _make_response(401, {})
        main.get_token("/game-bot/my-game")
        _, kwargs = mock_post.call_args
        body = json.loads(kwargs["data"])
        assert body["params"]["botGameUrl"] == "/game-bot/my-game"

    @patch("main.requests.post")
    def test_request_uses_bot_login_method(self, mock_post):
        mock_post.return_value = _make_response(401, {})
        main.get_token("/game-bot/tetris")
        _, kwargs = mock_post.call_args
        body = json.loads(kwargs["data"])
        assert body["method"] == "user.authentication.botLogin"

    @patch("main.requests.post")
    def test_content_type_header_is_json(self, mock_post):
        mock_post.return_value = _make_response(401, {})
        main.get_token("/game-bot/tetris")
        _, kwargs = mock_post.call_args
        assert kwargs["headers"]["Content-Type"] == "application/json"


# ---------------------------------------------------------------------------
# game_id
# ---------------------------------------------------------------------------

class TestGameId:
    """game_id fetches the numeric game ID from the Gamee API."""

    @patch("main.requests.post")
    def test_success_returns_integer_id(self, mock_post):
        mock_post.return_value = _make_response(200, {
            "result": {"game": {"id": 42}}
        })
        assert main.game_id("/game-bot/tetris") == 42

    @patch("main.requests.post")
    def test_non_200_returns_false(self, mock_post):
        mock_post.return_value = _make_response(404, {})
        assert main.game_id("/game-bot/tetris") is False

    @patch("main.requests.post")
    def test_server_error_returns_false(self, mock_post):
        mock_post.return_value = _make_response(500, {})
        assert main.game_id("/game-bot/tetris") is False

    @patch("main.requests.post")
    def test_network_exception_returns_false(self, mock_post):
        mock_post.side_effect = ConnectionError("no network")
        assert main.game_id("/game-bot/tetris") is False

    @patch("main.requests.post")
    def test_request_body_contains_game_url(self, mock_post):
        mock_post.return_value = _make_response(404, {})
        main.game_id("/game-bot/my-game")
        _, kwargs = mock_post.call_args
        body = json.loads(kwargs["data"])
        assert body["params"]["gameUrl"] == "/game-bot/my-game"

    @patch("main.requests.post")
    def test_request_uses_correct_method(self, mock_post):
        mock_post.return_value = _make_response(404, {})
        main.game_id("/game-bot/tetris")
        _, kwargs = mock_post.call_args
        body = json.loads(kwargs["data"])
        assert body["method"] == "game.getWebGameplayDetails"


# ---------------------------------------------------------------------------
# send_score
# ---------------------------------------------------------------------------

_LEADERBOARD_RESPONSE = {
    "result": {
        "surroundingRankings": [{
            "ranking": [
                {"rank": 1, "score": 9999, "user": {"firstname": "Alice", "lastname": "Smith"}},
                {"rank": 2, "score": 500,  "user": {"firstname": "Bob",   "lastname": "Jones"}},
            ]
        }]
    }
}

_ERROR_RESPONSE = {
    "error": {
        "message": "Cheating detected",
        "data": {"reason": "Score is too high"},
    },
    "user": {"cheater": {"banStatus": "24h"}},
}


class TestSendScore:
    """send_score submits a score and returns leaderboard text or an error string."""

    @patch("main.requests.post")
    def test_success_returns_string(self, mock_post):
        mock_post.return_value = _make_response(200, _LEADERBOARD_RESPONSE)
        result = main.send_score("9999", "30", "chk", "tok", "/game-bot/tetris", 1)
        assert isinstance(result, str)

    @patch("main.requests.post")
    def test_success_leaderboard_contains_player_names(self, mock_post):
        mock_post.return_value = _make_response(200, _LEADERBOARD_RESPONSE)
        result = main.send_score("9999", "30", "chk", "tok", "/game-bot/tetris", 1)
        assert "Alice" in result
        assert "Bob" in result

    @patch("main.requests.post")
    def test_success_leaderboard_contains_scores(self, mock_post):
        mock_post.return_value = _make_response(200, _LEADERBOARD_RESPONSE)
        result = main.send_score("9999", "30", "chk", "tok", "/game-bot/tetris", 1)
        assert "9999" in result
        assert "500" in result

    @patch("main.requests.post")
    def test_success_leaderboard_contains_ranks(self, mock_post):
        mock_post.return_value = _make_response(200, _LEADERBOARD_RESPONSE)
        result = main.send_score("9999", "30", "chk", "tok", "/game-bot/tetris", 1)
        assert "1" in result
        assert "2" in result

    @patch("main.requests.post")
    def test_error_response_returns_error_message(self, mock_post):
        mock_post.return_value = _make_response(200, _ERROR_RESPONSE)
        result = main.send_score("99999", "1", "chk", "tok", "/game-bot/tetris", 1)
        assert "Cheating detected" in result

    @patch("main.requests.post")
    def test_error_response_contains_reason(self, mock_post):
        mock_post.return_value = _make_response(200, _ERROR_RESPONSE)
        result = main.send_score("99999", "1", "chk", "tok", "/game-bot/tetris", 1)
        assert "Score is too high" in result

    @patch("main.requests.post")
    def test_error_response_contains_ban_status(self, mock_post):
        mock_post.return_value = _make_response(200, _ERROR_RESPONSE)
        result = main.send_score("99999", "1", "chk", "tok", "/game-bot/tetris", 1)
        assert "24h" in result

    @patch("main.requests.post")
    def test_non_200_returns_false(self, mock_post):
        mock_post.return_value = _make_response(403, {})
        result = main.send_score("100", "30", "chk", "tok", "/game-bot/tetris", 1)
        assert result is False

    @patch("main.requests.post")
    def test_network_exception_returns_false(self, mock_post):
        mock_post.side_effect = Exception("connection refused")
        result = main.send_score("100", "30", "chk", "tok", "/game-bot/tetris", 1)
        assert result is False

    @patch("main.requests.post")
    def test_authorization_header_uses_bearer_token(self, mock_post):
        mock_post.return_value = _make_response(403, {})
        main.send_score("100", "30", "chk", "my-secret-token", "/game-bot/tetris", 1)
        _, kwargs = mock_post.call_args
        assert kwargs["headers"]["Authorization"] == "Bearer my-secret-token"

    @patch("main.requests.post")
    def test_score_sent_as_integer_in_request_body(self, mock_post):
        mock_post.return_value = _make_response(403, {})
        main.send_score("750", "30", "chk", "tok", "/game-bot/tetris", 42)
        _, kwargs = mock_post.call_args
        body = json.loads(kwargs["data"])
        assert body["params"]["gameplayData"]["score"] == 750
        assert isinstance(body["params"]["gameplayData"]["score"], int)

    @patch("main.requests.post")
    def test_game_id_sent_in_request_body(self, mock_post):
        mock_post.return_value = _make_response(403, {})
        main.send_score("100", "30", "chk", "tok", "/game-bot/tetris", 99)
        _, kwargs = mock_post.call_args
        body = json.loads(kwargs["data"])
        assert body["params"]["gameplayData"]["gameId"] == 99

    @patch("main.requests.post")
    def test_checksum_included_in_request_body(self, mock_post):
        mock_post.return_value = _make_response(403, {})
        main.send_score("100", "30", "my-checksum", "tok", "/game-bot/tetris", 1)
        _, kwargs = mock_post.call_args
        body = json.loads(kwargs["data"])
        assert body["params"]["gameplayData"]["checksum"] == "my-checksum"
