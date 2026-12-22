NestJS 11: write an API-key guard with a public-route escape hatch.

Export from a single ```ts code block:
- `export const API_KEYS = 'API_KEYS';` (injection token for a `string[]` of valid keys)
- `export const IS_PUBLIC_KEY = 'isPublic';` and `export const Public = () => SetMetadata(IS_PUBLIC_KEY, true);`
- `export class ApiKeyGuard implements CanActivate`, `@Injectable()`, constructor `(@Inject(API_KEYS) keys: string[], reflector: Reflector)`.
  `canActivate(context: ExecutionContext): boolean`:
  - if `reflector.getAllAndOverride<boolean>(IS_PUBLIC_KEY, [context.getHandler(), context.getClass()])` is true → allow;
  - otherwise read the `x-api-key` header from the HTTP request (`context.switchToHttp().getRequest()`); allow if it is
    one of the keys, else throw `UnauthorizedException`.
