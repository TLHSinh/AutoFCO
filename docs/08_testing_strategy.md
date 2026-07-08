docs/08_testing_strategy.md

1. Testing Goal

The project must be testable before real automation is used.

The most important goal is to verify business logic with mock screenshots and mock services before clicking anything on the real game UI.

2. Test Levels

Required test levels:

Unit Tests
Integration Tests
E2E Mock Tests
Manual Safety Tests
Packaging Smoke Tests 3. Unit Tests

Unit tests should cover pure logic.

Required modules:

domain
config
scheduler
ocr price parser
rules
workflow stop conditions
state machine
repositories where possible

Examples:

test_reset_window_parser.py
test_schedule_generator.py
test_config_validator.py
test_price_parser.py
test_rule_engine.py
test_stop_conditions.py
test_state_machine.py 4. Integration Tests

Integration tests should verify multiple modules working together.

Required integration tests:

test_workflow_engine.py
test_database_repositories.py
test_logging_export.py
test_mock_screenshot_flow.py 5. E2E Mock Tests

E2E mock tests must simulate the full workflow without real clicks.

Required tests:

test_buy_full_mock_flow.py
test_sell_full_mock_flow.py

Mock services:

MockCaptureService
MockOCRService
MockVisionService
MockActionExecutor
MockSchedulerService
MockSafetyController
MockClock 6. Buy Workflow Mock Test Scenarios
Scenario 1: Buy Success After Price Change

Given:

LastMaxPrice = 140000
CurrentMaxPrice sequence = [140000, 140000, 150000]

Expected:

Workflow reads base price.
Workflow detects no change twice.
Workflow detects price change.
Workflow submits buy order.
Workflow verifies success.
Workflow stops with BUY_SUCCESS.
Scenario 2: Buy Stops When Reset Window Ends

Given:

Price never changes.
Reset window ends.

Expected:

Workflow stops with RESET_WINDOW_ENDED.
No submit action is executed.
Scenario 3: Buy Stops When Max Retry Exceeded

Given:

Price never changes.
max_retry = 3

Expected:

Workflow retries 3 times.
Workflow stops with MAX_RETRY_EXCEEDED.
Scenario 4: Buy Stops on OCR Failure

Given:

OCR fails repeatedly.

Expected:

Workflow stops with OCR_FAILURE.
Screenshot-on-error is saved if enabled. 7. Sell Workflow Mock Test Scenarios
Scenario 1: Sell Success After Price Change

Given:

LastMinPrice = 114000
CurrentMinPrice sequence = [114000, 114000, 110000]

Expected:

Workflow reads base price.
Workflow detects no change twice.
Workflow detects price change.
Workflow submits sell order.
Workflow verifies success.
Workflow stops with SELL_SUCCESS.
Scenario 2: Sell Stops When Reset Window Ends

Given:

Price never changes.
Reset window ends.

Expected:

Workflow stops with RESET_WINDOW_ENDED.
No submit action is executed.
Scenario 3: Sell Stops When Max Retry Exceeded

Given:

Price never changes.
max_retry = 3

Expected:

Workflow retries 3 times.
Workflow stops with MAX_RETRY_EXCEEDED.
Scenario 4: Sell Stops on Unknown UI State

Given:

Sell window cannot be detected.

Expected:

Workflow stops with UI_STATE_UNKNOWN. 8. Scheduler Test Cases
Case 1: Parse Odd Hour Expression

Input:

L-55

Expected:

hour_type = ODD
minute = 55
Case 2: Parse Even Hour Expression

Input:

C-15

Expected:

hour_type = EVEN
minute = 15
Case 3: Reject Invalid Minute

Input:

L-99

Expected:

Validation error
Case 4: Generate L-55 to C-15

Expected windows:

01:55 → 02:15
03:55 → 04:15
05:55 → 06:15
...
23:55 → 00:15
Case 5: Generate C-00 to C-30

Expected windows:

00:00 → 00:30
02:00 → 02:30
04:00 → 04:30
...
22:00 → 22:30
Case 6: Crossing Midnight

Input:

23:55 → 00:15

Expected:

Window is valid.
End time belongs to next day. 9. Price Parser Test Cases

Inputs and expected results:

"140,000B" → 140000
"114000B" → 114000
"1,200,000,000 BP" → 1200000000
" 140,000 B " → 140000
"abc" → error
"" → error 10. Rule Engine Test Cases

Required rules:

Price Changed Rule
last_price = 140000
current_price = 140000
expected = false
last_price = 140000
current_price = 150000
expected = true
Buy Success Rule

Input:

expected_price = 150000
last_row_price = 150000
last_row_quantity = 4

Expected:

success = true

Input:

expected_price = 150000
last_row_price = 150000
last_row_quantity = 5

Expected:

success = false
Sell Success Rule

Input:

expected_price = 110000
first_row_price = 110000
first_row_quantity = 2

Expected:

success = true

Input:

expected_price = 110000
first_row_price = 110000
first_row_quantity = 3

Expected:

success = false 11. Safety Test Cases

Safety tests must cover:

Emergency stop.
User stop.
Focus guard failure.
Invalid region.
Unsafe click blocked.
OCR confidence too low.
Unknown UI state.
Max retry exceeded. 12. Logging Test Cases

Logging tests must verify:

Workflow start is logged.
Price read is logged.
Price changed is logged.
Submit action is logged.
Success is logged.
Stop reason is logged.
Error is logged with screenshot path if available. 13. Database Test Cases

Database tests must verify:

Migrations apply successfully.
Profiles can be created.
Workflow run can be created.
Workflow run can be marked success.
Workflow events can be appended.
OCR results can be saved.
Error reports can be saved. 14. UI Manual Smoke Tests

Manual UI tests:

App launches.
Config panel appears.
User can enter position.
User can choose BUY or SELL.
User can enter reset window.
Invalid config shows error.
Start button starts mock workflow.
Stop button stops mock workflow.
Logs update.
Status updates.
Export log opens dialog. 15. Real Automation Safety Checklist

Before enabling real automation:

Mock BUY workflow passes.
Mock SELL workflow passes.
Emergency stop works.
Stop button works.
Region guard works.
Focus guard works.
OCR confidence threshold works.
Screenshot-on-error works.
Logs are exported correctly.
User has confirmed screen regions.
User has confirmed app usage is allowed. 16. Test Commands

Recommended commands:

pytest
pytest tests/unit
pytest tests/integration
pytest tests/e2e_mock
python scripts/run_tests.py 17. CI Recommendation

Future CI should run:

ruff
black --check
pytest tests/unit
pytest tests/integration

E2E mock tests should also run in CI if they do not require real screen capture.

18. Definition of Test Completion

Testing is complete for a ticket only when:

Relevant unit tests pass.
Integration tests pass if affected.
E2E mock tests pass if workflow is affected.
Manual test notes are added if UI is affected.
No real automation is required for automated tests.
