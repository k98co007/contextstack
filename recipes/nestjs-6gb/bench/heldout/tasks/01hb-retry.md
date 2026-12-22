Write a TypeScript retry helper with exponential backoff (no external libraries).

```ts
export interface RetryOptions {
  retries: number;                 // extra attempts after the first one
  baseDelayMs: number;             // delay before the 2nd attempt
  maxDelayMs?: number;             // cap for any single delay
  shouldRetry?: (err: unknown, attempt: number) => boolean;
  sleep?: (ms: number) => Promise<void>;   // injectable for tests; default uses setTimeout
}
export async function retry<T>(fn: (attempt: number) => Promise<T>, opts: RetryOptions): Promise<T>;
```

Rules: call `fn` with attempt numbers starting at 1, at most `retries + 1` times. Before attempt `n` (n >= 2) wait
`baseDelayMs * 2^(n-2)` ms, capped at `maxDelayMs` if given. If `shouldRetry` returns false for an error, rethrow that
error immediately without waiting. After the last failed attempt, rethrow the last error. Resolve with the first
successful result.

Put the whole solution in a single ```ts code block.
