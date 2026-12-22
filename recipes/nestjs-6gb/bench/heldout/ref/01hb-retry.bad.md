```ts
export interface RetryOptions {
  retries: number; baseDelayMs: number; maxDelayMs?: number;
  shouldRetry?: (err: unknown, attempt: number) => boolean;
  sleep?: (ms: number) => Promise<void>;
}
export async function retry<T>(fn: (attempt: number) => Promise<T>, opts: RetryOptions): Promise<T> {
  const sleep = opts.sleep ?? ((ms: number) => new Promise<void>(r => setTimeout(r, ms)));
  let last: unknown;
  for (let attempt = 1; attempt <= opts.retries + 1; attempt++) {
    if (attempt >= 2) {
      let d = opts.baseDelayMs * 2 ** (attempt - 1);
      if (opts.maxDelayMs !== undefined) d = Math.min(d, opts.maxDelayMs);
      await sleep(d);
    }
    try { return await fn(attempt); } catch (e) {
      last = e;
      if (opts.shouldRetry && !opts.shouldRetry(e, attempt)) throw e;
    }
  }
  throw last;
}
```
