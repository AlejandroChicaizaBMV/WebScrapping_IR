def test_fixture_loads(sample_book_html):
    assert "Sample Book" in sample_book_html


def test_fake_http(fake_http_response, sample_book_html):
    response = fake_http_response(status_code=200, text=sample_book_html)
    assert response.status_code == 200
    assert "Sample Book" in response.text


def test_fake_llm(fake_llm_response):
    assert fake_llm_response["book_id"] == "000123456789abcd"