from schema_suggester.core.html_features import extract


HTML_SNIPPET = """
<html>
<head>
  <title>Widget 2000</title>
  <meta name=\"description\" content=\"Premier widget\" />
  <meta property=\"og:image\" content=\"https://example.com/widget.jpg\" />
</head>
<body>
  <div itemprop=\"price\">$199.00</div>
  <div itemprop=\"ratingValue\">4.7</div>
  <button>Add to Cart</button>
  <section>
    <h2>FAQ</h2>
    <p>Question: What is it?</p>
    <p>Answer: A widget.</p>
  </section>
  <article>
    <p>By Jane Doe</p>
    <time datetime=\"2024-01-01\"></time>
    <p>Lots of words {}</p>
  </article>
</body>
</html>
""".format(" lorem" * 600)


def test_extract_features_detects_signals() -> None:
    features = extract(HTML_SNIPPET)
    assert features.title == "Widget 2000"
    assert features.flags.get("has_price")
    assert features.flags.get("has_review")
    assert features.flags.get("has_faq")
    assert features.flags.get("has_article_body")
    assert features.values["price"] == "199.00"
    assert "widget" in features.tokens
