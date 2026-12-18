다음 요구사항으로 Spring Boot(Java 21) REST API의 예외 처리 구조를 설계하고 코드를 작성해 주세요.
- 공통 에러 응답 형식: { "code": "...", "message": "...", "traceId": "...", "timestamp": "..." }
- 비즈니스 예외(BusinessException)와 ErrorCode enum(HTTP 상태 포함)을 정의할 것
- @RestControllerAdvice로 BusinessException, MethodArgumentNotValidException(필드별 오류 목록 포함), 그 외 Exception을 처리할 것
- 마지막에 이 설계의 장점과 주의할 점을 한국어로 3~5줄 요약할 것
코드는 ```java 블록으로, 설명은 모두 한국어로 작성하세요.
