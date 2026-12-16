import copy
from typing import Any, cast

TEST_CONFIG_SCHEMA = {
    "test_config": {
        "required": True,
        "type": dict,
        "schema": {
            "conformance": {
                "required": True,
                "type": dict,
                "schema": {
                    "tests": {
                        "required": True,
                        "type": list,
                        "schema": {
                            "name": {"required": True, "type": str},
                            "variations": {
                                "required": True,
                                "type": list,
                                "schema": {
                                    "name": {"required": True, "type": str},
                                    "description": {"required": False, "type": str},
                                    "interfaces": {
                                        "required": True,
                                        "type": list,
                                        "schema": {
                                            "name": {"required": True, "type": str},
                                            "port_names": {
                                                "required": True,
                                                "type": list,
                                            },
                                        },
                                    },
                                    "params": {
                                        "required": True,
                                        "type": dict,
                                        "schema": {
                                            "messages": {
                                                "required": True,
                                                "type": list,
                                                "schema": {
                                                    "action": {
                                                        "required": True,
                                                        "type": str,
                                                        "allowed": [
                                                            "receive",
                                                            "send",
                                                            "command",
                                                            "manual",
                                                        ],
                                                    },
                                                    "id": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "next_action": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "prompt": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "timeout": {
                                                        "required": False,
                                                        "type": int,
                                                    },
                                                    "prep_steps": {
                                                        "required": False,
                                                        "type": list,
                                                        "schema": {
                                                            "method_name": {
                                                                "required": False,
                                                                "type": str,
                                                            },
                                                            "kwargs": {
                                                                "required": False,
                                                                "type": dict,
                                                            },
                                                            "save_result_as": {
                                                                "required": False,
                                                                "type": str,
                                                            },
                                                        },
                                                    },
                                                    "type": {
                                                        "required": True,
                                                        "type": str,
                                                        "allowed": [
                                                            "SIP",
                                                            "HTTP",
                                                            "HTTPS",
                                                        ],
                                                    },
                                                    "if_name": {
                                                        "required": True,
                                                        "type": str,
                                                    },
                                                    "if_port_name": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "method": {
                                                        "required": True,
                                                        "type": [str, list],
                                                        "allowed": [
                                                            "INVITE",
                                                            "MESSAGE",
                                                            "ACK",
                                                            "BYE",
                                                            "CANCEL",
                                                            "REGISTER",
                                                            "OPTIONS",
                                                            "PRACK",
                                                            "SUBSCRIBE",
                                                            "NOTIFY",
                                                            "PUBLISH",
                                                            "INFO",
                                                            "REFER",
                                                            "UPDATE",
                                                            "GET",
                                                            "HEAD",
                                                            "PUT",
                                                            "POST",
                                                            "DELETE",
                                                            "OPTIONS",
                                                            "TRACE",
                                                            "CONNECT",
                                                            "PATCH",
                                                            "",
                                                        ],
                                                    },
                                                    "response_code": {
                                                        "required": False,
                                                        "type": [str, list],
                                                    },
                                                    "http_url": {
                                                        "required": False,
                                                        "type": [str, list],
                                                    },
                                                    "body": {
                                                        "required": False,
                                                        "type": [str, list],
                                                    },
                                                    "content_type": {
                                                        "required": False,
                                                        "type": [str, list],
                                                    },
                                                    "certificate_file": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "certificate_key": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "ssl_config_file": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "openssl_config_file": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "sipp_scenario": {
                                                        "required": False,
                                                        "type": dict,
                                                        "schema": {
                                                            "scenario_file_path": {
                                                                "required": False,
                                                                "type": str,
                                                            },
                                                            "dependencies": {
                                                                "required": False,
                                                                "type": list,
                                                            },
                                                            "kwargs": {
                                                                "required": False,
                                                                "type": dict,
                                                            },
                                                            "save_response_as": {
                                                                "required": False,
                                                                "type": str,
                                                            },
                                                            "save_log_as": {
                                                                "required": False,
                                                                "type": str,
                                                            },
                                                        },
                                                    },
                                                    "run_in_background": {
                                                        "required": False,
                                                        "type": str,
                                                        "allowed": ["True", "False"],
                                                    },
                                                },
                                            },
                                        },
                                    },
                                    "filtering_options": {
                                        "required": False,  # filtering_options optional
                                        "type": list,
                                        "schema": {
                                            "message_type": {
                                                "required": True,
                                                "type": str,
                                                "allowed": [
                                                    "stimulus",
                                                    "output",
                                                    "other",
                                                ],
                                            },
                                            "src_interface": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "dst_interface": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "sip_method": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "http_request_method": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "response_status_code": {
                                                "required": False,
                                                "type": [str, list],
                                            },
                                            "body_contains": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "header_contains": {
                                                "required": False,
                                                "type": str,
                                            },
                                        },
                                    },
                                },
                            },
                            "requirements": {
                                "required": True,
                                "type": list,
                                "schema": {
                                    "name": {"required": True, "type": str},
                                    "variations": {"required": True, "type": list},
                                },
                            },
                            "preamble_list": {
                                "required": False,
                                "type": list,
                                "schema": {
                                    "method_name": {"required": False, "type": str},
                                    "required_for": {"required": False, "type": list},
                                    "kwargs": {"required": False, "type": dict},
                                },
                            },
                            "postamble_list": {
                                "required": False,
                                "type": list,
                                "schema": {
                                    "method_name": {"required": False, "type": str},
                                    "kwargs": {"required": False, "type": dict},
                                },
                            },
                        },
                    },
                },
            },
        },
    }
}

TEST_INFO_SCHEMA = {
    "test_info": {
        "required": True,
        "type": dict,
        "schema": {
            "spec_name": {"required": True, "type": str},
            "spec_version": {"required": True, "type": str},
        },
    }
}

RUN_CONFIG_SCHEMA = {
    "run_config": {
        "required": True,
        "type": dict,
        "schema": {
            "output_folder": {"required": True, "type": str},
            "global": {
                "required": True,
                "type": dict,
                "schema": {
                    "response_timeout": {"required": False, "type": int},
                    "type": {"required": True, "type": str},
                    "report_files": {
                        "required": True,
                        "type": dict,
                        "schema": {
                            "output_folder_path": {"required": True, "type": str},
                            "prefix": {"required": True, "type": str},
                            "suffix": {"required": False, "type": str},
                            "detailed_view": {"required": False, "type": bool},
                            "types": {"required": True, "type": list},
                        },
                    },
                    "id_summary": {
                        "required": True,
                        "type": dict,
                        "schema": {
                            "lab": {
                                "required": True,
                                "type": dict,
                                "schema": {
                                    "name": {"required": True, "type": str},
                                    "accred_status": {"required": True, "type": str},
                                    "accred_ref": {"required": True, "type": str},
                                    "accred_auth": {"required": True, "type": str},
                                    "addr_line_1": {"required": True, "type": str},
                                    "addr_line_2": {"required": True, "type": str},
                                    "city": {"required": True, "type": str},
                                    "state": {"required": True, "type": str},
                                    "country": {"required": True, "type": str},
                                    "zip": {"required": True, "type": str},
                                    "url": {"required": True, "type": str},
                                    "eng_name": {"required": True, "type": str},
                                },
                            },
                            "supplier": {
                                "required": True,
                                "type": dict,
                                "schema": {
                                    "name": {"required": True, "type": str},
                                    "addr_line_1": {"required": True, "type": str},
                                    "addr_line_2": {"required": True, "type": str},
                                    "city": {"required": True, "type": str},
                                    "state": {"required": True, "type": str},
                                    "country": {"required": True, "type": str},
                                    "zip": {"required": True, "type": str},
                                    "url": {"required": True, "type": str},
                                },
                            },
                            "iut": {
                                "required": True,
                                "type": dict,
                                "schema": {
                                    "type": {"required": True, "type": str},
                                    "name": {"required": True, "type": str},
                                    "version": {"required": True, "type": str},
                                    "date_of_receipt": {"required": True, "type": str},
                                    "location": {"required": True, "type": str},
                                    "cs_id": {"required": True, "type": str},
                                },
                            },
                            "test_env": {
                                "required": True,
                                "type": dict,
                                "schema": {
                                    "ixit_id": {"required": True, "type": str},
                                    "spec_name": {"required": True, "type": str},
                                    "spec_version": {"required": True, "type": str},
                                    "test_period_start": {
                                        "required": True,
                                        "type": str,
                                    },
                                    "test_period_end": {"required": True, "type": str},
                                    "log_ref": {"required": False, "type": str},
                                    "log_ret_date": {"required": False, "type": str},
                                },
                            },
                        },
                    },
                    "log": {
                        "required": True,
                        "type": dict,
                        "schema": {
                            "level": {"required": True, "type": str},
                            "output_file": {"required": True, "type": str},
                        },
                    },
                    "comments": {
                        "required": True,
                        "type": list,
                        "schema": {
                            "author": {"required": True, "type": str},
                            "comment": {"required": True, "type": str},
                        },
                    },
                },
            },
            "tests": {
                "required": False,
                "type": list,  # <-- Changed from dict to list
                "schema": {  # This describes each element of the list
                    "name": {"required": True, "type": str},
                    "requirements": {
                        "required": True,
                        "type": list,
                        "schema": {
                            "name": {"required": True, "type": str},
                            "variations": {
                                "required": True,
                                "type": list,
                            },  # list of strings
                        },
                    },
                    "variations": {
                        "required": True,
                        "type": list,
                        "schema": {
                            "name": {"required": True, "type": str},
                            "description": {"required": False, "type": str},
                            "interfaces": {
                                "required": True,
                                "type": list,
                                "schema": {
                                    "name": {"required": True, "type": str},
                                    "port_names": {"required": True, "type": list},
                                },
                            },
                            "mode": {
                                "required": True,
                                "type": str,
                                "allowed": ["pcap", "online"],
                            },
                            "pcap_file": {"required": False, "type": str},  # optional
                            "params": {
                                "required": False,  # params optional
                                "type": dict,
                                "schema": {
                                    "messages": {
                                        "required": True,
                                        "type": list,
                                        "schema": {
                                            "action": {
                                                "required": True,
                                                "type": str,
                                                "allowed": [
                                                    "receive",
                                                    "send",
                                                    "command",
                                                    "manual",
                                                ],
                                            },
                                            "id": {"required": False, "type": str},
                                            "next_action": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "prompt": {"required": False, "type": str},
                                            "timeout": {"required": False, "type": int},
                                            "prep_steps": {
                                                "required": False,
                                                "type": list,
                                                "schema": {
                                                    "method_name": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "kwargs": {
                                                        "required": False,
                                                        "type": dict,
                                                    },
                                                    "save_result_as": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                },
                                            },
                                            "type": {
                                                "required": True,
                                                "type": str,
                                                "allowed": ["SIP", "HTTP", "HTTPS"],
                                            },
                                            "if_name": {"required": True, "type": str},
                                            "if_port_name": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "method": {
                                                "required": True,
                                                "type": [str, list],
                                                "allowed": [
                                                    "INVITE",
                                                    "MESSAGE",
                                                    "ACK",
                                                    "BYE",
                                                    "CANCEL",
                                                    "REGISTER",
                                                    "OPTIONS",
                                                    "PRACK",
                                                    "SUBSCRIBE",
                                                    "NOTIFY",
                                                    "PUBLISH",
                                                    "INFO",
                                                    "REFER",
                                                    "UPDATE",
                                                    "GET",
                                                    "HEAD",
                                                    "PUT",
                                                    "POST",
                                                    "DELETE",
                                                    "OPTIONS",
                                                    "TRACE",
                                                    "CONNECT",
                                                    "PATCH",
                                                    "",
                                                ],
                                            },
                                            "response_code": {
                                                "required": False,
                                                "type": [str, list],
                                            },
                                            "http_url": {
                                                "required": False,
                                                "type": [str, list],
                                            },
                                            "body": {
                                                "required": False,
                                                "type": [str, list],
                                            },
                                            "content_type": {
                                                "required": False,
                                                "type": [str, list],
                                            },
                                            "certificate_file": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "certificate_key": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "ssl_config_file": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "openssl_config_file": {
                                                "required": False,
                                                "type": str,
                                            },
                                            "sipp_scenario": {
                                                "required": False,
                                                "type": dict,
                                                "schema": {
                                                    "scenario_file_path": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "dependencies": {
                                                        "required": False,
                                                        "type": list,
                                                    },
                                                    "kwargs": {
                                                        "required": False,
                                                        "type": dict,
                                                    },
                                                    "save_response_as": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                    "save_log_as": {
                                                        "required": False,
                                                        "type": str,
                                                    },
                                                },
                                            },
                                            "run_in_background": {
                                                "required": False,
                                                "type": str,
                                                "allowed": ["True", "False"],
                                            },
                                        },
                                    }
                                },
                            },
                            "filtering_options": {
                                "required": False,  # filtering_options optional
                                "type": list,
                                "schema": {
                                    "message_type": {
                                        "required": True,
                                        "type": str,
                                        "allowed": ["stimulus", "output", "other"],
                                    },
                                    "src_interface": {"required": False, "type": str},
                                    "dst_interface": {"required": False, "type": str},
                                    "sip_method": {"required": False, "type": str},
                                    "http_request_method": {
                                        "required": False,
                                        "type": str,
                                    },
                                    "response_status_code": {
                                        "required": False,
                                        "type": [str, list],
                                    },
                                    "body_contains": {"required": False, "type": str},
                                    "header_contains": {"required": False, "type": str},
                                },
                            },
                        },
                    },
                    "preamble_list": {
                        "required": False,
                        "type": list,
                        "schema": {
                            "method_name": {"required": False, "type": str},
                            "required_for": {"required": False, "type": list},
                            "kwargs": {"required": False, "type": dict},
                        },
                    },
                    "postamble_list": {
                        "required": False,
                        "type": list,
                        "schema": {
                            "method_name": {"required": False, "type": str},
                            "kwargs": {"required": False, "type": dict},
                        },
                    },
                },
            },
        },
    }
}

LAB_CONFIG_SCHEMA = {
    "lab_config": {
        "required": True,
        "type": dict,
        "schema": {
            "pca_certificate_file": {"required": False, "type": str},
            "pca_certificate_key": {
                "required": False,
                "type": str,
                "extra_checks": [
                    "if_certificate_path_valid",
                ],
            },
            "test_suite_host_ip": {
                "required": True,
                "type": str,
                "extra_checks": ["if_ip_valid", "if_test_suite_host_ip_valid"],
            },
            "entities": {
                "required": True,
                "type": list,
                "schema": {
                    "name": {"required": True, "type": str},
                    "mode": {
                        "required": True,
                        "type": str,
                        "allowed": ["REAL_DEVICE", "STUB_SERVER"],
                    },
                    "role": {
                        "required": True,
                        "type": list,
                        "allowed": [
                            "SENDER",
                            "RECEIVER",
                            "IUT",
                            "OTHER",
                            "PROXY_SERVER",
                            "FORWARD_SERVER",
                        ],
                    },
                    "function": {
                        "required": True,
                        "type": str,
                        "allowed": [
                            "OSP",
                            "BCF",
                            "ESRP",
                            "ECRF-LVF",
                            "PS",
                            "LOG",
                            "CHFE",
                            "BRIDGE",
                            "LIS",
                            "ADR",
                            "PROXY",
                            "FORWARD",
                        ],
                    },
                    "fqdn": {
                        "required": False,
                        "type": str,
                        "nullable": True,
                        "extra_checks": [
                            "if_fqdn_valid",
                        ],
                    },
                    "ip_range": {
                        "required": False,
                        "type": str,
                        "nullable": True,
                    },
                    "ssh": {
                        "required": True,
                        "type": dict,
                        "schema": {
                            "user": {"required": True, "type": str},
                            "ssh_key": {"required": True, "type": str},
                        },
                    },
                    "certificate_file": {
                        "required": False,
                        "type": str,
                        "extra_checks": [
                            "if_certificate_path_valid",
                        ],
                    },
                    "certificate_key": {
                        "required": False,
                        "type": str,
                        "extra_checks": [
                            "if_certificate_path_valid",
                        ],
                    },
                    "api_http_url_prefix": {"required": False, "type": str},
                    "api": {
                        "required": False,
                        "type": dict,
                    },
                    "interfaces": {
                        "required": True,
                        "type": list,
                        "schema": {
                            "name": {"required": True, "type": str},
                            "fqdn": {
                                "required": False,
                                "type": str,
                                "nullable": True,
                                "extra_checks": [
                                    "if_fqdn_valid",
                                ],
                            },
                            "ip": {
                                "required": True,
                                "type": str,
                                "extra_checks": [
                                    "if_ip_valid",
                                    "if_ip_functional_valid",
                                ],
                            },
                            "mask": {
                                "required": True,
                                "type": str,
                                "extra_checks": [
                                    "if_subnet_mask_valid",
                                ],
                            },
                            "gateway": {
                                "required": False,
                                "type": str,
                                "nullable": True,
                            },
                            "dns": {
                                "required": False,
                                "type": list,
                                "extra_checks": [
                                    "if_dns_list_valid",
                                ],
                                "nullable": True,
                            },
                            "port_mapping": {
                                "required": True,
                                "type": list,
                                "schema": {
                                    "protocol": {
                                        "required": True,
                                        "type": str,
                                        "extra_checks": [
                                            "if_protocol_valid",
                                        ],
                                    },
                                    "port": {
                                        "required": True,
                                        "type": int,
                                        "extra_checks": [
                                            "if_port_valid",
                                        ],
                                    },
                                    "transport_protocol": {
                                        "required": True,
                                        "type": str,
                                        "extra_checks": [
                                            "if_transport_protocol_valid",
                                        ],
                                    },
                                },
                            },
                        },
                    },
                },
            },
        },
    }
}

LAB_INFO_SCHEMA = {
    "lab_info": {
        "required": True,
        "type": dict,
        "schema": {
            "name": {"required": True, "type": str},
            "accred_status": {"required": True, "type": str},
            "accred_ref": {"required": True, "type": str},
            "accred_auth": {"required": True, "type": str},
            "addr_line_1": {"required": True, "type": str},
            "addr_line_2": {"required": True, "type": str},
            "city": {"required": True, "type": str},
            "state": {"required": True, "type": str},
            "country": {"required": True, "type": str},
            "zip": {"required": True, "type": str},
            "url": {"required": True, "type": str},
        },
    }
}

LAUNCH_CONFIG_SCHEMA = {
    "launch_config": {
        "required": True,
        "type": dict,
        "schema": {
            "output_folder": {"required": True, "type": str},
            "global_config": {
                "required": True,
                "type": dict,
                "schema": {
                    "lab_info": {"required": True, "type": str},
                    "type": {"required": True, "type": str},
                    "report_files": {
                        "required": True,
                        "type": dict,
                        "schema": {
                            "output_folder_path": {"required": True, "type": str},
                            "prefix": {"required": True, "type": str},
                            "suffix": {"required": False, "type": str},
                            "detailed_view": {"required": False, "type": bool},
                            "types": {"required": True, "type": list},
                        },
                    },
                    "id_summary": {
                        "required": True,
                        "type": dict,
                        "schema": {
                            "eng_name": {"required": True, "type": str},
                            "supplier": {
                                "required": True,
                                "type": dict,
                                "schema": {
                                    "name": {"required": True, "type": str},
                                    "addr_line_1": {"required": True, "type": str},
                                    "addr_line_2": {"required": True, "type": str},
                                    "city": {"required": True, "type": str},
                                    "state": {"required": True, "type": str},
                                    "country": {"required": True, "type": str},
                                    "zip": {"required": True, "type": str},
                                    "url": {"required": True, "type": str},
                                },
                            },
                            "test_env": {
                                "required": True,
                                "type": dict,
                                "schema": {
                                    "ixit_id": {"required": True, "type": str},
                                    "test_method": {"required": True, "type": str},
                                    "test_period_start": {
                                        "required": True,
                                        "type": str,
                                    },
                                    "test_period_end": {"required": True, "type": str},
                                    "log_ref": {"required": False, "type": str},
                                    "log_ret_date": {"required": False, "type": str},
                                },
                            },
                        },
                    },
                    "log": {
                        "required": True,
                        "type": dict,
                        "schema": {
                            "level": {"required": True, "type": str},
                            "output_file": {"required": True, "type": str},
                            "dev_mode": {"required": False, "type": bool},
                            "show_timestamps": {"required": False, "type": bool},
                        },
                    },
                    "comments": {
                        "required": True,
                        "type": list,
                        "schema": {
                            "author": {"required": True, "type": str},
                            "comment": {"required": True, "type": str},
                        },
                    },
                },
            },
            "tests": {
                "required": True,
                "type": list,
                "schema": {
                    "iut": {
                        "required": True,
                        "type": dict,
                        "schema": {
                            "type": {
                                "required": True,
                                "type": str,
                                "allowed": [
                                    "OSP",
                                    "BCF",
                                    "ESRP",
                                    "ECRF-LVF",
                                    "PS",
                                    "LOG",
                                    "CHFE",
                                    "BRIDGE",
                                    "LIS",
                                    "ADR",
                                    "RT",
                                    "IO",
                                    "interoperability",
                                    "interop",
                                    "INTEROP",
                                ],
                            },
                            "name": {"required": True, "type": str},
                            "version": {"required": True, "type": str},
                            "date_of_receipt": {"required": True, "type": str},
                            "location": {"required": True, "type": str},
                            "cs_id": {"required": True, "type": str},
                        },
                    },
                    "lab_config": {"required": True, "type": str},
                    "forward_conduit_config": {"required": False, "type": str},
                    "requirements": {"required": True, "type": list},
                    "definition_mode": {"required": False, "type": bool},
                },
            },
        },
    },
}

FORWARD_CONDUIT_CONFIG_SCHEMA = {
    "forward_conduits": {
        "required": True,
        "type": list,
        "schema": {
            "name": {"required": True, "type": str},
            "from_if": {"required": True, "type": str},
            "to_if": {"required": True, "type": str},
            "proxy_if": {"required": True, "type": str},
        },
    }
}

BASE_CONFIG_SCHEMA = {
    "test_config": {
        "required": True,
        "type": str,
        "nested_yaml": True,
        "schema": TEST_CONFIG_SCHEMA,
    },
    "lab_config": {
        "required": True,
        "type": str,
        "nested_yaml": True,
        "schema": LAB_CONFIG_SCHEMA,
    },
    "run_config": {
        "required": False,
        "type": str,
        "nested_yaml": True,
        "schema": RUN_CONFIG_SCHEMA,
    },
}


# ============================================================
# Declarative Configuration Schemas
# ============================================================

# Reuse the existing TestConfig variation schema.
# Execution parameters must follow the legacy contract.

_LEGACY_TC_SCHEMA = cast(
    dict[str, Any],
    TEST_CONFIG_SCHEMA["test_config"]["schema"],
)
_LEGACY_TEST_SCHEMA = cast(
    dict[str, Any], _LEGACY_TC_SCHEMA["conformance"]["schema"]["tests"]["schema"]
)
_LEGACY_VARIATION_SCHEMA = cast(
    dict[str, Any], _LEGACY_TEST_SCHEMA["variations"]["schema"]
)


# ------------------------------------------------------------
# Standalone Variation Definition
# ------------------------------------------------------------

VARIATION_DEFINITION_SCHEMA = copy.deepcopy(_LEGACY_VARIATION_SCHEMA)

# Filtering belongs to TD.yaml, not Variation.yaml.
VARIATION_DEFINITION_SCHEMA.pop("filtering_options", None)

VARIATION_DEFINITION_SCHEMA["description"]["required"] = True


# ------------------------------------------------------------
# Evidence Filter
# ------------------------------------------------------------

_EVIDENCE_FILTER_SCHEMA = copy.deepcopy(
    _LEGACY_VARIATION_SCHEMA["filtering_options"]["schema"]
)

_PACKET_PREDICATE_SCHEMA = {
    "field": {
        "required": True,
        "type": str,
    },
    "operator": {
        "required": True,
        "type": str,
    },
    "value": {
        "required": False,
        "type": [
            str,
            int,
            float,
            bool,
            list,
            dict,
            type(None),
        ],
    },
}

_EVIDENCE_FILTER_SCHEMA.update(
    {
        "id": {
            "required": True,
            "type": str,
        },
        "sip_response_method": {
            "required": False,
            "type": str,
        },
        "packet_type": {
            "required": False,
            "type": [str, list],
        },
        "collection_mode": {
            "required": False,
            "type": str,
        },
        "predicates": {
            "required": False,
            "type": list,
            "schema": _PACKET_PREDICATE_SCHEMA,
        },
    }
)


# ------------------------------------------------------------
# Check Definition
# ------------------------------------------------------------

_CHECK_PREP_STEP_SCHEMA = {
    "method_name": {"required": True, "type": str},
    "kwargs": {"required": False, "type": dict},
    "save_result_as": {"required": True, "type": str},
}

_CHECK_DEFINITION_SCHEMA = {
    "name": {"required": True, "type": str},
    "check": {"required": True, "type": str},
    "evidence": {"required": True, "type": [str, list]},
    "parameters": {"required": False, "type": dict},
    "precondition": {"required": False, "type": [dict, bool]},
    "precondition_error": {"required": False, "type": str},
    "prep_steps": {
        "required": False,
        "type": list,
        "schema": _CHECK_PREP_STEP_SCHEMA,
    },
}

_VARIATION_SPECIFIC_CHECKS_SCHEMA = {
    "variation": {"required": True, "type": str},
    "include": {
        "required": False,
        "type": list,
        "schema": _CHECK_DEFINITION_SCHEMA,
    },
    "exclude": {
        "required": False,
        "type": list,
    },
}

# ------------------------------------------------------------
# Test Description
# ------------------------------------------------------------

TEST_DESCRIPTION_SCHEMA = {
    "test_id": {
        "required": True,
        "type": str,
    },
    "definitions": {
        "required": True,
        "type": dict,
    },
    "variations": {
        "required": True,
        "type": list,
        "schema": {
            "name": {
                "required": True,
                "type": str,
            },
            "ref": {
                "required": True,
                "type": str,
            },
            "filtering_options": {
                "required": False,
                "type": list,
                "schema": _EVIDENCE_FILTER_SCHEMA,
            },
        },
    },
    "requirements": {
        "required": True,
        "type": list,
        "schema": {
            "name": {
                "required": True,
                "type": str,
            },
            "variations": {
                "required": False,
                "type": list,
            },
            "checks": {
                "required": False,
                "type": list,
                "schema": _CHECK_DEFINITION_SCHEMA,
            },
            "variation_specific_checks": {
                "required": False,
                "type": list,
                "schema": _VARIATION_SPECIFIC_CHECKS_SCHEMA,
            },
        },
    },
}
