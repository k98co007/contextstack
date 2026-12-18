Microservices design question. An e-commerce system has Order, Payment, and Inventory services, each with its own PostgreSQL database, communicating via Kafka. Design the "place order" flow:
1) Compare choreography vs orchestration saga for this case and pick one with reasons.
2) Show the step sequence including compensating actions when payment fails and when inventory reservation fails.
3) Explain the transactional outbox pattern: give the outbox table DDL, how the relay (polling vs CDC/Debezium) publishes events, and how consumers stay idempotent (inbox / processed-message table DDL).
4) List 3 failure modes and how the design handles them.
