# Coding Standards — Acadion AI

## General

* Use clear, descriptive names
* Avoid abbreviations
* Keep functions small and focused

---

## FastAPI

* Routes must be thin
* Use dependency injection
* Return Pydantic schemas only

---

## SQLAlchemy

* Use Mapped[] and mapped_column()
* Define relationships correctly with back_populates
* Avoid lazy loading in lists

---

## Error Handling

* Use custom exception classes
* Do not raise generic Exception

---

## Logging

* Include request_id and school_id
* Log meaningful context

---

## Transactions

* Services control commit/rollback
* Ensure atomic operations
