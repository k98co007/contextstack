```ts
import { CallHandler, ExecutionContext, Injectable, NestInterceptor } from '@nestjs/common';
import { Observable } from 'rxjs';
import { map } from 'rxjs/operators';
@Injectable()
export class EnvelopeInterceptor implements NestInterceptor {
  intercept(context: ExecutionContext, next: CallHandler): Observable<{ data: unknown; meta: { path: string; durationMs: number } }> {
    const start = Date.now();
    const path = context.switchToHttp().getRequest<{ url: string }>().url;
    return next.handle().pipe(map(data => ({ data, meta: { path, durationMs: Date.now() - start } })));
  }
}
```
