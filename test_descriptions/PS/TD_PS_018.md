# Test Description: TD_PS_018

<!-- Group with TD_LOG_008 (RQ_LOG_218 / LOG) - same procedure, Policy objects posted to /Policies instead of LogEvents to /LogEvents
 Req IDs in Group - RQ_LOG_218, RQ_PS_145 -->

## Overview
### Summary
Support of JWS certificates provided by value or reference

### Description
Test covers support of Policy JWS certificates provided by value or by reference

### References
* Requirements : RQ_PS_145
* Test Case    : TC_PS_018

### Requirements
IXIT config file for Policy Store

### HTTP transport types
Test can be performed with 2 different HTTP transport types. Steps describing actions for specific one are marked as following:
- (TLS) - used by default inside ESInet on production environment
- (TCP) - used if default TLS is not possible

## Configuration
### Implementation Under Test Interface Connections
<!-- Identify each of the FEs that are part of the configuration and how they are connected -->
* Policy Store (PS)
  * IF_PS_ESRP - connected to Test System ESRP IF_ESRP_PS
  * IF_PS_LIS - connected to Test System LIS IF_LIS_PS
* Test System ESRP
  * IF_ESRP_PS - connected to IUT IF_PS_ESRP
* Test System LIS
  * IF_LIS_PS - connected to IUT IF_PS_LIS

### Test System Interfaces
<!-- Identify each of the test system interfaces and whether it will be in active or monitor mode -->
* Policy Store (PS)
  * IF_PS_ESRP - Active
  * IF_PS_LIS - Active
* Test System ESRP
  * IF_ESRP_PS - Active
* Test System LIS
  * IF_LIS_PS - Active

### Connectivity Diagram
<!--
https://mermaid.live/edit#pako:eNp1Ul1rwkAQ_CvHPieSy4cxR-lLa0FIIXg-1StyTc4kmNzJ5UK14n8vOastke7bzs7MDsueIFeFAAKu6zKZK7mtS8IkQqYSrSCo4Ho3tI1SO4LyhnddnTNp2dtGfeYV1waly4GDUNd_lJrvK7SimzldZmsGK9EZRI-dES0aIAbvF-5QixdL22T0gglZjIwyumaQqabOj4gapcVYn9FNuqBjyG76x3JlFaNog8fIOV3Q-2C_idGD6z7erbvp_o7TBQUHSl0XQIzuhQOt0C0fWjgNOgb23AwIYqBF0R_c4fBurhqlGTB5Bgf2XL4p1V4ttOrLCsiWN51woN8X3IjnmpeatzdUC1kI_aR6aYDgxLMmQE5wAOL6s0kc4yiIZqHnx4kXTB04AsFhNJmGkZcE_swLwySIzw582cV4gv3QC3EUxQH2PYxjB3hvFD3K_BpLFLVR-vXyVPa3ruHmdvKT7fwNpq6_4A
-->

![image](../_assets/PS/TD_PS_018_Connectivity_Diagram.png)


## Pre-Test Conditions
### Test System ESRP / Test System LIS
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Device is active
* ng911 repository cloned to local storage
* Generated own PCA-signed certificate and private key files (test_system.crt, test_system.key)
* (TLS) Certificate and key used by Policy Store copied to local storage
* (TLS) PCA certificate copied to local storage

### Policy Store (PS)
* Interfaces are connected to network
* Interfaces have IP addresses assigned by DHCP
* Default configuration is loaded
* IUT is initialized with steps from IXIT config file
* Device is active
* Device is in normal operating state

## Test Sequence

### Test Preamble

#### Test System ESRP
* Install Wireshark[^1]
* (TLS v1.2) Configure Wireshark to decode HTTP over TLS, use tests system and PS certificate keys [^2]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode HTTP over TLS [^3]
* Install Openssl[^4]
* Using Wireshark on 'Test System' start packet tracing on IF_ESRP_PS interface - run following filter:
   * (TLS)
     > ip.addr == IF_ESRP_PS_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_ESRP_PS_IP_ADDRESS and http
* merge contents of ESRP PCA-signed certificate file (test_system.crt) with PCA certificate into one text file, save as cert_chain.pem
* prepare JWS JSON message bodies for all variations:
1. Generate JWS:
```
python3 -m main generate_jws Policy_object_OriginationRoutePolicy.json --cert cert_chain.pem --key test_system.key --output_file var1.json
```

2. Generate JWS replacing IF_ESRP_PS_IP_OR_FQDN with IP address of IF_ESRP_PS interface or FQDN of Test System ESRP:
```
python3 -m main generate_jws Policy_object_OriginationRoutePolicy.json --cert cert_chain.pem --key test_system.key --cert_url https://IF_ESRP_PS_IP_OR_FQDN:8443/cert_chain.pem --disable_cert_url_checks --output_file var2.json
```

3. Merge contents of ESRP certificate with PCA certificate into one text file (cert_chain.pem, see above), then generate JWS signed with the cert_chain key:
```
python3 -m main generate_jws Policy_object_OriginationRoutePolicy.json --cert incorrect_cert_chain.pem --key cert_chain.pem --output_file var3.json
```

Edit generated `var3.json` file: Decode base64url contents of `protected` header field of `var3.json` file, replace string of ESRP certificate with e.g. `test_fail`. Then encode back to base64url and save `var3.json`

4. Merge contents of ESRP PCA-signed certificate file (test_system.crt) with PCA certificate into one text file, save as cert_chain.pem (see above), then generate JWS:
```
python3 -m main generate_jws Policy_object_OriginationRoutePolicy.json --cert broken_cert_chain.pem --key test_system.key --output_file var4.json
```

Edit generated `var4.json` file: Decode base64url contents of `protected` header field of `var3.json` file, replace string of PCA certificate with e.g. `test_fail`. Then encode back to base64url and save `var4.json`

5. Generate JWS:
```
python3 -m main generate_jws Policy_object_OriginationRoutePolicy.json --cert test_system.crt --key test_system.key --cert_url https://test.incorrect.example.123.com --disable_cert_url_checks --output_file var5.json
```

6. Generate JWS replacing IF_LIS_PS_IP_OR_FQDN with IP address of IF_LIS_PS interface or FQDN of Test System LIS:
```
python3 -m main generate_jws Policy_object_OriginationRoutePolicy.json --cert test_system.crt --key test_system.key --cert_url https://IF_LIS_PS_IP_OR_FQDN:8443/self-signed-cert.pem --disable_cert_url_checks --output_file var6.json
```

7. Generate JWS replacing IF_LIS_PS_IP_OR_FQDN with IP address of IF_LIS_PS interface or FQDN of Test System LIS:
```
python3 -m main generate_jws Policy_object_OriginationRoutePolicy.json --cert test_system.crt --key test_system.key --cert_url https://IF_LIS_PS_IP_OR_FQDN:8443/incorrect_cert_chain.pem --disable_cert_url_checks --output_file var7.json
```


#### Test System LIS
* Install Wireshark[^1]
* (TLS v1.2) Configure Wireshark to decode HTTP over TLS, use tests system and PS certificate keys [^2]
* (TLS v1.3) Configure logging of session keys and configure Wireshark to decode HTTP over TLS [^3]
* merge contents of ESRP PCA-signed certificate file (test_system.crt) with PCA certificate into one text file, save as `cert_chain.pem`
* Install Openssl[^4]
* generate self-signed certificate, run following commands:
```
openssl genpkey -algorithm Ed448 -out self-signed-key.pem
openssl req -x509 -new -key self-signed-key.pem -out self-signed-cert.pem -days 1 -subj "/C=US/ST=State/L=City/O=Organization/OU=OrgUnit/CN=localhost"
```
* merge contents of generated self-signed certificate (self-signed-cert.pem) with PCA certificate into one text file, save as `incorrect_cert_chain.pem`

* Using Wireshark on 'Test System' start packet tracing on IF_LIS_PS interface - run following filter:
   * (TLS)
     > ip.addr == IF_LIS_PS_IP_ADDRESS and tls
   * (TCP)
     > ip.addr == IF_LIS_PS_IP_ADDRESS and http
* Copy cert chain files generated on Test System ESRP:
  * `cert_chain.pem`
  * `self-signed-cert.pem`
  * `incorrect_cert_chain.pem`
* Run server using cert files depending on variations:
  * (Variation 2) Replace {FILE} with `cert_chain.pem`
  * (Variation 6) Replace {FILE} with `self-signed-cert.pem`
  * (Variation 7) Replace {FILE} with `incorrect_cert_chain.pem`
  * (TLS)
  ```
  python3 http_entry.py --ip IF_LIS_PS --port 443 --role RECEIVER --path /{FILE} --method GET \
  --body file.{FILE} --content_type application/pem-certificate-chain --response_code 200 --server_cert test_system.crt --server_key test_system.key
  ```
  * (TCP)
  ```
  python3 http_entry.py --ip IF_LIS_PS --port 80 --role RECEIVER --path /{FILE} --method GET \
  --body file.{FILE} --content_type application/pem-certificate-chain --response_code 200
  ```

### Test Body

#### Variations

1. Validate 201 Created response for Policy POST request with correct certificate chain provided by value
2. Validate 201 Created response for Policy POST request with correct certificate chain provided by reference
3. Validate 4xx error response for Policy POST request with incorrect certificate provided by value
4. Validate 4xx error response for Policy POST request with incorrect certificate chain provided by value
5. Validate 4xx error response for Policy POST request with incorrect certificate reference
6. Validate 4xx error response for Policy POST request with incorrect certificate provided by reference
7. Validate 4xx error response for Policy POST request with incorrect certificate chain provided by reference


#### Stimulus
Send HTTP POST to /Policies entrypoint of Policy Store with generated JWS object (replace X with current variation number):

- (TLSv1.2):

  `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.2 -X POST https://IF_PS_ESRP_IP_ADDRESS:PORT/Policies -H "Content-Type: application/json" -d @varX.json`

- (TLSv1.3):

  `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.3 -X POST https://IF_PS_ESRP_IP_ADDRESS:PORT/Policies -H "Content-Type: application/json" -d @varX.json`

- (TCP):

  `curl -X POST http://IF_PS_ESRP_IP_ADDRESS:PORT/Policies -H "Content-Type: application/json" -d @varX.json`

#### Response
* Variation  1
    - Policy Store responds with 201 Created
* Variation  2
    - Policy Store responds with 201 Created
    - Policy Store sends dereferencing HTTP GET to the URL matching value of "x5u" header field from stimulus JWS JSON body
* Variations  3-5
    - Policy Store responds with 4xx error message
* Variations  6-7
    - Policy Store responds with 4xx error message
    - Policy Store sends dereferencing HTTP GET to the URL matching value of "x5u" header field from stimulus JWS JSON body


VERDICT:
* PASSED - if Policy Store responded as expected
* FAILED - any other cases


### Test Postamble
#### Test System ESRP
* (Variations 1-2) remove Policy stored in the variation by sending HTTP DELETE with URL-encoded policyOwner, policyType and policyQueueName used in the variation, f.e.:

  - (TLSv1.2):

    `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.2 -X DELETE "https://IF_PS_ESRP_IP_ADDRESS:PORT/Policies?policyOwner=POLICY_OWNER&policyType=POLICY_TYPE&policyQueueName=POLICY_QUEUE_NAME"`

  - (TLSv1.3):

    `curl --cert test_system.crt --key test_system.key --cacert PCA.crt --tlsv1.3 -X DELETE "https://IF_PS_ESRP_IP_ADDRESS:PORT/Policies?policyOwner=POLICY_OWNER&policyType=POLICY_TYPE&policyQueueName=POLICY_QUEUE_NAME"`

  - (TCP):

    `curl -X DELETE "http://IF_PS_ESRP_IP_ADDRESS:PORT/Policies?policyOwner=POLICY_OWNER&policyType=POLICY_TYPE&policyQueueName=POLICY_QUEUE_NAME"`

* stop Wireshark (if still running)
* archive all logs generated
* disconnect interfaces from IUT
* (TLS) remove certificates

#### Test System LIS
* stop HTTP server (http_entry.py)
* stop Wireshark (if still running)
* archive all logs generated
* disconnect interfaces from IUT
* (TLS) remove certificates

#### Policy Store
* disconnect interfaces from Test System
* reconnect interfaces back to default

## Post-Test Conditions
### Test System ESRP / Test System LIS
* Test tools stopped
* interfaces disconnected from IUT

### Policy Store
* device connected back to default
* device in normal operating state

## Sequence Diagram
<!--
https://mermaid.live/edit#pako:eNq1lNFO2zAUhl_lyFegJZCkSQPWVGliaCsrEOFuk6bcGOe0WCR2d-KgdBUS78Ab8iRTUsrYQBOTmHJlnz_f-X2O9K-YsgUyznzfz42yZqbnPDcA7gIr5FBIuuyOpbWXHFQp61qr7qLSRJbeKWep5jCTZY256SE1fm_QKHyv5Zxk1YkBFpKcVnohjYNDcZaBrGGKtQOxrB1W_d1TZSY6XWZLrZYgnCV8qpmMxZ-wyVi8PafR1swSKCQHBRLOkNAobebbuem-jnNiHYK9Qur7e5Ox4PBFkpZOWwPhWtSV_NEoExw-TqcZZKdiCru9KY01vIGjrwKOxOkJbClLhMr1TfVMK-kQ1IXUBs6XcCXLBrfXzEz4o1EHvmdGQfjwzEYprOtZU5ZLOCCUDouXuI1e1-1mYL857lv22A-HU2iTBj6fTdb1yVg8bhsFAZx-gq0n7P82gBoGdze3yT9PQZvn5rDZF-zCL8GzM3n0iLhtX2R0eHdzm76e0Vda1fP83b-uLW5b5rE56YJxRw16rEKqZHdkq-6XnPVBkjMOOSMsmtbvIsVXtrSUs9xcM48tpPlmbbVBkG3mF4z3meKxZlFItwmTh1tCUyAd2MY4xtNk2EMYX7GWcT_a20nTMBkke3EQpfvBYOixJeNhnOwM4yTYH0R7QRzvD9Jrj_3oG4c7YRQHcZgk6SCMgjBMPSYbZ8XSqI0tLLSzdLyOyz41N-YO-8q9t-ufsRuutQ
-->

![image](../_assets/PS/TD_PS_018_Sequence_Diagram.png)


## Comments

Version:  010.3f.5.0.1

Date:     20261124

## Footnotes
[^1]: Wireshark - tool for packet tracing and anaylisis. Official website: https://www.wireshark.org/download.html
[^2]: Wireshark configuration to decrypt TLS packets: https://www.zoiper.com/en/support/home/article/162/How%20to%20decode%20SIP%20over%20TLS%20with%20Wireshark%20and%20Decrypting%20SDES%20Protected%20SRTP%20Stream
[^3]: TLS v1.3 session keys logging + Wireshark configuration to decrypt traffic: https://my.f5.com/manage/s/article/K50557518
[^4]: Openssl for Linux https://www.openssl.org/docs/
