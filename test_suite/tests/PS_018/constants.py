NOT_RUN = "NOT RUN -> No stimulus message found."
NO_PS_RESPONSE = "FAILED -> No Policy Store response found."
NO_X5U = "NOT RUN -> No 'x5u' header found in the JWS of the stimulus message."

# Variations where certificate is provided by reference - Policy Store has to dereference "x5u"
REFERENCE_VARIATIONS = (2, 6, 7)
SUCCESS_VARIATIONS = (1, 2)

VARIATIONS = {
    "JWS_cert_chain_by_value": 1,
    "JWS_cert_chain_by_reference": 2,
    "JWS_incorrect_cert_by_value": 3,
    "JWS_incorrect_cert_chain_by_value": 4,
    "JWS_incorrect_cert_reference": 5,
    "JWS_incorrect_cert_by_reference": 6,
    "JWS_incorrect_cert_chain_by_reference": 7,
}
