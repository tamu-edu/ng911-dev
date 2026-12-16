import os
import sys

from parser import get_command_parser

sys.path.append(os.path.abspath("test_suite"))
sys.path.append(os.path.abspath("proxy_server"))

from proxy_server.api import run_management_server
from shutdown import graceful_shutdown
from test_suite.api import (
    decode_jws,
    generate_jws,
    generate_report,
    run,
    validate_configs,
)
from test_suite.api_utils import (
    get_last_commit_details,
    get_last_commit_hash,
    running_as_root,
)
from testing_tools.api import run_tests
from testing_tools.stub_server_regression_test.api import (
    run_stub_server_regression_tests,
)


def main():
    _parser = get_command_parser()
    args = _parser.parse_args()

    print(
        f"Launching Test Suite based on {get_last_commit_hash()} commit. Details: {get_last_commit_details()}"
    )

    if not running_as_root():
        print("⚠️ Test Suite have to be run as a root. ⚠️ Exiting...")
        return

    # Dispatch to the appropriate function
    if args.command == "validate":
        validate_configs(
            args.run_config,
            args.lab_config,
            args.lab_info,
            args.test_config,
            args.test_info,
            args.launch_config,
        )
    elif args.command == "gen_report":
        generate_report(
            args.json_file, args.report_type, args.filename, args.folder, args.detailed
        )
    elif args.command == "run":
        run(args.launch, args.use_rc, args.gen_rc)
    elif args.command == "generate_jws":
        print(
            generate_jws(
                payload_source=args.payload_file_path,
                cert_path=args.cert,
                key_path=args.key,
                key_password=args.password,
                output_file=args.output_file,
                cert_url=args.cert_url,
                disable_cert_url_checks=args.disable_cert_url_checks,
                disable_eddsa_checks=args.disable_eddsa_checks,
                policy_array=args.policy_array,
                raw_payload=args.raw_payload,
            )
        )
    elif args.command == "decode_jws":
        print(decode_jws(args.jws_file_path, args.key, args.password))
    elif args.command == "ms":
        run_management_server(host=args.host, port=int(args.port))
    elif args.command == "test_ag_pcap":
        run_tests(args.tests, args.report_file)
    elif args.command == "test_stub_server_regression":
        run_stub_server_regression_tests(args.launch)
    else:
        _parser.print_help()


if __name__ == "__main__":
    try:
        main()

    except KeyboardInterrupt:
        graceful_shutdown("KeyboardInterrupt (Ctrl+C)")

    except Exception as e:
        graceful_shutdown("Unhandled exception", e)
