# Test Description: TD_CHFE_026

## Overview
### Summary
SIP REFER for blind transfers in ESInet using Ad Hoc

### Description
Test covers that CHFE in an Ad Hoc ESInet performs a Blind Transfer via SIP REFER to the caller without seizing the bridge, with the Refer-To header field specifying the transfer-to PSAP or other entity.

### References
* Requirements : RQ_CHFE_054, RQ_CHFE_055, RQ_CHFE_056, RQ_CHFE_287
* Test Case    : CHFE_026

### Requirements
IXIT config file for IUT

### HTTP transport types
Test can be performed with 2 different SIP transport types. Steps describing actions for specific one are marked as following:
- (TLS) - used by default inside ESInet on production environment
- (TCP) - used if default TLS is not possible

## Configuration
### Implementation Under Test Interface Connections
<!-- Identify each of the FEs that are part of the configuration and how they are connected -->
* Test System BCF
  * IF_BCF_ESRP - connected to IF_ESRP_BCF
  * IF_BCF_CHFE - connected to IF_CHFE_BCF
* Test System ESRP
  * IF_ESRP_BCF - connected to IF_BCF_ESRP
  * IF_ESRP_CHFE - connected to IF_CHFE_ESRP
* CHFE
  * IF_CHFE_BCF - connected to IF_BCF_CHFE
  * IF_CHFE_ESRP - connected to IF_ESRP_CHFE
  * IF_CHFE_BRIDGE - connected to IF_BRIDGE_CHFE
* Test System BRIDGE
  * IF_BRIDGE_CHFE - connected to IF_CHFE_BRIDGE

### Test System Interfaces
<!-- Identify each of the test system interfaces and whether it will be in active or monitor mode -->
* Test System BCF
  * IF_BCF_ESRP - Active
  * IF_BCF_CHFE - Active
* Test System ESRP
  * IF_ESRP_BCF - Active
  * IF_ESRP_CHFE - Active
* CHFE
  * IF_CHFE_BCF - Active
  * IF_CHFE_ESRP - Active
  * IF_CHFE_BRIDGE - Monitor
* Test System BRIDGE
  * IF_BRIDGE_CHFE - Monitor

### Connectivity Diagram
<!--
https://mermaid.live/edit#pako:eNp9U8tu2zAQ_BViz5LByHqFKHqwYrUGWqCwc2pYGKxEy0Ik0qAoNK7hfy9IWQ9HRXib2dnd2SV5gUzmHAi4rktFJsWhLAgVCOkjrzlBOVOvBlZSvhKUVaxpyowKqz5U8k92ZEqjb1ujQahpfxeKnY7oebdK0hcKz7zRaHduNK_RKkkp_OqE5qySdJ98TdcvFDbpvkczyXq3_TFKDBokXOSzvjf5tPFdjjmG2HcGN13J_XtzlhzdDfCD3jf1bAhDjN16NJeMgw7wP3W2m6cv62kpS3y4kiHn7jbu8-y2LTW9k5GYN-gvDH1y3c_DkGPM-O9iw4LF3WYniXZW8W7ILj71IMCBQpU5EK1a7kDNVc0MhIvJpmAfLQWCKCiet2-ueb5uJiupKFBxBQdOTPyUsu5LKNkWRyAHVjXcgfaUM82fSlYoVg-s4iLnKpGt0EC8KLBFgFzgDYjvL4IgeAhw7C9xHAZLB85AomjxGHgexj728BLj8OrAX9sVLx79II698CH2vciLwtAB1mq5O4us98TzUkv1vfuX9nv2ztY2cjN2_QerSBUx
-->

![image](../_assets/CHFE/TD_CHFE_026_Connectivity_Diagram.png)


## Pre-Test Conditions

### Test System BCF/Test System ESRP/Test System BRIDGE
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device is active
* ng911 repository cloned to local storage
* (TLS) Generated own PCA-signed certificate and private key files (test_system.crt, test_system.key)
* (TLS) Certificate and key used by CHFE copied to local storage
* (TLS) PCA certificate copied to local storage

### CHFE
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device configured (or able to discover) that it operates in an ESInet using the Ad Hoc method (see IXIT)
* Device configured to use Test System BRIDGE as a default bridge
* Device configured to support manual triggering of unattended (blind) transfer (see IXIT)
* Device configured to support manual triggering of blind transfers to target:
  * (Variation 1) - another PSAP e.g. `sip:chfe2@psap2.ng911.dev.lab`
  * (Variation 2) - other entity e.g. `tel:+12025551212`
* Device is active
* Device is in normal operating state
* IUT is initialized using IXIT config file

## Test Sequence
### Test Preamble

#### Test System BCF
* clone ng911 repository to the local storage
* Copy following XML scenario files to local storage:
    `SIP_call_from_BCF_receive_REFER.xml`
* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_BCF_ESRP and IF_BCF_CHFE interfaces - run following filter:
   * (TLS)
     > (ip.addr == IF_BCF_ESRP_IP_ADDRESS or ip.addr == IF_BCF_CHFE_IP_ADDRESS) and (tls or rtp)
   * (TCP)
     > (ip.addr == IF_BCF_ESRP_IP_ADDRESS or ip.addr == IF_BCF_CHFE_IP_ADDRESS) and (sip or rtp)

#### Test System ESRP
* clone ng911 repository to the local storage
* Copy following XML scenario files to local storage:
    `ESRP_call_with_REFER.xml`
* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_ESRP_BCF and IF_ESRP_CHFE interfaces - run following filter:
   * (TLS)
     > (ip.addr == IF_ESRP_BCF_IP_ADDRESS or ip.addr == IF_ESRP_CHFE_IP_ADDRESS) and tls
   * (TCP)
     > (ip.addr == IF_ESRP_BCF_IP_ADDRESS or ip.addr == IF_ESRP_CHFE_IP_ADDRESS) and sip
* Run custom SIP service using following command (replace names in {} with values):
  * (TLS transport)
    >   sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
  --scenario test_suite/test_files/SIPp_scenarios/sip_service/FEs/ESRP_call_with_REFER.xml \
  --scenario-type auto --bind-ip {IF_ESRP_BCF_IP} --bind-port 5061 \
  --remote-ip {IF_CHFE_ESRP_IP} --remote-port 5061 \
  --tls-cert {ESRP_CERT_FILE_PATH} --tls_key {ESRP_KEY_FILE_PATH} \
  --tls-ca {PCA_CERT_FILE_PATH} \
  --set IF_BCF_ESRP {IF_BCF_ESRP_IP} \
  --set IF_CHFE_ESRP {IF_CHFE_ESRP_IP} \
  --protocol TLS
  * (TCP transport)
    >   sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
  --scenario test_suite/test_files/SIPp_scenarios/sip_service/FEs/ESRP_call_with_REFER.xml \
  --scenario-type auto --bind-ip {IF_ESRP_BCF_IP} --bind-port 5060 \
  --remote-ip {IF_CHFE_ESRP_IP} --remote-port 5060 \
  --set IF_BCF_ESRP {IF_BCF_ESRP_IP} \
  --set IF_CHFE_ESRP {IF_CHFE_ESRP_IP} \
  --protocol TCP


#### Test System BRIDGE
* clone ng911 repository to the local storage
* Install SIPp by following steps from documentation[^1]
* Copy following XML scenario file to local storage:
  ```
  SIP_INVITE_RECEIVE.xml
  ```
* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and CHFE certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_BRIDGE_CHFE interface - run following filter:
   * (TLS)
     > ip.addr == IF_BRIDGE_CHFE_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_BRIDGE_CHFE_IP_ADDRESS and sip
* Prepare Test System BRIDGE to receive possible incoming SIP INVITE (replace names in {} with values):
  * (TLS transport)
    > sudo sipp -t l1 -tls_cert {CERTIFICATE_FILE} -tls_key {KEY_FILE} -sf test_suite/test_files/SIPp_scenarios/SIP_RECEIVE/SIP_INVITE_RECEIVE.xml \
    > -i {IF_BRIDGE_CHFE_IP_ADDRESS} -p 5061 {IF_CHFE_BRIDGE_IP_ADDRESS}
  * (TCP transport)
    > sudo sipp -t t1 -sf test_suite/test_files/SIPp_scenarios/SIP_RECEIVE/SIP_INVITE_RECEIVE.xml \
    > -i {IF_BRIDGE_CHFE_IP_ADDRESS} -p 5060 {IF_CHFE_BRIDGE_IP_ADDRESS}

### Test Body

#### Variations
1. Blind transfer to another PSAP
2. Blind transfer to other entity (tel number)

#### Stimulus
1. On Test System BCF establish a call and handle SIP REFER by running a custom sip_service scenario (replace names in {} with values) - example:
  * (TLS transport)
    ``` 
    sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py --bind-ip {IF_BCF_ESRP_IP_ADDRESS} --bind-port 5061 --remote-ip {IF_ESRP_BCF_IP_ADDRESS} --remote-port 5061 \
     --protocol TLS --scenario test_suite/test_files/SIPp_scenarios/sip_service/CALLS/SIP_call_from_BCF_receive_REFER.xml --message-timeout 5000 --transaction-timeout 5000 \
     --tls-cert {CERTIFICATE_FILE} --tls-key {KEY_FILE} --set IF_CHFE_BCF {IF_CHFE_BCF_IP}
    ```
  * (TCP transport)
    ```
    sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py --bind-ip {IF_BCF_ESRP_IP_ADDRESS} --bind-port 5060 --remote-ip {IF_ESRP_BCF_IP_ADDRESS} --remote-port 5060 \
     --protocol TCP --scenario test_suite/test_files/SIPp_scenarios/sip_service/CALLS/SIP_call_from_BCF_receive_REFER.xml --message-timeout 5000 --transaction-timeout 5000 --set IF_CHFE_BCF {IF_CHFE_BCF_IP}
    ```
2. Answer the call on the CHFE (auto-answer or manually)
3. Trigger unattended (blind) transfer to:
   * (Variation 1) another PSAP
   * (Variation 2) other entity (tel number)
4. Wait 10 seconds and then end all ongoing calls

#### Response

Using traced packets on Wireshark check if:
* CHFE did not send any SIP INVITE to Test System BRIDGE
* CHFE did not send a SIP REFER to Test System BRIDGE
* CHFE sends SIP REFER towards Test System BCF (via Test System ESRP) containing:
  * Request URI with the caller information - the SIP URI matching Contact header field value from the initial SIP INVITE outgoing from the Test System BCF
  * exactly one Refer-To header field with value being a SIP URI of the selected transfer target

VERDICT:
* ERROR - if Test System BCF / Test System ESRP did not establish initial call with the CHFE
* PASSED - if all checks passed
* FAILED - any other cases

### Test Postamble
#### Test System BCF / Test System ESRP
* stop SIP Service process (if still running)
* stop Wireshark (if still running)
* archive all logs generated
* disconnect interfaces from IUT
* (TLS) remove certificates

#### Test System BRIDGE
* stop SIPp process (if still running)
* stop Wireshark (if still running)
* archive all logs generated
* disconnect interfaces from IUT
* (TLS) remove certificates

#### CHFE
* end all ongoing calls (if still active)
* restore default configuration
* disconnect interfaces from all Test Systems
* reconnect interfaces back to default

## Post-Test Conditions
### Test System BCF/Test System ESRP/Test System BRIDGE
* Test tools stopped
* interfaces disconnected from IUT

### CHFE
* device connected back to default
* device in normal operating state

## Sequence Diagram
<!--
https://mermaid.live/edit#pako:eNqtVdtO4zAQ_ZWRn4oUo_S6qYUq9ZLsRkCpkoKWVV5M4haLxO46DtBF_PvKCYlKaRFa7VOUOcdnxnPzC4plwhBBGONIxFKs-JpEAkDfs4wRSKh6ML-plA8E4pTmOY-NIeNKSTWOtVQ5gRVNcxaJUiRnvwsmYjbjdK1oZsgAG6o0j_mGCg2TqQc0hyXLNYTbXLPMmD7y3DBY7BON7SNz-sNzDdN8D_gL_Nl394PL0hqJij-Zeng0MuoEQn8B_vzGX7rQWvgzD19cwc_LCwvC2eKkohsiHo2Mvy_xDRG_c9C2bViqLRfrHUU8Gk2m3mHCAQnHhoCL9Sca-4y51AzkI1NQhT4W-RNTptgQ0zQ9u1OjFi20xLQCpIKMioKm6Xb3JrtRdGwbrs6hFc4Wb3Lvc9QEc5S4n_vx9PxIlhtkMvXOznCDXbKE07qU-3f0BdecagaFoFozkbCkvOddykVyAlpRka-YIsZ4QxW0AYOWQIXU90zBIhwvaqhTQRXAhOZ6Cy3NUhBFdtfc530AVtVoBOay7hKpIHA9NzCyPIecCW1k6448mObyALQCM1y5xteBT_YnqORdB75ldCFgK6bwUpLafKQs_014v4xVvY9UchfcPzi_WvreLbTcRyY0AWX8WTvzcGwGv3juSAd_1rSHG2um5AbkatWMzxH9ya17WLwB_il1yEJrxRNEtCqYhTKmMmp-0Ys5GKFyg0eIQIQUS4pnbHY5jmUqVYQi8YostKHil5RZLaFksb5HpFzmFio2CdX1Fm-sygyQmspCaESGfacUQeQFPSPSc06ddr89aHe7_WHH7vQstEWk2z-12_Zw4PT63f7Q-ea8WuhP6dU-dZzucDjo9wadgdMbdDsWMtsn3Iq4joklXEt1WT1S5VtVR-aWyFtgr38BO1z70w
-->

![image](../_assets/CHFE/TD_CHFE_026_Sequence_Diagram.png)

## Comments

Version:  010.3f.5.0.1

Date:     20261203


## Footnotes

[^1]: SIPp - tool for SIP packet simulations. Official documentation: https://sipp.sourceforge.net/doc/reference.html#Getting+SIPp

[^2]: Wireshark - tool for packet tracing and anaylisis. Official website: https://www.wireshark.org/download.html

[^3]: Wireshark configuration to decrypt TLS packets: https://www.zoiper.com/en/support/home/article/162/How%20to%20decode%20SIP%20over%20TLS%20with%20Wireshark%20and%20Decrypting%20SDES%20Protected%20SRTP%20Stream

[^4]: TLS v1.3 session keys logging + Wireshark configuration to decrypt traffic: https://my.f5.com/manage/s/article/K50557518
