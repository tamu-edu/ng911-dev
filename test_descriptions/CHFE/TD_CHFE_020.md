# Test Description: TD_CHFE_020

## Overview

### Summary
Replaces header field and Refer-To feature tags

### Description
This test verifies that for outgoing SIP REFER the CHFE includes: 
- feature tags in the Refer-To header field according to RFC 4508
- Replaces header field as per RFC 3891

### References

* Requirements : RQ_CHFE_297
* Test Case    : TC_CHFE_020

### Requirements

IXIT config file for CHFE

### SIP transport types

Transport-specific steps are marked as follows:

- (TLS) - the default SIP transport in a production ESInet.
- (TCP) - a lab alternative when TLS cannot be used and the IUT permits TCP.

## Configuration

### Implementation Under Test Interface Connections

* Test System BCF
  * IF_BCF_ESRP - connected to ESRP IF_ESRP_BCF
  * IF_BCF_CHFE - connected to CHFE IF_CHFE_BCF
* Test System ESRP
  * IF_ESRP_BCF - connected to BCF IF_BCF_ESRP
  * IF_ESRP_CHFE - connected to CHFE IF_CHFE_ESRP
* CHFE
  * IF_CHFE_BCF - connected to Test System BCF IF_BCF_CHFE
  * IF_CHFE_ESRP - connected to Test System ESRP IF_ESRP_CHFE
  * IF_CHFE_BRIDGE - connected to Test System BRIDGE IF_BRIDGE_CHFE
* Test System BRIDGE
  * IF_BRIDGE_CHFE - connected to CHFE IF_CHFE_BRIDGE

### Test System Interfaces

* Test System BCF
  * IF_BCF_ESRP - Active
  * IF_BCF_CHFE - Active
* Test System ESRP
  * IF_ESRP_BCF - Active
  * IF_ESRP_CHFE - Active
* CHFE
  * IF_CHFE_BCF - Active
  * IF_CHFE_ESRP - Active
  * IF_CHFE_BRIDGE - Active
* Test System BRIDGE
  * IF_BRIDGE_CHFE - Active

### Connectivity Diagram

<!--
https://mermaid.live/edit#pako:eNqNk11PwjAUhv9Kc6402QhjjG2N8UI-lEQTA3ijNaRuZSxsLem6CBL-u2nHEEY0Xq19z7P3fOR0B5GIGWCwbZvwSPBFmmDCEVJLljOMYipX-poJscIoymhRpBHhhl5k4jNaUqnQ40QzCI1H87v-aD6cTp5vbPt2XB21dowbof8wGh4AfTTimUMTOHWohMl4cF8j1cUECK-4ovxIJF0v0YwVCk23hWI5Oro0ar0QKyctMB7_aXnx-3nDzaZ_N9XRNwL6g67GL7NrAu9nHo1BnQ2jke5kQv_r4pStx3A606MHWJDINAa8oFnBLMiZzKm-w05TBMzaEMCIgGRxubH1AtmRyIQkYFWM3qUKqfcJCN-DBWvKX4XIAStZMgukKJPlMVW5jqlig5Qmkv4gjMdM9kXJFeCOH4TGBPAONoD9oBU4nuOHvhOGbtvrWrAF3PVbbcdpux0vcFzX9fy9BV8ma7sVBG4Y9rxur9MLuj3XsYCWSky3PKoTsjhVQj5Vb8Y8nbqyoYkcyt1_Az7k-0Y
-->

![Connectivity Diagram](../_assets/CHFE/TD_CHFE_020_Connectivity_Diagram.png)

## Pre-Test Conditions

### Test System BCF / Test System ESRP / Test System BRIDGE

* Interfaces are connected to the network.
* Interfaces have IP addresses assigned.
* The ng911 repository is available locally.
* (TLS) Test System ESRP and Test System BRIDGE each have a PCA-signed certificate, its private key and the PCA certificate.

### CHFE
* Interfaces are connected to the network.
* Interfaces have IP addresses assigned.
* IUT is initialized with steps from IXIT config file
* CHFE is configured to use Test System ESRP for incoming calls 
* CHFE is configured to use Test System BRIDGE as its conference/media bridge
* An agent is logged in
* IUT is active
* IUT is in normal operating state
* No active calls

## Test Sequence

### Test Preamble

#### Test System BCF
* Install SIPp by following steps from documentation[^1]
* Install Wireshark[^2]
* Copy the following scenario and media files to local storage:
  ```
  SIP_basic_call_from_BCF.xml
  g711ulaw_rtp_stream.pcap
  SIP_basic_call_from_BCF_Text_RTP.xml
  text_media_rtp.pcap
  SIP_basic_call_from_BCF_Video_RTP.xml
  video_media_rtp.pcap
  ```
* (TLS transport) Copy to local storage PCA-signed TLS certificate and private key files:
  ```
  BCF-cacert.pem
  BCF-cakey.pem
  ```
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_BCF_ESRP and IF_BCF_CHFE interfaces - run following filter:
   * (TLS)
     > (ip.addr == IF_BCF_ESRP_IP_ADDRESS or ip.addr == IF_BCF_CHFE_IP_ADDRESS) and tls
   * (TCP)
     > (ip.addr == IF_BCF_ESRP_IP_ADDRESS or ip.addr == IF_BCF_CHFE_IP_ADDRESS) and (sip or rtp)

#### Test System ESRP
* Install Wireshark[^2]
* Copy following XML scenario files to local storage:
  ```
  ESRP_simple_call.xml
  ```
* (TLS transport) Copy to local storage PCA-signed TLS certificate and private key files:
  ```
  ESRP-cacert.pem
  ESRP-cakey.pem
  ```
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_ESRP_BCF and IF_ESRP_CHFE interfaces - run following filter:
   * (TLS)
     > (ip.addr == IF_ESRP_BCF_IP_ADDRESS or ip.addr == IF_ESRP_CHFE_IP_ADDRESS) and tls
   * (TCP)
     > (ip.addr == IF_ESRP_BCF_IP_ADDRESS or ip.addr == IF_ESRP_CHFE_IP_ADDRESS) and (sip or rtp)
* Run custom SIP service using following command (replace names in {} with values):
  * (TLS transport)
    >   sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
  --scenario test_suite/test_files/SIPp_scenarios/sip_service/FEs/ESRP_simple_call.xml \
  --scenario-type auto --bind-ip {IF_ESRP_BCF_IP} --bind-port 5061 \
  --remote-ip {IF_CHFE_ESRP_IP} --remote-port 5061 \
  --tls-cert {ESRP_CERT_FILE_PATH} --tls_key {ESRP_KEY_FILE_PATH} \
  --tls-ca {PCA_CERT_FILE_PATH} \
  --set IF_BCF_ESRP {IF_BCF_ESRP_IP} \
  --set IF_CHFE_ESRP {IF_CHFE_ESRP_IP} \
  --protocol TLS
  * (TCP transport)
    >   sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
  --scenario test_suite/test_files/SIPp_scenarios/sip_service/FEs/ESRP_simple_call.xml \
  --scenario-type auto --bind-ip {IF_ESRP_BCF_IP} --bind-port 5060 \
  --remote-ip {IF_CHFE_ESRP_IP} --remote-port 5060 \
  --set IF_BCF_ESRP {IF_BCF_ESRP_IP} \
  --set IF_CHFE_ESRP {IF_CHFE_ESRP_IP} \
  --protocol TCP

    
#### Test System BRIDGE
* Install Wireshark[^2]
* Copy following XML scenario files to local storage:
  ```
  BRIDGE_receive_INVITE_add_to_the_conference_and_handle_REFER.xml
  BRIDGE_receive_INVITE_add_to_the_conference_and_handle_REFER_video_media.xml
  BRIDGE_receive_INVITE_add_to_the_conference_and_handle_REFER_text_media.xml
  ```
* (TLS transport) Copy to local storage PCA-signed TLS certificate and private key files:
  ```
  BRIDGE-cacert.pem
  BRIDGE-cakey.pem
  ```
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_BRIDGE_CHFE interface - run following filter:
   * (TLS)
     > ip.addr == IF_BRIDGE_CHFE and tls
   * (TCP)
     > ip.addr == IF_BRIDGE_CHFE and  (sip or rtp)
* For running SIP Service use XML scenario depending on the current variation:
  * (Variation 1) `BRIDGE_receive_INVITE_add_to_the_conference_and_handle_REFER.xml`
  * (Variation 2) `BRIDGE_receive_INVITE_add_to_the_conference_and_handle_REFER_video_media.xml`
  * (Variation 3) `BRIDGE_receive_INVITE_add_to_the_conference_and_handle_REFER_text_media.xml`
* Run SIP Service from the ng911 repository (replace names in {} with values):
  * (TLS)

    ```
    sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
      --scenario test_suite/test_files/SIPp_scenarios/sip_service/FEs/{SCENARIO_XML} --scenario-type auto \
      --bind-ip {IF_BRIDGE_CHFE_IP_ADDRESS} --bind-port 5061 \
      --remote-ip {IF_CHFE_BRIDGE_IP_ADDRESS} --remote-port 5061 \
      --rtp-bind-ip {IF_BRIDGE_CHFE_IP_ADDRESS} --rtp-bind-port 5046 \
      --tls-cert {BRIDGE_CERT_FILE_PATH} --tls-key {BRIDGE_KEY_FILE_PATH} \
      --tls-ca {PCA_CERT_FILE_PATH} --tls-keylog-file {BRIDGE_TLS_KEYLOG_FILE} \
      --set conference_id {CONFERENCE_ID} --protocol TLS
    ```

  * (TCP)

    ```
    sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
      --scenario test_suite/test_files/SIPp_scenarios/sip_service/FEs/{SCENARIO_XML} --scenario-type auto \
      --bind-ip {IF_BRIDGE_CHFE_IP_ADDRESS} --bind-port 5060 \
      --remote-ip {IF_CHFE_BRIDGE_IP_ADDRESS} --remote-port 5060 \
      --rtp-bind-ip {IF_BRIDGE_CHFE_IP_ADDRESS} --rtp-bind-port 5046 \
      --set conference_id {CONFERENCE_ID} --protocol TCP
    ```

### Test Body

#### Variations

1. Audio media

Use SIPp scenario `SIP_basic_call_from_BCF.xml`.

2. Video media

Use SIPp scenario `SIP_basic_call_from_BCF_Video_RTP.xml`.

3. Text media

Use SIPp scenario `SIP_basic_call_from_BCF_Text_RTP.xml`.


#### Stimulus

1. Run SIPp scenario by using following command on Test System BCF (replace names in {} with values):
   * (TLS)

     ```
     sudo sipp -t l1 -tls_cert {BCF_CERT_FILE_PATH} -tls_key {BCF_KEY_PATH} \
       -tls_ca {PCA_CERT_FILE_PATH} \
       -i {IF_BCF_ESRP_IP_ADDRESS} -p 5061 \
       -m 1 -sf {SIPP_SCENARIO_FILE} {IF_ESRP_BCF_IP_ADDRESS}:5061
     ```

   * (TCP)

     ```
     sudo sipp -t t1  -i {IF_BCF_ESRP_IP_ADDRESS} -p 5061 \
      -m 1 -sf {SIPP_SCENARIO_FILE} {IF_ESRP_BCF_IP_ADDRESS}:5061
     ```

2. Answer the incoming call on CHFE
3. On the CHFE, trigger an attended call transfer to another PSAP. The CHFE establishes a conference on Test System BRIDGE using the conference URI received in the 302 response.

#### Response

Using Wireshark verify if:

* After establishing the conference, CHFE sends a SIP REFER to Test System BRIDGE
* First SIP REFER sent to Test System BRIDGE contains:
  * `Refer-To` header field with SIP URI value of Test System BCF
  * `Refer-To` header field with SIP URI value contains an escaped `Replaces` header field value:
    * Pattern: `Refer-To: <sip:{BCF_TARGET_SIP_URI}?Replaces={BCF-CHFE_CALL-ID}%3Bto-tag%3D{BCF-CHFE_From_tag}%3Bfrom-tag%3D{BCF-CHFE_To_tag}>`
    * `{BCF_TARGET_SIP_URI}` - is a SIP URI of Test System BCF, the same as in `From` header field of the initial SIP INVITE sent by Test System BCF
    * `{BCF-CHFE_CALL-ID}` - is a Call-ID header field value, the same as in `Call-ID` header field of the initial SIP INVITE sent by Test System BCF
    * `{BCF-CHFE_From_tag}` - is a value of `tag` parameter from `From` header field of the initial SIP INVITE sent by Test System BCF
    * `{BCF-CHFE_To_tag}` - is a value of `tag` parameter from `To` header field of the SIP 200 OK sent by the CHFE as the response for the initial SIP INVITE
  * `Refer-To` header field contain feature tag param depending on variation:
    * (Variation 1) `;audio`
    * (Variation 2) `;video`
    * (Variation 3) `;text`
  * `Refer-To` header field feature tag param must match SDP media arranged in the initial call between Test System BCF and CHFE e.g. for Variation 1 SDP contains `m=audio` then Refer-To in SIP REFER must contain `;audio`

VERDICT:
* NOT RUN - if Test System BRIDGE failed to establish conference with IUT
* PASSED - if all checks passed.
* FAILED - any other case.

#### Example

Variation 1 (audio). Only the fields used for the comparison are shown.

1. Initial INVITE, Test System BCF through Test System ESRP to the CHFE:

   ```
      INVITE urn:service:sos SIP/2.0
      Via: SIP/2.0/TCP bcf.example:5060;branch=test_branch_bcf_invite
      From: "NG911 Test" <sip:+12025551212@bcf.example:5060>;tag=test_from_tag_bcf_invite
      To: urn:service:sos
      Call-ID: call_id@bcf.example
      Cseq: 1 INVITE
      Contact: sip:+12025551212@bcf.example:5060
      Max-Forwards: 70
      Call-Info: <urn:emergency:uid:callid:123ABCdefg123ABCdefg123ABCdefg12:test.com>;purpose=emergency-CallId
      Call-Info: <urn:emergency:uid:incidentid:123ABCdefg123ABCdefg123ABCdefg12:test.com>;purpose=emergency-IncidentId
      Resource-Priority: esnet.1
      Geolocation-Routing: yes
      Geolocation: <cid:defaultlocation@bcf.example>
      Content-Type: multipart/mixed; boundary=next-content
      Content-Length: [len]

      --next-content
      Content-Type: application/pidf+xml
      Content-ID: <defaultlocation@bcf.example>

      <?xml version="1.0" encoding="utf-8"?>
      <presence xmlns="urn:ietf:params:xml:ns:pidf"
      xmlns:gp="urn:ietf:params:xml:ns:pidf:geopriv10"
      xmlns:bp="urn:ietf:params:xml:ns:pidf:geopriv10:basicPolicy"
      xmlns:ca="urn:ietf:params:xml:ns:pidf:geopriv10:civicAddr"
      xmlns:gs="http://www.opengis.net/pidflo/1.0"
      xmlns:gml="http://www.opengis.net/gml"
      entity="sip:+12025551212@bcf.example">
      <tuple id="0">
        <status>
          <gp:geopriv>
            <gp:location-info>
              <gml:Point srsName="urn:ogc:def:crs:EPSG::4326">
                <gml:pos>40.71668300756087 -73.99069756654683</gml:pos>
              </gml:Point>
            </gp:location-info>
          </gp:geopriv>
        </status>
        <timestamp>2050-05-15T12:30:00Z</timestamp>
      </tuple>
      </presence>

      --next-content
      Content-Type: application/sdp

      v=0
      o=user1 53655765 2353687637 IN IPv4 bcf.example
      s=-
      t=0 0
      c=IN IPv4 bcf.example
      m=audio 5004 RTP/AVP 0
      a=rtpmap:0 PCMU/8000

      --next-content--
   ```

2. 200 OK to that INVITE, CHFE to Test System BCF through Test System ESRP:

   ```
      SIP/2.0 200 OK
      Via: SIP/2.0/TCP bcf.example:5060;branch=test_branch_bcf_invite
      From: "NG911 Test" <sip:+12025551212@bcf.example:5060>;tag=test_from_tag_bcf_invite
      To: urn:service:sos;tag=test_to_tag_bcf_invite
      Call-ID: call_id@bcf.example
      Cseq: 1 INVITE
      Content-Type: application/sdp
      Content-Length: 188

      v=0
      o=user1 53655765 2353687637 IN IPv4 chfe.example
      s=-
      t=0 0
      c=IN IPv4 chfe.example
      m=audio 5004 RTP/AVP 0
      a=rtpmap:0 PCMU/8000
      a=sendrecv
   ```

3. REFER, CHFE to Test System BRIDGE:

   ```
    REFER sip:conf-020@bridge.example SIP/2.0
    Via: SIP/2.0/TCP chfe.example:5060;branch=test_branch_chfe_refer
    From: <sip:chfe@chfe.example>;tag=test_from_tag_chfe_refer
    To: <sip:conf-020@bridge.example>
    Call-ID: call_id_refer@chfe.example
    CSeq: 2 REFER
    Contact: <sip:chfe@chfe.example:5060;transport=tcp>
    Refer-To: <sip:+12025551212@bcf.example?Replaces=call_id%40bcf.example%3Bto-tag%3Dtest_from_tag_bcf_invite%3Bfrom-tag%3Dtest_to_tag_bcf_invite>;audio
    Referred-By: <sip:chfe@chfe.example>
    Allow: INVITE, ACK, BYE, CANCEL, OPTIONS, REFER, NOTIFY
    Supported: replaces
    Max-Forwards: 70
    Content-Length: 0
   ```

Decoded `Replaces` value from step 3:

```
Replaces=call_id@bcf.example;to-tag=test_from_tag_bcf_invite;from-tag=test_to_tag_bcf_invite
```

For video and real-time text, use the same comparison with the tag and dialog identifiers from that variation's own capture. Compare the decoded fields, not the example string.

### Test Postamble

* End any remaining test calls on CHFE while the test processes and packet capture are still running. Confirm the BYE exchanges where the calls are still active. The scenario observes only the initial refer NOTIFY; ending the calls does not by itself prove termination of the REFER subscription. Verify a clean CHFE test state before proceeding to another variation. If the subscription state cannot be confirmed or may affect the next run, resolve the cleanup procedure before continuing.

#### Test System BCF / Test System ESRP / Test System BRIDGE

* Stop test processes and packet capture.
* Archive the generated logs and packet captures.
* Restore test interfaces to their normal state.

#### CHFE

* Restore only the settings changed for this test.

## Post-Test Conditions

### Test System BCF / Test System ESRP / Test System BRIDGE

* Test tools are stopped.
* Test interfaces are returned to their normal state.

### CHFE

* IUT is in normal operating state.
* No test call remains active.

## Sequence Diagram

<!--
https://mermaid.live/edit#pako:eNqVVWtv2koQ_SujlSpR1aZ-8DBuim5wTIvaJAhodVv5y9Yem9XFu-56nYYb5b9frR0Iz7T3E_LOmTNnXswDiUWCxCemaUY8FjxlmR9xgJxJKeRlrIQsfUjpqkT9rJaYow8Jlf9EvPYp8WeFPMYrRjNJcw0CKKhULGYF5QpGwRhoCQssFczXpcJcPx3jwvlsegjUb8fI4OM41Mj6tzX5snh9IupscvUhPApcv0a8wd8IhSDuUGpBRh3Mh_nVFGLBFWXcv_ghh1-pZFQxwcEGE2iVMAE5JozuGx0w4Y4leNLoggkK71Vja4KPgrE5HD7FnExhcvN1sgihNZ1cjc3Pt_D39WdDi3nKTQPN4VCn_Ed4DTT3AtiWBQu5ZjzbYTSHw1EwPg04QeFZMGM8e4HjEPFc40b6JS9_odRzBDFdrXSdWrRSwqSNQUjIKa_oarXezWRXhWNZcPsJWrpTDd1-jbZizgIPa38ZfDpT5a1lFIwvLsyt7bpp5OkcF5JlGco6QVCS8jLVKQugXKglSpjOL6cb56f0msncb-28KgohFSY-SCxWNMZyk0CN3lPqWg5ciztMYIF5ISSVbLWGVqBHOVY-BIKnKPWmThJ4A6xMRVyVr8-KqDP_ncSSFf4e8f_T3DToZQnPrmfrf8J1Fo7D2cUP-Xb4BmaYojQXAn4xtYTZOIBO1_IgRaoqiaaimZ5CjWv01hDXG9gN-6tXgO2svTX70HG6A8f7q1gKjm28p3mxwraQ2TslNNv7fr_jvkulyOuvXqfv_LYCZwE3t4vJ-Bu0wjvkStc0RWnsrOr5Bu5TH85oyBPQ4yl4JhjP6lktXyjo6Fv4h0kc7evW9XA_nzkP9nF3Lo5W8jlaxIlBMskS4itZoUFylDnVn-RBO0ekPlcR8SEiEpPq3tSHy4zFSsiIRPyRGKSg_LsQ-YZCiipbEr8-eAapioSqzWnbvkrkCcpAVFwR3-l7g5qF-A_knvh9r-3ZXbs_6NuDgWt1OwZZE7_Tb1u2bblO17Nd1-32Hw3ybx3WanueOxj0up2e0_M6PdcxiP5DnK95vBGFCVNCXjeXuj7YG2lhbXlS9vgf-xJKig
-->

![Sequence Diagram](../_assets/CHFE/TD_CHFE_020_Sequence_Diagram.png)

## Comments

Version: 010.3d.5.0.1

Date: 20261204

## Footnotes

[^1]: SIPp - tool for SIP packet simulations. Official documentation: https://sipp.sourceforge.net/doc/reference.html#Getting+SIPp

[^2]: Wireshark - tool for packet tracing and analysis. Official website: https://www.wireshark.org/download.html

[^3]: Wireshark TLS decryption using a session-key log: https://wiki.wireshark.org/TLS

[^4]: If SIPp supplies the session keys, use a build with TLS key logging enabled and set `SSLKEYLOGFILE` in the SIPp process environment before startup. See https://github.com/SIPp/sipp#building
