
# Declarative Test Flow

> **NG911 TestSuite · Engineer's guide**  
> **Status:** MVP Implemented · **Updated:** November 2026  
> **Goal:** Define *what to test* in YAML. Let the existing TestSuite handle *how to run, evaluate, and report it*.

**Start here:** [Engineer step-by-step guide](Declarative_Engineer_Quick_Start.md) · [Commented TD template](TD_TEMPLATE.yaml) · [Quick start](#quick-start) · [One diagram](#the-entire-approach-in-one-diagram) · [Build a check](#build-a-check-from-start-to-finish) · [Troubleshooting](#troubleshooting)

---

## 1. The idea in 30 seconds

In the conventional approach, engineers write test-specific Python services to **collect packets, extract values, call validators, and assemble checks**. Declarative mode adds a way to configure **named evidence and reusable checks in a Test Description (`TD_*.yaml`)** instead. RunConfig preparation also uses the Test Description and referenced Variation YAML files rather than the conventional TestConfig. Variation execution, assessment, and reporting remain part of the established TestSuite.

| Question | Where you answer it |
| --- | --- |
| **Which test do I run?** | `launch_config.yaml` |
| **What does the scenario do?** | `variations/<TEST_ID>/*.yaml` |
| **What evidence proves behavior?** | `test_descriptions/<TYPE>/TD_<TEST_ID>.yaml` → `filtering_options` |
| **How is that evidence judged?** | Same `TD_*.yaml` → `requirements[].checks[]` |
| **What validation algorithms are available?** | Registered validators in `test_suite/checks/` |
| **Who maps executed checks to report requirements?** | Existing `ReportService` using `REQUIREMENTS_SCHEMA` |
| **Who produces the final verdict/report?** | Existing assessment, oracle, and reporting services |

**Key principle:** A *variation* describes execution; a *Test Description* describes declarative assessment. Do not put executable scenario steps into checks, or Python validator logic into YAML. **Conventional behavior is the migration compatibility reference.** The Test Description determines which checks the declarative engine constructs; `ReportService` independently applies the established requirement-to-check report mapping. Declarative mode must not redefine that mapping or the report hierarchy.

## 2. The entire approach in one diagram

```mermaid
flowchart TD
    A["LaunchConfig<br/>Choose requirements + definition_mode"]
    B["LabConfig<br/>Hosts, interfaces, ports, certificates"]
    C["Variation YAML<br/>The messages and actions to run"]
    D["Test Description YAML<br/>Named evidence + checks + preconditions"]
    P["ConfigService / RunConfigService<br/>Build RunConfig from TD + Variation"]
    E["Existing TestSuite execution<br/>Run scenario and capture traffic"]
    F["Declarative TestEngine<br/>Resolve evidence and construct checks"]
    G["Existing TestAssessmentService / TestOracle"]
    R["Existing ReportService<br/>REQUIREMENTS_SCHEMA mapping + aggregation"]
    H["Canonical report_data + artifacts"]

    A --> P
    C --> P
    D --> P
    B --> P
    P --> E
    E -->|"Captured packets"| F
    D --> F
    B -->|"Interface bindings"| F
    F --> G --> R --> H
```

**Nothing changes in how the laboratory is orchestrated.** For interoperability tests, TSH still coordinates the existing PSH/FSH capture and forwarding setup. Declarative mode changes **test authoring and check assembly**, not the on-wire behavior.

### The two authoring paths

```mermaid
flowchart TD
    L["LaunchConfig"] --> M{"definition_mode?"}
    M -->|false| C["Conventional<br/>TestConfig to RunConfig"]
    M -->|true| D["Declarative<br/>TD + Variation YAML to RunConfig"]
    C --> E["Existing variation execution + capture"]
    D --> E
    E --> P["Conventional Python test services"]
    E --> T["Declarative TestEngine + validators"]
    P --> K["TestCheck"]
    T --> K
    K --> A["Existing TestAssessmentService / TestOracle"]
    A --> R["Existing ReportService"]
    R --> O["Canonical RQ / Check / Variation report"]
```

The diagram shows two **authoring and preparation paths**, not two reporting architectures. In an actual run, the configured mode selects the corresponding check-construction path. Both produce ordinary `TestCheck` instances and converge on the same assessment and reporting contracts. Existing conventional tests remain supported.

---

## 3. Quick start

**To run the already-migrated `INTEROP_001` test, you do not need to write Python.**

### Step A — Choose declarative mode

Open your existing complete LaunchConfig (for example `templates/artem_env/interop/dec/launch_config.yaml`). In the relevant item under `launch_config.tests`, set:

```yaml
definition_mode: true
requirements:
  - "RQ_INTEROP_125"
```

This is a **fragment** of one test entry, not a complete launch file. Keep its existing `iut`, `lab_config`, global configuration, network setup, and reporting settings. `definition_mode: false` or the legacy configuration path continues using legacy test definitions.

For a complete interoperability campaign, you may select `"RQ_INTEROP_*"`; that expands the configured requirements for this IUT. A requirement with no checks directly declared in the TD is **not automatically NOT RUN** in the report. The existing `ReportService` applies the canonical mapping; only the resulting associated check verdicts determine the requirement verdict.

### Step B — Confirm the two source files

```text
test_descriptions/INTEROP/TD_INTEROP_001.yaml      ← evidence + assessment
variations/INTEROP_001/INTEROP_2.4_VAR_11.yaml   ← executable scenario
```

The Test Description explicitly references the variation by project-root-relative path. The variation name must match the name declared in its file.

### Step C — Run from the repository root

```bash
sudo ../io/bin/python3 -m main run \
  --launch ./templates/artem_env/interop/dec/launch_config.yaml
```

The command above matches the established laboratory environment. On another machine, use the interpreter from your own installed environment (for example `.venv/bin/python3`) and the correct launch path.

### Step D — Review the report

Find the report in the configured output folder. Inspect **individual checks and their reasons**, not only the overall requirement verdict. In particular, distinguish:

- **FAILED:** a check ran and evidence/behavior did not meet its criterion.
- **NOT RUN (precondition):** a named prerequisite did not occur; evaluation was not applicable.
- **NOT RUN (report requirement):** no applicable check results remain after canonical mapping, or the associated check verdicts aggregate to `NOT RUN`.

---

## 4. Files and ownership

```text
ng911-exp/
├── templates/.../
│   ├── launch_config.yaml          # Which requirements, mode, lab and report?
│   └── lab_config*.yaml            # Where are the entities and interfaces?
├── test_descriptions/
│   └── INTEROP/
│       └── TD_INTEROP_001.yaml     # What evidence and checks do we need?
├── variations/
│   └── INTEROP_001/
│       └── INTEROP_2.4_VAR_11.yaml # How is the scenario performed?
└── test_suite/
    ├── checks/                     # Reusable validators (Python)
    └── services/
        ├── config/                 # Load and strictly validate definitions
        │   └── schemas/
        │       └── requirements_schema.py # Canonical report associations
        └── test_services/          # Resolve evidence, bind parameters, assemble checks
```

| Modify this | When you want to... |
| --- | --- |
| **LaunchConfig** | Select requirements, toggle `definition_mode`, choose lab/report options |
| **LabConfig** | Change lab entities, addresses, interfaces, or transport settings |
| **Variation YAML** | Change sent/received messages, scenario actions, or their ordering |
| **Test Description YAML** | Add an evidence filter, define a check for execution under a TD requirement, or declare a prerequisite |
| **REQUIREMENTS_SCHEMA** | Maintain the established requirement-to-check associations used by the final report; preserve conventional semantics |
| **Validator Python** | Implement a **new validation algorithm** unavailable in the registry |

**Most new tests should require a new or updated Test Description, not another bespoke Python test service.**

---

## 5. Build a check from start to finish

The three building blocks for declarative check construction are **evidence → validator → check definition**. A check is declared under a requirement in the TD; final report associations are determined later by the existing `ReportService`. An optional **precondition** controls whether the validator should run.

```mermaid
flowchart LR
    P["PCAP"] --> E["Evidence filter<br/>bcf_to_osp_200_ok"]
    P --> F["Evidence filter<br/>osp_to_bcf_ack"]
    E --> PRE{"Prerequisite exists?"}
    PRE -->|No| N["NOT RUN"]
    PRE -->|Yes| V["Validator<br/>registered check"]
    F --> V
    V --> C["Check verdict for this variation"]
    C --> R["Existing ReportService maps result to requirements"]
```

### 5.1 Name the evidence

Evidence is a *filtered selection of captured packets*, identified by a stable ID. Define it inside the appropriate variation reference's `filtering_options` in `TD_INTEROP_001.yaml`:

```yaml
variations:
  - name: "INTEROP_2.4_VAR_11_The_Request-URI_is_a_SIP_URI_with_a_911_telephone_number."
    ref: "variations/INTEROP_001/INTEROP_2.4_VAR_11.yaml"
    filtering_options:
      - id: "bcf_to_osp_200_ok"
        message_type: "output"
        src_interface: "IF_BCF_OSP"
        dst_interface: "IF_OSP_BCF"
        sip_response_method: "INVITE"
        response_status_code: "200"

      - id: "osp_to_bcf_ack"
        message_type: "stimulus"
        src_interface: "IF_OSP_BCF"
        dst_interface: "IF_BCF_OSP"
        sip_method: "ACK"
```

These are **real filter shapes from `INTEROP_001`**. The source/destination names refer to logical interfaces in LabConfig; the evidence service resolves them against captured traffic. Do not assume a packet's physical proxy interface is the logical SIP endpoint.

Common filter selectors include `sip_method`, `sip_response_method` + `response_status_code`, `http_request_method`, `header_contains`, `body_contains`, and `packet_type` (for example `RTP`). Keep each ID unique within its variation.

### 5.2 Attach a validator to a requirement

Later in the **same Test Description**, define the check under its requirement:

```yaml
requirements:
  - name: "RQ_INTEROP_125"
    variations: []
    checks:
      - name: "OSP sends ACK to BCF"
        check: "is_data_present"
        evidence: ["osp_to_bcf_ack", "bcf_to_osp_200_ok"]
        precondition:
          $evidence: "bcf_to_osp_200_ok"
          extract: "exists"
        precondition_error: "NOT RUN -> No BCF to OSP 200 OK found"
        parameters:
          test_data:
            $evidence: "osp_to_bcf_ack"
            extract: "first"
          error: "FAILED -> OSP did not send ACK to BCF"
```

**Read this in plain English:**

1. Look for a BCF → OSP `200 OK` to INVITE.
2. **If absent:** do not evaluate the ACK; return `NOT RUN` with the prerequisite reason.
3. **If present:** take the first OSP → BCF `ACK`, and run the existing registered `is_data_present` validator.
4. Produce the named check verdict for this variation. `TestOracle` retains the result; `ReportService` later associates it with applicable requirements using the established report mapping.

This is an **excerpt**, not a standalone TD containing all requirements or variation details. In the real file, keep all existing definitions and append/edit only what is needed. **`requirements[].checks[]` in a TD controls declarative check construction; it does not replace `REQUIREMENTS_SCHEMA` associations in the final report.** A check executed once may appear under several report requirements.

### 5.3 Understand `$evidence`, `$interface`, and `extract`

`$` marks a **TestSuite binding directive**. It is not special YAML syntax, an environment variable, or a shell operation.

| Syntax | Result |
| --- | --- |
| `$evidence: "some_id"` | Reference a named packet selection |
| `extract: "exists"` | Boolean: any matching packet? |
| `extract: "first"` | First matching packet, or `None` (also the default) |
| `extract: "packet"` | Alias of `first` |
| `extract: "packets"` | All matching packets |
| `extract: "count"` | Number of matching packets |
| `extract: "sip_header"` + `header` | SIP header value from the first match |
| `extract: "sip_field"` + `field` | SIP field value from the first match |
| `extract: "sip_body"` | Body content from the first match |
| `extract: "sip_call_info"` + `purpose` | Matching Call-Info value |
| `extract: "geolocation_data"` | Geolocation header and message-body data |
| `$interface: "IF_BCF_ESRP"` | Interface FQDN (or IP fallback) from LabConfig |
| `$entity: "BCF"` + `field: "certificate_file"` | Configured certificate path for the named entity |
| `$entity: "BCF"` + `field: "certificate_key"` | Configured key path for the named entity |
| `"var.some_value"` | Result from an earlier `prep_step` in **the same check** |

The binding service also supports `extract: "packet"` as an alias for the first packet. Validation parameters may nest these bindings in lists and dictionaries. A check may refer only to declared evidence IDs; invalid bindings should fail validation or check construction rather than silently fabricate evidence.

**`evidence:` versus `$evidence:`**

- `evidence: "osp_to_bcf_ack"` declares which evidence the check depends on.
- `$evidence: "osp_to_bcf_ack"` inside `parameters` or `precondition` **resolves** that evidence into a runtime value.

They serve different purposes and are not interchangeable.

---

## 6. Preconditions and verdicts

```mermaid
flowchart TD
    S["Check definition"] --> P{"Precondition configured?"}
    P -->|No| V["Execute validator"]
    P -->|Yes| C{"Precondition satisfied?"}
    C -->|No| N["NOT RUN<br/>precondition_error"]
    C -->|Yes| V
    V --> R{"Validator result"}
    R -->|Pass| OK["PASSED"]
    R -->|Fail| FAIL["FAILED"]
```

| Situation | Correct result | Why |
| --- | --- | --- |
| Required upstream message missing, **and explicitly named as precondition** | `NOT RUN` | Cannot legitimately assess the dependent behavior |
| Upstream prerequisite exists, but target message is missing | `FAILED` | Check was applicable and failed |
| Prerequisite exists, target validates | `PASSED` | Check was applicable and passed |
| No applicable check results after canonical report mapping | `NOT RUN` | The requirement has no check results to aggregate |

**Do not automatically convert every missing packet into `NOT RUN`.** A missing *prerequisite* is different from a missing *required result*. This distinction is essential to accurate conformance and interoperability reporting.

Preconditions are **optional**, so ordinary checks need no additional YAML. Literal `precondition: true` is supported for compatibility with legacy semantics, but is not a useful dependency test; prefer a meaningful evidence-based prerequisite for new work.

The existing `TestAssessmentService` and `TestOracle` retain check execution and variation-level assessment responsibilities. `ReportService` calculates the **report check verdict from applicable variation verdicts** and the **report requirement verdict from its associated check verdicts** using the conventional aggregation rules. **Do not implement separate declarative verdict or report aggregation.**

---

## 7. What happens after you press Run?

```mermaid
sequenceDiagram
    autonumber
    actor Engineer
    participant Config as ConfigService / RunConfigService
    participant Oracle as TestOracle
    participant Lab as Scenario / TSH-PSH-FSH
    participant Engine as Declarative TestEngine
    participant Evidence as Evidence + parameter services
    participant Assess as TestAssessmentService
    participant Report as ReportService

    Engineer->>Config: run --launch ...
    Config->>Config: Validate TD, references, and selected requirements
    Config->>Oracle: Build RunConfig
    Oracle->>Lab: Execute the selected variation
    Lab-->>Oracle: PCAP, logs, available artifacts
    Oracle->>Engine: Assess variation in declarative mode
    Engine->>Evidence: Resolve named evidence IDs
    Evidence-->>Engine: Packets and bound values
    Engine->>Engine: Resolve preconditions + registered validators
    Engine->>Assess: Constructed TestCheck objects
    Assess-->>Oracle: Check verdicts / reasons
    Oracle->>Report: Variation-level check results
    Report->>Report: Enumerate canonical check names
    Report->>Report: Apply REQUIREMENTS_SCHEMA mapping
    Report->>Report: Group results by check and variation
    Report->>Report: Aggregate check and requirement verdicts
    Report-->>Engineer: Canonical report_data + artifacts
```

**The boundary is important:** `TD_*.yaml` is validated when preparing the run, but **evidence values are resolved only after traffic is available**. For interoperability, TSH/PSH/FSH still provide their previously defined network behavior; this diagram does not alter their session state machine or cleanup obligations.

### The report transformation

Test execution is **variation-oriented**: each variation produces verdicts for its executed checks. Reporting reverses the viewpoint into **Requirement → Check → Variation**.

```text
Variation → Executed check → Actual verdict
                 |
                 v
           ReportService
                 |
                 v
Requirement → Associated check → Variation result
```

The canonical check list comes from the conventional test module's `get_test_names()` in the current implementation. `ReportService` uses `REQUIREMENTS_SCHEMA` and its `subtests` semantics to associate checks with requirements, then collects variation results and calculates check and requirement verdicts. An empty `subtests` list selects all checks for that requirement in the established implementation. **These are report entries, not repeated check executions.**

The declarative approach must feed compatible variation-level verdicts into this same transformation; it must not construct an alternative report from the TD's `requirements[].checks[]` hierarchy.

---

## 7A. Engineer authoring walkthrough and field reference

**Prefer the short [engineer quick-start](Declarative_Engineer_Quick_Start.md)** when writing a test. Use the [fully commented `TD_TEMPLATE.yaml`](TD_TEMPLATE.yaml) as the starting point. This section explains the exact supported contracts and the boundaries that the examples rely on.

### Step 1 — Create the TD before writing assessment Python

For a new test, create `test_descriptions/<TYPE>/TD_<TEST_ID>.yaml`. The TD contains **exactly three main sections**:

```yaml
# Structure only: replace example values with your test's real identifiers.
test_id: "EXAMPLE_001"
variations:
  - name: "Basic_scenario"
    ref: "variations/EXAMPLE_001/Basic_scenario.yaml"
    filtering_options:
      - id: "incoming_invite"
        message_type: "stimulus"
        src_interface: "IF_OSP_BCF"
        dst_interface: "IF_BCF_OSP"
        sip_method: "INVITE"
requirements:
  - name: "RQ_EXAMPLE_001"
    variations: ["Basic_scenario"]
    checks:
      - name: "Verify INVITE exists"
        check: "is_data_present"
        evidence: "incoming_invite"
        parameters:
          test_data:
            $evidence: "incoming_invite"
            extract: "first"
          error: "FAILED -> INVITE not found"
```

`test_id`, `variations`, and `requirements` are required. `variations[].name` is the scenario name; `ref` points to its standalone file; `filtering_options` names captured packet groups. `requirements[].variations` limits applicability to named variations; **an empty list means all variations**. `requirements[].checks` contains checks common to those variations. `variation_specific_checks[].include` adds checks to a named variation; `exclude` removes common checks **by their human-readable `name`**, not their function ID.

Each check has a report `name`, a registered validator ID in `check`, and an `evidence` ID or list. Optional `parameters` are keyword arguments passed to the validator, `precondition` is a prerequisite, `precondition_error` explains an unsatisfied prerequisite, and `prep_steps` adapt evidence for the validator. **The `parameters` keys must match the validator's Python function signature.**

### Step 2 — Define named evidence with the available selectors

A filter requires `id` (unique within that variation) and `message_type` (`stimulus`, `output`, or `other`). The optional selectors are:

| Field | Meaning |
| --- | --- |
| `src_interface`, `dst_interface` | Logical source/destination interface names from LabConfig |
| `sip_method` | SIP request method, e.g. `INVITE`, `ACK`, `NOTIFY` |
| `sip_response_method` | SIP method to which a response belongs, e.g. `SUBSCRIBE` |
| `http_request_method` | HTTP request method, e.g. `GET` or `POST` |
| `response_status_code` | Expected exact response status, e.g. `200` |
| `header_contains`, `body_contains` | Substring constraints in the captured message |
| `packet_type` | Protocol selector supported by the capture/filter runtime, e.g. `SIP` or `HTTP` |

**`filtering_options` do not send packets.** They search packets already available to the capture service. Use logical interface directions, even when interoperability traffic traverses PSH and FSH.

### Step 3 — Create referenced standalone variations

Put executable scenario definitions at `variations/<TEST_ID>/<VARIATION>.yaml`. Use the existing supported standalone variation schema (`name`, `description`, `interfaces`, `params.messages`). Action values include `send`, `receive`, `command`, and `manual`; message types include `SIP`, `HTTP`, and `HTTPS`. Reuse the known-working SIPp/HTTP scenario definitions and scenario `prep_steps`. A standalone variation **does not contain the legacy `test_config`/`conformance`/`tests` wrapper** and should not contain TD-owned packet `filtering_options`.

### Step 4 — Confirm the validator exists

```python
from checks.check_registry import CheckRegistry
print(CheckRegistry.is_registered("is_data_present"))
print(CheckRegistry.list_available())
```

Validators are auto-discovered only when explicitly registered from modules under `test_suite/checks/**/checks.py`. For a new validator, use `@register_check("validate_example")` on `def validate_example(...):`, or the equivalent post-definition registration. **The registered key, actual function name, and `check:` value must be identical (case-sensitive).** The human-readable `name` may differ. A validator returns the existing assessment verdict string (e.g. `PASSED` or `FAILED -> reason`); a Boolean-producing helper belongs in preparation, not directly in the check registry without a verdict adapter.

### Step 5 — Bind inputs and use preparation only when needed

Evidence bindings (`$evidence`) can return the first packet, all packets, a count, existence, SIP headers/fields/body/Call-Info, or geolocation data. See the table in §5.3. The `sip_field` mode requires `field`; `sip_header` requires `header`; and `sip_call_info` requires `purpose`. `$interface` resolves a LabConfig interface FQDN or fallback IP. `$entity` is currently restricted to `certificate_file` and `certificate_key` for a named LabConfig entity. Unknown bindings should be treated as configuration errors, not silently accepted.

```yaml
prep_steps:
  - method_name: "get_first_packet"
    kwargs:
      packets:
        $evidence: "incoming_invite"
        extract: "packets"
    save_result_as: "var.selected_packet"
parameters:
  test_data: "var.selected_packet"
  error: "FAILED -> Packet missing"
```

Preparation runs **top-to-bottom for each check**, after evidence is available. Its saved `var.*` results are visible to later steps and the validator **only within the same check**. Do not expect values saved in one check to be visible to another check or to an executing variation.

Place new reusable read-only preparation functions in `test_suite/services/checks_pre_steps/` (for example `packet_actions.py`), then expose them through `test_suite/services/prep_services.py`. The current `TestEngine` obtains the callable via `getattr(prep_services, method_name)`. Reuse existing JSON and message helper functions by import rather than copying their implementations. **Variation YAML `prep_steps` are a different facility**: they prepare data and actions for scenario execution, potentially writing temporary files or generating test messages. TD check preparation should not modify laboratory state or network traffic.

### Step 6 — Choose a meaningful precondition

An optional precondition may be `true`/`false`, an evidence existence binding (`$evidence` + `extract: exists`), or a previously prepared `$result` with `operator: exists | not_empty | equals | not_equals` (and `value` for comparisons). Prefer an explicit stimulus precondition when missing stimulus should make a check `NOT RUN`. Do **not** use a missing expected output as a precondition merely to avoid a `FAILED` verdict.

Missing mandatory evidence and preparation exceptions have their own engine paths. Negative-case verdicts must therefore be verified; a valid YAML file is not proof of legacy parity.

### Step 7 — Validate, run and compare

Load the TD and referenced variations using the existing `ConfigService.load_test_description()` entry point (see §9), check that each `check` ID is registered, ensure each preparation method is exposed, and validate parameter signatures and referenced interface/entity names. Then launch through the existing `main run --launch` workflow and inspect check-level reasons. When migrating, compare against the conventional implementation using **identical captured evidence** and verify the canonical requirement/check/variation report mapping separately.

### M4.2 roadmap — RunConfig generation and PCAP-first development

The agreed next development phase is **not yet a verified runtime capability**. It will be carried out in steps:

1. Review `RunConfigService` generation in both modes: conventional LaunchConfig + LabConfig + TestConfig, and declarative LaunchConfig + LabConfig + TD + separate variation files. Preserve the existing `RunConfig` consumer contract and conventional tests.
2. Validate variation reference loading, requirement/variation selection, generated message actions, and schema compatibility for all three `BCF_016` scenarios.
3. Support an explicit **offline PCAP assessment** workflow reusing the same declarative evidence/parameter/check engine, without requiring live scenario traffic. Engineers should be able to develop and iterate against PCAP before switching to online laboratory execution. The precise launch flag/setting and orchestration boundary must be confirmed in M4.2; do not invent one in documentation.
4. Exercise the same test in live-lab mode, then compare individual check results, missing-evidence behavior, and canonical reports with the conventional implementation on the same PCAP.
5. Resolve the current reporting dependency on conventional `get_test_names()` for declarative-only tests without introducing a second reporting algorithm.

The M4.1 `BCF_016` definition already covers JWS and policy checks, including the new `$entity` certificate binding; its M4.2 loading/execution and behavior parity remain pending. **BCF_016 Variation 2:** legacy Python expects **6xx**; prose TD mentions **4xx**. Keep the legacy expectation for migration until the requirement owners resolve the inconsistency.

---

## 8. Migrate an existing Python test

```mermaid
flowchart TD
    A["Existing Python checks"] --> B["List check names, requirements and preconditions"]
    B --> C["Identify collected packets and filters"]
    C --> D["Assign stable evidence IDs in TD YAML"]
    D --> E{"Validator already registered?"}
    E -->|Yes| F["Reference validator ID + bind parameters"]
    E -->|No| G["Implement and register reusable validator"]
    G --> F
    F --> H["Map checks to requirements + preserve preconditions"]
    H --> I["Validate TD + run variation"]
    I --> J["Compare against legacy on the same capture"]
```

**Migration checklist**

- [ ] Preserve the existing scenario: same message sequence, variation, and lab assumptions.
- [ ] Inventory all legacy `TestCheck` names, parameters, error texts, prerequisite expressions, and requirement associations.
- [ ] Define each named evidence filter from actual protocol direction, method/status, and interface pair.
- [ ] Choose an existing registered validator when it already expresses the required behavior.
- [ ] Use `$evidence` / `$interface` to map legacy arguments to runtime values.
- [ ] Encode applicable prerequisites with `precondition` and `precondition_error`.
- [ ] Preserve canonical check names, ordering, and access to variation-level verdicts.
- [ ] Verify final requirement-to-check associations using `REQUIREMENTS_SCHEMA`, independently of TD check placement.
- [ ] Verify the complete RQ → Check → Variation structure and aggregation against conventional output.
- [ ] Validate the TD and referenced variation; run locally/lab as appropriate.
- [ ] Compare the **same PCAP** under both implementations before claiming semantic parity.

**When must you write Python?** If an existing validator cannot perform the assertion, add a reusable registered validator. If a validator exists but the captured data needs reshaping or correlation, add a small reusable **read-only preparation helper** under `services/checks_pre_steps/` and expose it through `prep_services.py`. Do not recreate per-test imperative assessment services for either case.

### `INTEROP_001` — migration reference

The reference TD defines **83 requirements, 30 evidence filters, 70 checks, and 28 explicit preconditions**. Its 70 checks are declared under **15 TD requirement entries**. The other TD entries are not automatically `NOT RUN` in the final report: `ReportService` applies conventional requirement associations independently of TD check placement.

The November 11, 2026 laboratory run produced **33 PASSED / 14 FAILED / 23 NOT RUN** among the 70 executed checks and demonstrated prerequisite-driven `NOT RUN` behavior.

**Reporting compatibility was verified on November 17, 2026.** Both conventional and declarative report outputs contained:

- **83 requirements**;
- **70 distinct checks**;
- **4,142 requirement-associated check entries** and **4,142 variation result entries**;
- **19 PASSED / 64 FAILED requirements**;
- **2,780 PASSED / 1,362 FAILED report check entries**.

Requirement associations, check and variation ordering, and every reported verdict matched. The discrepancy was resolved by removing the separate declarative reporting branch and using the established `ReportService` for both approaches. This is the **Interop Phase 2 reporting baseline**.

The reports came from separate live runs. Matching report structure and verdicts does **not** establish identical evidence filtering, validator parameters, precondition decisions, or error reasons. Full behavioral parity must still be checked with identical captures.

### Known dependency for declarative-only tests

The current `ReportService` obtains canonical check names from the conventional Python test module's `get_test_names()`. This works for `INTEROP_001` because its conventional module remains available. Before removing that module dependency for new declarative-only tests, provide an equivalent canonical check-name source **without creating a separate report algorithm**. Preserve the existing names, order, `REQUIREMENTS_SCHEMA` mapping, and aggregation behavior.

---

## 9. Validate before the lab

**A. Structural and reference validation** (from repository root, in the project Python environment):

```bash
PYTHONPATH=test_suite python3 - <<'PY'
from services.config.config_service import ConfigService

path = "test_descriptions/INTEROP/TD_INTEROP_001.yaml"
td, _ = ConfigService.load_test_description(
    td_path=path,
    project_root=".",
)

checks = [c for rq in td.requirements for c in rq.checks]
preconditions = [c for c in checks if c.precondition is not None]

print(f"Requirements: {len(td.requirements)}")
print(f"Checks: {len(checks)}")
print(f"Preconditions: {len(preconditions)}")
PY
```

This loads the TD and its referenced Variation YAML. For the **current `INTEROP_001` reference**, expect **83 / 70 / 28**. These counts are reference-case expectations, not requirements for every new test. Parsing does **not** run the scenario or prove the registered check will pass.

**B. Live execution:** use the normal `main run --launch` command from [Quick start](#quick-start). Confirm the intended `definition_mode`, the selected requirement IDs, and the output folder before starting traffic.

**C. Inspect failures:** separate *configuration errors*, *check construction/errors*, *missing prerequisites*, and *real validator failures*. They have different remedies.

---

## 10. Troubleshooting

| Symptom | First thing to inspect | Typical fix |
| --- | --- | --- |
| `unknown fields ['precondition', 'precondition_error']` | Strict `_CHECK_SCHEMA` in config schemas | Update the schema to accept both optional fields; keep the `CheckDefinition` dataclass aligned |
| Check appears with `precondition=None` | Parsed `CheckDefinition` and deployed `TD_*.yaml` | Verify you deployed the correct YAML, not the reverted version; check the parser path |
| Preconditions exist but dependent checks still `FAILED` | `TestEngine` check construction | Ensure resolved `precondition` and `precondition_error` reach `TestCheck` |
| `unknown evidence` / undeclared binding | `filtering_options` IDs, check `evidence`, and binding `$evidence` | Correct spelling and ensure the referenced ID exists for that variation |
| Missing message despite visible traffic | Logical interface pair, protocol selector, status/method, decryption, capture completeness | Verify filter semantics and decoded PCAP before changing the validator |
| Declarative report has fewer check entries than conventional | ReportService dispatch, canonical check enumeration, `REQUIREMENTS_SCHEMA` | Ensure both modes use the same report algorithm and association rules |
| Declarative-only test cannot enumerate report checks | Conventional module `get_test_names()` dependency | Provide an equivalent canonical check list without duplicating reporting logic |
| Legacy and declarative verdicts differ | PCAP identity, bound values, preconditions, validator arguments, requirement mapping | Replay the **same capture** through both paths before editing the verdict rules |
| URI/location/port is blank | LabConfig and variation `prep_steps` / generated files | Correct environment and scenario data; this is not necessarily a declarative assessment defect |

### Debug in this order

```mermaid
flowchart TD
    A["Wrong report result?"] --> B{"Did TD load?"}
    B -->|No| C["Schema, paths, YAML types"]
    B -->|Yes| D{"Was evidence found?"}
    D -->|No| E["PCAP, interfaces, filters, TLS decoding"]
    D -->|Yes| F{"Was precondition satisfied?"}
    F -->|No| G["Expected NOT RUN"]
    F -->|Yes| H["Inspect bound parameters and validator"]
```

---

## 11. Rules worth remembering

1. **LaunchConfig chooses; Variation YAML executes; Test Description evaluates.**
2. **Evidence IDs are stable names** for observed packet selections, not magic packet generators.
3. **`$evidence` resolves values**; `evidence` declares check dependencies.
4. **A prerequisite is not an expected result.** Missing prerequisite → `NOT RUN`; missing expected result after prerequisite → `FAILED`.
5. **Preserve the conventional `TestCheck` → assessment → `ReportService` pipeline.** Declarative mode adds no alternative verdict or report authority.
6. **Reuse validators before writing Python.** New algorithms belong in the shared registry.
7. **Compare like with like.** Same PCAP, same requirement/check mapping, same expected inputs.
8. **Preserve conventional mode.** Migration is opt-in and must not silently change existing test behavior.
9. **Separate TD check placement from report associations.** `REQUIREMENTS_SCHEMA` remains authoritative for report mapping during migration.
10. **Verify reporting parity.** Names, ordering, associations, variation entries, check verdicts, and requirement verdicts must match the conventional report contract.

---

**Related:** [README.md](README.md) · [Engineer Quick Start](Declarative_Engineer_Quick_Start.md) · [TD Template](TD_TEMPLATE.yaml) · `test_descriptions/INTEROP/TD_INTEROP_001.yaml` · `test_suite/services/config/` · `test_suite/services/test_services/` · `test_suite/checks/` · Architecture KB (`architecture.md`, `adr.md`, `invariants.md`, `lessons_learned.md`)