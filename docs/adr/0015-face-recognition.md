# ADR 0015 · Gate check-in and biometric consent

Wallet card check-in provides a fallback for schools that enable the gate feature. A gate event records the card, student, direction, timestamp and acting operator. The event is a scan record. Attendance decisions remain with the attendance workflow.

A separate tenant flag governs recording guardian consent for optional biometrics. An active primary guardian with a linked account can grant or withdraw consent. The consent record and changes are audited. The first implementation records consent and does not capture images or generate embeddings.

For a future recognition integration, use an offline ONNX adapter and evaluate an ArcFace-compatible model after the school verifies the specific model's license and approves local testing. Store encrypted embeddings only, use school-approved retention and thresholds, and provide deletion upon withdrawal. Low-confidence matches need human review, with card check-in available as a fallback.
