# Filtering Manual

NG911 TestSuite — Declarative evidence filtering

## 1. Purpose and scope

This manual describes the filtering contract implemented in M1–M3 (December 2026). Use it when authoring Test Description (TD) YAML. It complements `Definitive_Flow.md` (scenario and assessment workflow) rather than replacing it.

Filtering selects captured packets for named evidence. It does not send messages, execute checks, or assign verdicts. Conventional Python tests retain their existing retrieval APIs. Declarative authoring is opt-in (`definition_mode: true`); Conformance and Interoperability are independent execution topologies.

## 2. Where filtering belongs

Declare evidence under `variations[].filtering_options` in TD YAML. Launch configuration selects the test; Variation YAML defines execution; TD YAML defines evidence and checks. A named evidence ID is local to its variation. The examples below are TD fragments, not complete runnable test descriptions; use actual interface names from your LabConfig.

```yaml
variations:
  - name: VAR_001
    ref: VAR_001.yaml
    filtering_options:
      - id: invite
        message_type: stimulus
        src_interface: IF_OSP_BCF
        dst_interface: IF_BCF_OSP
        sip_method: INVITE
      - id: invite_ok
        message_type: response
        src_interface: IF_BCF_OSP
        dst_interface: IF_OSP_BCF
        sip_response_method: INVITE
        response_status_code: "200"
        predicates:
          - field: sip.call_id
            operator: equals
            value:
              $evidence: invite
              extract: sip_field
              field: call_id
```

`src_interface` and `dst_interface` describe logical traffic direction, not proxy IPs. They must form a valid logical reverse-interface pair. `message_type` retains the existing evidence classification; use explicit direction and protocol selectors to specify the desired traffic. PcapCaptureService translates logical I/O filtering to physical capture coordinates as needed.

## 3. Evidence definition reference

| Key | Meaning |
|---|---|
| `id` | Required unique evidence identifier within the variation |
| `message_type` | Required existing evidence classification, e.g. stimulus or response |
| `src_interface`, `dst_interface` | Logical directional interface pair; required for successful directional resolution |
| `packet_type` | SIP, HTTP, RTP or UDP; specify explicitly if no legacy method selector infers SIP/HTTP |
| `sip_method` | SIP request method; excludes responses |
| `sip_response_method` | SIP response CSeq method; excludes requests |
| `http_request_method` | HTTP request method; excludes responses |
| `response_status_code` | Legacy response status selector (quote as string) |
| `header_contains` | Legacy header substring selector |
| `body_contains` | Legacy body substring selector |
| `predicates` | Optional list of generic packet predicates |

Legacy method matching is case-insensitive; generic string comparison is case-sensitive. Header/body substring matching retains legacy semantics. Do not mix SIP and HTTP method selectors, or SIP request and response method selectors in one definition. Explicit packet type must agree with inferred protocol. A legacy request method combined with legacy response status is not a response filter (the status is ignored in the established request-selector behavior); avoid this combination. Select responses separately. Status selectors apply only to SIP/HTTP.

Directional collection and legacy filtering occur before generic predicates. All generic predicates are combined with AND. An omitted or empty predicate list preserves legacy selection. An evidence definition can return zero, one or many packets; no implicit first-match restriction is applied to the result list.

## 4. Supported packet fields

The catalog in `test_suite/services/messages/packet_fields.py` defines supported generic fields and normalized types. Names are exact. Missing or malformed fields return None; an unknown catalog field is invalid configuration.

| Field | Type | Meaning |
|---|---|---|
| `packet.number` | int | Capture frame number |
| `packet.timestamp` | Decimal | Capture epoch timestamp; preserves fractional precision |
| `ip.src`, `ip.dst` | str | Captured IP endpoints, not logical interface addresses |
| `tcp.srcport`, `tcp.dstport` | int | TCP ports |
| `tcp.stream` | int | Dissector TCP stream index, capture-local |
| `udp.srcport`, `udp.dstport` | int | UDP ports |
| `sip.call_id` | str | SIP Call-ID |
| `sip.method` | str | SIP request method |
| `sip.cseq_method` | str | CSeq method |
| `sip.via_branch` | str | Exposed Via branch scalar |
| `sip.from_tag`, `sip.to_tag` | str | Dialog tags |
| `sip.event` | str | Event header scalar |
| `sip.cseq` | int | Numeric CSeq, not full CSeq header |
| `sip.status_code` | int | SIP response status |
| `http.request_method` | str | HTTP request method |
| `http.request_uri` | str | Request target |
| `http.request_full_uri` | str | Full request URI as dissected |
| `http.response_code` | int | HTTP response status |
| `http.request_in` | int | Dissector reference to request frame |
| `http.response_in` | int | Dissector reference to response frame |
| `rtp.ssrc` | int | RTP synchronization source |
| `rtp.seq` | int | RTP sequence number |
| `rtp.timestamp` | int | RTP media timestamp (not capture time) |
| `rtp.p_type` | int | RTP payload type |

Integer normalization supports decimal and hexadecimal representations. Decimal timestamps must be finite. Boolean values are not numeric operands. String values must be nonempty when extracted; missing protocol layers do not create placeholder values. Raw check-parameter extraction is a separate contract and may return different representations.

## 5. Static predicates

```yaml
predicates:
  - field: sip.method
    operator: equals
    value: INVITE
  - field: tcp.dstport
    operator: equals
    value: 5060
```

| Operator | Supported target types | Operand | Dynamic scalar supported |
|---|---|---|---|
| `equals` | str, int, Decimal | scalar | Yes |
| `not_equals` | str, int, Decimal | scalar | Yes |
| `contains` | str | substring | Yes |
| `in` | str, int, Decimal | nonempty list of compatible scalars | No |
| `exists` | str, int, Decimal | Boolean; omitted/null defaults to true | No |
| `matches` | str | Python regular-expression pattern (search) | No |
| `greater_than` | int, Decimal | scalar | Yes |
| `greater_or_equal` | int, Decimal | scalar | Yes |
| `less_than` | int, Decimal | scalar | Yes |
| `less_or_equal` | int, Decimal | scalar | Yes |

Static operand values are normalized to the target type. For precise timestamps use quoted decimal strings to avoid YAML floating-point precision loss. `matches` performs regex search, not full-string matching; use anchors if required. All ordinary comparisons return false when the target field is unavailable, even `not_equals`. `exists: false` is the explicit way to select missing fields.

```yaml
predicates:
  - field: sip.status_code
    operator: in
    value: [180, 183, 200]
  - field: sip.to_tag
    operator: exists
    value: true
```

```yaml
predicates:
  - field: sip.method
    operator: matches
    value: '^(INVITE|ACK)$'
  - field: packet.timestamp
    operator: greater_than
    value: '1796464800.123456789'
```

## 6. Dynamic operands

A predicate value can be a mapping referencing another evidence definition:

```yaml
- field: sip.call_id
  operator: equals
  value:
    $evidence: invite
    extract: sip_field
    field: call_id
    select: earliest
```

| Binding key | Contract |
|---|---|
| `$evidence` | Required nonempty evidence ID in the same variation |
| `extract` | Required `sip_field` or `packet_field` |
| `field` | Required supported extraction field |
| `select` | Optional selector; defaults to `first` |
| `index` | Non-negative integer position when `select: index` |

With `sip_field`, use the unqualified SIP name, e.g. `call_id`. With `packet_field`, use the full catalog identifier, e.g. `sip.call_id` or `packet.number`. Source and destination normalized types must match exactly; cross-field comparisons of compatible types are permitted. Unknown binding keys are rejected. Dynamic `in`, `exists`, and `matches` are unsupported because they require collection/Boolean/regex semantics rather than a captured scalar. Lists containing dynamic references are not supported.

Dependencies may be declared before or after their consumers. Shared and transitive dependencies are allowed; unknown IDs, duplicate IDs and circular references are rejected. A source with no selected packet or extractable value causes the entire dependent evidence to be empty, even for `not_equals`. There is no automatic fallback or partial predicate evaluation.

This contract applies to dynamic predicate operands. Existing check parameter bindings in DeclarativeParameterService retain their own contract; do not assume all predicate options apply to them.

## 7. Packet selection

| Selector | Meaning |
|---|---|
| `first` | First in existing collection order (default) |
| `last` | Last in existing collection order |
| `earliest` | Minimum normalized capture timestamp |
| `latest` | Maximum normalized capture timestamp |
| `index` | Zero-based collection position, requires index |

```yaml
value:
  $evidence: invite_requests
  extract: packet_field
  field: sip.call_id
  select: index
  index: 1
```

Do not confuse collection position with frame number. Chronological selection ignores missing/malformed timestamps; equal timestamps retain the first occurrence. No valid timestamps or an out-of-range index means no selection. Other selectors must not have a non-null index. The selected packet is not replaced if its requested field is missing. Selection never sorts or mutates the original collection. Serialization omits default `select: first` and null index.

## 8. SIP recipes

### 8.1 Correlate a response to a selected INVITE transaction

```yaml
filtering_options:
  - id: invite
    message_type: stimulus
    src_interface: IF_OSP_BCF
    dst_interface: IF_BCF_OSP
    sip_method: INVITE
  - id: response
    message_type: response
    src_interface: IF_BCF_OSP
    dst_interface: IF_OSP_BCF
    sip_response_method: INVITE
    predicates:
      - field: sip.call_id
        operator: equals
        value: {$evidence: invite, extract: sip_field, field: call_id, select: earliest}
      - field: sip.via_branch
        operator: equals
        value: {$evidence: invite, extract: sip_field, field: via_branch, select: earliest}
      - field: sip.cseq
        operator: equals
        value: {$evidence: invite, extract: sip_field, field: cseq, select: earliest}
      - field: sip.status_code
        operator: in
        value: [180, 183, 200]
```

Use the same selector for each field when they must originate from the same packet. Narrow the source evidence to the intended transaction first. These are explicit correlation criteria, not a complete RFC transaction matcher (e.g. Via sent-by and legacy transaction rules are outside this catalog).

### 8.2 Dialog and reverse direction

Call-ID alone cannot distinguish forked dialogs. Match both tags against an evidence definition containing the intended dialog-establishing response. For a request originated by the opposite endpoint, swap the source tag fields:

```yaml
predicates:
  - field: sip.call_id
    operator: equals
    value: {$evidence: established_dialog, extract: sip_field, field: call_id}
  - field: sip.from_tag
    operator: equals
    value: {$evidence: established_dialog, extract: sip_field, field: to_tag}
  - field: sip.to_tag
    operator: equals
    value: {$evidence: established_dialog, extract: sip_field, field: from_tag}
```

For same-originator requests, compare corresponding tags instead. A CANCEL shares the INVITE branch and sequence number but uses a different CSeq method. ACK for a non-2xx final response reuses the INVITE branch; ACK for a 2xx response uses a new branch, so correlate using dialog tags and INVITE CSeq instead. Do not universally require branch equality. Retransmissions remain distinct capture frames.

### 8.3 Temporal bounds

```yaml
predicates:
  - field: packet.timestamp
    operator: greater_than
    value: {$evidence: initial_invite, extract: packet_field, field: packet.timestamp, select: earliest}
  - field: packet.timestamp
    operator: less_than
    value: {$evidence: final_response, extract: packet_field, field: packet.timestamp, select: latest}
```

Both bounds are exclusive; choose inclusive operators if desired. Do not confuse RTP media timestamps with capture timestamps.

## 9. HTTP recipes

### 9.1 Direct frame-reference matching

```yaml
filtering_options:
  - id: log_request
    message_type: stimulus
    src_interface: IF_BCF_LOG
    dst_interface: IF_LOG_BCF
    packet_type: HTTP
    http_request_method: POST
    predicates:
      - field: http.request_uri
        operator: equals
        value: /LogEvents
  - id: log_response
    message_type: response
    src_interface: IF_LOG_BCF
    dst_interface: IF_BCF_LOG
    packet_type: HTTP
    predicates:
      - field: http.request_in
        operator: equals
        value: {$evidence: log_request, extract: packet_field, field: packet.number}
      - field: tcp.stream
        operator: equals
        value: {$evidence: log_request, extract: packet_field, field: tcp.stream}
      - field: http.response_code
        operator: equals
        value: 201
```

The request must be narrowed to the intended transaction, e.g. by port, URI or explicit selection. An alternative, when available, is to compare candidate `packet.number` against the selected request's `http.response_in`. Do not require both directions of reference unless both are known to be available.

**Observed limitation:** In M3's BCF_006 capture, `http.response_in` was unavailable under the current PcapCaptureService configuration. The engine correctly returned empty dependent evidence. `http.request_in`, stream and timestamp correlation passed. The underlying reason for forward-reference absence was not established; no production fallback was introduced.

### 9.2 Explicit heuristic correlation

```yaml
predicates:
  - field: tcp.stream
    operator: equals
    value: {$evidence: log_request, extract: packet_field, field: tcp.stream}
  - field: packet.timestamp
    operator: greater_than
    value: {$evidence: log_request, extract: packet_field, field: packet.timestamp}
  - field: http.response_code
    operator: equals
    value: 201
```

This selects responses on the same connection after the request, not necessarily the corresponding transaction. Persistent connections can contain many transactions. To select the earliest candidate explicitly, define candidate evidence, then match `packet.number` against its earliest selected packet in a separate dependent evidence definition. Never treat temporal proximity as proof of association.

HTTP/2 multiplexing is not covered by this HTTP field contract. Stream indices and frame references are capture-local; separate proxy connections can have different stream identities.

## 10. Missing evidence, verdicts and diagnostics

`resolve()` returns ordered packet lists. Empty results are valid; invalid configuration raises an exception. A missing explicit check prerequisite produces NOT RUN; missing expected evidence after a satisfied prerequisite is evaluated by the existing validator/assessment path. Filtering never independently assigns a verdict.

Enable DEBUG logging through the existing LoggerService configuration to diagnose resolution:

| Marker | Meaning / action |
|---|---|
| `NO_CANDIDATES` | Inspect protocol, logical direction, capture and mapping |
| `NO_LEGACY_MATCHES` | Check method/status/header/body selectors |
| `EMPTY_DEPENDENCY` | Inspect referenced evidence first |
| `SELECTION_UNAVAILABLE` | Check selector, index or capture timestamps |
| `OPERAND_UNAVAILABLE` | Selected source field absent or malformed; inspect dissector output |
| `UNRESOLVED_PREDICATES` | Required dynamic operand unavailable; dependent evidence empty |
| `NO_PREDICATE_MATCHES` | Candidates existed but conjunction did not match |
| `RESOLVED` | Successful resolution, including zero matches |

Example:

```text
[EvidenceResolution][OPERAND_UNAVAILABLE] variation=VAR_REAL_PCAP evidence=response predicate=1 source=request field=http.response_in selector=first index=None
```

The diagnostics include context and counts, not captured operand values. Cached results do not repeat resolution diagnostics. Invalid dependency/configuration errors remain exceptions rather than ordinary missing-value outcomes.

## 11. Verification and maintenance

Use the existing PcapCaptureService and MessageCollectorService; do not build another capture reader just for testing. Run from repository root in the configured environment:

```bash
PYTHONPATH="$PWD:$PWD/test_suite" python -m pytest test_suite/unit_tests/test_filtering/ -v
PYTHONPATH="$PWD:$PWD/test_suite" python -m pytest test_suite/unit_tests/test_filtering/test_real_pcap.py -v
PYTHONPATH="$PWD:$PWD/test_suite" python -m pytest test_suite/unit_tests/ -v
```

M3 uses `test_suite/pcaps/BCF_006/REINVITE_ACK_BCF_006_pass.pcap`. Final reported complete regression: 670 passed, 3 skipped, 1 warning (37.84 s), including 61 real-PCAP cases. Synthetic filtering baseline before M3: 581 passed. Derived filtering total: 642. Quality checks are deferred to final PR jobs. The warning identity was not reconfirmed.

The real-PCAP module verifies representative SIP/HTTP field extraction, operators, selection, dependencies, temporal matching, cache lifecycle and SIP retrieval parity. It does not establish full Interoperability scenario parity, actual RTP/UDP/TLS coverage, HTTP/2 correlation, all multi-value SIP dissector behavior or forward HTTP reference availability. Full scenario execution remains subsequent work (including INTEROP_001 Phase 2). Compare identical capture evidence before claiming conventional/declarative parity.

For architecture decisions and hard guarantees see `adr.md`, `architecture.md`, `invariants.md`, `lessons_learned.md` and `rules.md`.
