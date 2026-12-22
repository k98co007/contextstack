NestJS 11: write a response-envelope interceptor.

Export `@Injectable() class EnvelopeInterceptor implements NestInterceptor` whose `intercept(context, next)` returns an
Observable that wraps every handler result as:

```json
{ "data": <handler result>, "meta": { "path": "<request.url>", "durationMs": <number >= 0> } }
```

`path` comes from the HTTP request (`context.switchToHttp().getRequest().url`), `durationMs` is the time between
`intercept` being called and the handler's value arriving. Use rxjs operators (`map`). Errors from the handler must pass
through unchanged. Put the whole solution in a single ```ts code block.
