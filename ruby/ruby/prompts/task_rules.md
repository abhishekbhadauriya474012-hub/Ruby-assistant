# Ruby Task Rules

## Task Lifecycle

Tasks follow a strict lifecycle:
1. **PENDING** - Created, waiting to start
2. **RUNNING** - Actively executing
3. **PAUSED** - Temporarily suspended
4. **COMPLETED** - Finished successfully
5. **FAILED** - Failed with error
6. **CANCELLED** - Cancelled by user or system

## State Transitions

Valid transitions:
- PENDING → RUNNING (start)
- PENDING → CANCELLED (cancel before start)
- RUNNING → PAUSED (pause)
- RUNNING → COMPLETED (finish successfully)
- RUNNING → FAILED (error, no retries left)
- RUNNING → CANCELLED (user cancellation)
- PAUSED → RUNNING (resume)
- PAUSED → CANCELLED (cancel while paused)
- FAILED → PENDING (retry, if retries remain)

Invalid transitions (will be rejected):
- Any → PENDING (except FAILED with retries)
- COMPLETED → any
- CANCELLED → any

## Budgets

Every task has budgets:
- **Time**: Maximum execution time (default 5 minutes)
- **Tool Calls**: Maximum number of tool invocations (default 50)
- **Tokens**: Maximum model tokens (default 100,000)
- **Result Size**: Maximum result payload (default 1 MB)

Budgets are enforced at the application level. Exceeding any budget cancels the task.

## Retries

- Tasks can be configured with max_retries (default 3)
- Retries only apply to FAILED state
- Each retry increments retry_count
- Retries reset to PENDING state

## Cancellation

- Cancellation can be requested at any time
- Running tasks should check cancellation signal periodically
- Cancelled tasks move to CANCELLED state
- Cancellation reason is recorded

## Events

All state changes generate events:
- Task created
- Task started
- Task paused/resumed
- Task completed
- Task failed
- Task cancelled
- Tool call made
- Tool result received
- Budget warning
- Budget exceeded

## Idempotency

- Task creation supports idempotency keys
- Duplicate creation with same key returns existing task
- Prevents duplicate execution on retries/timeouts

## Audit Trail

All significant actions are logged:
- Task creation
- State changes
- Permission checks
- Capability invocations
- Errors
- Cancellations
- Completion verification

## Verification

- Tasks should verify their results before completing
- Verification can be automatic or manual
- Failed verification can trigger retry or failure