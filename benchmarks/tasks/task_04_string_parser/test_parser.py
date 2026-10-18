import pytest
from parser import extract_markdown_links


def test_extract_standard_links():
    text = "Visit [Google](https://google.com) and [GitHub](https://github.com)"
    links = extract_markdown_links(text)
    assert links == [("Google", "https://google.com"), ("GitHub", "https://github.com")]


def test_extract_empty_label_link():
    text = "Here is a bare link: [](https://example.com/item)"
    links = extract_markdown_links(text)
    assert links == [("", "https://example.com/item")]


def test_extract_with_query_params():
    text = "Search link [Query](https://api.site.com/search?q=ai&page=1)"
    links = extract_markdown_links(text)
    assert links == [("Query", "https://api.site.com/search?q=ai&page=1")]
