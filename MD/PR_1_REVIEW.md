# Review of PR #1: "added LLM chat window with MCP"

- **PR:** https://github.com/rozyczko/easyqm/pull/1, `llm_chat` → `main`
- **Commit reviewed:** `3ce9550`. It is the PR's only commit, branched from `main` at `0e751a7`.
- **Size:** 22 files, +3999 / −111. Line numbers below are at `3ce9550`.

## Status of the fixes

**Findings 1–13, 15 and 20 are fixed** in the working tree of `llm_chat`. The fixes are not committed yet.
- **Diff:** 12 files, about +370 / −60.
- **Tests:** 12 new tests and two updated, which bring the total to 283, all passing.
  - The new and updated tests for findings 1–9 were also run against the PR as it stands, and every one of them fails there.
- **Headless GUI load:** no QML warnings, and the credential store is not touched at start-up.
- **Findings 14, 16–19 and 21** are still open.

Each fixed finding below ends with a **Fixed** line that says what changed.

## Verdict

**Approve after the five medium-high and medium fixes below** (now fixed, see above).

The architecture is sound:
- A Qt-free turn loop runs on a worker thread.
- Every worker event reaches the GUI through queued signals and carries a turn id.
- One field registry drives the snapshot, the tool schemas and the validation.
- A user-approval gate guards every change, with a stale-state check before an approved action runs.

The problems are in the details:
- Two Claude API usage errors weaken the assistant (finding 1) or can make it fail until the conversation is cleared (finding 2).
- Model text can load remote resources (finding 3).
- A few paths can hang a turn (finding 4) or let an approved action run against a changed workspace (finding 5).
- The newly editable charge and multiplicity can reach states that are invalid or that the assistant itself refuses (findings 6 and 7).

None of these needs a redesign.

## What was checked

| Check | Result |
|---|---|
| Tests at the PR head | 271 passed |
| Merge into the current `main` (`67304f5`) | Clean. `main` has only added the `MD/` folder. |
| `ruff check` | 21 findings, compared with 20 at the base. The only new one is the import order in `tests/test_assistant.py`. It comes from the ruff configuration, which is fixed on the `ci` branch. |
| Strict-tool limits of the Claude API | Within the limits: 18 strict tools out of 20, 10 optional parameters out of 24, no union types out of 16. The two patch tools are correctly left non-strict. `tests/test_assistant.py:204` checks the limits. Only two more strict tools can be added. |
| CI | Not run: the workflow arrives with the `ci` branch, which is stacked on this one. |
| CodeRabbit's 8 comments | Each was checked against the code. Seven are confirmed; the Escape-key one (finding 21) is plausible but unconfirmed. They are folded in below, marked *(CodeRabbit)*. |

How the work was done:
- **Reading:** two reviewers read the Python backend, and the QML, Sample changes and tests, independently of each other.
- **Verification:** the API findings were checked against the Claude API reference.
- **Live runs:** the QML was loaded headless and showed no binding warnings.

## Findings

### Medium-high

**1. After the first tool call, the model no longer sees the workspace snapshot**
- **Where:** `logic/claude_backend.py:136-138`
- **Problem:**
  - The snapshot is sent once per turn, as a `role: "system"` message with `clear_at: "next_user_message"`.
  - According to the API reference, a user message that holds only `tool_result` blocks counts as the next user message. The snapshot is therefore cleared after the first tool round.
- **Scenario:** "Show the Method page and set the basis to def2-TZVP." The model calls `show_page`. On its second request it can no longer see the basis set choices, the revisions or the atom indices. It then either guesses, and gets refused, or spends one of its six requests on `get_workspace`.
- **Fix:** after each `tool_result` message, append a fresh turn-scoped snapshot and leave the earlier copies in place, which is the pattern the API reference gives. The snapshot must be built on the main thread; `_dispatch` could return it with the last outcome.
- **Fixed:**
  - Before each request that follows a tool round, `Turn.run` gets the current snapshot through a new `refresh` callback (`logic/claude_backend.py`).
  - The main thread builds it, through a `snapshot` bridge signal answered like a tool call (`assistant.py`).
  - It is sent as a new turn-scoped system message, and the earlier copies stay in place.
  - For a model without system messages it is sent as a text block after the tool results.
  - Tests: `test_a_turn_runs_tools_and_keeps_the_conversation_append_only` and `test_without_system_messages_the_snapshot_follows_the_tool_results`.

**2. A refusal before any output breaks the conversation until it is cleared**
- **Where:** `logic/claude_backend.py:155-161`
- **Problem:**
  - The assistant message is appended to the history before `stop_reason` is checked.
  - A refusal before any output arrives with empty `content`, so the history keeps `{'role': 'assistant', 'content': []}`.
  - The API rejects an empty non-final assistant message, so every later request should fail until the user clicks Clear. This follows from the API rules; it was not confirmed with a live request.
  - Haiku 5.5 has no server-side fallback, and a chemistry application can trigger the biology classifiers.
- **Fix:**
  - On `refusal`, or whenever the content is empty, drop that assistant message.
  - Drop the turn's trailing system snapshot too: a system message followed directly by a user message is also rejected.
  - After a mid-stream refusal, discard the partial output, as the API reference recommends.
- **Fixed:**
  - On a refusal or an empty answer, the assistant message is not kept, and neither is a system snapshot at the end of the turn (`_answered` in `logic/claude_backend.py`).
  - A question that got no answer at all is dropped, as for a failed request.
  - Text streamed before a refusal is removed from the panel (`TurnResult.refused`).
  - Test: `test_a_refusal_leaves_no_empty_answer_in_the_conversation`.

**3. Model and backend text can load remote resources** *(CodeRabbit, two comments)*
- **Where:** `Gui/Components/AssistantPanel.qml:53-55`, `435-440` and `473`, and the labels at `309` and `500-541`
- **Problem:**
  - `markdown()` removes only inline `![alt](url)` images, so reference-style images (`![x][r]` with `[r]: url`) get through.
  - The hidden `measure` text receives the raw assistant text with the default `Text.AutoText`.
  - The approval, action and notice labels also use `AutoText`.
  - A reply, file name or error message can therefore make the application fetch a remote URL. Such text can come from prompt injection through file content.
- **Confirmed with a local HTTP server that logs every request:**
  - Qt fetched the URL of a reference-style image in `MarkdownText`.
  - Qt fetched the URL of an `<img>` tag in `AutoText`.
  - Qt did not fetch raw `<img>` HTML inside `MarkdownText`, so that part of CodeRabbit's comment does not hold.
- **Fix:**
  - Give `measure` and every label that shows backend or model text `textFormat: Text.PlainText`.
  - Escape `<` and every `!` before Markdown parsing.
- **Fixed:**
  - `measure` and the approval, action and notice labels are now `Text.PlainText`.
  - Outside code spans and blocks, `markdown()` escapes `<` as `&lt;` and `![` as `!\[`, which neutralises raw HTML and both inline and reference-style images. Code is shown as written.
  - With the same server, none of these cases fetches anything any more.

### Medium

**4. An exception while a tool call is prepared leaves the turn hanging**
- **Where:** `assistant.py:291-302` and `workspace.py:447-450` *(CodeRabbit)*
- **Problem:**
  - `prepare` catches only `TypeError`. `approval_needed` and `changed_since` are not guarded at all.
  - The two patch tools are not strict, so their arguments are whatever the model sends.
  - Any other exception, such as a `KeyError` or `AttributeError`, escapes the Qt slot. The `Future` is then never resolved.
  - The worker thread waits on that `Future` with no timeout. The panel shows "Thinking" until the user presses Cancel.
- **Fix:** wrap the whole of `_on_tool` and resolve the `Future` with a `failed` outcome on any exception.
- **Fixed:**
  - `_on_tool` now wraps the new `_handle_tool`. Any exception gives the worker a `failed` outcome, and the model gets it as an error result.
  - The new snapshot callback passes its exceptions on to the worker, which ends the turn with an error.
  - Test: `test_an_error_in_a_tool_call_fails_the_call_not_the_turn`.

**5. An approved action does not check whether a job started while it waited**
- **Where:** `assistant.py:304-315` and `workspace.py:445` and `459-461`
- **Problem:** "A job is running" is checked only when the call is prepared, and `Action.revisions` do not cover the job.
- **Scenarios:**
  - A "Load caffeine.xyz" card is waiting. The user clicks Run, then Allow. The structure is replaced in the middle of the run, although the GUI blocks such edits while a job runs.
  - A "Stop run A" card is waiting. Run A ends and the user starts run B. Allow then stops run B.
  - A Run card is approved after the user already started the job by hand. Nothing happens, yet the model is told "Started run …".
- **Fix:**
  - Add a `job` revision, raised on `job.stateChanged` or tied to the run id.
  - In `_execute`, check `job.running` again for setup tools.
- **Fixed:**
  - `Workspace.revisions` has a `job` counter, raised whenever a job starts or ends, but not on step changes.
  - An action that waited across a start or an end is therefore refused as stale: "The job changed while this waited".
  - A second check in `_execute` is not needed: setup tools are already refused while a job runs, so only a start during the wait was missing, and the revision covers it.
  - Test: `test_an_approval_is_stale_once_a_job_started_meanwhile`.

**6. The Sample page allows a multiplicity above 1 with the RKS reference, which the assistant refuses**
- **Where:** `sample.py:586-606` and `ElectronicState.qml:17-38`, against `workspace.py:549`
- **Problem:**
  - With the default RKS reference, charge +1 on benzene moves to a doublet automatically, and the combo also offers triplets.
  - `Job.preflight` does not check the reference either.
  - The ORCA input then gets `RKS` with `* xyz 1 2`. That ORCA aborts on this is not verified.
- **Fix:** switch the reference to UKS when the multiplicity rises above 1, or refuse such a run in preflight. The workspace already has the message for it.
- **Fixed:**
  - There is now one rule, `reference_problem` in `logic/method.py`, used by the workspace's two checks and by `Job._prepare`.
  - A run from the GUI or the assistant therefore stops with "Multiplicity 2 needs an open-shell reference, not RKS. Change it on the Sample or Method page."
  - The reference is not switched automatically.
  - Quantum ESPRESSO needs the check too: with RKS it ignores the multiplicity.
  - Test: `test_a_run_needs_an_electronic_state_its_reference_describes`.

**7. Adding or removing atoms can leave an invalid charge or multiplicity**
- **Where:** `logic/sample.py:329-333`, reached through `remove_atoms` and `add_atom`
- **Problem:**
  - `_electrons_changed` corrects only the parity.
  - Because this PR makes the charge editable, the bad states are now easy to reach.
  - Nothing stops a run in these states.
- **Reproduced:**
  - Benzene at multiplicity 7, with 10 atoms removed, becomes H₂ with multiplicity 7. The combo offers [1, 3] and shows a blank.
  - Benzene at charge +4, with 11 atoms removed, becomes an H atom with −3 electrons. Every multiplicity is then refused.
- **Fix:**
  - In `_electrons_changed`, apply the same rule as `set_charge`: take the lowest allowed multiplicity, and reset the charge when the electron count would be negative.
  - Check `electronic_state_problem` in preflight.
- **Fixed:** both.
  - `_electrons_changed` resets a charge that leaves no electrons to 0, and moves a multiplicity the electron count no longer allows to the lowest one it allows.
  - `Job._prepare` also checks `electronic_state_problem`.
  - Test: `test_atoms_that_go_leave_an_electronic_state_the_electrons_allow`.

**8. The credential store is written at every start-up**
- **Where:** `Gui/Globals/BackendWrapper.qml:308` and `assistant_settings.py:151-153` and `220-231`
- **Problem:**
  - QML evaluates `secureStoreAvailable` when the singleton is created.
  - `_probe()` then writes, reads and deletes a "probe" entry in the OS credential store, before the user opens the assistant.
  - On macOS, or on Linux with a locked keyring, this can show an access or unlock prompt on the GUI thread at launch.
- **Fix:** probe only when the settings dialog opens, or check the keyring backend without writing to it.
- **Fixed:**
  - `secureStoreAvailable` no longer probes the store. It is False until the store has been tried.
  - The store is tried by a new `checkSecureStore` slot, which the settings dialog calls when it opens, or by remembering a key.
  - Test: `test_starting_writes_nothing_to_the_credential_store`.
  - In a headless load of the application, the store was not touched.

**9. With `ANTHROPIC_API_KEY` set, the first question is sent before the disclosure can be read**
- **Where:** `assistant.py:199-214`
- **Problem:**
  - The disclosure notice is added in the same step that sends the question and the snapshot.
  - Developers often have the variable set, so for them the structure is shared on their first question.
- **Decision for the author:** if the disclosure is meant to inform the user before anything is shared, hold the first turn until the user confirms it.
- **Fixed:**
  - The first question of a session now waits on a card in the approval area, "Share this with Anthropic (model)?". The card lists what would be sent and has the button Send.
  - The approval card needed no QML change for this.
  - **Send** shares the question and records the disclosure in the conversation.
  - **Cancel** sends nothing and says so.
  - No other question goes out while the card waits.
  - Once the user agrees, later questions in that session go at once.
  - Test: `test_the_first_question_waits_for_consent`.
  - The `chat` test fixture starts with this agreement given.

### Low

**10. The 240 s turn limit includes the time spent waiting for approval**
- **Where:** `logic/claude_backend.py:141, 147`, with the 5-minute approval timeout at `assistant.py:38`
- **Problem:** a user who takes over 4 minutes on a card and then clicks Allow gets the action run, but the turn then stops without a report from the model.
- **Fix:** don't count time spent waiting for approval.
- **Fixed:**
  - `MAX_SECONDS` now limits only the time spent waiting for the model: the turn adds up the duration of each request.
  - Tool calls and approval waits don't count.
  - Test: `test_waiting_for_an_approval_does_not_count_towards_the_time_limit`.

**11. `MAX_OUTPUT_TOKENS = 8000` is tight now that thinking is on by default**
- **Where:** `logic/claude_backend.py:27`
- **Problem:** thinking counts towards `max_tokens`, so at effort `high`, or with a long `move_atoms` call, answers are cut off.
- **Fix:** the requests already stream, so raise the limit to about 32k and control cost through effort and the per-turn limits.
- **Fixed:** `MAX_OUTPUT_TOKENS = 32000`.

**12. An empty Anthropic CLI profile folder counts as a credential**
- **Where:** `assistant_settings.py:142-143` and `162`
- **Problem:** the reviewer reproduced this with SDK 1.17. When the folder `~/.config/anthropic` exists but holds no usable credentials, every turn shows "Unexpected error: Could not resolve authentication method". The offline stub never answers.
- **Fix:** check that the credentials resolve, or treat that error as "not configured".
- **Fixed:**
  - The folder checked was also the wrong one on Windows. SDK 1.17 reads `%APPDATA%\Anthropic` there, not `~/.config/anthropic`.
  - `cli_profile_file()` in `assistant_settings.py` now finds the profile the way SDK 1.17 does, without importing the SDK:
    - The folder is `ANTHROPIC_CONFIG_DIR`, or the platform default.
    - The profile is `configs/<name>.json`. Its name comes from `ANTHROPIC_PROFILE`, the folder's `active_config` file, or else is `default`.
  - A profile counts as a credential only when that file exists.
  - A profile that exists but gives no credential now reports "No usable credential: the Anthropic CLI profile gave none…" instead of an unexpected error.
  - Test: `test_a_cli_profile_counts_only_when_its_file_exists`.

**13. Two kinds of text reach the model without the home-folder redaction**
- **Where:** `workspace.py:855-858` and `871`
- **Problem:**
  - `job.preflight()` messages go into tool results as they are. Some contain paths, such as Quantum ESPRESSO's "not found next to … in {dir}".
  - So does `job.message`, which also bypasses the "send engine output" switch.
- **Fix:** pass both through `_home()`, and leave out `job.message` when output sharing is off.
- **Fixed:**
  - A new `_home_text()` replaces every mention of the home folder in free text with `~`. It matches the folder with either kind of slash, in any letter case.
  - It is applied to:
    - the preflight problem returned by `run_workflow`;
    - the message of a job that did not start, which is now left out when output sharing is off;
    - the job message and output tail in the snapshot;
    - `get_job_output`.
  - One limitation: Windows short names such as `C:\Users\ABCDEF~1` inside free text are not recognised. `_home()` handles them for whole paths only.
  - Test: `test_messages_for_the_model_show_the_home_folder_as_tilde`.

**14. Cancel cannot interrupt a request that has not started streaming** *(partly unverified)*
- **Where:** `logic/claude_backend.py:126-132` and `208-209`
- **Problem:** while the connection opens, or during the SDK's retries (120 s timeout, two retries), Cancel only sets a flag.
- **Fix:** use a shorter timeout and fewer retries for interactive turns, or create one client per turn and close it on Cancel.

**15. `setCharge` always emits `electronicStateChanged`** *(CodeRabbit)*
- **Where:** `sample.py:592`
- **Problem:** it emits even for a refused charge, or when the field only loses focus. The project is then marked as edited, and a pending approval becomes stale.
- **Fix:** emit only on a change. The QML already restores its binding.
- **Fixed:**
  - `setCharge` now emits only when the charge or the multiplicity actually changed.
  - Leaving the field without an edit, or entering a refused charge, no longer marks the project as edited and no longer makes a pending approval stale.
  - Test: `test_a_refused_or_unchanged_charge_is_no_edit`.

**16. The offline stub routes some questions to the wrong reply** *(CodeRabbit, extended)*
- **Where:** `logic/assistant.py:21-28` and `101-103`
- **Problem:**
  - Two of its own suggestion chips miss their replies: "What does the output say?" and "Are these energies reasonable?". In the second, "energies" doesn't contain "energy".
  - "What is a frequency calculation for?" matches "frequenc" and gets "There are no results yet".
  - With result sharing off, the stub says there are no results even when there are.
- **Fix:** add the missing word stems, and answer the result-sharing-off case first.

**17. Clicks and wheel events go through the panel to the page underneath**
- **Where:** `AssistantPanel.qml:15-170`
- **Problem:** the root rectangle, the header and the gaps between sections don't accept mouse input.
- **Fix:** add a full-size `MouseArea` as the panel's first child.

**18. A suggestion chip deletes the user's draft**
- **Where:** `AssistantPanel.qml:36-43` and `346`
- **Problem:** `send()` always clears the input.
- **Fix:** clear it only when the input's own text is sent.

**19. Verify contacts the API in offline mode**
- **Where:** `AssistantSettingsDialog.qml:78-85` and `assistant_settings.py:182-196`
- **Problems:**
  - Offline mode promises never to contact the model, yet Verify still calls `models.retrieve`.
  - A result from an earlier opening of the dialog can overwrite the cleared message.
- **Fix:** disable Verify when offline, and ignore results that arrive after the dialog was reopened.

**20. Without a secure store, the key is saved as plain text by default** *(CodeRabbit)*
- **Where:** `AssistantSettingsDialog.qml:56-57`
- **Problem:** `rememberBox` is checked even when no secure store is available. The label says so, but the unsafe choice is the default.
- **Fix:** check it by default only when the secure store is available.
- **Fixed:**
  - `rememberBox.checked` is now bound to `assistantSettingsSecureStoreAvailable`, which is tried when the dialog opens (finding 8).
  - Without a working store, the box starts unticked, so a key is saved as plain text only if the user ticks it.
  - There is no automated test, since this is QML. The application still loads with no QML warnings.

**21. Escape may not reject a pending approval** *(CodeRabbit, unverified)*
- **Where:** `AssistantPanel.qml:285`
- **Problem:** the input loses focus while the card is shown, and the card never receives focus, so the card's Escape handler may not run.

### Tests

**What is good:**
- The new assistant tests check real behaviour: request payloads, the shape of the history, approval, stale state, and the cancel and clear races.
- They use a fake client and a fake keyring, with no network.
- They wait by polling with a 10 s limit rather than sleeping.
- The 52 lines removed from `test_py_parts.py` moved unchanged to `tests/fakes.py`, so no coverage was lost.

**What is missing:**
- **A QML smoke test.** No test loads `ApplicationWindow.qml`, so a mistyped binding would still pass CI. A headless load with a check for QML warnings would be cheap.
- **Untested paths:**
  - the `PyBackend` wiring: the `refresh` connections, and `reset()` clearing the conversation during a turn;
  - the electronic state after atoms are removed;
  - `verify()`;
  - findings 1, 2 and 4, which now have tests.
- **Isolation from the user's settings.** The `PyBackend()` test at `test_py_parts.py:745` builds `AssistantSettings` on the user's real QSettings, so it may read the real keyring.
- **One Windows-only failure.** `test_structures_load_only_from_allowed_places` fails on Windows when the repository and the temporary folder are on different drives. This is already fixed on the `ci` branch.

## Done well

- The worker thread never touches a QObject. All events go through `_Bridge` signals, and the turn id and generation checks drop late events after Cancel or Clear.
- The history is only ever appended to, and every `tool_use` gets a `tool_result`, also when a limit is reached or the answer is cut off.
- The API key is never a QML property and never appears in the snapshot. The run folders are redacted.
- `_resolve` uses `resolve()` and `is_relative_to`, which stops both `..` and symlink escapes from the examples folder.
- The new Sample methods raise `ValueError` and leave the state unchanged. The assistant gets precise errors, and the GUI behaves as before.

## Housekeeping

- **The description is incomplete.** It covers the settings, the job record and the selection signals. It leaves out the core of the PR: the workspace tool registry (`workspace.py`, 953 lines), the approval flow and the assistant panel.
- **The branches are stacked:** `llm_chat` (this PR) → `excitations` → `ci`.
  - Merging `ci` would bring this PR and `excitations` into `main` with it.
  - To review and merge them one at a time, merge this PR first. Then open the other two, each against the branch it builds on.
  - To give this PR a CI run before it merges, cherry-pick the workflow commits onto `llm_chat`.
