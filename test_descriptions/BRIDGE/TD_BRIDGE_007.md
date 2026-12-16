# Test Description: TD_BRIDGE_007

## Overview
### Summary
SIP REFER and refer notification handling

### Description
This test verifies that: 
- the BRIDGE is able to receive and handle a SIP REFER
- BRIDGE sends a SIP NOTIFY (Event: refer) with 200 OK after successfully adding target to the conference

### References
* Requirements : RQ_BRG_048, RQ_BRG_054
* Test Case : TC_BRIDGE_007

### Requirements
IXIT config file for BRIDGE

### SIP transport types
Test can be performed with one of the following SIP transport types. Steps describing actions for specific one are marked as following:
- (TLS) - used by default inside ESInet on production environment
- (TCP) - used if default TLS is not possible

## Configuration
### Implementation Under Test Interface Connections
* Test System CHFE
  * IF_CHFE_BRIDGE - connected to IF_BRIDGE_CHFE
* BRIDGE
  * IF_BRIDGE_CHFE - connected to IF_CHFE_BRIDGE
  * IF_BRIDGE_CHFE-2 - connected to IF_CHFE-2_BRIDGE
* Test System CHFE-2
  * IF_CHFE-2_BRIDGE - connected to IF_BRIDGE_CHFE-2

### Test System Interfaces
* Test System CHFE
  * IF_CHFE_BRIDGE - Active
* BRIDGE
  * IF_BRIDGE_CHFE - Active
  * IF_BRIDGE_CHFE-2 - Active
* Test System CHFE-2
  * IF_CHFE-2_BRIDGE - Active

### Connectivity Diagram

![image](../_assets/BRIDGE/TD_BRIDGE_007_Connectivity_Diagram.png)

<!--
https://mermaid.live/edit#pako:eNqNUl1rgzAU_SvhQumLlmim1jD2sH5she2l3dMIjMykrVSTEiNrJ_73Ua2dtAz2Ejj3HM454d4KEi0kUBgMqlSllqJqaLcyl0OKhoKb3dBBDDKtdwwogyTjRZEmDOp6MGBqnemvZMuNRS9LphBCaDH_mDzPZx-Py8X0aXbvug-L-Rk0xEXVm7n-WdeCM9Uq27coPzeG77foTRYWrY6FlTn6tbsNbudSCaauHPr8bZW_5q7fc_xHr07fa3b1MakEOLAxqQBqTSkdyKXJ-QlCdZIwaPbAgCIGRory4J724SY604YBUzU4sOfqXesc6JpnhXTA6HKzvaByL7iV05RvDM-7GCOVkGaiS2WBehF2gJdWr44q6RRSpFab1_YumvNogoBWcAAae6MxuQswDgMyDsOIOHAE6hEywn4UhJEfBSSOo6B24LuphkdxTDyMI-xHoR9iMu6azZqgc936B49Cv-E
-->

## Pre-Test Conditions

### Test System CHFE, Test System CHFE-2
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device is active
* ng911 repository cloned to local storage
* (TLS) Generated own PCA-signed certificate and private key files (test_system.crt, test_system.key)
* (TLS) Certificate and key used by BRIDGE copied to local storage
* (TLS) PCA certificate copied to local storage
 
### BRIDGE
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device is active
* Device is in normal operating state
* IUT is initialized using IXIT config file
* No active calls


## Test Sequence
### Test Preamble

#### Test System CHFE
* Copy following XML scenario files to local storage:
```
  CHFE_BRIDGE_007.xml
```
* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_CHFE_BRIDGE interface - run following filter:
   * (TLS)
     > ip.addr == IF_CHFE_BRIDGE_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_CHFE_BRIDGE_IP_ADDRESS and sip


#### Test System CHFE-2
* Copy following XML scenario files to local storage:
```
  SIP_RECEIVE_basic_call_answer_and_drop_off.xml
```
* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_CHFE-2_BRIDGE interface - run following filter:
   * (TLS)
     > ip.addr == IF_CHFE-2_BRIDGE_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_CHFE-2_BRIDGE_IP_ADDRESS and sip

* Run SIP Service process (replace names in {} with values):
  * (TLS transport)
    >  sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
  --scenario test_suite/test_files/SIPp_scenarios/sip_service/CALLS/SIP_RECEIVE_basic_call_answer_and_drop_off.xml \
  --scenario-type auto \
  --bind-ip {IF_CHFE-2_BRIDGE} --bind-port 5061 \
  --remote-ip {IF_BRIDGE_CHFE-2} --remote-port 5061 \
  --tls-cert {CHFE-2_CERT_FILE_PATH} --tls-key {CHFE-2_KEY_FILE_PATH} \
  --tls-ca {PCA_CERT_FILE_PATH} \
  --protocol TLS

  * (TCP transport)
    > sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
  --scenario test_suite/test_files/SIPp_scenarios/sip_service/CALLS/SIP_RECEIVE_basic_call_answer_and_drop_off.xml \
  --scenario-type auto \
  --bind-ip {IF_CHFE-2_BRIDGE} --bind-port 5060 \
  --remote-ip {IF_BRIDGE_CHFE-2} --remote-port 5060 \
  --protocol TCP

### Test Body

#### Stimulus

Run SIP Service scenario (replace names in {} with values):
  * (TLS transport)
    >  sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
  --scenario test_suite/test_files/SIPp_scenarios/sip_service/BRIDGE_007/CHFE_BRIDGE_007.xml \
  --scenario-type auto \
  --bind-ip {IF_CHFE_BRIDGE} --bind-port 5061 \
  --remote-ip {IF_BRIDGE_CHFE} --remote-port 5061 \
  --tls-cert {CHFE_CERT_FILE_PATH} --tls-key {CHFE_KEY_FILE_PATH} \
  --tls-ca {PCA_CERT_FILE_PATH} \
  --set CHFE_tel {CHFE_tel_number} \
  --set IF_CHFE2_BRIDGE {IF_CHFE-2_BRIDGE} \
  --protocol TLS

  * (TCP transport)
    >  sudo python3 test_suite/services/stub_server/sip_service/sip_entry.py \
  --scenario test_suite/test_files/SIPp_scenarios/sip_service/BRIDGE_007/CHFE_BRIDGE_007.xml \
  --scenario-type auto \
  --bind-ip {IF_CHFE_BRIDGE} --bind-port 5060 \
  --remote-ip {IF_BRIDGE_CHFE} --remote-port 5060 \
  --set CHFE_tel {CHFE_tel_number} \
  --set IF_CHFE2_BRIDGE {IF_CHFE-2_BRIDGE} \
  --protocol TCP


Started process will:
1. Create and join the conference on the BRIDGE.
2. Send SIP REFER to BRIDGE to request adding Test System CHFE-2 to the conference.
3. Respond with 200 OK for all received SIP NOTIFY
6. End call by sending SIP BYE 10s after SIP REFER

#### Response
Using Wireshark verify if:
- The BRIDGE accepts the SIP REFER received from Test System CHFE and answers it with a SIP 200 OK
- (optional) After accepting SIP REFER the BRIDGE sends SIP NOTIFY to Test System CHFE containing:
  * `Event` header field with the value `refer`
  * `Content-Type` header field set to `message/sipfrag`
  * `Subscription-State` header field with the value `active`
  * message body containing `100 Trying`

- The BRIDGE invites the target of the SIP REFER by sending a SIP INVITE towards Test System CHFE-2 containing:
  * Request-URI set to the URI found in the `Refer-To` header field of the SIP REFER

- After receiving the SIP 200 OK from Test System CHFE-2, the BRIDGE sends a final SIP NOTIFY towards Test System CHFE containing:
  * `Event` header field with the value `refer`
  * `Content-Type` header field set to `message/sipfrag`
  * `Subscription-State` header field with the value `terminated`
  * message body containing `200 OK`

VERDICT:

* NOT RUN - if Test System CHFE-2 did not respond with SIP 200 OK
* PASSED – if all mandatory checks passed
* FAILED - any other cases

#### Example

```
sip:conference-contact@192.168.1.20:5060 is received from BRIDGE 302 response for the initial INVITE


(TCP transport) transaction:

INVITE sip:conference-contact@192.168.1.20:5060 SIP/2.0
Via: SIP/2.0/TCP 192.168.1.30:5060;branch=z9hG4bK-inv-33333
From: <sip:5551001@192.168.1.30:5060>;tag=chfebridge
To: <sip:conference-contact@192.168.1.20:5060>
Call-ID: chfeconference2@192.168.1.30:5060
CSeq: 1 INVITE
Contact: sip:5551001@192.168.1.30:5060
Call-Info: <urn:emergency:uid:callid:123ABCdefg123ABCdefg123ABCdefg12:test.com>;purpose=emergency-CallId
Call-Info: <urn:emergency:uid:incidentid:123ABCdefg123ABCdefg123ABCdefg12:test.com>;purpose=emergency-IncidentId
Max-Forwards: 70
Content-Type: application/sdp
Content-Length: ...
(SDP Offer)
-------------------------------------
SIP/2.0 200 OK
Via: SIP/2.0/TCP 192.168.1.30:5060;branch=z9hG4bK-inv-33333
From: <sip:5551001@192.168.1.30:5060>;tag=chfebridge
To: <sip:conference-contact@192.168.1.20:5060>;tag=bridge-tag-0
Call-ID: chfeconference2@192.168.1.30:5060
CSeq: 1 INVITE
Contact: <sip:conference-contact@192.168.1.20:5060>;isfocus
Content-Type: application/sdp
Content-Length: ...
(SDP Answer)
-------------------------------------
(SIP ACK from Test System CHFE)
-------------------------------------
REFER sip:conference-contact@192.168.1.20:5060 SIP/2.0
Via: SIP/2.0/TCP 192.168.1.30:5060;branch=z9hG4bK-refer-44444
From: <sip:5551001@192.168.1.30:5060>;tag=chfebridge
To: <sip:conference-contact@192.168.1.20:5060>;tag=bridge-tag-0
Call-ID: chfeconference2@192.168.1.30:5060
CSeq: 2 REFER
Refer-To: <sip:CHFE-2@192.168.1.10:5060>;serviceurn="urn:service:sos"
Referred-By: <sip:5551001@192.168.1.30:5060>
Contact: sip:5551001@192.168.1.30:5060
Max-Forwards: 70
Content-Length: 0
-------------------------------------
SIP/2.0 200 OK
Via: SIP/2.0/TCP 192.168.1.30:5060;branch=z9hG4bK-refer-44444
From: <sip:5551001@192.168.1.30:5060>;tag=chfebridge
To: <sip:conference-contact@192.168.1.20:5060>;tag=bridge-tag-0
Call-ID: chfeconference2@192.168.1.30:5060
CSeq: 2 REFER
Contact: <sip:conference-contact@192.168.1.20:5060>;isfocus
Content-Length: 0
-------------------------------------
NOTIFY sip:5551001@192.168.1.30:5060 SIP/2.0
Via: SIP/2.0/TCP 192.168.1.20:5060;branch=z9hG4bK-notify-55555
From: <sip:conference-contact@192.168.1.20:5060>;tag=bridge-tag-0
To: <sip:5551001@192.168.1.30:5060>;tag=chfebridge
Call-ID: chfeconference2@192.168.1.30:5060
CSeq: 1 NOTIFY
Contact: <sip:conference-contact@192.168.1.20:5060>;isfocus
Event: refer
Subscription-State: active;expires=60
Max-Forwards: 70
Content-Type: message/sipfrag;version=2.0
Content-Length: 20

SIP/2.0 100 Trying
-------------------------------------
SIP/2.0 200 OK
Via: SIP/2.0/TCP 192.168.1.20:5060;branch=z9hG4bK-notify-55555
From: <sip:conference-contact@192.168.1.20:5060>;tag=bridge-tag-0
To: <sip:5551001@192.168.1.30:5060>;tag=chfebridge
Call-ID: chfeconference2@192.168.1.30:5060
CSeq: 1 NOTIFY
Contact: sip:5551001@192.168.1.30:5060
Content-Length: 0
-------------------------------------
(BRIDGE -> Test System CHFE-2)

INVITE sip:CHFE-2@192.168.1.10:5060 SIP/2.0
Via: SIP/2.0/TCP 192.168.1.20:5060;branch=z9hG4bK-inv-11111
From: <sip:conference-contact@192.168.1.20:5060>;tag=bridge-tag-1
To: <sip:CHFE-2@192.168.1.10:5060>
Call-ID: call-12345@192.168.1.20
CSeq: 1 INVITE
Contact: <sip:conference-contact@192.168.1.20:5060>;isfocus
Call-Info: <urn:emergency:uid:callid:123ABCdefg123ABCdefg123ABCdefg12:test.com>;purpose=emergency-CallId
Call-Info: <urn:emergency:uid:incidentid:123ABCdefg123ABCdefg123ABCdefg12:test.com>;purpose=emergency-IncidentId
Max-Forwards: 70
Content-Type: application/sdp
Content-Length: ...
(SDP Offer)
-------------------------------------
(SIP 200 OK Test System CHFE-2 -> BRIDGE
-------------------------------------
(SIP ACK BRIDGE -> Test System CHFE-2
-------------------------------------
NOTIFY sip:5551001@192.168.1.30:5060 SIP/2.0
Via: SIP/2.0/TCP 192.168.1.20:5060;branch=z9hG4bK-notify-66666
From: <sip:conference-contact@192.168.1.20:5060>;tag=bridge-tag-0
To: <sip:5551001@192.168.1.30:5060>;tag=chfebridge
Call-ID: chfeconference2@192.168.1.30:5060
CSeq: 2 NOTIFY
Contact: <sip:conference-contact@192.168.1.20:5060>;isfocus
Event: refer
Subscription-State: terminated;reason=noresource
Max-Forwards: 70
Content-Type: message/sipfrag;version=2.0
Content-Length: 16

SIP/2.0 200 OK
-------------------------------------
SIP/2.0 200 OK
Via: SIP/2.0/TCP 192.168.1.20:5060;branch=z9hG4bK-notify-66666
From: <sip:conference-contact@192.168.1.20:5060>;tag=bridge-tag-0
To: <sip:5551001@192.168.1.30:5060>;tag=chfebridge
Call-ID: chfeconference2@192.168.1.30:5060
CSeq: 2 NOTIFY
Contact: sip:5551001@192.168.1.30:5060
Content-Length: 0
-------------------------------------
```

### Test Postamble

#### Test System CHFE, Test System CHFE-2

* Stop the SIP service process started by `sip_entry.py` if still running
* Archive generated logs
* Stop packet capture
* Disconnect test interfaces

#### BRIDGE

* Restore the default interface configuration

## Post-Test Conditions

### Test System CHFE, Test System CHFE-2

* Test tools are stopped
* Test interfaces are disconnected

### BRIDGE

* Device is connected back to the default configuration
* Device is in normal operating state

## Sequence Diagram

<!--
https://mermaid.live/edit#pako:eNqlVW1v2kgQ_iujPaEkkh3ZplDYkyKlBO5QlRcFWiknf9nujsk2eJebXdNSxH-vbOO8Ab1U920Zzz7zzPMMO2smrULGWRiGqZHWZHrGUwOQayJL59JbchwyMXeYmiqp1Vproz2H9ZG_xxyPOBwpQQ9HAaRsbu1DynjK5Fw4p2XKNptWKzWpcfhvgUbihRYzEnlZA6DVgtEQFoK8lnohjHd1_FkEBn-PhiAcTNF5mKycx7yK7WZ-uB1f_FXlbk_H40_Tk_2IyT7IMCmZlulX1iPYJVIVD7aAHG4IpTVKe20N37kPklB4dCCMgq9WGwcDazKksvEauCpzdtbgTcY3ML76PJ4OwekFf8oeiVL6FRxPLm7gOsuQto3UN8OzsxKpBmhHCVzaJSqYYr6wJEjPV3A8sMYL6fkr5LH6o9P_U7vMysKdHGR1PvjYiPFWzmP1JrpJFMH1x7fxC6AEPDfu2yPir7keMm47RQ-Ps-EtaLPUHh-dPwB-OxwNb_d0eosZUji1W_4VyH813bDck3B1PR2P7uB4uETjOVCJHkAcRTCllTazACbFFydJL8rZCydeeOQgpNdLPKzMy7JP4tQ5Qf1X4I0mDo1yz_31dqtOeRJKgfblyd8jyFeD_aKlZHdKapjfMP35FD31l-xtsJ67F2Oyj88b5uQ880hAKFEvtZk1-BnZ5olocuHy02RaSQaZNmLeOPhN-3tI2VZ59puG19f2m-2Rcm2ER3UC_9fx3acPFNmFA5tlICoROu6w7B_uhodlPkThpdI7j-dT_Y6DufBIB5vcX_55dRawGWnFuKcCA5Yj5aL8ydblxZRVqytlHFJGqIrvYbnCQmnnlkrPNixgC2H-sTZvIMgWs3vGq1UYsGKhhG-W2WOU0CikgS2MZ7z9rluBML5m3xlP4tN-3I6juPs-ipJ21A3YivGwnUSncdLutztRrxP3484mYD-qsvFpu_eu1-32O0mv343jXhIwUXg7WRnZkEKlvaXLeodXq7yhNqy-bJltfgJHM1xv
-->


![image](../_assets/BRIDGE/TD_BRIDGE_007_Sequence_Diagram.png)

## Comments

Version:  010.3f.5.0.0

Date:     20261201

## Footnotes
[^1]: SIPp - tool for SIP packet simulations. Official documentation: https://sipp.sourceforge.net/doc/reference.html#Getting+SIPp

[^2]: Wireshark - tool for packet tracing and analysis. Official website: https://www.wireshark.org/download.html

[^3]: Wireshark configuration to decrypt TLS packets: https://www.zoiper.com/en/support/home/article/162/How%20to%20decode%20SIP%20over%20TLS%20with%20Wireshark%20and%20Decrypting%20SDES%20Protected%20SRTP%20Stream

[^4]: TLS v1.3 session keys logging + Wireshark configuration to decrypt traffic: https://my.f5.com/manage/s/article/K50557518