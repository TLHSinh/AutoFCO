docs/00_project_rules.md

1. Project Identity

Project name: FC Auto Desktop Automation

This project is a Windows desktop automation application for personal use.
The application helps the user observe the FC Online transfer market interface and execute predefined mouse/keyboard workflows based on visible screen information, OCR, computer vision, reset-time windows, and user-defined stop conditions.

The application is designed as a conditional auto-click assistant, not as a game exploit, anti-cheat bypass, memory manipulation tool, packet inspection tool, commercial trading bot, or destructive automation system.

2. Main Project Goal

Build a desktop app that can:

Monitor the FC Online transfer market screen.
Read visible price information from the game interface.
Detect reset-time price changes.
Execute configured buy/sell workflows through normal UI interaction.
Log all workflow actions.
Stop safely based on success, timeout, retry limit, user stop, or error.
Support multiple player profiles.
Allow configuration without editing code.
Be testable using mock screenshots before real UI automation. 3. Allowed Interaction Methods

The app may interact only through normal desktop-level operations:

Screen capture.
Region capture.
OCR.
Computer vision.
Template matching.
Mouse click.
Keyboard input.
Hotkey listener.
User-configured coordinates and regions. 4. Forbidden Interaction Methods

The app must never implement:

Game memory reading.
Game file modification.
DLL injection.
Process injection.
Packet sniffing.
Packet modification.
Anti-cheat bypass.
Credential collection.
Stealth behavior.
Hidden background manipulation.
Multi-account automation.
Bot farming.
Market manipulation features.
Destructive or abusive automation.
Anything that tries to avoid detection by the game, operating system, or security software.

If a requested feature requires one of the forbidden methods, the implementation must be refused and replaced with a safe alternative based only on screen reading and normal user-level inputs.

5. User Control Rules

The user must always stay in control.

The application must provide:

Start button.
Stop button.
Reset button.
Emergency stop hotkey.
Visible running status.
Visible workflow state.
Visible live logs.
Configurable retry limit.
Configurable delay.
Configurable reset window.
Configurable player row position.
Configurable action type: BUY or SELL.
Configurable quantity.
Configurable safety options.

The app must never start automation without explicit user action.

6. Safety Stop Rules

The workflow must stop when any of these conditions occurs:

User clicks Stop.
Emergency stop hotkey is pressed.
Configured reset window ends.
Buy order success is verified.
Sell order success is verified.
Retry count exceeds max retry.
OCR fails repeatedly.
Required UI element cannot be detected.
Game window focus is lost, if focus guard is enabled.
Required capture region is invalid.
Workflow enters an unknown state.
Critical exception occurs. 7. Workflow Safety Rules

All workflows must be implemented as explicit state machines.

A workflow must not randomly click.

A workflow must not click outside configured safe regions.

A workflow must not continue if the UI state is unknown.

A workflow must not submit an order if the required price value cannot be read confidently.

A workflow must not submit an order if the action type is unclear.

A workflow must always log the reason for stopping.

8. Configuration Rules

All user-specific values must live in config or database, not in code.

Configurable values include:

Player row position.
Action type.
Quantity.
Reset window.
Retry interval.
Max retry.
Stop condition.
Speed mode.
OCR confidence threshold.
Capture regions.
Button regions.
Price regions.
Success verification regions.
Safety options.
Hotkey settings.

Hardcoded screen coordinates are not allowed in workflow logic.

9. Logging Rules

The app must log:

Workflow start.
Workflow end.
Stop reason.
Selected profile.
Player row position.
Action type.
Quantity.
Reset window.
Last price.
Current price.
Price comparison result.
Retry count.
UI action executed.
OCR result.
OCR confidence.
Success verification result.
Warning.
Error.
Screenshot-on-error path.

Logs must be readable by the user and exportable for debugging.

10. Architecture Rules

Use modular layered architecture.

The UI layer must not contain business logic.

The workflow layer must not directly call PyAutoGUI or pynput.

The workflow layer must call high-level actions through ActionExecutor.

The automation layer must abstract mouse and keyboard operations.

The capture layer must abstract screenshot and region capture.

The OCR layer must abstract OCR engines.

The vision layer must abstract template matching and UI detection.

The persistence layer must use repositories.

The scheduler layer must not depend on UI.

The rule layer must evaluate business and stop conditions.

11. Development Lifecycle

Every feature must follow this lifecycle:

Idea
→ Requirements
→ Architecture
→ Database
→ UI Design
→ Ticket List
→ Code each Ticket
→ Review
→ Test
→ Commit Git
→ Release

Do not skip directly from idea to code.

12. Codex Agent Working Rules

Before implementing anything, the Agent must read:

docs/00_project_rules.md
docs/01_requirements.md
docs/02_architecture.md
docs/03_workflows.md
docs/04_tickets.md
docs/05_coding_rules.md
docs/06_database.md
docs/07_ui_design.md
docs/08_testing_strategy.md

The Agent must not write code unless the user explicitly asks to implement a ticket.

The Agent must not modify unrelated files.

The Agent must add or update tests for non-trivial behavior.

The Agent must summarize changed files after each implementation task.

13. Definition of Done

A ticket is considered done only when:

The requested scope is implemented.
No unrelated behavior is changed.
Relevant tests are added or updated.
Relevant tests pass.
Code follows project coding rules.
Logs are meaningful.
Errors are handled.
Documentation is updated if behavior changes.
Safety rules are not violated.
