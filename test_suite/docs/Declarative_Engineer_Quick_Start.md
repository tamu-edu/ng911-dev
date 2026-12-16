# Declarative TestSuite: Engineer Quick Start

**Audience:** engineers creating or migrating NG911 test cases.  
**Status:** authoring guide for the current M4.1/M4.2 implementation; `BCF_016` integration and legacy parity are still under verification.  
**Goal:** get a test running without writing a new Python test class for every test case.

## The whole idea in 30 seconds

A test has three separate questions:

| Question | File | What you put there |
| --- | --- | --- |
| **What must be verified?** | `test_descriptions/<TYPE>/TD_<TEST_ID>.yaml` | Requirements, named captured messages, checks, inputs, preconditions |
| **How do we trigger it?** | `variations/<TEST_ID>/<VARIATION>.yaml` | Stub actions, requests/responses, test data, scenario steps |
| **What do we run?** | Launch configuration (`launch_config.yaml`) | IUT/lab, selected requirements, `definition_mode: true` |

The TestSuite executes the variation, captures packets, finds the named evidence in the PCAP, prepares check inputs, executes existing validators and produces the normal report. **You still control the test logic. You simply describe it in reusable pieces.**

## Follow these steps, in order

### Step 1 — Read the test requirement

Start with the test description/specification (`TD_*.md`), its sequence diagram and the legacy Python test if migrating. Note: requirement IDs; variation names; stimulus messages; expected messages; exact assertions; what counts as `PASSED`, `FAILED` or `NOT RUN`. Keep exact legacy behavior unless a difference is approved. For `BCF_016`, Variation 2 currently tests **6xx** in legacy Python even though the prose specification mentions **4xx**: report and resolve that discrepancy; never silently change expected behavior.

### Step 2 — Create TD YAML

Copy [`TD_TEMPLATE.yaml`](TD_TEMPLATE.yaml) to `test_descriptions/<TYPE>/TD_<TEST_ID>.yaml` and replace the example names. The TD contains **three top-level fields**: `test_id`, `variations` and `requirements`.

Define each variation's `name`, `ref` (the standalone variation file), and `filtering_options` (named packet queries). Give each relevant packet group a memorable ID such as `osp_to_bcf_invite` or `bcf_to_logger_post`. The ID is **local to the variation** and should be stable.

Under `requirements`, associate requirements with variation names. Add human-readable `checks`. Each check chooses the registered Python validator (`check`), declares available evidence (`evidence`), and supplies exact Python kwargs (`parameters`). Use `precondition` only when a genuine prerequisite exists, not to hide missing expected output.

### Step 3 — Create standalone Variation YAML files

For every `variations[].ref` in TD, create the corresponding file under `variations/<TEST_ID>/`. Use the existing scenario authoring contract: required `name`, `description`, `interfaces`, and `params.messages`. Do not copy the legacy `test_config` envelope or `filtering_options` into a standalone variation. `filtering_options` belong **only in TD** in declarative mode.

A simple execution message looks like:

```yaml
name: "Basic_scenario"
description: "Send an INVITE to the implementation under test"
interfaces:
  - name: "IF_OSP_BCF"
    port_names: []
params:
  messages:
    - action: "send"
      if_name: "IF_OSP_BCF"
      type: "SIP"
      method: "INVITE"
      sipp_scenario:
        scenario_file_path: "file.test_suite/test_files/SIPp_scenarios/EXAMPLE.xml"
        dependencies: []
        kwargs: {}
        save_response_as: "example_response.log"
        save_log_as: "example.log"
      run_in_background: "False"
```

The scenario XML shown above is **an example path**, not a supplied file. Replace it with an existing scenario. When using `receive`, `command` or `manual`, copy a working variation pattern and check the currently supported field contract. Supported action values in the uploaded schema: `receive`, `send`, `command`, `manual`; supported message `type` values: `SIP`, `HTTP`, `HTTPS`. Existing execution `prep_steps` work as before.

### Step 4 — Find an existing check before writing Python

If a suitable check exists, reuse it. Confirm the arguments in `parameters:` exactly match the function signature. If no suitable check exists, add a reusable validator in the appropriate `test_suite/checks/<area>/checks.py` module and explicitly register it. **Mandatory rule: registry key = Python function name = TD `check` value** (case-sensitive, no aliases).

```python
from checks.check_decorator import register_check

@register_check("validate_example_field")
def validate_example_field(actual_value: str, expected_value: str) -> str:
    if actual_value == expected_value:
        return "PASSED"
    return "FAILED -> Example field does not match"
```

Or use `register_check("validate_example_field")(validate_example_field)` after the function definition. Return the verdict string expected by the assessment service, not just a Boolean, unless the Boolean is being calculated in a preparation step and passed to a verdict-producing validator. Registry discovery only scans `checks.py` under the checks tree, and it detects explicitly registered functions.

### Step 5 — Understand `evidence` and `extract`

Think of a named evidence filter as **a saved question to the PCAP**. Example:

```yaml
filtering_options:
  - id: "osp_to_bcf_invite"
    message_type: "stimulus"
    src_interface: "IF_OSP_BCF"
    dst_interface: "IF_BCF_OSP"
    sip_method: "INVITE"
```

A check declares it can read the evidence:

```yaml
evidence: "osp_to_bcf_invite"
parameters:
  test_data:
    $evidence: "osp_to_bcf_invite"
    extract: "first"
```

`evidence` is the dependency declaration; `$evidence` resolves its value. All `$evidence` IDs used by a check (including inside preparation steps) must be declared by that check and defined in its applicable variation.

**Supported `extract` values in the uploaded parameter resolver:**

| Value | Returns | When to use |
| --- | --- | --- |
| `first` | First matching packet, or `None` | Check one message; also default if omitted |
| `packet` | Same as `first` | Explicit single packet |
| `packets` | List of all matching packets | Search/match among messages |
| `count` | Number of matches (integer) | Assert message quantity |
| `exists` | `True`/`False` | Presence tests, preconditions |
| `sip_field` | A PyShark SIP field from the first packet | `field: "status_code"` / `field: "call_id"` |
| `sip_header` | A SIP header value | Requires `header: "Event"` |
| `sip_body` | Parsed SIP body parts | Body/content checks |
| `sip_call_info` | Selected SIP Call-Info value | Requires `purpose: "..."` |
| `geolocation_data` | Geolocation + body object | Validators expecting that bundle |

For `sip_field`, add `field`; for `sip_header`, add `header`; for `sip_call_info`, add `purpose`. Other extract modes must **not** add those keys.

The TD filter itself accepts `id`, `message_type` (`stimulus`, `output`, `other`), `src_interface`, `dst_interface`, `sip_method`, `sip_response_method`, `http_request_method`, `response_status_code`, `header_contains`, `body_contains`, `packet_type`. Only `id` and `message_type` are schema-required per filter. Fill optional selectors when they actually narrow the target. Interface names must exist in LabConfig, and packet-type values must be supported by the runtime.

### Step 6 — Resolve other values without hardcoding

`parameters` can contain ordinary values, lists, dictionaries, and these special bindings:

```yaml
# Named PCAP evidence:
actual_data:
  $evidence: "outgoing_invite"
  extract: "sip_field"
  field: "status_code"

# LabConfig logical interface: FQDN if set, otherwise IP:
expected_host:
  $interface: "IF_BCF_ESRP"

# LabConfig entity certificate/key (current supported fields only):
cert_filepath:
  $entity: "BCF"
  field: "certificate_file"
key_filepath:
  $entity: "BCF"
  field: "certificate_key"
```

`$entity` supports `certificate_file` and `certificate_key`, not arbitrary entity attributes. The entity and values must be configured. Do not put machine-specific certificate paths directly into TD.

### Step 7 — Use `prep_steps` only if raw evidence is not enough

A prep step transforms evidence into the exact input a validator needs. It does **not** decide the verdict. Use it for parsing a body, extracting a field, correlating Call-IDs, creating a list, etc.

```yaml
prep_steps:
  - method_name: "get_first_packet"
    kwargs:
      packets:
        $evidence: "incoming_invite"
        extract: "packets"
    save_result_as: "var.first_packet"
parameters:
  test_data: "var.first_packet"
  error: "FAILED -> Packet missing"
```

Execution is top-to-bottom; each `save_result_as` becomes a `var.*` value for **later steps in that same check**. **Prepared variables do not carry over to another check.** Each check must prepare its own data.

**Where to put new preparation functions:**

- Put reusable, small functions in `test_suite/services/checks_pre_steps/`, e.g. `packet_actions.py`, grouped by responsibility.
- Expose/import them through the current `test_suite/services/prep_services.py` facade, following the existing import chain. The current declarative TestEngine resolves functions using `getattr(prep_services, step.method_name)`.
- Use the same facade for Variation YAML execution `prep_steps` where appropriate, without mixing the two runtimes' responsibilities.
- Reuse existing helpers in `message_services.py` and `json_services.py`; do not copy their logic into new modules.
- If Ruff complains about an intentionally re-exported unused import, put `# noqa: F401` on that import **only**. Do not disable F401 globally.
- Assessment helpers should be read-only and deterministic. Do not send traffic, modify files, or generate random values as part of an assessment check.

**Important distinction:** Variation `prep_steps` prepare data for sending/receiving during test execution; TD check `prep_steps` operate on captured evidence during assessment. They may use the same Python facade but do **not** share `var.*` state.

### Step 8 — Set the right precondition

```yaml
precondition:
  $evidence: "incoming_invite"
  extract: "exists"
precondition_error: "NOT RUN -> No stimulus message found."
```

This means: if there was no stimulus, the check could not properly run. By contrast, if the stimulus exists and an expected output is absent, the verdict should be `FAILED`. Avoid using a missing expected output as a reason for `NOT RUN` unless the specification explicitly makes it a prerequisite.

Also supported: `precondition: true` or `false`, and prepared-result preconditions using `$result: "var.name"` with `operator: exists | not_empty | equals | not_equals` (`value` mandatory for equality operators). **Caution:** `TestEngine` currently treats missing mandatory evidence differently from empty prepared results, and failure-path equivalence is pending tests. For standard stimulus gating, prefer the explicit `$evidence` precondition shown above.

### Step 9 — Use variation-specific checks only when necessary

Put checks shared by a requirement's selected variations under `checks`. Under `variation_specific_checks`, use `include` for extra checks and `exclude` for names of common checks to omit. `exclude` targets the check **display name**, not its registered ID; do not both include and exclude the same check. If `requirements[].variations` is omitted or empty, the requirement applies to **all variations** in that TD.

### Step 10 — Select the test and run it

In the relevant LaunchConfig, enable `definition_mode: true`, select the required requirement(s), and use the same laboratory and reporting settings as conventional mode. The exact complete LaunchConfig shape is controlled by the repository's current config schema; **do not assume the example TD is itself a launch config**. Confirm the referenced scenario files exist and LabConfig contains all interfaces/entity paths.

Run a configuration preflight, then one variation at a time. The pipeline remains: Variation execution → PCAP capture → named evidence → `TestEngine` → existing `TestAssessmentService`/verdict aggregator → normal report. The legacy mode stays available for comparison.

### Step 11 — Validate before calling it migrated

Use the checklist in this order:

- [ ] TD YAML parses and passes `TEST_DESCRIPTION_SCHEMA` and `TestDescription.validate()`.
- [ ] Every variation file exists, loads under `VARIATION_DEFINITION_SCHEMA`, and has the exact TD variation name.
- [ ] Every check ID appears in `CheckRegistry.list_available()` and equals the actual function name.
- [ ] Every `evidence` ID is defined in the applicable variation; interfaces exist in LabConfig.
- [ ] Every prep function is exposed by `prep_services` and accepts the given kwargs.
- [ ] `var.*` values are produced before use, within the same check.
- [ ] Check parameters match the Python signature and return a valid verdict.
- [ ] Missing stimulus, missing expected output, malformed input, and valid input are tested separately.
- [ ] Legacy and declarative verdicts are compared against the **same PCAP**.
- [ ] Report requirement/check/variation mapping and aggregation are unchanged.

**If you're migrating `BCF_016` now:** M4.1 has an assessment definition draft; M4.2 still needs the three standalone variation YAML files, launch wiring and execution/parity checks. The four JWS checks should not be called lab-verified until those checks pass.

## Common mistakes and quick fixes

| Symptom | First thing to check |
| --- | --- |
| Unknown check | `check` name differs from registered Python function; module not discovered |
| Unknown prep method | Function not imported/exposed in `prep_services.py` |
| Unknown evidence | `$evidence` ID missing from check's `evidence` or TD `filtering_options` |
| Unknown preparation result | `var.*` typo or used before the step that sets it; different check scope |
| Incorrect kwargs | `parameters` or `prep_steps.kwargs` keys do not match Python function parameters |
| Wrong message matched | Logical source/destination, protocol selector or correlation is too broad |
| `NOT RUN` rather than `FAILED` | Check prerequisite versus expected-output semantics; preparation exception |
| Certificate binding error | Entity name or `certificate_file`/`certificate_key` absent from LabConfig |
| Variation cannot load | `ref` path missing, standalone schema invalid or `name` differs |

## Why this approach is worth learning

For a new test, most work becomes **describing the scenario and selecting existing checks**, rather than implementing PCAP filters, check assembly and report mapping all over again. One validator or preparation helper can serve many requirements. Tests also become more reviewable: an engineer can read the YAML and see exactly which messages and rules matter. **The framework is not replacing protocol expertise; it is moving repeated plumbing out of each test.**

For deeper implementation details, see `Definitive_Flow.md` and `architecture.md`. Use `TD_BCF_016.yaml` as an evolving real-world example, but remember its M4.2 parity validation is still pending.
