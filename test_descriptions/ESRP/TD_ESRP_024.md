# Test Description: TD_ESRP_024
## Overview
### Summary
Verification of ACK handling by ESRP for 2xx and non-2xx final responses to SIP INVITE

### Description
Verifies that ESRP, forwards the end-to-end ACK for 2xx responses, generates a hop-by-hop ACK for non-2xx final responses received from downstream, uses the ACK for non-2xx responses it sent upstream, and sends no ACK for BYE or CANCEL.

### HTTP and SIP transport types
Test can be performed with 2 different SIP and HTTP transport types. Steps describing actions for specific one are marked as following:
- (TLS transport) - should be used by default
- (TCP transport) - used in lab for testing purposes only if default TLS is not possible

### References
* Requirements : RQ_ESRP_180
* Test Case    : TC_ESRP_024

### Requirements
IXIT config file for ESRP

## Configuration
### Implementation Under Test Interface Connections
<!-- Identify each of the FEs that are part of the configuration and how they are connected -->
* Test System BCF
  * IF_BCF_ESRP - connected to IF_ESRP_BCF

* ESRP
  * IF_ESRP_BCF - connected to Test System BCF IF_BCF_ESRP
  * IF_ESRP_CHFE - connected to Test System CHFE IF_CHFE_ESRP

* Test System CHFE
  * IF_CHFE_ESRP - connected to IF_ESRP_CHFE

### Test System Interfaces
<!-- Identify each of the test system interfaces and whether it will be in active or monitor mode -->
* Test System BCF
  * IF_BCF_ESRP - Active

* ESRP
  * IF_ESRP_BCF - Active

* Test System CHFE
  * IF_CHFE_ESRP - Active

### Connectivity Diagram
<!--
https://mermaid.live/edit#pako:eNp1UstqwzAQ_BWxZzvI8SO2Dj00TWighZL0VAxBteUHsaUgyzRpyL9XlmMnGHoRu7OzM8OiCyQiZUDAtu2YJ4JnZU5ijpAqWM0ISqk8dG0lxIGgpKJNUyYxN-ysEj9JQaVCb9uOg9BmvX9erver3fZDM-ynTV934EgwwPJ1vRoYXW3QntK_TfudS3os0CdrFNqdG8VqNMpMvHqQ8XSye589ek9VxkD_yTxGuPNu25P04zZYkMsyBaJkyyyomaxp18Klm8dg7hsD0aVkaXuyu0vbiaiEjCHmV71_pPxLiHqQkKLNCyAZrRrdtceUKvZSUp2xHlGp_ZlcipYrII7nGxEgFzgB8fHMjxwvCFwfh-HCgrOmuNEs8HDohS52o3kQXC34NZ54Fs191_E9N1pgB4d4bgFtldideTIkYmmphHzvP5D5R0OulZncYl3_ACtht2g
-->

![image](../_assets/ESRP/TD_ESRP_024_Connectivity_Diagram.png)


## Pre-Test Conditions

### Test System BCF, Test System CHFE
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device is active
* No active calls
* (TLS transport) Test System has its own certificate signed by PCA

### ESRP
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Default configuration is loaded
* Device is initialized with steps from IXIT config file
* Device is active
* Device is in normal operating state
* No active calls


## Test Sequence
### Test Preamble

#### Test System BCF
* Install SIPp by following steps from documentation[^1]
* Copy following XML scenario files to local storage:
  ```
    SIP_basic_call_with_RTP.xml
    SIP_basic_call_late_offer.xml
    SIP_INVITE_ReINVITE_BYE.xml
    SIP_INVITE_with_CANCEL_ACK_487.xml
    SIP_INVITE_busy_from_BCF.xml  
  ```
* Install Wireshark[^2]
* (TLS transport) Copy to local storage PCA-signed TLS certificate and private key files:
  ```
  PCA-cacert.pem
  PCA-cakey.pem
  ```
* (TLS transport) Copy to local storage TLS certificate and private key files used by ESRP:
  ```
  ESRP-cacert.pem
  ESRP-cakey.pem
  ```
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on Test System BCF start packet tracing on IF_BCF_ESRP interface - run following filter:
   * (TLS transport)
     > ip.addr == IF_BCF_ESRP_IP_ADDRESS and tls
   * (TCP transport)
     > ip.addr == IF_BCF_ESRP_IP_ADDRESS and sip

#### Test System CHFE
* Install SIPp by following steps from documentation[^1]
* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Copy following XML scenario files to local storage:
  ```
    SIP_RECEIVE_basic_call_and_answer_with_RTP.xml
    SIP_RECEIVE_basic_call_and_answer_late_offer.xml
    SIP_ReINVITE_BYE_RECEIVE.xml
    SIP_INVITE_RECEIVE_CANCEL_487.xml
    SIP_INVITE_RECEIVE_486_Busy.xml
  ```
* (TLS transport) Copy to local storage SIP TLS certificate and private key files used to decrypt SIP packets within ESInet:
  > cacert.pem
  > cakey.pem
* Using Wireshark on 'Test System CHFE' start packet tracing on IF_CHFE_ESRP interface - run following filter:
   * (TLS transport)
     > ip.addr == IF_CHFE_ESRP_IP_ADDRESS and tls
   * (TCP transport)
     > ip.addr == IF_CHFE_ESRP_IP_ADDRESS and sip
* Prepare Test System to receive SIP INVITE - run following SIPp command on Test System, example:
    * (TLS transport)
      > sudo sipp -t l1 -sf SCENARIO_FILE_CHFE.xml -tls_cert cacert.pem -tls_key cakey.pem -i IF_CHFE_ESRP_IP_ADDRESS -p 5061
    * (TCP transport)
      > sudo sipp -t t1 -sf SCENARIO_FILE_CHFE.xml -i IF_CHFE_ESRP_IP_ADDRESS -p 5060

### Test Body

#### Variations
 
1. **ACK for 2xx** - Test System CHFE answers the INVITE with 200 OK. ESRP forwards the ACK received from Test System BCF to Test System CHFE.
2. **Late offer** - INVITE is sent without SDP, so the SDP answer is carried in the ACK. ESRP forwards this ACK to Test System CHFE with the SDP body unchanged.
3. **re-INVITE and BYE** - After the call is established, Test System BCF sends a re-INVITE within the same dialog and ESRP forwards the ACK for its 200 OK. The call is then terminated with BYE, and no ACK is sent for the 200 OK to BYE.
4. **CANCEL (ACK for 487)** - Test System BCF cancels the call after 180 Ringing, and Test System CHFE answers the CANCEL with 487. ESRP sends its own ACK for 487 to Test System CHFE and does not forward the ACK received from Test System BCF.
5. **Busy (ACK for 486 and 600)** - Test System CHFE answers the INVITE with 486 Busy Here, and ESRP sends its own ACK for it. ESRP then executes BusyAction, sends 600 Busy Everywhere to Test System BCF and does not forward the ACK received for it.

#### Stimulus
For each variation send SIP packet to ESRP - run following SIPp command on Test System BCF, example:
    * (TCP transport)
       ```
       sudo sipp -t t1 -sf SIPP_XML_SCENARIO_FILE -i IF_BCF_ESRP IF_ESRP_BCF_IP_ADDRESS:5060 -m 1
       ```
    * (TLS transport)
       ```
       sudo sipp -t l1 -sf SIPP_XML_SCENARIO_FILE -tls_cert cacert.pem -tls_key cakey.pem -i IF_BCF_ESRP IF_ESRP_BCF_IP_ADDRESS:5061 -m 1
      ```

#### Response

Using traced packets on Wireshark on IF_CHFE_ESRP interface verify if:
* (Variation 1, 2, 3) ESRP sends SIP ACK to Test System CHFE after receiving SIP 200 OK 
* (Variation 4) ESRP sends SIP ACK to Test System CHFE after receiving SIP 487 Request Terminated
* (Variation 5) ESRP sends SIP ACK to Test System CHFE after receiving SIP 486 Busy Here
* ESRP does not send SIP ACK after receiving SIP 200 OK response for SIP BYE
* ESRP does not send SIP ACK after receiving SIP 200 OK response for SIP CANCEL
* ESRP sends only one SIP ACK after receiving a SIP INVITE final response (not provisional like 100/180 etc.)
* outgoing SIP ACK:
  * (Variation 1, 2, 3) has the Request-URI set to the URI found in the Contact header field of the received SIP 200 OK response;
  * (Variation 4, 5) has the Request-URI set to the same URI used in the Request-URI of the corresponding SIP INVITE;
  * (Variation 1, 2, 3) has a Via header field containing a newly generated branch parameter that is different from the one used in the corresponding SIP INVITE, as it constitutes a separate transaction;
  * (Variation 4, 5) has a Via header field containing the exact same branch parameter as the one used in the corresponding SIP INVITE, as it is part of the same client transaction;
  * has a 'From' header field matching the 'From' header field of the corresponding SIP INVITE;
  * has a 'To' header field matching the 'To' header field of the received SIP 200/486/487 response, including the 'tag' parameter;
  * has a 'Call-ID' header field matching the 'Call-ID' of the corresponding SIP INVITE;
  * has a 'CSeq' header field with the method set to ACK and the sequence number matching the 'CSeq' number of the corresponding SIP INVITE;
  * contains a 'Max-Forwards' header field.
  * (optional)(Variation 4, 5) if the corresponding SIP INVITE has a Route header field, then outgoing SIP ACK must contain its exact copy
  * (Variation 2) ACK contains Content-Type `application/sdp` with SDP answer

VERDICT:
* ERROR - if the stimulus SIP INVITE was not sent from Test System BCF to ESRP 
* PASSED - all checks passed
* FAILED - any other cases.

### Test Postamble
#### Test System BCF, Test System CHFE
* stop all SIPp processes (if still running)
* stop all python HTTP server processes (if still running)
* archive all logs generated
* remove all XML scenarios (SIPp, HTTP)
* disconnect interfaces from ESRP
* stop Wireshark (if still running)
* (TLS transport) remove certificates

#### ESRP
* reconnect interfaces back to default
* no active calls

## Post-Test Conditions
### Test System BCF, Test System CHFE
* Test tools stopped
* interfaces disconnected from ESRP

### ESRP
* device connected back to default
* device in normal operating state

## Sequence Diagram
<!--
Variation 1-3
https://mermaid.live/edit#pako:eNrFVVFPIjEQ_iuTPmncGnYpoH0gkRVyxjvPiDHx0pe6LdDITrluV_GM__3SIgoeYO5e7qnp9JuZb75Op8-ksEoTTiilAguLIzPmAgH8RJeag5LuPmyn1t5zKKayqkwRDKVxzrqTwltXcRjJaaUFxiCV_llrLPSpkWMnS4Ez6bwpzEyih14-AFnBta48DJ8qr8tgWsf0h1eXARTW9ZP8y6D_0T3YBILAC-s12AftQsQkmDncSGekNxYhBQon-TmMrINsPhfYywe02w05OAzPLuHs4ubsug97tUNeafdgCs0rWyUwPL0EOxppty8wwGm3uwi-6nVjJBzAlS6sU_TK1l6HbVylUlrtCwxOaxmzRgO-n8NeSCCxelzN0MsHO0AfuZ_k5xu4hXL3RtY9Sqe0AgqoHyEQvXMSi0kClSw15EP9E7Au72LkT3XMgMJXGRBBkoU6C15gcEFkm7JoA3qXim-InVp9uIyNUi0xG5TaLPgO2VZKrLGYSBzH-_xUqiZQcJq-FidRQe-2v10eg8YbOd2lzztki0DbRPm3ltnfTvatrtcuUkZO7TiJ3XSQ7qphxdOF96Hgwci1l_Mfy4sX9IdbtP41pffmWPhc2Jhfjnzol9s-ScjYGUW4d7VOSKldKcOWPIf5KkicwIJwEMRpVc9pmMW0sFPrBBH4QhIyk_jD2nIZwtl6PCE8DuOE1DMl_XIKv1mdRqVdbmv0hDPWjkEIfyZzwtvsMMuOGDtOG532UafFEvJEOG2m7LDZYh3G2seMHXXSl4T8imnTwzRjDZa2Wp1mmjXStJMQWXs7fMJiSUor4637tvhl4mezpNaPJ6_MXn4DM-H4Vg

Variation 4-5
https://mermaid.live/edit#pako:eNqtVMFu2zAM_RVCpxSwA9ux40yHAImXoEW3tGiCHgZfVJt1hMZSRslt3aD_PshZirbJsB12MvTIx_dEmtqxQpfIOPN9P1eFVvey4rkCsGuskUMp6MEdN1o_cCg2whhZOKCWRJomhdVkONyLjcFcdUUM_mxQFfhViopEnautICsLuRXKwjSbgzCwQmNh2RqLtYM-5syWN9cuyX0_RrLz-ewz3WHOUK4W2iLoRyRX0nM4h1tBUlipFcTgQzZZZLNvHkyyS7jXBPEozdU0m_vjsRPjsLy4hovF7cVqliuH-OPxvs77gEM-MMJRADdSVVJVb7RpNj8R_Ky1N3RMioIAri6ht4-fnTBzYB6ZOaIeZcSjFG7ckIyFFVItlbBYntBwbepVqJBcAty1-9H4YESNcCsF3JFQxdqNZN-cs-Or_Entcysm2WWu_jrFBHyYNqZ9P8MhCFXCMAigR42CjTD27H-M1VV2WnCOhP_cHq_jLa5Wzt2ToBJLaLbGEor6RHuc7U5k9ojUPq07qRO9YR6rSJaMW2rQYzVSLdyR7bqfn3X7mjMOOSMsm2ffba5f6I2mnOXqlXlsK9QPretDCdJNtWa8W12PNdtS2MPOvqGEqkTKdKMs4_Fw0BVhfMeeGfcH_TQNk3gURXEYj-IoGXisZdxPBmF_kMSjMAq_xMM0TV499tIJh_0wioM4TJJ0EEZBGKYeE43Vy1YVB1tYSqvp-_5V6h6ng7lZF_nt7fUXexJwmg
-->

![image](../_assets/ESRP/TD_ESRP_024_Sequence_Diagram_1.png)
![image](../_assets/ESRP/TD_ESRP_024_Sequence_Diagram_2.png)



## Comments

Version:  010.3f.5.0.0

Date:     20261119

## Footnotes
[^1]: SIPp - tool for SIP packet simulations. Official documentation: https://sipp.sourceforge.net/doc/reference.html#Getting+SIPp

[^2]: Wireshark - tool for packet tracing and analysis. Official website: https://www.wireshark.org/download.html

[^3]: Wireshark configuration to decrypt TLS packets: https://www.zoiper.com/en/support/home/article/162/How%20to%20decode%20SIP%20over%20TLS%20with%20Wireshark%20and%20Decrypting%20SDES%20Protected%20SRTP%20Stream

[^4]: TLS v1.3 session keys logging + Wireshark configuration to decrypt traffic: https://my.f5.com/manage/s/article/K50557518
