"""Events from this backend to other services (plate/deploy/service-contract.md, section 2).

capture.py  writes an outbox row whenever a user or organization changes, in the
            same transaction as the change
dispatch.py sends pending rows: Pub/Sub first, a direct signed POST to the menu
            engine if that fails, and retries with backoff if both fail
"""
