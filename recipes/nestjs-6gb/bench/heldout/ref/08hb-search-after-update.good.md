```json
{ "size": 20,
  "query": { "bool": {
    "must": [ { "multi_match": { "query": "wireless headphones", "fields": ["name^3", "description"], "fuzziness": "AUTO" } } ],
    "filter": [ { "term": { "in_stock": true } } ] } },
  "sort": [ { "_score": "desc" }, { "id": "asc" } ],
  "search_after": [12.5, "p-100"],
  "_source": ["id", "name", "price"] }
```
```json
{ "query": { "term": { "stock": 0 } },
  "script": { "source": "ctx._source.in_stock = false", "lang": "painless" } }
```
