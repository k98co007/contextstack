```json
{
  "query": {
    "multi_match": {
      "query": "wireless headphones",
      "fields": ["name^3", "description"],
      "fuzziness": "AUTO"
    }
  },
  "post_filter": {
    "term": {
      "in_stock": true
    }
  },
  "size": 20,
  "sort": [
    { "_score": { "order": "desc" } },
    { "id": { "order": "asc" } }
  ],
  "search_after": [12.5, "p-100"],
  "_source": ["id", "name", "price"]
}
```

```json
{
  "query": {
    "term": {
      "stock": 0
    }
  },
  "script": {
    "source": "ctx._source.in_stock = false"
  }
}
```