🧪 Backend Testing Strategy
This document defines how, when, and what we test in this backend codebase.
The goal is high confidence without slowing development.
Testing is phased, intentional, and aligned with module maturity.
🧱 Core Principles
Test foundations early, workflows later
Repositories are tested for correctness, not performance
Services own business logic — most tests live here
Routes are tested only when APIs stabilize
Performance testing is a pre-production concern
No UI assumptions in backend tests
Multi-tenancy is ALWAYS tested
🧪 Testing Phases Overview
Phase	When	Scope
Phase 1	During module development	Domain correctness
Phase 2	After module completion	Module workflows
Phase 3	After modules integrate	Cross-module behavior
Phase 4	Pre-deployment	System & performance
🟢 Phase 1 — Domain Foundation Testing (CURRENT DEFAULT)
When:
While building a module (e.g. Academic Structure)
What we test
✅ Repository methods
✅ Service-level business rules
✅ Tenant isolation (school_id)
✅ Transaction safety (commit / rollback)
✅ Uniqueness & FK validations
What we do NOT test
❌ HTTP routes
❌ Performance
❌ Pagination depth
❌ Edge-case filters
❌ UI-driven flows
Why
Foundational logic must be correct early
Bugs here cascade into every downstream module
Tests are stable and unlikely to change
Example modules in Phase 1
Academic Structure
Core (schools, roles, profiles)
Inventory master data
🟡 Phase 2 — Module Completion Testing
Triggered when:
A module’s full business workflow is implemented
What we add
✅ End-to-end flows within the module
✅ Pagination correctness
✅ Sorting & filtering edge cases
✅ Domain-specific invariants
Example (Academics)
Exam → Marks → Grades → Report Card
Subject removal impact on classes
Class promotion readiness
Why now?
APIs are stable
Query shapes are final
Tests won’t need frequent rewrites
🔵 Phase 3 — Cross-Module Integration Testing
Triggered when:
Two or more modules depend on each other
What we test
✅ Cross-module read/write flows
✅ Data consistency across modules
✅ Side-effects of updates
Example
Student promoted → class_history updated
Class change → attendance + fees impacted
Academics read by LMS
What we still avoid
❌ UI testing
❌ Load testing
🔴 Phase 4 — System & Production Readiness Testing
Triggered when:
The system can onboard and operate a real school
What we test
✅ HTTP routes
✅ Auth & permissions matrix
✅ Performance & query plans
✅ Large dataset behavior
✅ Rate limiting & abuse
✅ Background jobs / async tasks
This phase happens before production deployment, not during feature development.
🧪 Test Types Used
Repository Tests
Validate raw DB behavior
FK enforcement
Unique constraints
Tenant isolation
Service Tests (Primary)
Business rules
Cross-entity validation
Transaction boundaries
Error propagation
Integration Tests (Later phases)
Multi-module workflows
Data consistency
🗂️ Test Directory Structure
tests/
  core/
  academic/
    test_stream_service.py
    test_subject_service.py
    test_class_service.py
    test_class_subject_service.py
    test_class_period_service.py
  finance/
  inventory/
Each test file:
Focuses on one service
Contains 6–12 focused test cases
Avoids mocking the database
🧪 Database Strategy for Tests
Uses a dedicated test database
Each test runs in a transaction
Transactions are rolled back after each test
No test depends on another test’s data
❗ Non-Negotiable Rules
🚫 No tests that:
Depend on test order
Assume seeded production data
Cross tenant boundaries without asserting failure
Mock core domain behavior
✅ Every test must:
Explicitly pass school_id
Assert failure paths, not just success
Be deterministic
📌 When in Doubt
Ask:
“Is this testing domain correctness or system behavior?”
Domain correctness → Test now
System behavior → Test later
✅ Summary
We test early, but only what matters
We defer heavy tests until APIs stabilize
We prioritize confidence over coverage numbers
We never compromise on tenant isolation
This strategy allows fast iteration without sacrificing correctness.