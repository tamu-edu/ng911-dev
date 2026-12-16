NOT_RUN = "NOT RUN -> No stimulus message found."

VARIATION_PSAP = "Blind_transfer_to_another_PSAP"
VARIATION_ENTITY = "Blind_transfer_to_other_entity"
VARIATIONS = (VARIATION_PSAP, VARIATION_ENTITY)

# Transfer targets configured on the CHFE (hard-coded in the SIPp scenarios)
EXPECTED_PSAP_URI = "sip:chfe2@psap2.ng911.dev.lab"
EXPECTED_ENTITY_NUMBER = "+12025550123"

NOTIFY_EVENT = "refer"
NOTIFY_SIPFRAG = "SIP/2.0 100 Trying"

BRIDGE_INTERFACE = "IF_BRIDGE_CHFE"
CHFE_BRIDGE_INTERFACE = "IF_CHFE_BRIDGE"
