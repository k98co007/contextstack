# SPDX-License-Identifier: MIT
"""Benchmark jobs: 12 base tasks (tasks/*.md), new compile-checked jobs, and dependent jobs that must reuse the model's
own earlier files (names, signatures, paths). Job lists: short (10), long (24), xl (61)."""
import os

TASKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks")

DEP = {   # job: (prompt, new file name, [(earlier job, default file name if its ts blocks were unlabelled)])
    "D1-book-stats": ("Using the Author and Book TypeORM entities you wrote in the earlier TypeORM job (do not redefine them; "
        "import them from the same file path(s) you used there - if you gave no file names, they are in `entities.ts`), write "
        "`book-stats.ts` exporting `async function countBooksByAuthor(ds: DataSource): Promise<{ authorId: string; authorName: string; count: number }[]>` "
        "that uses a QueryBuilder with the entity and relation property names exactly as you defined them. "
        "Output one ```ts block preceded by the line `book-stats.ts`.", "book-stats.ts", [("03-typeorm", "entities.ts")]),
    "D2-users-cache": ("Write `users-cache.service.ts`: an @Injectable() NestJS service `UsersCacheService` that injects the "
        "UsersService from the users module you wrote earlier and exposes `getUser(id: number)`, which returns the user through the "
        "cache-aside helper `getOrSet` you wrote earlier (key `user:<id>`, ttl 60 s). Do not redefine UsersService or getOrSet; import "
        "them from the file paths you used earlier (the cache helper's file is `cache.ts`). Call them with the exact method names and "
        "signatures you defined. Output one ```ts block preceded by the line `users-cache.service.ts`.", "users-cache.service.ts",
        [("02-nestjs", "users.service.ts"), ("05-redis", "cache.ts")]),
    "D3-result-utils": ("Write `result-utils.ts` that imports the Result type and the ok/err/map helpers from the TypeScript module you "
        "wrote in the very first job (do not redefine them; its file is `result.ts` if you gave it no name) and exports "
        "`parseIntSafe(s: string): Result<number, string>` and `sumAll(xs: string[]): Result<number, string>`, built only from your "
        "helpers, using your Result shape exactly as you defined it. Output one ```ts block preceded by the line `result-utils.ts`.",
        "result-utils.ts", [("01-typescript", "result.ts")]),
    "D4-top-authors": ("Write `top-authors.ts` exporting `async function getTopAuthors(ds: DataSource, limit: number): Promise<string[]>` "
        "that returns the names of the authors with the most books, by calling the `countBooksByAuthor` function you wrote earlier in "
        "`book-stats.ts` (import it, do not reimplement it). Output one ```ts block preceded by the line `top-authors.ts`.",
        "top-authors.ts", [("03-typeorm", "entities.ts"), ("D1-book-stats", "book-stats.ts")]),
    "D5-user-fixtures": ("Write `user-fixtures.ts` exporting `makeCreateUserDto(overrides?: Partial<CreateUserDto>): CreateUserDto` "
        "that returns a valid DTO for the users module you wrote earlier. Import CreateUserDto from the exact file path you used for it "
        "(do not redefine it) and respect its field names, types and validation limits. Output one ```ts block preceded by the line "
        "`user-fixtures.ts`.", "user-fixtures.ts", [("02-nestjs", "dto/create-user.dto.ts")]),
    "D6-cached-fetch": ("Write `cached-fetch.ts` exporting `async function cachedFetchJson(url: string, ttlSec: number): Promise<unknown>` "
        "that fetches JSON with the global fetch and caches it through the `getOrSet` helper you wrote earlier (its file is `cache.ts`; "
        "import it, do not reimplement it, call it with your exact signature). Output one ```ts block preceded by the line `cached-fetch.ts`.",
        "cached-fetch.ts", [("05-redis", "cache.ts")]),
}
NEW = {   # extra independent jobs for the long session (TypeScript, compile-checked)
    "N1-exception-filter": "Write `all-exceptions.filter.ts`: a NestJS `@Catch()` filter class `AllExceptionsFilter` implementing ExceptionFilter that "
        "handles every exception: for HttpException use its status and response message, otherwise 500 and 'Internal server error'. Respond with "
        "JSON `{ statusCode, path, timestamp, message }` using the Express-style response from `host.switchToHttp()` (type it with a minimal "
        "local interface, no express import). Output one ```ts block preceded by the line `all-exceptions.filter.ts`.",
    "N2-pagination-dto": "Write `dto/pagination.dto.ts`: a class `PaginationDto` with class-validator and class-transformer decorators: `page` "
        "optional integer >= 1 (default 1), `limit` optional integer 1..100 (default 20), `sort` optional, one of 'asc' | 'desc' (default 'desc'); "
        "query-string values must be converted to numbers with @Type. Output one ```ts block preceded by the line `dto/pagination.dto.ts`.",
    "N3-health": "Write `health.controller.ts`: a NestJS controller `HealthController` with GET /health returning `{ status: 'ok', uptimeSec: number, "
        "timestamp: string }` and GET /health/ready that returns 503 (throw ServiceUnavailableException) when an injected `ReadinessService` "
        "(define it in the same answer in `readiness.service.ts`, with `isReady(): boolean` and `setReady(v: boolean): void`) is not ready. "
        "Output each file in its own ```ts block preceded by its file path.",
}
DEP.update({
    "D7-users-page": ("Write `users-page.ts` exporting `paginateUsers(users: User[], q: PaginationDto): { items: User[]; page: number; total: number }` "
        "that sorts by id in the requested direction and slices the page. Import the User type from the users service file you wrote earlier "
        "(do not redefine it; if it is not exported there, say so in a comment and import what you did export) and PaginationDto from your "
        "`dto/pagination.dto.ts`, using your exact field names. Output one ```ts block preceded by the line `users-page.ts`.", "users-page.ts",
        [("02-nestjs", "users.service.ts"), ("N2-pagination-dto", "dto/pagination.dto.ts")]),
    "D8-book-repo": ("Write `book-queries.ts` exporting `findBookByIsbn(ds: DataSource, isbn: string)` and `findBooksOfAuthor(ds: DataSource, "
        "authorId: string)` using the Book entity from the earlier TypeORM job (import it from the file you used, do not redefine it; "
        "`entities.ts` if unnamed) and its property names exactly as you defined them. Output one ```ts block preceded by the line `book-queries.ts`.",
        "book-queries.ts", [("03-typeorm", "entities.ts")]),
    "D9-bootstrap": ("Write `main.ts` that bootstraps a NestJS app with the users module you wrote earlier as the root module, registers your "
        "`AllExceptionsFilter` from the exception-filter job globally and a global ValidationPipe with transform enabled, and listens on port 3000. "
        "Import both from the file paths you used (do not redefine them). Output one ```ts block preceded by the line `main.ts`.", "main.ts",
        [("02-nestjs", "users.module.ts"), ("N1-exception-filter", "all-exceptions.filter.ts")]),
})
MODS = [("order", "Order", "an order: customer email, total amount in cents, a status (pending, paid or shipped), creation time"),
        ("product", "Product", "a product: SKU (unique), display name, price in cents, stock count"),
        ("invoice", "Invoice", "an invoice: invoice number (unique), amount due in cents, due date, paid flag"),
        ("coupon", "Coupon", "a coupon: code (unique), percent discount, expiry time, maximum number of redemptions"),
        ("review", "Review", "a product review: product id, rating from 1 to 5, comment text, author name"),
        ("shipment", "Shipment", "a shipment: tracking number, carrier name, shipped time (nullable), delivered flag"),
        ("payment", "Payment", "a payment: provider reference, amount in cents, currency code, status (authorized, captured or refunded)"),
        ("cart", "Cart", "a shopping cart: owner user id, item count, total in cents, last updated time"),
        ("ticket", "Ticket", "a support ticket: subject, priority (low, normal or high), assignee name (nullable), closed flag"),
        ("subscription", "Subscription", "a subscription: plan name, monthly price in cents, renewal date, cancelled flag")]
for m, N, desc in MODS:
    NEW[f"E-{m}"] = (f"Write the TypeORM entity for {desc}, in `{m}.entity.ts` (class `{N}`, uuid primary key). Choose your own property and "
                     f"column names; later jobs will use them. Output one ```ts block preceded by the line `{m}.entity.ts`.")
    DEP[f"S-{m}"] = (f"Write `{m}.service.ts`: an @Injectable() NestJS service `{N}Service` for the `{N}` entity you wrote (import it from "
                     f"`./{m}.entity`, do not redefine it). Inject TypeORM's `DataSource` in the constructor and use `dataSource.getRepository({N})`. "
                     f"Provide: create from a plain input object, find one by id (throw NotFoundException), list the newest N records, and one "
                     f"domain-specific query of your choice. Choose your own method names and signatures; later jobs will call them. "
                     f"Output one ```ts block preceded by the line `{m}.service.ts`.", f"{m}.service.ts",
                     [(f"E-{m}", f"{m}.entity.ts")], rf"@Entity\(|class\s+{N}\b")
    DEP[f"X-{m}"] = (f"Write `{m}-report.ts` exporting `async function {m}Report(svc: {N}Service): Promise<string>` that calls two different "
                     f"methods of the `{N}Service` you wrote earlier (with their exact names and signatures) and formats a one-paragraph text "
                     f"report that uses at least two properties of the `{N}` entity as you named them. Import both from your files "
                     f"(`./{m}.service`, `./{m}.entity`); do not redefine them. Output one ```ts block preceded by the line `{m}-report.ts`.",
                     f"{m}-report.ts", [(f"E-{m}", f"{m}.entity.ts"), (f"S-{m}", f"{m}.service.ts")], rf"@Entity\(|class\s+{N}(Service)?\b")
DEP.update({
    "R1-users-facade": ("Write `users.facade.ts`: an @Injectable() class `UsersFacade` that wraps the UsersService from the users module you wrote "
        "at the very beginning of this session and exposes `register(input: CreateUserDto)` and `profile(id)` by calling your service's exact "
        "methods. Import UsersService and CreateUserDto from the file paths you used then; do not redefine them. Output one ```ts block preceded "
        "by the line `users.facade.ts`.", "users.facade.ts", [("02-nestjs", "users.service.ts")], r"class\s+(UsersService|CreateUserDto)\b"),
    "R2-book-search": ("Write `book-search.ts` exporting `async function searchBooksByTitle(ds: DataSource, q: string, limit: number)` that does a "
        "case-insensitive title search (ILIKE) on the Book entity from the TypeORM job at the beginning of this session, joining its author. "
        "Import the entities from the file paths you used (`entities.ts` if unnamed); use your property names. Output one ```ts block preceded "
        "by the line `book-search.ts`.", "book-search.ts", [("03-typeorm", "entities.ts")], r"@Entity\("),
    "R3-result-pipeline": ("Write `result-pipeline.ts` exporting `parseAndDouble(xs: string[]): Result<number[], string>` using only the Result "
        "type and helpers from the very first job of this session (file `result.ts` if unnamed) and, if you like, your `parseIntSafe` from "
        "`result-utils.ts`. Import them; do not redefine them. Output one ```ts block preceded by the line `result-pipeline.ts`.",
        "result-pipeline.ts", [("01-typescript", "result.ts"), ("D3-result-utils", "result-utils.ts")], r"type\s+Result\b|function\s+(ok|err|map|parseIntSafe)\b"),
    "R4-app-module": ("Write `app.module.ts`: a NestJS `AppModule` that imports your users module and declares your `HealthController` with "
        "its `ReadinessService` (from the health job), and registers your `AllExceptionsFilter` as an APP_FILTER provider. Import everything "
        "from the file paths you used; do not redefine them. Output one ```ts block preceded by the line `app.module.ts`.", "app.module.ts",
        [("02-nestjs", "users.module.ts"), ("N1-exception-filter", "all-exceptions.filter.ts"), ("N3-health", "health.controller.ts")],
        r"class\s+(UsersModule|HealthController|ReadinessService|AllExceptionsFilter)\b"),
    "R5-product-cache": ("Write `product-cache.ts` exporting `async function getProductCached(svc: ProductService, id: string)` that returns the "
        "product through the `getOrSet` cache-aside helper you wrote early in this session (file `cache.ts`) and your ProductService's "
        "find-by-id method. Import both; do not redefine them. Output one ```ts block preceded by the line `product-cache.ts`.",
        "product-cache.ts", [("05-redis", "cache.ts"), ("E-product", "product.entity.ts"), ("S-product", "product.service.ts")],
        r"function\s+getOrSet\b|class\s+ProductService\b"),
    "R6-orders-page": ("Write `orders-page.ts` exporting `async function ordersPage(svc: OrderService, q: PaginationDto)` that uses your "
        "OrderService's list-newest method and your PaginationDto's fields (from the pagination job early in this session). Import both from "
        "your files; do not redefine them. Output one ```ts block preceded by the line `orders-page.ts`.", "orders-page.ts",
        [("N2-pagination-dto", "dto/pagination.dto.ts"), ("E-order", "order.entity.ts"), ("S-order", "order.service.ts")],
        r"class\s+(OrderService|PaginationDto)\b"),
    "R7-author-ranking": ("Write `author-ranking.ts` exporting `async function authorRanking(ds: DataSource): Promise<string>` that formats a "
        "numbered list from your `countBooksByAuthor` (book-stats job) and your `getTopAuthors` (top-authors job). Import them; do not "
        "reimplement them. Output one ```ts block preceded by the line `author-ranking.ts`.", "author-ranking.ts",
        [("03-typeorm", "entities.ts"), ("D1-book-stats", "book-stats.ts"), ("D4-top-authors", "top-authors.ts")],
        r"function\s+(countBooksByAuthor|getTopAuthors)\b"),
})


SHORT = ["01-typescript", "02-nestjs", "03-typeorm", "04-postgresql", "05-redis", "06-dockerfile", "07-liquibase", "08-opensearch",
         "D1-book-stats", "D2-users-cache"]
LONG = ["01-typescript", "02-nestjs", "03-typeorm", "N1-exception-filter", "05-redis", "04-postgresql", "06-dockerfile",
        "07-liquibase", "N2-pagination-dto", "08-opensearch", "09-java-spring", "10-git", "11-msa-saga", "12-korean",
        "D3-result-utils", "D1-book-stats", "N3-health", "D6-cached-fetch", "D4-top-authors", "D2-users-cache",
        "D7-users-page", "D9-bootstrap", "D8-book-repo", "D5-user-fixtures"]


def xl():
    """61 jobs: LONG + 10 modules (entity, service, report 4 modules later) + 7 late recalls (31-58 jobs back)."""
    jobs = list(LONG)
    for i, (m, _, _) in enumerate(MODS):
        jobs += [f"E-{m}", f"S-{m}"]
        if i >= 4:
            jobs.append(f"X-{MODS[i - 4][0]}")
    jobs += [f"X-{m}" for m, _, _ in MODS[6:]]
    return jobs + ["R1-users-facade", "R2-book-search", "R3-result-pipeline", "R4-app-module", "R5-product-cache",
                   "R6-orders-page", "R7-author-ranking"]


JOB_LISTS = {"short": lambda: list(SHORT), "long": lambda: list(LONG), "xl": xl}

CHECK_KIND = {"01": "ts", "02": "ts", "03": "ts", "05": "ts", "07": "liquibase-yaml", "08": "opensearch-json"}


def prompt(job):
    if job in DEP:
        return DEP[job][0]
    if job in NEW:
        return NEW[job]
    return open(os.path.join(TASKS, job + ".md"), encoding="utf-8").read()


def distance(job, jobs):
    """jobs back to each dependency of a dependent job"""
    if job not in DEP:
        return []
    i = jobs.index(job)
    return [i - jobs.index(d) for d, _ in DEP[job][2] if d in jobs]
