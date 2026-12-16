POLICIES_URL_PART = "/Policies"

# Verdict messages
NOT_RUN = "NOT RUN -> No stimulus message found."
NO_PS_RESPONSE = "FAILED -> No Policy Store response to the HTTP request found"
NOT_RUN_NO_SETUP_POST = "NOT RUN -> No preliminary HTTP POST creating the policy found"
FAILED_NO_SETUP_POST_RESPONSE = (
    "FAILED -> No Policy Store response to the preliminary HTTP POST found"
)
NOT_RUN_SETUP_POST_REJECTED = (
    "NOT RUN -> Preliminary HTTP POST was not accepted by Policy Store. "
    "Expected: {expected}, Actual: {actual}"
)
