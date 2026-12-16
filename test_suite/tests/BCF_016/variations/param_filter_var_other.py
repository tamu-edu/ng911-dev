from services.config.config_enum import FilterMessageType
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.config.types.lab_config import LabConfig
from services.config.types.test_config import MessageFilter


def get_filter_parameters_var_other(
    lab_config: LabConfig, filtering_options: list[MessageFilter]
):
    """
    Method to retrieve all required filtering params to work with the pcap file
    :param lab_config: LabConfig instance
    :param filtering_options: list of MessageFilter
    :return: Tuple of filtering parameters (stimulus_src_ip, stimulus_dst_ip, other_src_ip, other_dst_ip,
     stimulus_header_contains, other_header_contains,response_status_code), strings
    """
    messages_by_type = {m.message_type: m for m in filtering_options}
    stimulus = messages_by_type.get(FilterMessageType.STIMULUS)
    other = messages_by_type.get(FilterMessageType.OTHER)

    if not stimulus and not other:
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "parameters for filtering"
        )

    ip_by_interface_name = {}
    for entity in lab_config.entities:
        for interface in entity.interfaces:
            ip_by_interface_name[interface.name] = interface.ip

    stimulus_src_ip = ip_by_interface_name.get(stimulus.src_interface)
    stimulus_dst_ip = ip_by_interface_name.get(stimulus.dst_interface)
    other_src_ip = ip_by_interface_name.get(other.src_interface)
    other_dst_ip = ip_by_interface_name.get(other.dst_interface)

    if None in (stimulus_src_ip, stimulus_dst_ip):
        raise WrongConfigurationError(
            "It seems that the LabConfig does not contain required parameters for IP addresses"
        )

    stimulus_header_contains = stimulus.header_contains
    other_header_contains = other.header_contains

    if None in (stimulus_header_contains, stimulus_dst_ip):
        raise WrongConfigurationError(
            "It seems that the LabConfig does not contain header_contains for 'stimulus' or 'other' message types"
        )

    response_status_code = stimulus.response_status_code
    if not response_status_code:
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "response_status_code value"
        )

    return (
        stimulus_src_ip,
        stimulus_dst_ip,
        other_src_ip,
        other_dst_ip,
        stimulus_header_contains,
        other_header_contains,
        response_status_code,
    )
