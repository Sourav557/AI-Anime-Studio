import urllib.request

from core.review_link import ReviewLinkServer


def test_token_url_serves_package(tmp_path):
    (tmp_path / "review.html").write_text(
        "<h1>Review</h1>", encoding="utf-8")
    server = ReviewLinkServer(str(tmp_path))
    url = server.start()
    try:
        with urllib.request.urlopen(url) as response:
            body = response.read().decode("utf-8")
        assert "Review" in body
    finally:
        server.stop()


def test_wrong_token_is_404(tmp_path):
    (tmp_path / "review.html").write_text("ok", encoding="utf-8")
    server = ReviewLinkServer(str(tmp_path))
    url = server.start()
    try:
        bad = url.replace(server.token, "wrong-token")
        try:
            urllib.request.urlopen(bad)
            assert False, "expected HTTP error"
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
    finally:
        server.stop()


def test_directory_traversal_is_blocked(tmp_path):
    (tmp_path / "review.html").write_text("ok", encoding="utf-8")
    server = ReviewLinkServer(str(tmp_path))
    url = server.start()
    try:
        bad = url + "../../etc/passwd"
        try:
            urllib.request.urlopen(bad)
            assert False, "expected HTTP error"
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
    finally:
        server.stop()
