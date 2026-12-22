OpenSearch: product search with deep pagination, and a bulk fix-up. Output exactly two ```json code blocks containing only
the request bodies (no `GET`/`POST` lines inside the blocks).

1. Body for `GET /products/_search`: `multi_match` query for `"wireless headphones"` on `name^3` and `description` with
   `fuzziness: "AUTO"`; a non-scoring filter `in_stock: true` (term); `size: 20`; sort by `_score` descending then `id`
   ascending; `search_after: [12.5, "p-100"]`; `_source` limited to `id`, `name` and `price`.
2. Body for `POST /products/_update_by_query`: a term query on `stock: 0` and a painless `script` whose `source` sets
   `ctx._source.in_stock = false`.
