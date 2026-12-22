Implement a generic LRU cache in TypeScript (no external libraries).

Export `class LruCache<K, V>` with:
- `constructor(capacity: number)` — throw a `RangeError` if `capacity` is not an integer >= 1.
- `get(key: K): V | undefined` — returns the value and marks the key as most recently used.
- `set(key: K, value: V): void` — inserts or updates (an update also marks the key as most recently used); when the size would exceed the capacity, evict the least recently used entry.
- `has(key: K): boolean` (does not change recency), `delete(key: K): boolean`, and a `size` getter.
- `keys(): K[]` — keys from least to most recently used.

Put the whole solution in a single ```ts code block.
