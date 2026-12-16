# Test Description: TD_CHFE_024

## Overview
### Summary
ECRF usage for finding right responder

### Description
The test ensures that the CHFE uses ECRF to route calls to the correct responders.

Test checks if CHFE when transferring an emergency call: 
- sends to the ECRF a LoST `findService` query containing correct service and location
- uses SIP URI from `findServiceResponse` in SIP REFER

### References
* Requirements : RQ_CHFE_298
* Test Case    : TC_CHFE_024

### Requirements
IXIT config file for CHFE

### SIP transport types
Test can be performed with 2 different SIP/HTTP transport types. Steps describing actions for specific one are marked as following:
- (TLS transport) - should be used by default
- (TCP transport) - used in lab for testing purposes only if default TLS is not possible

## Configuration
### Implementation Under Test Interface Connections
<!-- Identify each of the FEs that are part of the configuration and how they are connected -->

* Test System ESRP
  * IF_ESRP_CHFE - connected to IF_CHFE_ESRP
* CHFE
  * IF_CHFE_ESRP - connected to IF_ESRP_CHFE
  * IF_CHFE_ECRF-LVF - connected to IF_ECRF-LVF_CHFE
* Test System ECRF-LVF
  * IF_ECRF-LVF_CHFE - connected to IF_CHFE_ECRF-LVF


### Test System Interfaces
<!-- Identify each of the test system interfaces and whether it will be in active or monitor mode -->

* Test System ESRP
  * IF_ESRP_CHFE - Active
* CHFE
  * IF_CHFE_ESRP - Active
  * IF_CHFE_ECRF-LVF - Active
* Test System ECRF-LVF
  * IF_ECRF-LVF_CHFE - Active

### Connectivity Diagram

<!--
https://mermaid.live/edit#pako:eNp1Ul1rwjAU_SvhPjfSr9kujL04ywYOho49jIBkaWyLbSJpynTif1-bWl2Fvd1zz8m5J5d7BK5SAQQwxlRyJTdFRqhEyOSiEgSlTG87WCq1JYiXrK4LTqVVb0r1zXOmDVosOw1CL8l6vlq-rWfPyRzjxxZ2le1dBH1ntkzw4iN56FUDtCSVvbZuvjLNdjl6F7VBq0NtRIWuVrfz-q6Q6c3rKzcKcOszivWf1yjJSDukGX_krws4kOkiBWJ0IxyohK5YB-HY0RTswimQttQibfa4Wz3mqlSaApWn9v2OyU-lqsFCqybLgWxYWbeo2aXMiKeCtVGrS1e344WeqUYaIOHUegA5wh5I4E-CIHTjqRt63n3gRg4cgPhhPIkCP_bdKIp9L_DikwM_dqo7iaM7B1hj1Oog-RBDpIVR-rU_I3tNQ5i5Zc5ZTr-cDbqP
-->

![image](../_assets/CHFE/TD_CHFE_024_Connectivity_Diagram.png)


## Pre-Test Conditions
### Test System ESRP / Test System ECRF-LVF
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device is active
* No active calls
* ng911 repository cloned to local storage
* (TLS) Generated own PCA-signed certificate and private key files (test_system_NAME.crt, test_system_NAME.key)
* (TLS) Certificates and keys used by other devices copied to local storage
* (TLS) PCA certificate copied to local storage

### CHFE
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* IUT is active
* No active calls
* IUT is in normal operating state
* The IUT is able to accept and answer the incoming test call.
* IUT is initialized using IXIT config file
* IUT is configured to allow call transfers to targets based on geolocation provided manually with possibility to specify responder type
* IUT is configured to use Test System ECRF-LVF with entrypoint `/lost` as a default ECRF-LVF

## Test Sequence

### Test Preamble

#### Test System ESRP

* Install Wireshark[^2].
* Copy following existed XML scenario file to local storage:
  ```
  SIP_call_invite_IUT_to_the_conference_and_accept_REFER.xml
  ```
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and FE certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Start packet capture on the interface connected to CHFE:
  * (TLS)
    `ip.addr == IF_ESRP_CHFE_IP_ADDRESS and tls`
  * (TCP)
    `ip.addr == IF_ESRP_CHFE_IP_ADDRESS and sip`


#### Test System ECRF-LVF
* Copy following LoST response files to local storage:
  ```
  findServiceResponse.xml
  ```
* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode HTTP over TLS, use test system and CHFE certificate keys[^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode HTTP over TLS[^4]
* Using Wireshark on 'Test System ECRF-LVF' start packet tracing on IF_ECRF-LVF_CHFE interface - run following filter:
   * (TLS)
     > ip.addr == IF_ECRF-LVF_CHFE_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_ECRF-LVF_CHFE_IP_ADDRESS and http
* (Variation 1) Make copy of `findServiceResponse.xml` name as e.g. `findServiceResponse_police.xml` file and change `<service>urn:service:sos</service>` to `<service>urn:emergency:service:responder.police</service>`
* Run HTTP server acting as ECRF-LVF (LoST server) - depending on current variation use one of following response files as `LOST_RESPONSE_FILE`:
  * Variation 1 - use `findServiceResponse_police.xml` with mapping for service `urn:emergency:service:responder.police`
  * Variation 2 - `findServiceResponse.xml` with mapping for service `urn:service:sos`
  * (TLS)
  ```
  python3 http_entry.py --ip IF_ECRF-LVF_CHFE_IP_ADDRESS --port 4443 --role RECEIVER --path /lost --method POST --body "file.LOST_RESPONSE_FILE" --content_type application/lost+xml --response_code 200 --server_cert test_system.crt --server_key test_system.key
  ```
  * (TCP)
  ```
  python3 http_entry.py --ip IF_ECRF-LVF_CHFE_IP_ADDRESS --port 8080 --role RECEIVER --path /lost --method POST --body "file.LOST_RESPONSE_FILE" --content_type application/lost+xml --response_code 200
  ```

### Test Body

#### Variations
Variation 1 - route call to the correct responder (urn:emergency:service:responder.police)

Variation 2 - route misrouted call to another PSAP (urn:service:sos)


#### Stimulus
* Establish a call from Test System ESRP - run SIP Service scenario by using following command on Test System ESRP:
    * (TLS transport)
    >   sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
        --scenario test_suite/test_files/SIPp_scenarios/sip_service/CALLS/SIP_call_invite_IUT_to_the_conference_and_accept_REFER.xml \
        --scenario-type auto --bind-ip {IF_ESRP_CHFE_IP} --bind-port 5061 \
        --remote-ip {IF_CHFE_ESRP_IP} --remote-port 5061 \
        --tls-cert {ESRP_CERT_FILE_PATH} --tls-key {ESRP_KEY_FILE_PATH} \
        --tls-ca {PCA_CERT_FILE_PATH} \
        --protocol TLS \
        --set conference_id "{ESRP_CONFERENCE_ID}" \
        --set CHFE_tel "{CHFE_TEL_NUMBER}"
    * (TCP transport)
    >   sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
        --scenario test_suite/test_files/SIPp_scenarios/sip_service/CALLS/SIP_call_invite_IUT_to_the_conference_and_accept_REFER.xml \
        --scenario-type auto --bind-ip {IF_ESRP_CHFE_IP} --bind-port 5060 \
        --remote-ip {IF_CHFE_ESRP_IP} --remote-port 5060 \
        --protocol TCP \
        --set conference_id "{ESRP_CONFERENCE_ID}" \
        --set CHFE_tel "{CHFE_TEL_NUMBER}"
* Answer the incoming call on the CHFE and initiate the call transfer: 
   * (Variation 1) - transfer to police responder. Enter target `urn:emergency:service:responder.police` manually
   * (Variation 2) - transfer of a misrouted call to the correct PSAP. Enter target `urn:service:sos` and it's location manually (point `40.71587254183402 -73.99083413725719`)

#### Response

Using traced packets on Wireshark verify if:
  * CHFE sends HTTP POST with LoST XML request to Test System ECRF-LVF, containing:
    * `<findService>`
    * `<service>` tag with value:
      * (Variation 1) - `urn:emergency:service:responder.police`
      * (Variation 2) - `urn:service:sos`
    * `<location>` element containing location information matching:
      * (Variation 1) - the location provided in the PIDF-LO body of the initial SIP INVITE
      * (Variation 2) - the location manually entered on the CHFE while transferring (point `40.71587254183402 -73.99083413725719`)
  * CHFE sends SIP REFER to Test System ESRP with `Refer-To` header field value containing a SIP URI received from HTTP 200 OK response from Test System ECRF-LVF (`<uri>` tag)

VERDICT:
* NOT RUN - Test System ECRF-LVF did not respond for HTTP POST
* PASSED - if all checks passed
* FAILED - any other cases

### Test Postamble

#### Test System ESRP/Test System ECRF-LVF

* Stop the SIP Service process, if still running.
* Stop packet tracing.
* Archive required test evidence.
* Remove test-specific temporary files, if applicable.
* Disconnect the test interface, if required.
* (TLS) Remove test-specific certificates and keys, if applicable.

#### CHFE
* End the test call, if still active.
* Restore any configuration changed specifically for the test.
* Return the device to its normal operating state.


## Post-Test Conditions

### Test System ESRP/Test System ECRF-LVF

* Test tools are stopped.
* Test-specific temporary files are removed.
* Test interface is returned to its normal state.

### CHFE
* IUT connected back to default
* IUT in normal operating state
* No test call remains active.


## Sequence Diagram

<!--
https://mermaid.live/edit#pako:eNqtVdtu2zgQ_ZUBn1zUChI5tmViYcBRZdRoLobkBO3CLyxFKUQl0juk3HqD_PuClOWkdV0sdusXg3M5c3g4o3kiXOeCUBIEwVpxrQpZ0rUCqCWixhm3Gg2FglVGOLN9FLWgkDP84o6V1l8o8IoZI_larZWHMeKvRigu3klWIqtdIMCGoZVcbpiykGTpEpiBlTAWsp2xova2Pz7jtJfqxgqYVRXErKoMPEgGzsEg1qoQ6JCD2VeGAu5nb47B4_fzxIH7_94KmTKFwKBAXf8kOonT-RGVOJ0H1w9zdyEX76gF06kDpJAtlrC4fVisEujFWlnGLX3FbJHDW5Cm0LwxfVgu3s2D6zv4eHO9r-1AgunUQbZY4fk53H04UWgWf-hIHCVm91dZnC6uEuglW6EsBX5g8eYE3i-L3d6tFvNPp9FOUm_drLLwwFAyK7WCCwp2Lz1Y7foGUJiNVrnANt79brUVoLcCoaWxQlmWAoGzqjrK3-hK8lcwrikKjd5Xad7W1YU_O4CXMh3zOJ1TeL9aLWF5l63gLRRS5ZnArcP9eHPt--yrtI8veK5t9u_tnKYNptCgoqIWWArFd7QzH7idtWRfKPie6tT2FFr1vieR-nzjyXS6isqIV8KGr4TVBTCopUE3MvletVYsrhEFt7DMZsv_oDdT2j4K9Onu3hvUW5kLsAxL0aJCKfRBppqphlXV7rdovi-WH1CPlO8ORpv_J7EXWOUnhyxN5kkKvVS4T8hKt8b7dNH2xU9gf8fkoavWh6z5bDjKjdMkyCyzggLjVm7_5UD--NizwgqEoXEXBvfgWpVaqtK__l7HE8BXn5Jf3ov0SYkyJ9RiI_qkFlgzdyRPLm1N_NpYEwprgiJvvgVugQRcVxrXZK2eSZ9smPpT67qDQN2Uj4T6xdMnzSZnttsnBysKN2qxbpQldBCNIo9C6BP5RmgQjs7Gk8F4NAnHl9FoOByEfbIjNLo4G0-icBwNBxfhZDQePvfJ377w-VkUTQajSXg5GVwOonEY9glrrM52ine0RC6txpt2Z_rV2ZFLvGfP7fkfl6tLBg
-->

![image](../_assets/CHFE/TD_CHFE_024_Sequence_Diagram.png)

## Comments

Version:  010.3f.5.0.2

Date: 20261208

## Footnotes
[^1]: SIPp - tool for SIP packet simulations. Official documentation: https://sipp.sourceforge.net/doc/reference.html#Getting+SIPp

[^2]: Wireshark - tool for packet tracing and analysis. Official website: https://www.wireshark.org/download.html

[^3]: Wireshark configuration to decrypt TLS packets: https://www.zoiper.com/en/support/home/article/162/How%20to%20decode%20SIP%20over%20TLS%20with%20Wireshark%20and%20Decrypting%20SDES%20Protected%20SRTP%20Stream

[^4]: TLS v1.3 session keys logging + Wireshark configuration to decrypt traffic: https://my.f5.com/manage/s/article/K50557518
