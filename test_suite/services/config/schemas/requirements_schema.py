from .requirements_schema_PS import REQUIREMENTS_SCHEMA as PS
from .requirements_schema_BCF import REQUIREMENTS_SCHEMA as BCF
from .requirements_schema_CHFE import REQUIREMENTS_SCHEMA as CHFE
from .requirements_schema_LIS import REQUIREMENTS_SCHEMA as LIS
from .requirements_schema_BRIDGE import REQUIREMENTS_SCHEMA as BRIDGE
from .requirements_schema_ECRF import REQUIREMENTS_SCHEMA as ECRF
from .requirements_schema_ESRP import REQUIREMENTS_SCHEMA as ESRP
from .requirements_schema_LOG import REQUIREMENTS_SCHEMA as LOG
from .requirements_schema_ECRF_LVF import REQUIREMENTS_SCHEMA as ECRF_LVF
from .requirements_schema_LVF import REQUIREMENTS_SCHEMA as LVF
from .requirements_schema_INTEROP import REQUIREMENTS_SCHEMA as INTEROP
from .requirements_schema_RT import REQUIREMENTS_SCHEMA as RT

REQUIREMENTS_SCHEMA = {
    **PS,
    **BCF,
    **CHFE,
    **LIS,
    **BRIDGE,
    **ECRF,
    **LOG,
    **ECRF_LVF,
    **ESRP,
    **LVF,
    **INTEROP,
    **RT,
}
