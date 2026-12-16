import os

from test_suite.api import create_rc
from test_suite.api_utils import (
    running_as_root,
    parse_launch_config,
    create_test_id,
    prepare_environment,
    logger_setup,
    parse_lab_config,
    generate_forward_conduit_config,
    check_forward_conduits_presence,
    stop_logger,
)
from test_suite.logger.error_parser_service import ErrorParserService
from test_suite.services.test_services.test_oracle import TestOracle
from testing_tools.stub_server_regression_test.utils import (
    capture_console,
    print_test_report,
)


def run_stub_server_regression_tests(
    launch_config_file: str = os.path.join(
        os.path.dirname(__file__), "launch_config_rt.yaml"
    ),
):
    if not running_as_root():
        print("⚠️ Test Suite have to be run as a root. ⚠️ Exiting...")
        return

    try:
        launch_config = parse_launch_config(launch_config_file)
        test_id = create_test_id(launch_config)
        prepare_environment(launch_config, launch_config_file, test_id)
        logger_setup(launch_config)
    except Exception as e:
        parsed_error = ErrorParserService(e, note="Method: run (setup)")
        parsed_error.pretty_print()
        parsed_error.send_to_log()
        return

    for test in launch_config.tests:
        try:
            with capture_console() as captured:
                lab_config = parse_lab_config(test, launch_config)

                forward_conduit_config = None
                if launch_config.global_config.type == "interoperability":
                    forward_conduit_config = generate_forward_conduit_config(lab_config)
                    lab_config.generate_prx_ifs(
                        forward_conduit_config=forward_conduit_config
                    )
                    check_forward_conduits_presence(lab_config, forward_conduit_config)

                run_config_service = create_rc(launch_config, test, lab_config)

                test_oracle = TestOracle(
                    lab_config=lab_config,
                    run_config=run_config_service.get_run_config(),
                    test_id=test_id,
                    fwd_conduit_config=forward_conduit_config,
                )
                test_oracle.prepare_variation_results()
                test_oracle.asses_var_results()
                test_oracle.calculate_general_verdict()

            print_test_report(test_oracle, captured.getvalue())

            stop_logger(launch_config)
        except Exception as e:
            parsed_error = ErrorParserService(e, note=f"Method: run (test {test_id})")
            parsed_error.pretty_print()
            parsed_error.send_to_log()
            continue


if __name__ == "__main__":
    run_stub_server_regression_tests()
