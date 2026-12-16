# Test Description: TD_PS_019

## Overview

### Summary
InvokePolicyAction members validation.

### Description
Verify that the Policy Store validates the members of `InvokePolicyAction` when storing or updating a Route Policy.

### References
- Requirements: RQ_PS_009
- Test Case: TC_PS_019

### Requirements
IXIT config file for Policy Store

### HTTP transport types
Test can be performed with 2 different HTTP transport types. Steps describing actions for specific one are marked as following:
- (TLS) - used by default inside ESInet on production environment
- (TCP) - used if default TLS is not possible


## Configuration
### Implementation Under Test Interface Connections
* Policy Store (PS)
  * IF_PS_ESRP - connected to Test System ESRP IF_ESRP_PS
* Test System ESRP
  * IF_ESRP_PS - connected to Policy Store IF_PS_ESRP

### Interface Modes
* Policy Store (PS)
  * IF_PS_ESRP - Active
* Test System ESRP
  * IF_ESRP_PS - Active

### Connectivity Diagram

<!--
https://mermaid.live/edit#pako:eNpdktGK2zAQRX9FzLMcbMWNHVEKpd3QQAtm3adGJajy2BErS0GS23VD_r3IabZ09TZzL2dGl7mAch0ChyzLhFXO9nrgwhISTzgiJ530T6k0zj1xoowMQavU6J2NOzlqM3Mi4L3X0lDyCc1PjFpJSoK0IQvodS9A2IXeG_dLnaSP5PNjQhASph-Dl-cTeWgfm4OArxgiaecQcVxaAr7fjOntd8VBwH53TMqxaV9EtN0rXNMeBDTOaDWTNjqPr0DsBmra439TXkD7XUHeZtm7ZBUWKAxed8Cjn5DCiH6UqYRLcgtYohKQcvDYTc9ZCi1Tzjif_n4FCmdpvzk33hHeTcMJeC9NQArTuZMRP2o5ePnPgrZD_8FNNgLPFwLwCzwDL_NVXRXrPN9Wm5yV24rCDLxg61XJWF1vSlYXFauqK4Xfy8x8VdcbxtbbqqjLdVVs31CQU3TtbNV9HHY6Ov_ldgvLSdz3eliUv8te_wCVbq3G
-->

![TD_PS_019 Connectivity Diagram](../_assets/PS/TD_PS_019_Connectivity_Diagram.png)

## Pre-Test Conditions
### Test System ESRP
* Interfaces are connected to network
* Interfaces have configured IP addresses
* ng911 repository cloned to local storage
* A valid PCA-signed Test System certificate and matching private key (test_system.crt, test_system.key), together with the PCA CA certificate (PCA.crt), are available in the working directory used to run curl

### Policy Store (PS)
* Interfaces are connected to network
* Interfaces have configured IP addresses
* Default configuration is loaded
* IUT is initialized with steps from IXIT config file
* Device is in normal operating state

## Test Sequence

### Test Preamble
#### Test System ESRP
* Install Wireshark[^1]
* (TLS v1.2) Configure Wireshark to decode HTTP over TLS, use test system and PS certificate keys [^2]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode HTTP over TLS [^3]
* Using Wireshark on 'Test System ESRP' start packet tracing on IF_ESRP_PS interface - run following filter:
   * (TLS)
     > ip.addr == IF_ESRP_PS_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_ESRP_PS_IP_ADDRESS and http
* Make temporary working copies of `Policy_object_OriginationRoutePolicy_InvokePolicyAction.json`, named e.g. `policy1.json` and `policy2.json`.
* Edit both policy files `policy1.json` and `policy2.json`:
  * change `POLICY_QUEUE_NAME` to e.g. `sip:queue1@ng911.test`
  * change `POLICY_OWNER` to e.g. `agency.test.example`
* (optional) If `policyExpirationTime` is present, make sure it is set to a time in the future.
* (Variations 2-34) Edit JSON members and values within `policy2.json` depending on the current variation (check Variations section)

* Generate a temporary signed JWS file `jws1.json` from `policy1.json`, example command:
  ```
  python3 -m main generate_jws policy1.json --cert test_system.crt --key test_system.key --output_file jws1.json
  ```
* (Variations 18-34) Store the initial policy. Send HTTP POST to /Policies entrypoint of Policy Store and make sure that Policy Store responded with HTTP 201 Policy Successfully Created:

   - (TLSv1.2):

   `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.2 -X POST https://IF_PS_ESRP:PORT/Policies -H "Content-Type: application/json" -d @jws1.json`
    
   - (TLSv1.3):

   `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.3 -X POST https://IF_PS_ESRP:PORT/Policies -H "Content-Type: application/json" -d @jws1.json`
    
   - (TCP):

   `curl -X POST http://IF_PS_ESRP:PORT/Policies -H "Content-Type: application/json" -d @jws1.json`
* Generate a temporary signed JWS file `jws2.json` from `policy2.json` (for variations containing duplicated JSON member use additional param `--raw_payload`), example command:
  ```
  python3 -m main generate_jws policy2.json --cert test_system.crt --key test_system.key --raw_payload --output_file jws2.json
  ```

### Test Body

#### Variations
1. HTTP POST with a correct `InvokePolicyAction` with `policyType` set to `OriginationRoutePolicy`. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OriginationRoutePolicy"
        }
      ]
```
 
2. HTTP POST with a correct `InvokePolicyAction` with `policyType` set to `NormalNextHopRoutePolicy`. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "NormalNextHopRoutePolicy"
        }
      ]
```
 
3. HTTP POST with a correct `InvokePolicyAction` with `policyType` set to `OtherRoutePolicy`. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyId": "common-policy-1",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
```
 
4. HTTP POST with `InvokePolicyAction` missing `policyType`. Remove `policyType`; use:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction"
        }
      ]
```
 
5. HTTP POST with `InvokePolicyAction` containing `policyType` with integer value. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": 1
        }
      ]
```
 
6. HTTP POST with `policyType` set to a Policy Types Registry value outside the permitted subset. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "DequeueExpirationTime"
        }
      ]
```
 
7. HTTP POST with `InvokePolicyAction` containing duplicated `policyType` member. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyType": "OtherRoutePolicy",
          "policyId": "common-policy-1",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
```
 
8. HTTP POST with `policyType` set to `OtherRoutePolicy` and missing `policyId`. Remove `policyId`; use:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
```
 
9. HTTP POST with `policyType` set to `OriginationRoutePolicy` and containing `policyId`. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OriginationRoutePolicy",
          "policyId": "common-policy-1"
        }
      ]
```
 
10. HTTP POST with `policyType` set to `NormalNextHopRoutePolicy` and containing `policyId`. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "NormalNextHopRoutePolicy",
          "policyId": "common-policy-1"
        }
      ]
```
 
11. HTTP POST with `policyType` set to `OtherRoutePolicy` and duplicated `policyId` member. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyId": "common-policy-1",
          "policyId": "common-policy-1",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
```
 
12. HTTP POST with `policyType` set to `OtherRoutePolicy` and missing `policyQueueName`. Remove `policyQueueName`; use:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyId": "common-policy-1"
        }
      ]
```
 
13. HTTP POST with `policyType` set to `OtherRoutePolicy` and `policyQueueName` that is not a URI. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyId": "common-policy-1",
          "policyQueueName": "test"
        }
      ]
```
 
14. HTTP POST with `policyType` set to `OtherRoutePolicy` and duplicated `policyQueueName` member. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyId": "common-policy-1",
          "policyQueueName": "sip:common@esrp.test.example",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
```
 
15. HTTP POST with `policyType` set to `OriginationRoutePolicy` and containing `policyQueueName`. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OriginationRoutePolicy",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
```
 
16. HTTP POST with `policyType` set to `NormalNextHopRoutePolicy` and containing `policyQueueName`. Use values:
```
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "NormalNextHopRoutePolicy",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
```
 
17. HTTP POST with two rules; the `InvokePolicyAction` of the first rule is correct, the `InvokePolicyAction` of the second rule has `policyType` set to `OtherRoutePolicy` and has missing `policyId`. The second rule has a unique `id`. Use values:
```
  "policyRules": [
    {
      "description": "Correct rule 1",
      "id": "R01",
      "priority": 0,
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OriginationRoutePolicy"
        }
      ]
    },
    {
      "description": "Incorrect rule",
      "id": "R02",
      "priority": 1,
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
    }
  ]
```
 
18. HTTP PUT with a correct `InvokePolicyAction` with `policyType` set to `OriginationRoutePolicy` and an updated rule description. Use values:
```
  "policyRules": [
    {
      "description": "Updated invoke policy routing rule set",
      "id": "R01",
      "priority": 0,
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OriginationRoutePolicy"
        }
      ]
    }
  ]
```
 
19. HTTP PUT with a correct `InvokePolicyAction` with `policyType` set to `NormalNextHopRoutePolicy`and an updated rule description. Use values:
```
  "policyRules": [
    {
      "description": "Updated invoke policy routing rule set",
      "id": "R01",
      "priority": 0,
      "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "NormalNextHopRoutePolicy"
        }
      ]
    }
  ]
```

20. HTTP PUT with a correct `InvokePolicyAction` with `policyType` set to `OtherRoutePolicy`and an updated rule description. Use values:
```
  "policyRules": [
    {
      "description": "Updated invoke policy routing rule set",
      "id": "R01",
      "priority": 0,
        "actions": [
        {
          "actionType": "InvokePolicyAction",
          "policyType": "OtherRoutePolicy",
          "policyId": "common-policy-1",
          "policyQueueName": "sip:common@esrp.test.example"
        }
      ]
    }
  ]
```

21. HTTP PUT with `InvokePolicyAction` missing `policyType`. Use values from Variation 4.
22. HTTP PUT with `InvokePolicyAction` containing `policyType` with integer value. Use values from Variation 5.
23. HTTP PUT with `policyType` set to a Policy Types Registry value outside the permitted subset. Use values from Variation 6.
24. HTTP PUT with `InvokePolicyAction` containing duplicated `policyType` member. Use values from Variation 7.
25. HTTP PUT with `policyType` set to `OtherRoutePolicy` and missing `policyId`. Use values from Variation 8.
26. HTTP PUT with `policyType` set to `OriginationRoutePolicy` and containing `policyId`. Use values from Variation 9.
27. HTTP PUT with `policyType` set to `NormalNextHopRoutePolicy` and containing `policyId`. Use values from Variation 10.
28. HTTP PUT with `policyType` set to `OtherRoutePolicy` and two `policyId` members. Use values from Variation 11.
29. HTTP PUT with `policyType` set to `OtherRoutePolicy` and missing `policyQueueName`. Use values from Variation 12.
30. HTTP PUT with `policyType` set to `OtherRoutePolicy` and `policyQueueName` that is not a URI. Use values from Variation 13.
31. HTTP PUT with `policyType` set to `OtherRoutePolicy` and two `policyQueueName` members. Use values from Variation 14.
32. HTTP PUT with `policyType` set to `OriginationRoutePolicy` and containing `policyQueueName`. Use values from Variation 15.
33. HTTP PUT with `policyType` set to `NormalNextHopRoutePolicy` and containing `policyQueueName`. Use values from Variation 16.
34. HTTP PUT with two rules; the `InvokePolicyAction` of the first rule is correct, the `InvokePolicyAction` of the second rule has `policyType` set to `OtherRoutePolicy` and is missing `policyId`. Use values from Variation 17.

#### Stimulus

Send HTTP request to /Policies entrypoint of Policy Store. Use appropriate method, request parameters and generated file depending on variation:
* (Variation 1) {METHOD} = "POST", {FILE} = "@jws1.json", {REQUEST_PARAMS} = ""
* (Variations 2–17) {METHOD} = "POST", {FILE} = "@jws2.json", {REQUEST_PARAMS} = ""
* (Variations 18–34) {METHOD} = "PUT", {FILE} = "@jws2.json", {REQUEST_PARAMS} = "?policyOwner={POLICY_OWNER}&policyType=OriginationRoutePolicy&policyQueueName={POLICY_QUEUE_NAME}"
     For PUT, URL-encode the identity of the policy created by the successful POST, using the same `policyOwner`, `policyType` and `policyQueueName` in both requests.


   - (TLSv1.2):

   `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.2 -X {METHOD} "https://IF_PS_ESRP:PORT/Policies{REQUEST_PARAMS}" -H "Content-Type: application/json" -d {FILE}`
    
   - (TLSv1.3):

   `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.3 -X {METHOD} "https://IF_PS_ESRP:PORT/Policies{REQUEST_PARAMS}" -H "Content-Type: application/json" -d {FILE}`
    
   - (TCP):

   `curl -X {METHOD} "http://IF_PS_ESRP:PORT/Policies{REQUEST_PARAMS}" -H "Content-Type: application/json" -d {FILE}`


#### Response
* (Variations 1–3) Policy Store responds with HTTP `201` Policy Successfully Created.
* (Variations 4–7) Policy Store rejects the invalid POST `InvokePolicyAction` with HTTP `437` Bad Policy Structure or `451` Unknown Or Bad Policy Type.
* (Variations 8–17) Policy Store rejects the invalid POST `InvokePolicyAction` with HTTP `437` Bad Policy Structure.
* (Variations 18-20) After the valid POST returns HTTP `201`, Policy Store responds to the PUT with HTTP `200` Policy Successfully Updated.
* (Variations 21-24) After the valid POST returns HTTP `201`, Policy Store rejects the invalid PUT `InvokePolicyAction` with HTTP `437` Bad Policy Structure or `451` Unknown Or Bad Policy Type.
* (Variations 25-34) After the valid POST returns HTTP `201`, Policy Store rejects the invalid PUT `InvokePolicyAction` with HTTP `437` Bad Policy Structure.

VERDICT:
* NOT RUN - (Variation 18-34) If storing of initial Policy has failed (error response for the initial HTTP POST)
* PASSED - if Policy Store responded as expected
* FAILED - any other cases

### Test Postamble
#### Test System ESRP
* remove created policies by sending HTTP DELETE to the Policy Store:
  - (TLSv1.2):

    `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.2 -X DELETE "https://IF_PS_ESRP_IP_ADDRESS:PORT/Policies?policyOwner={POLICY_OWNER}&policyType=OriginationRoutePolicy&policyQueueName={POLICY_QUEUE_NAME}"`

  - (TLSv1.3):

    `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.3 -X DELETE "https://IF_PS_ESRP_IP_ADDRESS:PORT/Policies?policyOwner={POLICY_OWNER}&policyType=OriginationRoutePolicy&policyQueueName={POLICY_QUEUE_NAME}"`

  - (TCP):

    `curl -X DELETE "http://IF_PS_ESRP_IP_ADDRESS:PORT/Policies?policyOwner={POLICY_OWNER}&policyType=OriginationRoutePolicy&policyQueueName={POLICY_QUEUE_NAME}"`
  
* stop Wireshark (if still running)
* archive all logs generated
* disconnect interfaces from IUT
* (TLS) remove certificates

#### Policy Store
* disconnect interfaces from Test System ESRP
* reconnect interfaces back to default

## Post-Test Conditions
### Test System ESRP
* Test tools stopped
* interfaces disconnected from IUT

### Policy Store
* device connected back to default
* device in normal operating state
* No test-created policies remain in the Policy Store

## Sequence Diagram

<!--
https://mermaid.live/edit#pako:eNrtVl1v2jAU_SuWH6ZNixn5AEK0MqGOqq1WSBtYtSlS5TkXajWxme3QMsR_n5wAQlon0arqUx_jc-65xzlOrleYyQxwhAkhqWBSTPksSgVC5hYKiFBG1Z19zKW8ixDLqdac2YWCKyVVnxmpdISmNNeQikpEw-8SBIOvnM4ULSwZoTlVhjM-p8KgQXIVI6rRGLRByVIbKKq1f5lxYnmxzDlbosRIBamoWUNpAMkFqKrSiZMIfaeKU8Ol0Mglfk2zIOn1LHw6HscoHiVj9KkS5KDRR3R-naDzZDRE7--5uUVMKgXMoDOxkHdQN-4zK_qhFowT0utZ1Y2g13R3_krGQOtpmedLdKyAGsgOsxuQzvPscvFkw4HfQVKhoOUe5i0k7quaOzDgkHjNA20taM6zPXOsigbNKzvPjfXRzpO9xl9q_dG9AHW0ikffzo5_3Iyuh4Or9bvPv1SvhsfLORyNFJ9xUe3sSpZm86L2WJcllDCkBeyELieDyeBm2L8YrC3tJc5x89ENT-bZ4efYc4kXvKXy31Re4XP1WsR_i-ClI0gFdvBM8QxH1aRzcAGqoPYZr2xViqt5meIIpVhBVj4QOzkJk7lUKXZqjh2iNWU7SLfIVApzQgueL2u8rzjNHXQK-QIMZ9RBmgpNNCg-3RVtB60tWdXeU7w_ly1Q-92i1K6fPL2ZrRXSwDNLC9Cazp5YbYvXqVhjB8-p-CllgSOjSnCwkuXsdhdFWf2iNreNHQVEBupYlsLgyA_bYSWCoxV-wJHntxstr-N2ukGr0wy6YeDgJY6IF3oNz_V9v93yQj9orR38p2rrNiy7HTa7vtvsun6z62BaGpksBdt2hIwbqS7q21R1qdpaG1TIxu_6L629Cc8
-->

![TD_PS_019 Sequence Diagram](../_assets/PS/TD_PS_019_Sequence_Diagram.png)

## Comments

Version:  010.3f.5.0.4

Date:     20261209

## Footnotes
[^1]: Wireshark - tool for packet tracing and analysis. Official website: https://www.wireshark.org/download.html

[^2]: Wireshark configuration to decrypt TLS packets: https://www.zoiper.com/en/support/home/article/162/How%20to%20decode%20SIP%20over%20TLS%20with%20Wireshark%20and%20Decrypting%20SDES%20Protected%20SRTP%20Stream

[^3]: TLS v1.3 session keys logging + Wireshark configuration to decrypt traffic: https://my.f5.com/manage/s/article/K50557518
