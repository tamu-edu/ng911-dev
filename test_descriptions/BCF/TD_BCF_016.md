# Test Description: TD_BCF_016

## Overview
### Summary
Verification of JWS Protected Header algorithm and certificate chain in LogEvents, and JWS algorithm enforcement for policies retrieval

### Description
Test covers that BCF, when sending LogEvents to the Logging Service, forms a JWS Protected Header that:
* contains exactly one "alg" field set to "EdDSA" (signed) or "none" (unsigned)
* for signed LogEvents — includes the signing entity's X.509 certificate with all intermediate certificates up to the 
  trusted root, either by value (x5c) or by reference (x5u + x5t#S256)

Test covers that BCF correctly enforces JWS algorithm requirements during policies retrieval

### References
* Requirements : RQ_BCF_203, RQ_BCF_205
* Test Case    : TC_BCF_016

### Requirements
IXIT config file for IUT

### HTTP transport types
Test can be performed with 2 different SIP and HTTP transport types. Steps describing actions for specific one are marked as following:
- (TLS) - used by default inside ESInet on production environment
- (TCP) - used if default TLS is not possible

## Configuration
### Implementation Under Test Interface Connections
<!-- Identify each of the FEs that are part of the configuration and how they are connected -->
* Test System OSP
  * IF_OSP_BCF - connected to IF_BCF_OSP
* Test System ESRP
  * IF_ESRP_BCF - connected to IF_BCF_ESRP
* BCF
  * IF_BCF_OSP - connected to IF_OSP_BCF
  * IF_BCF_ESRP - connected to IF_ESRP_BCF
  * IF_BCF_LOG - connected to IF_LOG_BCF 
  * IF_BCF_PS - connected to IF_PS_BCF
* Test System Logging Service
  * IF_LOG_BCF - connected to IF_BCF_LOG
* Test System Policy Store
  * IF_PS_BCF - connected to IF_BCF_PS

### Test System Interfaces
<!-- Identify each of the test system interfaces and whether it will be in active or monitor mode -->
* Test System OSP
  * IF_OSP_BCF - Active
* Test System ESRP
  * IF_ESRP_BCF - Active
* BCF
  * IF_BCF_OSP - Active
  * IF_BCF_ESRP - Active
  * IF_BCF_LOG - Active
  * IF_BCF_PS - Active
* Test System Logging Service
  * IF_LOG_BCF - Active
* Test System Policy Store
  * IF_PS_BCF - Active

### Connectivity Diagram
<!--
https://mermaid.live/edit#pako:eNqNksFq4zAQhl9FDIRcnGDLm9gRZQ_bbUshpSbqaREU1VYdUVsKsrzb1PjdKzupG6dQ1gehmd_zz6dhGkh1JoDAZNJIJS1BzdRuRSmmBE0zbl6mHmJQaP3CgDBIC15VMmXQtpMJU8-F_pduubFovWEKue_2-vGeJo-_Lq8vZrOfLnK3LjOoV3RzLnepQe8S6_ubo-xuXWakJvQoJvRTO5xV_ZQbvtuiB1FZRPeVFSUauo_5DjmhMqa-Kf5kO-M_Kf_SfZBPqM8pxg8fP_5LLqH_R7vWeS5Vjqgwf2UqRj6jUTqjw9S-MUt0IdM9olabsdPp3J0ReJAbmQGxphYelMKUvAuh6UcD_Tq57XFXI7L6ddat1SzVhTYMmGpd_Y6rP1qXQJ55UTkPo-t8O0T1LuNW_JbcMZ7841oLc6lrZYEEfuABr62me5V-kIhMOva7w373a953AtLAqytZxvNVEMR4FcU4XuB46cEeSITnePUjDBfYx4HvR0HrwVvP5s8jHIVxFGK8CFdh5C8_0K76Rkey9h19CvwN
-->

![image](../_assets/BCF/TD_BCF_016_Connectivity_Diagram.png)


## Pre-Test Conditions

### Test System OSP/Test System ESRP/Test System Logging Service/Test System Policy Store
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device is active
* ng911 repository cloned to local storage
* (TLS) Generated own PCA-signed certificate and private key files (test_system.crt, test_system.key)
* (TLS) Certificate and key used by BCF copied to local storage
* (TLS) PCA certificate copied to local storage

### BCF
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device configured to use Test System Logging Service as a Logging Service
* Device is active
* Device is in normal operating state
* IUT is initialized using IXIT config file
* IUT has no locally provisioned access rights for emergency-ElementState subscriptions - access is granted exclusively via a valid ElementState policy fetched from the Policy Store (Variation 2).

## Test Sequence
### Test Preamble

#### Test System OSP
* Install SIPp by following steps from documentation[^1]
* Copy following XML scenario file to local storage:

  `SIP_INVITE_with_CANCEL.xml`

* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode SIP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_OSP_BCF interface - run following filter:
   * (TLS)
     > ip.addr == IF_OSP_BCF_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_OSP_BCF_IP_ADDRESS and sip

#### Test System ESRP
* Install SIPp by following steps from documentation[^1]
* Copy following XML scenario file to local storage:

  `SIP_SUBSCRIBE_ElementState.xml`

* Edit `SIP_SUBSCRIBE_ElementState.xml` and replace `[service]@[remote_ip]:[remote_port]` with FQDN/IP of the BCF
* Install Wireshark[^2]
* (TLS v1.2) Configure Wireshark to decode SIP and HTTP over TLS, use tests system and IUT certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode SIP and HTTP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_ESRP_BCF interface - run following filter:
   * (TLS)
     > ip.addr == IF_ESRP_BCF_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_ESRP_BCF_IP_ADDRESS and (sip or http)

#### Test System Logging Service
* Install Wireshark[^2]
* Install OpenSSL v1.1.1 or higher[^5].
* (TLS v1.2) Configure Wireshark to decode HTTP over TLS, use tests system and BCF certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode HTTP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_LOG_BCF interface - run following filter:
   * (TLS)
     > ip.addr == IF_LOG_BCF_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_LOG_BCF_IP_ADDRESS and http
* The Logging Service must be configured to accept and process HTTP POST requests. To verify this manually, you can simulate a listening HTTP endpoint on port 8080 using command in the terminal:
    * Step 1 - Prepare logEventId and JSON body
      ```
      ID="urn:emergency:uid:logid:$(date +%s%N):logger.state.pa.us"
      BODY="{\"logEventId\":\"$ID\"}"
      ```
    * Step 2 - Run server:
      * (TLS)
      ```
      python3 http_entry.py --ip IF_LOG_BCF --port 4443 --role RECEIVER --path /LogEvents --method POST --body "$BODY" --content_type application/json --response_code 201 --server_cert /tmp/cert.crt --server_key /tmp/cert.key
      ```
      * (TCP)
      ```
      python3 http_entry.py --ip IF_LOG_BCF --port 8080 --role RECEIVER --path /LogEvents --method POST --body "$BODY" --content_type application/json --response_code 201
      ```
    * Step 3 - In another terminal, send a POST request to verify it is working:
      * (TLS)
      ```
      curl -k -X POST https://localhost:4443/LogEvents -d '{"log":"test"}'
      ```   
      * (TCP)
      ```
      curl -X POST http://localhost:8080/LogEvents -d '{"log":"test"}'
      ```   

#### Test System Policy Store
* Install Wireshark[^2]
* Copy following XML file to local storage:
  ```
    XACML_ElementState.xml 
  ```
* Edit the `XACML_ElementState.xml` scenario file, find and change following string values:
  * `ALLOWED_FQDN` -> change to FQDN of the Test System ESRP
  * `IUT_FQDN` -> change to FQDN of the BCF
* Note: The XACML payload within `XACML_ElementState.xml` must be kept as minimal and basic as possible. Since this test focuses on JWS algorithm enforcement, we must prevent false test failures caused by the IUT's potential lack of advanced XACML parsing capabilities.
* (TLS v1.2) Configure Wireshark to decode HTTP over TLS, use tests system and BCF certificate keys [^3]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode HTTP over TLS [^4]
* Using Wireshark on 'Test System' start packet tracing on IF_PS_BCF interface - run following filter:
   * (TLS)
     > ip.addr == IF_PS_BCF_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_PS_BCF_IP_ADDRESS and http
* Prepare certificate files to be used for JWS generation:
  * Variation 2 (unsupported algorithm for JWS - RSA):
    ```
    openssl genrsa -out test_system.key 2048
    ```
    ```
    openssl req -new -key test_system.key -out test_system.csr -sha256 -subj "/C=US/ST=Texas/L=College Station/O=TAMU/CN=ps.ng911.dev.lab"
    ```
    ```
    openssl req -in test_system.csr -CA PCA.crt -CAkey PCA.key -CAcreateserial -out test_system.crt -days 1 -sha256
    ```
  * Variation 3 (correct algorithm - EdDSA):
    ```
    openssl genpkey -algorithm Ed448 -out test_system.key
    ```
    ```
    openssl req -new -key test_system.key -out test_system.csr -subj "/C=US/ST=Texas/L=College Station/O=TAMU/CN=ps.ng911.dev.lab"
    ```
    ```
    openssl req -in test_system.csr -CA PCA.crt -CAkey PCA.key -CAcreateserial -out test_system.crt -days 1
    ```
* The Policy Store must be configured to accept and process HTTP GET requests.
  * For Variation 2 and 3 (ElementState Policy), generate JWS object and save to file jws.json example:
  ```
  python3 -m main generate_jws XACML_ElementState.xml --cert test_system.crt --key test_system.key --output_file jws.json
  ```
  * For Variation 2 and 3 (ElementState Policy), simulate a listening HTTP endpoint on port 8080:
  * (TLS):
    * `python3 http_entry.py --ip IF_PS_BCF --port 4443 --role RECEIVER --path /Policies?policyType=ElementState --method GET --body jws.json --server_cert test_system.crt --server_key test_system.key`
  * (TCP):
    * `python3 http_entry.py --ip IF_PS_BCF --port 8080 --role RECEIVER --path /Policies?policyType=ElementState --method GET --body jws.json`

    
### Test Body

#### Variations
1. JWS with LogEvents sent by the BCF
2. Rejecting ElementState policy JWS signed by a certificate using an unsupported algorithm (RSA)
3. Applying ElementState XACML policies from a correct JWS (EdDSA)

#### Stimulus

##### Variation 1
Run SIPp scenario by using following command on Test System OSP, example:
  * (TLS transport)
    ``` 
    sudo sipp -t l1 -i IF_OSP_BCF_IPv4 -p 5061 -bind_local -tls_cert test_system.crt -tls_key test_system.key -sf \
    SIP_INVITE_with_CANCEL.xml IF_BCF_OSP_IPv4:5061
    ```
  * (TCP transport)
    ```
    sudo sipp -t t1 -i IF_OSP_BCF_IPv4 -p 5060 -bind_local -sf SIP_INVITE_with_CANCEL.xml IF_BCF_OSP_IPv4:5060
    ```

##### Variations 2-3
1. Restart BCF to trigger fetching policies from the Test System Policy Store
2. From 'Test System ESRP' start subscription to emergency-ElementState event - run following SIPp scenario file, example command:
  * (TLS transport)
    ``` 
    sudo sipp -t l1 -timeout 7s -i IF_ESRP_BCF_IPv4 -p 5061 -bind_local -tls_cert test_system.crt -tls_key test_system.key -sf \
    SIP_SUBSCRIBE_ElementState.xml IF_BCF_ESRP_IPv4:5061
    ```
  * (TCP transport)
    ```
    sudo sipp -t t1 -timeout 7s -i IF_ESRP_BCF_IPv4 -p 5060 -bind_local -sf SIP_SUBSCRIBE_ElementState.xml IF_BCF_ESRP_IPv4:5060
    ```

#### Response

##### Variation 1

Using traced packets on Wireshark check:
* If BCF sends HTTP POST to Test System Logging Service with JWS body. Then decode JWS fields from Base64url and verify the following:
  * The "payload" field decoded from Base64url contains a valid LogEvent JSON object (e.g. CallSignalingMessageLogEvent). This confirms the JWS wraps actual LogEvent content.
  * Decode the "protected" field from Base64url into a raw string;
  * Verify that the raw decoded string contains the exact substring "alg" only once (to prevent duplicate key injection like {"alg": "none", "alg": "EdDSA"} );
  * Parse the raw string into a JSON object and verify the value of the "alg" field is either:
    * "none";
    * "EdDSA";
    * no other values are permitted for the "alg" field.

  * If "protected" contains "alg": "none":
    * check that "signature" is an empty string
  
  * If "protected" contains "alg": "EdDSA":
    * check if "signature" contains non-empty string value
    * using PCA-signed key file used by BCF verify if JWS object is properly signed, use decode_jws method, example command:
      
    ```
           python3 -m main decode_jws JWS_FILE_PATH --key BCF.key --password pass123
    ```

    * verify if method did not return any decoding errors
    * verify if key file used by BCF for JWS signing is Edwards-curve Digital Signature Algorithm with Curve448, run example command:
    ```
       openssl pkey -in BCF.key -text -noout
    ```
      Command must return "ED448", example:
    ```
    ED448 Private-Key:
    priv:
        cb:18:b3:9a:3a:09:ba:87:ad:86:79:0c:84:08:79:
        2a:16:31:76:19:a1:0f:92:1e:11:e5:7f:2c:7a:01:
        66:7e:f8:2a:04:47:8a:da:25:c2:c8:99:3a:52:20:
        37:54:a5:ea:d9:1d:a0:70:29:d8:3b:20
    pub:
        07:cc:7b:cc:d0:ff:e6:1c:79:fc:65:df:18:fc:f2:
        89:15:db:68:6a:08:2c:b6:7d:20:45:e8:81:64:b6:
        4c:8f:62:f1:63:df:f5:b3:38:ea:14:d4:28:0a:2b:
        88:62:7d:32:ed:c3:ab:8d:fc:a3:e0:80
    ```
    * The Protected Header shall contain one of the following keys:
      * `x5c` - with value being an array with X.509 certificate and all intermediate certificates up to one signed 
        by the trusted root. Example:
      ```
        {
            "alg": "EdDSA",
            "x5c": ["BASE64_CERT", "BASE64_INTERMEDIATE_CERT"]
        }
      ```
      * `x5u` with string value containing a valid URL pointing to a certificate chain.
        `x5u` field MUST be used with `x5t#S256` field - the SHA-256 thumbprint of the certificate, to allow detection of when the certificate chain needs to be retrieved. Example:
          ```
          {
          "alg": "EdDSA",
          "x5u": "https://certs.example.agency.gov/bcf-signing.crt",
          "x5t#S256": "BASE64URL_SHA256_THUMBPRINT"
          }
          ```
        * Verify the `x5u` URL is resolvable and download the certificate chain (respons 200):
            ```
            curl -o cert_chain.pem <x5u_URL_value>
            ```
        * Verify the downloaded chain is complete up to the PCA root — inspect certificates in the chain
        * Extract the leaf certificate (first in chain) and compute its SHA-256 thumbprint:
           ```
          openssl x509 -in cert_chain.pem -outform DER | openssl dgst -sha256 -binary | base64 | tr '+/' '-_' | tr -d '='
          ```
          Output MUST match the value in "x5t#S256" field of the Protected Header

##### Variation 2

Using traced packets on Wireshark check:
* If the BCF successfully rejected the policy due to the unsupported JWS algorithm (RSA) - the SIP SUBSCRIBE request from Test System ESRP is rejected with a SIP error - 603
   (Decline) or 403 (Forbidden).

##### Variation 3

Using traced packets on Wireshark check:
* If the BCF successfully validated the required JWS algorithm (EdDSA) - the SIP SUBSCRIBE request from Test System ESRP is accepted and the BCF sends a SIP NOTIFY (Event: emergency-ElementState) back to the Test System ESRP.

VERDICT:
* PASSED - if all checks passed
* FAILED - any other cases (Note: Test failures explicitly caused by the IUT's inability to parse the XACML payload - if XACML is not yet fully implemented by the IUT - shall not result in a FAILED verdict for this specific JWS algorithm test).

### Test Postamble
#### Test System OSP/Test System ESRP
* stop SIPp (if still running)
* stop Wireshark (if still running)
* archive all logs generated
* disconnect interfaces from IUT
* (TLS) remove certificates

#### Test System Logging Service/Test System Policy Store
* stop Wireshark (if still running)
* archive all logs generated
* disconnect interfaces from IUT
* (TLS) remove certificates

#### BCF
* restore default configuration
* disconnect interfaces from Test Systems
* reconnect interfaces back to default

## Post-Test Conditions
### Test System OSP/Test System ESRP/Test System Logging Service/Test System Policy Store
* Test tools stopped
* interfaces disconnected from IUT

### BCF
* device connected back to default
* device in normal operating state

## Sequence Diagram
<!--
https://mermaid.live/edit#pako:eNrNVm1v4kYQ_iujrVCICjljSAJbJRU4kNKS2GJ96Yv8ZW89mO2ZXW53SUNR_ntl-5wiSK9VeyfVHyzt7jMzz8w8a8-OCJ0ioaTdbidKaLWQGU0UwEoao81QOG0shQXPLSaqBDUaO6mko7A7cUtc4QmFk5Sb9yctSEiu9fuE0ISInFsrRUKenxuNRCXK4ocNKoE3kmeGr4oYAGtunBRyzZWDkEXALcRoHbCtdbgqto5xYzY_AhZ7x8hRMCmAo2ByfDYLbw-dzHSWSZUBQ_MoBR7bROzQJNK5FFtgThsskiwsGg24-sfPi8nDcD4dxtPwHjr0X_u51w5BP6IpKteCiFF44EZyJ7WCDn3J8DfplvD9j6yyClnUvr4eBRMKbBrB9P5hGo-hyW4iCBcLNKcVrHqPgkn7-jpkUQXueB7EZitVVqdfAWbhLYXv4jiCKGQxvJnpbPyIylloBjzPmcwUz3Opsju0lmdYn3-MNQtva0qlE9_rQGCQO0yhWWOBbYRAaxebPN-WuWF6WtM4KEXparhwaMD3wKIAwZXA3IJbIphCm9a9Wo5geB-MZ68m73sehD98rr77X6jvPoVxjitUjjnusNZsqYGpEtoYFA6GeaaNdMsVNOdseHrotyzHHK3jxsH0bQxOgzMyy9DAunK4QCeWR0IouJQtvB3H8KaMLdF-W9nE2zVe7ZOrLCN20PyizPB1oVj4aRjczUqOYGWmyo6_QrW4-gZ_ReFsza85Tm_YEKQt2y3NnliKz8d-z9nbEQvm09EYmqXSKOAKTYZKbNv7dE_3My2cVOYXXhduUORSIWgDPa8LE23eyTRF9bnU0qXwZeTS_YRcgmOxlEX938ulav2nBFOQLP8X63Uu0UJ9L6rI_1UoLRg_raVBS6F74Xl_oZv6e_La2X0YTyc__20YtnlnhZHropXtco8CF04-4lfng2-wInG1x-Ewo4oDaZHMyJRQZzbYIis0K14sya6wSkj5408IhYQYTDdP7WIAaAuda5OQRD2TFllz9YvWK0LL2aFFjN5ky5fVZp1yV88Cf2JQpWgCvVGO0HO_RfjGabZVoiaCqXTa3FUjSzm5lIEI3ZEnQi-9s0F_0Pcuu_55v9cbdFpkS2i75591_c7lwL_snA8Gg95F77lFfi-5dc46XW_Q7_e7F36_3zv3OzW1cRnpI7PnPwAdocCl
-->

![image](../_assets/BCF/TD_BCF_016_Sequence_Diagram.png)


## Comments

Version:  010.3d.5.0.0

Date:     20261123


## Footnotes

[^1]: SIPp - tool for SIP packet simulations. Official documentation: https://sipp.sourceforge.net/doc/reference.html#Getting+SIPp

[^2]: Wireshark - tool for packet tracing and anaylisis. Official website: https://www.wireshark.org/download.html

[^3]: Wireshark configuration to decrypt TLS packets: https://www.zoiper.com/en/support/home/article/162/How%20to%20decode%20SIP%20over%20TLS%20with%20Wireshark%20and%20Decrypting%20SDES%20Protected%20SRTP%20Stream

[^4]: TLS v1.3 session keys logging + Wireshark configuration to decrypt traffic: https://my.f5.com/manage/s/article/K50557518

[^5]: OpenSSL v1.1.1 or higher - toolkit required for TLS operations and certificate/key handling. Official website and downloads: https://www.openssl.org/source/ . Installation documentation: https://github.com/openssl/openssl/blob/master/INSTALL.md
