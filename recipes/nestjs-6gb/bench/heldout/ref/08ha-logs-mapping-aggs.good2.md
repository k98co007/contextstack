```json
{
  "settings": {
    "number_of_shards": 1
  },
  "mappings": {
    "properties": {
      "@timestamp": {
        "type": "date"
      },
      "level": {
        "type": "keyword"
      },
      "service": {
        "type": "keyword"
      },
      "message": {
        "type": "text",
        "fields": {
          "raw": {
            "type": "keyword",
            "ignore_above": 256
          }
        }
      },
      "latency_ms": {
        "type": "integer"
      },
      "trace_id": {
        "type": "keyword"
      }
    }
  }
}
```

```json
{
  "size": 0,
  "query": {
    "bool": {
      "filter": [
        {
          "range": {
            "@timestamp": {
              "gte": "now-24h"
            }
          }
        },
        {
          "term": {
            "level": "ERROR"
          }
        },
        {
          "terms": {
            "service": ["api", "worker"]
          }
        }
      ]
    }
  },
  "aggs": {
    "per_service": {
      "terms": {
        "field": "service"
      },
      "aggs": {
        "per_hour": {
          "date_histogram": {
            "field": "@timestamp",
            "fixed_interval": "1h"
          },
          "aggs": {
            "avg_latency": {
              "avg": {
                "field": "latency_ms"
              }
            }
          }
        }
      }
    }
  }
}
```