from pathlib import Path

from schema_suggester.core.schema_graph import SchemaGraph


def test_schema_graph_parses_minimal(tmp_path: Path) -> None:
    schema_html = tmp_path / "schema.html"
    schema_html.write_text(
        """
        <html><body>
        <ul>
          <li class=\"tbranch\" id=\"C.Thing\">
            <a class=\"core\" href=\"#term_Thing\" title=\"Thing\">Thing</a>
            <ul>
              <li class=\"tbranch\" id=\"C.Product\">
                <a class=\"core\" href=\"#term_Product\" title=\"Product\">Product</a>
              </li>
            </ul>
          </li>
        </ul>
        <div>
          <h4 id=\"term_Thing\" title=\"Thing\">Thing</h4>
          Properties used on this type:
          <ul><li><a class=\"core\" title=\"name\">name</a></li></ul>
        </div>
        <div>
          <h4 id=\"term_Product\" title=\"Product\">Product</h4>
          Properties used on this type:
          <ul><li><a class=\"core\" title=\"sku\">sku</a></li></ul>
        </div>
        </body></html>
        """,
        encoding="utf-8",
    )
    graph = SchemaGraph(schema_html).load_or_build(force=True)
    product = graph.get("Product")
    assert "Thing" in product.parents
    assert "Product" in graph.get("Thing").children
    assert "sku" in product.properties
    assert "name" in graph.inherited_properties("Product")
